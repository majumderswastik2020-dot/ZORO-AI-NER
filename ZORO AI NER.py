"""
ZORO NER VOICE-ONLY - 100% Voice Command for Robot (No Buttons)
Elderly dementia - 4 cognitive games fully voice-controlled + reminders + dashboard
"""
import os, re, json, time, random, threading
from datetime import datetime
from pathlib import Path
import sys, asyncio
import speech_recognition as sr
import pygame
import edge_tts
from groq import Groq

DATA_DIR = Path("zoro_data")
DATA_DIR.mkdir(exist_ok=True)
def _load_json(path: Path, default):
    if not path.exists(): return default
    try:
        with open(path, "r", encoding="utf-8") as f: return json.load(f)
    except: return default
def _save_json(path: Path, data):
    tmp = path.with_suffix(".tmp")
    with open(tmp, "w", encoding="utf-8") as f: json.dump(data, f, indent=2, ensure_ascii=False)
    tmp.replace(path)

# 1. EMOTION
class EmotionEngine:
    EMOTIONS = ["happiness","sadness","anger","stress","excitement","fear","love","boredom"]
    POSITIVE_WORDS = {"love","great","awesome","happy","joy","w","win","fire","bet","thanks","good","amazing","hype","lit","best","slay","goat","fr","yess","lets go","excited","grateful","blessed","proud","wonderful","haha","lol"}
    NEGATIVE_WORDS = {"sad","hate","angry","stress","cooked","tired","bad","worst","l","trash","boring","bored","depressed","mad","upset","cry","lonely","hurt","pain","anxious","nervous","scared","fear","worried","guilt","sorry","miss","hopeless"}
    LOVE_WORDS = {"love","care","miss","appreciate","heart","always","need you"}
    FEAR_WORDS = {"scared","fear","anxious","nervous","worried","afraid","panic"}
    HALF_LIFE_H = {"happiness":4.0, "sadness":10.0, "anger":2.0, "stress":5.0, "excitement":3.0, "fear":3.5, "love":12.0, "boredom":6.0}
    BASELINES = {"happiness":52, "sadness":14, "anger":8, "stress":18, "excitement":38, "fear":10, "love":35, "boredom":20}
    def __init__(self, path=None):
        self.path = Path(path) if path else DATA_DIR / "emotions.json"
        data = _load_json(self.path, None)
        if data is None:
            data = {e: self.BASELINES[e] for e in self.EMOTIONS}
            data.update({"last_update": datetime.now().isoformat(),"mood":"neutral","energy":70,"valence":0.0,"arousal":0.4,"history":[],"last_trigger":None,"empathy":55})
            _save_json(self.path, data)
        for e in self.EMOTIONS:
            if e not in data: data[e]=self.BASELINES[e]
        for k in ["energy","valence","arousal","empathy","last_trigger"]:
            if k not in data: data[k]={"energy":70,"valence":0.0,"arousal":0.4,"empathy":55,"last_trigger":None}[k]
        self.data=data
    def _save(self): self.data["last_update"]=datetime.now().isoformat(); _save_json(self.path,self.data)
    def _intensity(self, text: str) -> float:
        intensity=1.0
        if "!!" in text or "??" in text: intensity+=0.35
        if text.isupper() and len(text)>4: intensity+=0.25
        if re.search(r"(.)\1{2,}", text): intensity+=0.15
        return min(1.8,max(0.7,intensity))
    def decay(self):
        try: last=datetime.fromisoformat(self.data.get("last_update", datetime.now().isoformat()))
        except: last=datetime.now()
        hours=(datetime.now()-last).total_seconds()/3600
        if hours<0.04: return
        for e in self.EMOTIONS:
            half=self.HALF_LIFE_H[e]; factor=1-pow(0.5,hours/half); b=self.BASELINES[e]
            self.data[e]+=(b-self.data[e])*factor*0.9; self.data[e]=max(0,min(100,round(self.data[e],1)))
        self.data["energy"]=round(max(10,min(100,self.data["energy"]+(hours*3.0 if self.data["stress"]<=60 else -hours*2.5))),1)
        self._recalc_pad(); self.data["mood"]=self.get_mood(); self._save()
    def _recalc_pad(self):
        h,s,a,st,ex,f,love,bored=[self.data[e] for e in self.EMOTIONS]
        valence=(h*0.35+love*0.25+ex*0.15-s*0.45-a*0.25-st*0.2-f*0.2-bored*0.15)/100
        arousal=(ex*0.35+a*0.3+st*0.25+f*0.2+h*0.1-bored*0.3)/100
        self.data["valence"]=max(-1,min(1,round(valence,3))); self.data["arousal"]=max(0,min(1,round(arousal,3)))
    def _apply_inertia(self, emotion: str, delta: float):
        hist=self.data.get("history",[])[-6:]
        if hist:
            recent=[h.get(emotion,self.BASELINES[emotion]) for h in hist if emotion in h]
            if recent:
                avg=sum(recent)/len(recent)
                if (delta>0 and self.data[emotion]>avg+10) or (delta<0 and self.data[emotion]<avg-10): delta*=0.65
        self.data[emotion]=max(0,min(100,self.data[emotion]+delta))
    def update_from_text(self, text: str, relationship_affinity: float = 20):
        t=text.lower(); intensity=self._intensity(text); empathy_boost=1.0+(relationship_affinity/100)*0.6
        pos=sum(1 for w in self.POSITIVE_WORDS if w in t); neg=sum(1 for w in self.NEGATIVE_WORDS if w in t)
        love_hit=sum(1 for w in self.LOVE_WORDS if w in t); fear_hit=sum(1 for w in self.FEAR_WORDS if w in t)
        if pos>0:
            self._apply_inertia("happiness",pos*5.0*intensity*(0.9+empathy_boost*0.15)); self._apply_inertia("excitement",pos*4.2*intensity)
            self._apply_inertia("sadness",-pos*2.8*intensity); self._apply_inertia("boredom",-pos*2.5*intensity)
            if love_hit>0: self._apply_inertia("love",love_hit*6.5*intensity*empathy_boost)
            self.data["energy"]=min(100,self.data["energy"]+pos*1.2)
        if neg>0:
            self._apply_inertia("sadness",neg*4.8*intensity*empathy_boost); self._apply_inertia("stress",neg*3.2*intensity)
            self._apply_inertia("fear",fear_hit*5.0*intensity); self._apply_inertia("happiness",-neg*3.5*intensity)
            if any(w in t for w in ["hate","angry","mad","pissed"]): self._apply_inertia("anger",neg*5.2*intensity)
            self.data["energy"]=max(10,self.data["energy"]-neg*1.5)
        if love_hit>0 and pos==0: self._apply_inertia("love",love_hit*5.0*intensity*empathy_boost); self._apply_inertia("happiness",love_hit*3.0*intensity)
        for e in self.EMOTIONS: self.data[e]=max(0,min(100,round(self.data[e],1)))
        self._recalc_pad(); self.data["mood"]=self.get_mood(); self.data["last_trigger"]="positive" if pos>neg else "negative" if neg>pos else "neutral"
        snap={e:self.data[e] for e in self.EMOTIONS}; snap.update({"t":datetime.now().isoformat(),"text":text[:120],"pos":pos,"neg":neg,"intensity":round(intensity,2),"valence":self.data["valence"]})
        self.data.setdefault("history",[]).append(snap); self.data["history"]=self.data["history"][-80:]; self._save()
        return {"positive":pos>neg,"negative":neg>pos,"pos":pos,"neg":neg,"intensity":intensity}
    def boost(self, emotion: str, delta: float):
        if emotion in self.EMOTIONS: self._apply_inertia(emotion,delta); self._recalc_pad(); self.data["mood"]=self.get_mood(); self._save()
    def get_mood(self) -> str:
        h,s,a,st,ex,f,love,bored=[self.data[e] for e in self.EMOTIONS]; v,ar=self.data.get("valence",0),self.data.get("arousal",0.4); energy=self.data.get("energy",70)
        if s>65 and love>60: return "bittersweet"
        if a>62: return "angry"
        if f>60 and st>55: return "anxious"
        if s>60 and energy<35: return "exhausted_sad"
        if s>58: return "sad"
        if st>68: return "stressed"
        if bored>65 and ar<0.35: return "bored"
        if ex>72 and h>62 and ar>0.65: return "hyped"
        if love>70 and h>60: return "loved"
        if h>68 and love>55: return "happy"
        if h>60 and ar>0.5: return "happy"
        if v>0.15 and energy>65: return "content"
        if v<-0.25: return "low"
        if energy<30: return "tired"
        return "neutral"
    def get_state(self): return {e:self.data[e] for e in self.EMOTIONS} | {"mood":self.get_mood(),"valence":self.data.get("valence",0),"arousal":self.data.get("arousal",0.4),"energy":self.data.get("energy",70),"empathy":self.data.get("empathy",55)}
    def human_feeling(self) -> str:
        s=self.get_state(); m=s["mood"]
        mapping={"bittersweet":f"bittersweet (sadness {s['sadness']:.0f})","angry":f"irritated (anger {s['anger']:.0f})","anxious":f"anxious (fear {s['fear']:.0f})","exhausted_sad":f"drained (energy {s['energy']:.0f})","sad":f"down (sadness {s['sadness']:.0f})","stressed":f"stressed ({s['stress']:.0f})","bored":f"bored ({s['boredom']:.0f})","hyped":f"hyped (excitement {s['excitement']:.0f})","loved":f"loved (love {s['love']:.0f})","happy":f"happy ({s['happiness']:.0f})","content":f"content","low":f"low","tired":f"tired (energy {s['energy']:.0f})","neutral":f"neutral"}
        return mapping.get(m,f"feeling {m}")
    def emotion_based_prompt_snippet(self) -> str:
        s=self.get_state()
        return (f"[ZORO HUMAN EMOTION — {self.human_feeling()} | happy:{s['happiness']:.0f} sad:{s['sadness']:.0f} anger:{s['anger']:.0f} stress:{s['stress']:.0f} excited:{s['excitement']:.0f} fear:{s['fear']:.0f} love:{s['love']:.0f} bored:{s['boredom']:.0f} energy:{s['energy']:.0f}]")
    def face_for_mood(self) -> str: return {"happy":"HAPPY","hyped":"HYPED","loved":"HAPPY","content":"HAPPY","bittersweet":"SAD","sad":"SAD","exhausted_sad":"SAD","low":"SAD","angry":"SAD","anxious":"THINKING","stressed":"THINKING","bored":"CHILL","tired":"THINKING","neutral":"CHILL"}.get(self.get_mood(),"CHILL")

class RelationshipSystem:
    TIERS=["Unknown","Acquaintance","Friend","Close Friend","Best Friend","Family"]; THRESHOLDS=[0,15,35,55,75,90]
    def __init__(self, path=None):
        self.path=Path(path) if path else DATA_DIR/"relationship.json"
        data=_load_json(self.path,None)
        if data is None:
            data={"trust":10,"respect":10,"friendship":5,"affinity":8,"tier":"Unknown","conversations":0,"last_seen":None}
            _save_json(self.path,data)
        self.data=data
    def _save(self): _save_json(self.path,self.data)
    def _recalc(self):
        aff=round((self.data["trust"]*0.35+self.data["respect"]*0.25+self.data["friendship"]*0.4),1); self.data["affinity"]=max(0,min(100,aff))
        tier="Unknown"
        for th,name in zip(self.THRESHOLDS,self.TIERS):
            if aff>=th: tier=name
        self.data["tier"]=tier
    def on_interaction(self, positive: bool, negative: bool):
        if positive: self.data["trust"]=min(100,self.data["trust"]+1.2); self.data["friendship"]=min(100,self.data["friendship"]+1.5); self.data["respect"]=min(100,self.data["respect"]+0.8)
        if negative: self.data["trust"]=max(0,self.data["trust"]-0.8); self.data["friendship"]=max(0,self.data["friendship"]-0.5)
        self.data["conversations"]+=1; self.data["last_seen"]=datetime.now().isoformat(); self._recalc(); self._save()
    def add_bonus(self, trust=0, respect=0, friendship=0): self.data["trust"]=max(0,min(100,self.data["trust"]+trust)); self.data["respect"]=max(0,min(100,self.data["respect"]+respect)); self.data["friendship"]=max(0,min(100,self.data["friendship"]+friendship)); self._recalc(); self._save()
    def get_style_instruction(self) -> str: return f"[Relationship: {self.data['tier']} | affinity {self.data['affinity']:.0f}]"
    def milestone_check(self):
        c=self.data["conversations"]
        if c in (5,10,25,50,100): return f"Milestone: {c} conversations! Tier: {self.data['tier']}"
        return None

class BrainEngine:
    def __init__(self, path=None, emotion_engine: EmotionEngine=None, relationship: RelationshipSystem=None):
        self.path=Path(path) if path else DATA_DIR/"brain.json"
        self.emotion=emotion_engine; self.relationship=relationship
        data=_load_json(self.path,None)
        if data is None:
            data={"preferences":{},"hobbies":[],"colours":[],"names":[],"facts":[],"word_counts":{"positive":0,"negative":0},"history":[]}
            _save_json(self.path,data)
        self.data=data
    def _save(self): _save_json(self.path,self.data)
    def learn(self, user_text: str):
        t=user_text.lower()
        for pat in ["my name is ","i am ","call me ","i'm ","im "]:
            if pat in t:
                idx=t.find(pat)+len(pat); name=t[idx:].split()[0].strip(".,!") if t[idx:] else ""
                if name and len(name)>1 and name not in self.data["names"]: self.data["names"].append(name.capitalize())
        pos=sum(1 for w in ["love","great","thanks","happy"] if w in t); neg=sum(1 for w in ["sad","hate","bad"] if w in t)
        self.data["word_counts"]["positive"]+=pos; self.data["word_counts"]["negative"]+=neg; self.data["history"].append({"t":datetime.now().isoformat(),"text":user_text[:120]}); self.data["history"]=self.data["history"][-200:]; self._save()
        emotion_result=None
        if self.emotion: aff=self.relationship.data.get("affinity",20) if self.relationship else 20; emotion_result=self.emotion.update_from_text(user_text, relationship_affinity=aff)
        if self.relationship and emotion_result is not None: self.relationship.on_interaction(positive=emotion_result["positive"], negative=emotion_result["negative"])
        return {"pos":pos,"neg":neg}
    def context_snippet(self) -> str:
        parts=[]
        if self.data["names"]: parts.append(f"Name: {', '.join(self.data['names'][-2:])}")
        if self.data["hobbies"]: parts.append(f"Hobbies: {', '.join(self.data['hobbies'][-3:])}")
        return "[Brain: "+(" | ".join(parts) if parts else "new user")+"]"

class DreamEngine:
    DREAMS=["dreamt of flying over tea gardens with you","dreamt we built a bamboo house together","dreamt of Bihu dance with you","dreamt we solved a puzzle together"]
    def __init__(self, path=None):
        self.path=Path(path) if path else DATA_DIR/"dreams.json"
        data=_load_json(self.path,None)
        if data is None:
            data={"dreams":[],"last_dream":None}
            _save_json(self.path,data)
        self.data=data
    def _save(self): _save_json(self.path,self.data)
    def maybe_generate(self, force=False):
        last=self.data.get("last_dream")
        if not force and last:
            try:
                hrs=(datetime.now()-datetime.fromisoformat(last)).total_seconds()/3600
                if hrs<6: return None
            except: pass
        dream=random.choice(self.DREAMS); entry={"t":datetime.now().isoformat(),"dream":dream}; self.data["dreams"].append(entry); self.data["dreams"]=self.data["dreams"][-20:]; self.data["last_dream"]=entry["t"]; self._save(); return dream
    def dream_cycle_tick(self):
        if random.random()<0.12: return self.maybe_generate(force=True)
        return None

class SelfGrowthEngine:
    TRAITS=["kindness","confidence","curiosity","humour","bravery","creativity","patience"]
    def __init__(self, path=None, brain: BrainEngine=None, relationship: RelationshipSystem=None):
        self.path=Path(path) if path else DATA_DIR/"growth.json"
        self.brain=brain; self.relationship=relationship
        data=_load_json(self.path,None)
        if data is None:
            data={"traits":{t:50 for t in self.TRAITS},"reflections":[],"level":1,"xp":0}
            _save_json(self.path,data)
        self.data=data
    def _save(self): _save_json(self.path,self.data)
    def reflect(self, user_text: str = "", reply_text: str = "") -> str:
        thought=random.choice(["Noted user vibe - be more empathetic","Keep it punchy for elderly","Confidence from listening"])
        self.data["xp"]+=1
        if self.data["xp"]>=self.data["level"]*10: self.data["level"]+=1; self.data["xp"]=0
        entry={"t":datetime.now().isoformat(),"thought":thought}; self.data["reflections"].append(entry); self.data["reflections"]=self.data["reflections"][-50:]; self._save(); return thought
    def personality_snippet(self) -> str: top=sorted(self.data["traits"].items(), key=lambda x: x[1], reverse=True)[:2]; return f"[Personality lv{self.data['level']} | {', '.join(f'{k}:{v:.0f}' for k,v in top)}]"

class DecisionEngine:
    def decide(self, user_text: str, emotion: EmotionEngine, relationship: RelationshipSystem, brain: BrainEngine) -> dict:
        mood=emotion.get_mood() if emotion else "neutral"; t=user_text.lower()
        if any(w in t for w in ["sad","tired","hurt","lonely","anxious"]): face,vibe="SAD","EMPATHY MODE"
        elif any(w in t for w in ["love","miss you"]): face,vibe="HAPPY","LOVE MODE"
        elif any(w in t for w in ["hype","awesome","bet"]): face,vibe="HYPED","HYPED"
        else: face,vibe=emotion.face_for_mood() if emotion else "TALKING","SPEAKING"
        length="very short, 1-2 sentences" if len(user_text.split())<=3 else "short, 2-3 sentences"
        tone="gentle, validating" if mood in ("sad","anxious") else "hype" if mood=="hyped" else "chill, human"
        return {"face_key":face,"vibe":vibe,"length_hint":length,"tone":tone,"mood":mood}
    def build_system_prompt(self, base_prompt: str, emotion: EmotionEngine, relationship: RelationshipSystem, brain: BrainEngine, growth: SelfGrowthEngine, dream: DreamEngine) -> str:
        parts=[base_prompt]
        if emotion: parts.append(emotion.emotion_based_prompt_snippet())
        if relationship: parts.append(relationship.get_style_instruction())
        if brain: parts.append(brain.context_snippet())
        if growth: parts.append(growth.personality_snippet())
        parts.append("Keep replies voice-friendly: 1-3 short sentences, no tables.")
        return "\n".join(parts)

# 7. NER VOICE-ONLY MODULES
class LanguageEngine:
    VOICES={"en":"en-US-GuyNeural","as":"as-IN-PriyaNeural","bn":"bn-IN-TanishaaNeural","mni":"en-IN-NeerjaNeural","bodo":"en-IN-NeerjaNeural"}
    LANGS={"play in english":"en","english":"en","assamese":"as","asomiya":"as","bengali":"bn","bangla":"bn","manipuri":"mni","bodo":"bodo"}
    CULTURAL_ITEMS={"en":["Bihu dhol","Majuli","Tea garden","Gamosa","Bamboo"],"as":["বিহু ঢোল","মাজুলী","চাহ বাগিছা","গামোচা"],"bn":["বিহু","চা বাগান","গামছা"],"mni":["Lai Haraoba","Loktak","Phanek"]}
    def __init__(self): self.current="en"
    def set_lang_by_voice(self, text):
        t=text.lower()
        for key, code in self.LANGS.items():
            if key in t:
                self.current=code; return code
        return None
    def voice_for_current(self): return self.VOICES.get(self.current,"en-US-GuyNeural")
    def items_for_current(self): return self.CULTURAL_ITEMS.get(self.current, self.CULTURAL_ITEMS["en"])

class VoiceHelper:
    def __init__(self, recognizer):
        self.recognizer=recognizer
    def listen_voice(self, prompt="Speak now", timeout=8, phrase_time=6, retries=2):
        for attempt in range(retries+1):
            try:
                with sr.Microphone() as source:
                    print(f"[VOICE] {prompt} (Attempt {attempt+1}/{retries+1}) - Speak clearly!")
                    self.recognizer.adjust_for_ambient_noise(source, duration=0.5)
                    audio=self.recognizer.listen(source, timeout=timeout, phrase_time_limit=phrase_time)
                    text=self.recognizer.recognize_google(audio)
                    print(f"You said (voice): \"{text}\"")
                    return text
            except sr.WaitTimeoutError:
                print("No speech heard, please speak louder...")
                if attempt < retries: print(f"[ZORO] I didn't hear you, please speak again a bit louder")
            except sr.UnknownValueError:
                print("Didn't catch that...")
                if attempt < retries: print(f"[ZORO] Sorry, I didn't catch that, please say again slowly")
            except Exception as e:
                print(f"Voice error: {e}")
                if attempt < retries: time.sleep(1)
        return None

class CognitiveGameEngineVoiceOnly:
    def __init__(self, language: LanguageEngine, voice_helper: VoiceHelper, path=None):
        self.lang=language; self.voice=voice_helper
        self.path=Path(path) if path else DATA_DIR/"game_scores.json"
        self.scores=_load_json(self.path, {"memory_match":[],"attention_tap":[],"daily_routine":[],"pattern_recognize":[],"level":1, "total_plays":0})
    def _save(self): _save_json(self.path, self.scores)
    def adaptive_level(self):
        all_scores=[]
        for k in ["memory_match","attention_tap","daily_routine","pattern_recognize"]:
            all_scores.extend(self.scores.get(k,[])[-5:])
        avg=sum(all_scores)/max(1,len(all_scores)) if all_scores else 50
        lvl=max(1,min(5,int(avg/20)+1)); self.scores["level"]=lvl; self._save(); return lvl
    async def _speak_game(self, text):
        voice=self.lang.voice_for_current()
        communicate=edge_tts.Communicate(text, voice, rate="+5%", pitch="+2Hz")
        await communicate.save("zoro_game.mp3")
        pygame.mixer.music.load("zoro_game.mp3"); pygame.mixer.music.play()
        while pygame.mixer.music.get_busy(): time.sleep(0.1)
        pygame.mixer.music.unload()
        try: os.remove("zoro_game.mp3")
        except: pass
        print(f"[ZORO GAME VOICE] {text}")
    def speak_game(self, text): asyncio.run(self._speak_game(text))
    def play_memory(self):
        lvl=self.adaptive_level(); items=self.lang.items_for_current()[:3+lvl]
        self.speak_game(f"Memory game level {lvl}. Listen carefully. Remember these three: {', '.join(items[:3])}. I will repeat slowly.")
        time.sleep(0.5); self.speak_game(f"{', '.join(items[:3])}")
        time.sleep(1); self.speak_game("Now, please say the three items you remember. Speak now.")
        heard=self.voice.listen_voice("Say the three items", timeout=8, phrase_time=6)
        if not heard: heard=""
        score=sum(1 for it in items[:3] if it.lower() in heard.lower())/3*100
        self.scores["memory_match"].append(score); self.scores["total_plays"]+=1; self._save()
        if score==100: self.speak_game("Perfect! Excellent memory! You remembered all three! Wonderful!")
        elif score>=60: self.speak_game(f"Good job! You got {score:.0f} percent. Let's keep practicing!")
        else: self.speak_game(f"You got {score:.0f} percent. It's okay, we will improve together. The items were {', '.join(items[:3])}")
        return score
    def play_attention(self):
        lvl=self.adaptive_level(); seq=[random.randint(1,5) for _ in range(4+lvl)]
        self.speak_game(f"Attention game level {lvl}. I will say numbers. Say the word TAP each time you hear number 3.")
        time.sleep(0.5); self.speak_game("Listen: " + " . ".join(map(str, seq)))
        self.speak_game("Now your turn. Say TAP for each 3 you heard. For example, say tap tap if you heard two threes. Speak now.")
        heard=self.voice.listen_voice("Say TAP for each 3", timeout=8, phrase_time=6)
        if not heard: heard=""
        taps=heard.lower().count("tap") + heard.lower().count("three") 
        if taps==0:
            m=re.search(r"(\d+|one|two|three|four|five)", heard.lower())
            if m:
                word=m.group(1); mapping={"one":1,"two":2,"three":3,"four":4,"five":5}
                taps=mapping.get(word, int(word) if word.isdigit() else 0)
        expected=seq.count(3); score=max(0,100-abs(taps-expected)*30)
        self.scores["attention_tap"].append(score); self._save()
        self.speak_game(f"You said {taps}, correct was {expected}. Score {score:.0f} percent.")
        return score
    def play_routine(self):
        lvl=self.adaptive_level(); routine=["wake up","have tea","take medicine","do walk"][:2+lvl]
        self.speak_game(f"Daily routine game level {lvl}. I will say your morning steps mixed up. You say the correct order by voice.")
        shuffled=random.sample(routine, len(routine)); self.speak_game("Mixed order: " + ", ".join(shuffled))
        self.speak_game(f"Now say the correct order. Example: say {' then '.join(routine)} . Speak now.")
        heard=self.voice.listen_voice("Say correct order", timeout=10, phrase_time=7)
        if not heard: heard=""
        score=0
        for step in routine:
            if step in heard.lower(): score+=100/len(routine)
        self.scores["daily_routine"].append(score); self._save()
        self.speak_game(f"Score {score:.0f} percent. Correct order is {' then '.join(routine)}")
        return score
    def play_pattern(self):
        lvl=self.adaptive_level(); patterns={"Gamosa":["red","white","red","white"],"Bamboo":["long","short","long","short"],"Bihu":["dhol","pepa","dhol","pepa"]}
        key=random.choice(list(patterns.keys())); seq=patterns[key]
        self.speak_game(f"Pattern game level {lvl}. {key} pattern: {', '.join(seq[:-1])} and what comes next? Say your answer by voice.")
        heard=self.voice.listen_voice("Say what comes next", timeout=8, phrase_time=5)
        if not heard: heard=""
        expected=seq[-1]; score=100 if expected in heard.lower() else 0
        self.scores["pattern_recognize"].append(score); self._save()
        if score==100: self.speak_game(f"Correct! It is {expected}. Well done!")
        else: self.speak_game(f"The answer is {expected}. You said {heard}. Let's try again next time!")
        return score
    def export_for_dashboard(self): return {"level":self.scores["level"],"total_plays":self.scores["total_plays"],"avg_memory":sum(self.scores["memory_match"][-10:])/max(1,len(self.scores["memory_match"][-10:]))}

class ReminderEngine(threading.Thread):
    def __init__(self, on_alert):
        super().__init__(daemon=True); self.on_alert=on_alert; self.path=DATA_DIR/"reminders.json"; self.reminders=_load_json(self.path, [])
    def add(self, time_str, msg, kind="medicine"):
        self.reminders.append({"time":time_str,"msg":msg,"kind":kind,"created":datetime.now().isoformat()}); _save_json(self.path,self.reminders)
        print(f"[REMINDER SET - VOICE CONFIRMED] {kind} at {time_str}: {msg}")
    def run(self):
        while True:
            now=datetime.now().strftime("%H:%M")
            for r in list(self.reminders):
                if r["time"]==now:
                    try: self.on_alert(r)
                    except: pass
                    time.sleep(60)
            time.sleep(20)
    def list_reminders(self): return self.reminders

class OfflineSyncEngine:
    def __init__(self): self.queue_path=DATA_DIR/"sync_queue.json"; self.queue=_load_json(self.queue_path, [])
    def is_online(self):
        try: import socket; socket.create_connection(("8.8.8.8",53),timeout=2); return True
        except: return False
    def push(self, data): self.queue.append({"t":datetime.now().isoformat(),"data":data}); _save_json(self.queue_path,self.queue)
    def sync(self):
        if not self.is_online() or not self.queue: return 0
        n=len(self.queue); self.queue=[]; _save_json(self.queue_path,self.queue); print(f"[SYNC] Uploaded {n} records"); return n

class AutonomousBehaviour:
    def __init__(self, emotion: EmotionEngine, dream: DreamEngine, growth: SelfGrowthEngine, on_thought=None, on_dream=None, idle_seconds=50):
        self.emotion=emotion; self.dream=dream; self.growth=growth; self.on_thought=on_thought; self.on_dream=on_dream; self.idle_seconds=idle_seconds; self._stop=threading.Event(); self._thread=None; self._last=time.time()
    def notify_interaction(self): self._last=time.time()
    def start(self):
        if self._thread and self._thread.is_alive(): return
        self._stop.clear(); self._thread=threading.Thread(target=self._loop, daemon=True); self._thread.start()
    def stop(self):
        self._stop.set()
        if self._thread: self._thread.join(timeout=1.5)
    def _loop(self):
        while not self._stop.is_set():
            for _ in range(int(self.idle_seconds*2)):
                if self._stop.is_set(): return
                time.sleep(0.5)
            if time.time()-self._last < self.idle_seconds: continue
            try: self.emotion.decay()
            except: pass
            try:
                d=self.dream.dream_cycle_tick()
                if d and self.on_dream: self.on_dream(d)
            except: pass
            self._last=time.time()-self.idle_seconds*0.3
    def random_idle_face(self): return random.choice(["CHILL","HAPPY","THINKING"])

# GROQ + VOICE
API_KEY = "PASTE YOUR API HERE"
AI_MODEL = "qwen/qwen3.8-27b"
try: client = Groq(api_key=GROQ_API_KEY)
except Exception as e: print("Error initializing Groq client. Check your API key!"); sys.exit(1)
pygame.mixer.init()
NEURAL_VOICE = "en-US-GuyNeural"
FACES = {"CHILL": "( u _ u )","HAPPY": "( ^ _ ^ )","HYPED": "( * O * )","SAD": "( T _ T )","SMUG": "( - v - )","THINKING": "( o _ o )","TALKING": "( e _ e )"}
def draw_oled(vibe="CHILL", face_key="CHILL"):
    print("\n==================================================")
    print("          [ VIRTUAL ZORO OLED DISPLAY ]           ")
    print("==================================================")
    print(f"\n   {FACES.get(face_key, '( u _ u )')}   [ VIBE: {vibe} ]\n")
    print("==================================================")
async def generate_human_voice(text, filename="zoro_speech.mp3"):
    voice = lang_engine.voice_for_current() if 'lang_engine' in globals() else NEURAL_VOICE
    communicate = edge_tts.Communicate(text, voice, rate="+8%", pitch="+2Hz")
    await communicate.save(filename)
def speak_zoro(text, vibe="TALKING", face_key="TALKING"):
    draw_oled(vibe=vibe, face_key=face_key)
    asyncio.run(generate_human_voice(text, "zoro_speech.mp3"))
    try: sound = pygame.mixer.Sound("zoro_speech.mp3"); duration = sound.get_length()
    except: duration = 3.0
    words = text.split(); delay_per_word = duration / len(words) if len(words) > 0 else 0.1
    pygame.mixer.music.load("zoro_speech.mp3"); pygame.mixer.music.play()
    interrupted=False; bg_recognizer=sr.Recognizer(); bg_recognizer.pause_threshold=0.3; bg_recognizer.non_speaking_duration=0.2; bg_recognizer.energy_threshold=300
    def interrupt_callback(rec, audio):
        nonlocal interrupted
        if interrupted: return
        try:
            phrase = rec.recognize_google(audio, language="en-US").lower()
            trigger_words = ["shut up zoro", "zoro shut up", "shut up", "stop zoro", "zoro stop", "stop", "be quiet", "quiet", "hold on"]
            if any(word in phrase for word in trigger_words):
                interrupted=True; pygame.mixer.music.stop(); print("\n\n[🛑 ZORO stopped: Command detected!]")
        except (sr.UnknownValueError, sr.RequestError): pass
    stop_bg_listen=None
    try: bg_mic=sr.Microphone(); stop_bg_listen=bg_recognizer.listen_in_background(bg_mic, interrupt_callback, phrase_time_limit=1.0)
    except: pass
    print('\nZORO speaks: "', end="", flush=True); start_time=time.time(); word_idx=0
    while pygame.mixer.music.get_busy() and not interrupted:
        elapsed=time.time()-start_time; target_word_idx=int(elapsed/delay_per_word)+1
        while word_idx < min(target_word_idx, len(words)) and not interrupted: print(words[word_idx]+" ", end="", flush=True); word_idx+=1
        pygame.time.Clock().tick(30)
    if not interrupted:
        while word_idx < len(words): print(words[word_idx]+" ", end="", flush=True); word_idx+=1
        print("\"\n")
    else: print("[CUT OFF]\"\n")
    if stop_bg_listen: stop_bg_listen(wait_for_stop=False)
    pygame.mixer.music.unload()
    if os.path.exists("zoro_speech.mp3"):
        try: os.remove("zoro_speech.mp3")
        except: pass

# INIT ALL ENGINES
emotion = EmotionEngine()
relationship = RelationshipSystem()
brain = BrainEngine(emotion_engine=emotion, relationship=relationship)
dream = DreamEngine()
growth = SelfGrowthEngine(brain=brain, relationship=relationship)
decider = DecisionEngine()
lang_engine = LanguageEngine()
recognizer = sr.Recognizer()
voice_helper = VoiceHelper(recognizer)
cognitive = CognitiveGameEngineVoiceOnly(language=lang_engine, voice_helper=voice_helper)
def _on_reminder(r): 
    txt=f"Reminder {r['kind']}: {r['msg']}"
    print(f"\n[🔔 REMINDER VOICE] {txt}\n")
    offline.push({"type":"reminder_alert","reminder":r})
    try: speak_zoro(txt, vibe="REMINDER", face_key="HYPED")
    except: print(txt)
reminder_engine = ReminderEngine(on_alert=_on_reminder)
reminder_engine.start()
offline = OfflineSyncEngine()
def _on_autonomous_thought(thought: str): print(f"\n[🤖 Autonomous thought] {thought}")
def _on_autonomous_dream(dream_text: str):
    print(f"\n[🌙 ZORO dreamt] {dream_text}"); growth.data["traits"]["creativity"]=min(100,growth.data["traits"]["creativity"]+0.8)
autonomous = AutonomousBehaviour(emotion=emotion, dream=dream, growth=growth, on_thought=_on_autonomous_thought, on_dream=_on_autonomous_dream, idle_seconds=50)
autonomous.start(); emotion.decay()
_boot_dream = dream.maybe_generate(force=False)
if _boot_dream: print(f"[🌙 ZORO woke from dream] {_boot_dream}")

if not _load_json(DATA_DIR/"reminders.json", []):
    reminder_engine.add("08:00","Time for morning medicine","medicine")
    reminder_engine.add("10:00","Drink water, stay hydrated","hydration")
    reminder_engine.add("18:00","Evening walk and Bihu music time","activity")

BASE_SYSTEM_PROMPT = (
    "You are ZORO, a warm companion for elderly dementia patients in North East India. "
    "Speak SLOWLY, respectfully, warmly. Use NER culturally familiar examples (Bihu, Majuli, tea garden, Gamosa, Hornbill). "
    "Adapt to user's language. Be patient, validating, never rush. Keep replies very short, punchy, ideal for voice synthesis. "
    "You feel HUMAN emotions — inertia, mixed feelings, empathy. If user sad/anxious → mirror gently."
)

draw_oled(vibe="ONLINE / HYPED", face_key="HYPED")
welcome_extra = f" Welcome back! We're {relationship.data['tier']}s ({relationship.data['conversations']} chats). " if relationship.data["conversations"]>0 else " "
speak_zoro("ZORO NER is ready, voice-only!." + welcome_extra + "Say play game, set reminder, change language, or just talk. Everything by voice!", vibe="ONLINE", face_key="HYPED")

print("\n" + "="*60)
print(" ZORO NER - 100% VOICE COMMAND (No Buttons)")
print(" Say: 'play game' | 'set reminder' | 'change language' | 'show progress' | 'talk' | 'exit'")
print("="*60)

while True:
    try:
        draw_oled(vibe="LISTENING...", face_key="CHILL")
        user_text = voice_helper.listen_voice("Listening... Say: play game, set reminder, change language, or talk naturally", timeout=10, phrase_time=7, retries=2)
        if not user_text:
            print("No voice heard, staying listening...")
            continue
        print(f"You said (voice): \"{user_text}\""); autonomous.notify_interaction(); brain_info=brain.learn(user_text); emotion.decay()
        low=user_text.lower()
        if any(k in low for k in ["play game","start game","game","one","memory game"]):
            draw_oled(vibe="GAME TIME!", face_key="HYPED")
            speak_zoro("Let's play 4 voice games! I will adapt to you.", vibe="GAME", face_key="HYPED")
            cognitive.play_memory()
            cognitive.play_attention()
            cognitive.play_routine()
            cognitive.play_pattern()
            offline.push({"type":"game_session","scores":cognitive.export_for_dashboard()}); offline.sync()
            speak_zoro(f"Great session! Your level is {cognitive.adaptive_level()}. Caregiver can see progress on dashboard.", vibe="HAPPY", face_key="HAPPY")
            continue
        if any(k in low for k in ["set reminder","reminder","medicine","add reminder"]):
            speak_zoro("Tell me reminder time and message. For example, say eight o clock take medicine. Speak now.", vibe="THINKING", face_key="THINKING")
            r_text = voice_helper.listen_voice("Say time and message, like eight o clock medicine", timeout=10, phrase_time=7)
            if not r_text: continue
            r_text_lower=r_text.lower()
            m=re.search(r"(\d{1,2})[: ](\d{2})", r_text_lower)
            if m: time_str=f"{int(m.group(1)):02d}:{m.group(2)}"; msg=r_text_lower.split(m.group(0))[-1].strip() or "Reminder"
            else:
                words_map={"one":1,"two":2,"three":3,"four":4,"five":5,"six":6,"seven":7,"eight":8,"nine":9,"ten":10,"eleven":11,"twelve":12}
                found=None
                for w,n in words_map.items():
                    if w in r_text_lower and "o clock" in r_text_lower:
                        found=n; break
                if found: time_str=f"{found:02d}:00"; msg=r_text_lower.replace(w,"").replace("o clock","").strip() or "Reminder"
                else: time_str="08:00"; msg=r_text
            reminder_engine.add(time_str, msg, "voice_set")
            speak_zoro(f"Done! I will remind you at {time_str} for {msg} by voice.", vibe="HAPPY", face_key="HAPPY")
            continue
        if any(k in low for k in ["change language","language","assamese","bengali","manipuri","bodo","english"]):
            found=lang_engine.set_lang_by_voice(low)
            if found: speak_zoro(f"Language changed to {found}. I will now speak in {found}.", vibe="HAPPY", face_key="HAPPY")
            else:
                speak_zoro("Say English, Assamese, Bengali, Manipuri or Bodo to change language. Speak now.", vibe="THINKING", face_key="THINKING")
                lang_choice=voice_helper.listen_voice("Say language", timeout=7, phrase_time=5)
                if lang_choice: lang_engine.set_lang_by_voice(lang_choice)
            continue
        if any(k in low for k in ["show progress","progress","caregiver","dashboard","report"]):
            dashboard_data={"emotion":emotion.get_state(),"relationship":relationship.data,"brain":brain.data,"games":cognitive.export_for_dashboard(),"reminders":reminder_engine.list_reminders(),"offline_queue":len(offline.queue)}
            _save_json(DATA_DIR/"dashboard_export.json", dashboard_data)
            print("\n[CAREGIVER DASHBOARD] Exported to zoro_data/dashboard_export.json")
            speak_zoro(f"Dashboard updated by voice. Your game level is {cognitive.scores['level']}, total plays {cognitive.scores['total_plays']}. Caregiver can see it offline too!", vibe="HAPPY", face_key="HAPPY")
            offline.push({"type":"dashboard_view","data":dashboard_data}); offline.sync()
            continue
        if any(k in low for k in ["exit","quit","bye","stop","close","six"]):
            growth.reflect(user_text, "goodbye"); speak_zoro("Catch you later! Take care, stay hydrated! Goodbye!", vibe="OFFLINE", face_key="CHILL"); break
        draw_oled(vibe="THINKING...", face_key="THINKING")
        decision=decider.decide(user_text, emotion, relationship, brain)
        system_prompt=decider.build_system_prompt(BASE_SYSTEM_PROMPT, emotion, relationship, brain, growth, dream)
        system_prompt+=f"\n[Tone: {decision['tone']} | Length: {decision['length_hint']} | Mood: {decision['mood']} | Relationship: {relationship.data['tier']} | Language: {lang_engine.current} | Culture: NER familiar | Adaptive Level: {cognitive.adaptive_level()}]"
        if not offline.is_online():
            reply="I am here with you, offline too. Let's play a voice memory game! Just say play game. (Offline mode)"
            offline.push({"type":"chat","user":user_text,"offline":True})
        else:
            response=client.chat.completions.create(model=AI_MODEL, messages=[{"role":"system","content":system_prompt},{"role":"user","content":user_text}])
            reply=response.choices[0].message.content
            offline.push({"type":"chat","user":user_text,"reply":reply}); offline.sync()
        growth.reflect(user_text, reply)
        speak_zoro(reply, vibe=decision["vibe"], face_key=decision["face_key"])
        print(f"[HUD] {emotion.human_feeling()} | Level:{cognitive.scores['level']} | Lang:{lang_engine.current} | Voice-Only Mode")
    except KeyboardInterrupt:
        print("\n[Shutdown requested]"); autonomous.stop(); break
    except Exception as e:
        print(f"Error: {e}"); emotion.boost("stress",3)
try: autonomous.stop()
except: pass
