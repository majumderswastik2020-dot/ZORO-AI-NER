# 🤖 ZORO NER: Voice-First AI Companion for Dementia Care in North-East India

> A voice-controlled companion (robot or tablet) that plays memory games with elderly dementia patients, reminds them of medicines and routines, talks with them warmly, and gives caregivers a progress report, with no buttons or typing required.

---

## 📑 Table of Contents

1. [Problem Statement](#-problem-statement)
2. [Our Solution](#-our-solution)
3. [Implementation Status](#-implementation-status)
4. [How It Works](#-how-it-works)
5. [Voice Commands](#-voice-commands)
6. [Cognitive Games](#-cognitive-games)
7. [Adaptive Difficulty](#-adaptive-difficulty)
8. [Emotion, Relationship and Memory](#-emotion-relationship-and-memory)
9. [Languages and Cultural Content](#-languages-and-cultural-content)
10. [Reminders](#-reminders)
11. [Caregiver Dashboard](#-caregiver-dashboard)
12. [Offline Behaviour](#-offline-behaviour)
13. [Hardware Build](#-hardware-build)
14. [Installation](#-installation)
15. [Data Files](#-data-files)
16. [Known Limitations](#-known-limitations)
17. [Roadmap](#-roadmap)
18. [Privacy and Disclaimer](#-privacy-and-disclaimer)
19. [Team and License](#-team-and-license)

---

## 🧩 Problem Statement

The North Eastern Region (NER) of India is seeing a steady rise in dementia and age-related memory loss. Families in remote and rural areas face:

- Limited access to neurologists, cognitive therapy, and long-term elderly care
- Patients who experience memory decline, confusion, anxiety, and social isolation
- Caregivers who cannot monitor and engage the patient continuously
- A lack of affordable, culturally inclusive digital therapeutics in regional languages

---

## 💡 Our Solution

**ZORO** is a **voice-first companion**, not just an app. The patient never types or taps. They simply speak, and ZORO:

- 🎮 Runs **4 voice-controlled cognitive games** themed on NER culture (Gamosa, Bihu, bamboo, tea gardens)
- 📈 **Adapts game difficulty** from the patient's recent scores
- 💬 **Chats warmly** using an LLM (Groq) whose tone adapts to the patient's detected mood
- ⏰ **Speaks reminders** for medicine, hydration, and daily activities
- 📊 **Exports a caregiver report** (mood, game scores, reminders) on request
- 🧠 **Remembers the patient** over time: name, mood history, and a relationship level that grows with conversations

---

## ✅ Implementation Status

| Feature | Status | Notes |
|---------|:------:|-------|
| 4 voice-controlled cognitive games | ✅ Working | Memory, Attention, Daily Routine, Pattern |
| Score-based adaptive difficulty (levels 1-5) | ✅ Working | Based on the last 5 scores per game |
| Voice-only control | ✅ Working | Speech in via Google Speech Recognition, out via Edge TTS |
| Emotion engine with mood-aware chat tone | ✅ Working | Keyword-based; see [limitations](#-known-limitations) |
| Relationship, memory, dream, and growth engines | ✅ Working | Persisted as JSON |
| Reminders (medicine, hydration, activity) | ✅ Working | Background thread, set by voice |
| Caregiver dashboard export | ✅ Working | JSON file, generated on voice command |
| Multilingual voice output | 🟡 Partial | Assamese and Bengali have native voices; Manipuri and Bodo use an Indian-English voice |
| Multilingual speech *input* | 🟠 Not yet | Recognizer is set to English only |
| Offline operation | 🟡 Partial | Data and reminder logic are local; speech and chat need internet |
| Cloud sync | 🟠 Stub | Queue is built, but the upload step is not implemented |
| OLED eyes (SSD1306) | 🟠 Simulated | Faces are drawn in the terminal; hardware driver is planned |
| 4G connectivity (SIM7600), GPS | 🟠 Hardware planned | No code yet |
| Caregiver alerts (SMS/app) | 🟠 Planned | |

---

## 🏗️ How It Works

```mermaid
flowchart TD
    P[👵 Patient speaks] --> MIC[VoiceHelper: Google Speech Recognition]
    MIC --> R{Command router}

    R -->|play game| G[CognitiveGameEngineVoiceOnly]
    R -->|set reminder| RE[ReminderEngine thread]
    R -->|change language| L[LanguageEngine]
    R -->|show progress| D[Dashboard export]
    R -->|anything else| C[Companion chat]

    C --> BR[BrainEngine + EmotionEngine + RelationshipSystem]
    BR --> DE[DecisionEngine: tone, length, face]
    DE -->|online| LLM[Groq LLM]
    DE -->|offline| FB[Canned offline reply]

    G --> TTS[Edge TTS voice + pygame playback]
    LLM --> TTS
    FB --> TTS
    RE --> TTS
    TTS --> S[🔊 Speaker + terminal face]

    G --> J[(zoro_data/*.json)]
    BR --> J
    RE --> J
    D --> J
    J --> Q[sync_queue.json]
```

**Main loop:** listen → learn from what was said (update emotion and relationship) → match a voice command → otherwise chat with the LLM → speak the reply. A background thread handles reminders, and an idle thread lets emotions decay and generates occasional "dreams".

---

## 🎙️ Voice Commands

| Say | What happens |
|-----|--------------|
| **"play game"** / "start game" / "memory game" | Runs all 4 games back to back |
| **"set reminder"** / "add reminder" | ZORO asks for a time and message, e.g. *"eight o clock take medicine"* |
| **"change language"** / "Assamese" / "Bengali" / "Manipuri" / "Bodo" / "English" | Switches voice and game items |
| **"show progress"** / "caregiver" / "dashboard" / "report" | Writes `dashboard_export.json` |
| **"exit"** / "bye" / "quit" | Says goodbye and shuts down |
| *Anything else* | Natural conversation with ZORO |

While ZORO is speaking, the patient (or caregiver) can say **"stop"**, **"quiet"**, or **"hold on"** to interrupt it.

---

## 🎮 Cognitive Games

| Game | Skill | How it plays |
|------|-------|--------------|
| **Memory** | Short-term recall | ZORO says three cultural items (e.g. Gamosa, Majuli, Tea garden) twice; the patient repeats them |
| **Attention** | Focus | ZORO reads a number sequence; the patient says "TAP" for each **3** they hear |
| **Daily Routine** | Sequence recall | ZORO lists morning steps (wake up, have tea, take medicine, do walk) mixed up; the patient says the correct order |
| **Pattern** | Pattern recognition | A Gamosa (red-white), Bamboo (long-short), or Bihu (dhol-pepa) pattern is given; the patient says what comes next |

Each game gives encouraging spoken feedback and stores the score.

---

## 📈 Adaptive Difficulty

`adaptive_level()` averages the **last 5 scores of each game** and maps it to a level from 1 to 5:

```
level = clamp( int(average_score / 20) + 1 , 1 , 5 )
```

Higher levels add more items (memory), longer number sequences (attention), and more routine steps. Lower averages keep the games easy.

> The emotion engine currently shapes ZORO's **chat tone** (gentle and validating when the patient seems sad or anxious). Using emotion to adjust **game difficulty** is on the roadmap.

---

## 💞 Emotion, Relationship and Memory

| Engine | Purpose |
|--------|---------|
| `EmotionEngine` | Tracks 8 emotions (happiness, sadness, anger, stress, excitement, fear, love, boredom), with decay over time, a derived mood, and a face for the display |
| `RelationshipSystem` | Trust, respect, and friendship grow with positive chats and unlock tiers from *Unknown* up to *Family* |
| `BrainEngine` | Learns the patient's name and keeps recent conversation history |
| `DecisionEngine` | Chooses tone, reply length, and face; builds the LLM system prompt |
| `DreamEngine` | Occasionally generates a gentle "dream" (e.g. flying over tea gardens) while idle |
| `SelfGrowthEngine` | Tracks ZORO's own personality traits and level |
| `AutonomousBehaviour` | Idle background loop for emotion decay and dreams |

The LLM prompt asks for slow, respectful, very short replies with NER-familiar references, and to mirror gently when the patient is sad or anxious.

---

## 🌏 Languages and Cultural Content

| Language | Spoken voice | Game items |
|----------|--------------|------------|
| English | `en-US-GuyNeural` | Bihu dhol, Majuli, Tea garden, Gamosa, Bamboo |
| Assamese | `as-IN-PriyaNeural` | বিহু ঢোল, মাজুলী, চাহ বাগিছা, গামোচা |
| Bengali | `bn-IN-TanishaaNeural` | বিহু, চা বাগান, গামছা |
| Manipuri | `en-IN-NeerjaNeural` (Indian English stand-in) | Lai Haraoba, Loktak, Phanek |
| Bodo | `en-IN-NeerjaNeural` (Indian English stand-in) | Falls back to English items |

Themes are NER-native (Bihu, Majuli, Gamosa, Hornbill, bamboo, tea gardens) rather than generic puzzles, which helps familiarity and recall.

---

## ⏰ Reminders

`ReminderEngine` runs in a background thread and checks `reminders.json` every 20 seconds. When a reminder is due, ZORO speaks it aloud and queues an alert record for caregivers.

Default reminders created on first run:

| Time | Type | Message |
|------|------|---------|
| 08:00 | Medicine | Time for morning medicine |
| 10:00 | Hydration | Drink water, stay hydrated |
| 18:00 | Activity | Evening walk and Bihu music time |

New reminders are added by voice, e.g. *"eight o clock take medicine"* (24-hour style times such as "14 30" also work).

---

## 📊 Caregiver Dashboard

Saying **"show progress"** writes `zoro_data/dashboard_export.json` containing:

- Current emotional state and mood
- Relationship tier and conversation count
- Game level, total plays, and average memory score
- All reminders
- Number of records waiting in the sync queue

This file can be read by a caregiver app or a web dashboard (planned).

---

## 📡 Offline Behaviour

| Part | Works without internet? |
|------|:----------------------:|
| Game logic, scoring, levels | ✅ |
| Reminder scheduling | ✅ |
| Emotion, relationship, memory, JSON storage | ✅ |
| Dashboard export | ✅ |
| Speech recognition (Google) | ❌ needs internet |
| Voice output (Edge TTS) | ❌ needs internet |
| LLM chat (Groq) | ❌ falls back to a short canned reply |

When offline, ZORO detects the missing connection, replies with a fixed supportive message, and **queues** chats and scores in `sync_queue.json`. The 4G module in the hardware build is meant to bring connectivity to remote homes. Fully offline voice (Vosk for speech recognition, Piper or eSpeak-NG for speech output) is the top roadmap item.

---

## 🔧 Hardware Build

The code runs on any laptop or Raspberry Pi with a microphone and speaker. The robot build adds:

<details>
<summary><b>Full component list</b></summary>

**Core:** Raspberry Pi 4 (4/8GB), 32/64GB microSD (A2), USB card reader

**4G:** Waveshare SIM7600G-H HAT, 4G LTE SMA antenna, GPS magnetic antenna, micro-USB cable, active Nano-SIM and adapter set

**Display:** 0.96" I2C OLED (SSD1306, 128x64)

**Audio:** USB mini microphone; plug-and-play speaker *or* PAM8403 amplifier with 2x 3W 8Ω speakers and 3.5mm cable

**Power:** 10,000-20,000 mAh power bank (5V/3A), short USB-C cable, 5V 3A USB-C wall adapter

**Enclosure:** 3D-printed or acrylic box, M2.5 brass standoffs and screws (4 standoffs, 8 screws and nuts), M3 screws and nuts, 3M foam tape, hot glue gun

**Wiring:** Female-Female DuPont jumpers (min. 4), Female-Male and Male-Male sets, half-size breadboard

**Tools:** precision screwdriver kit, tweezers, wire cutters, USB flash drive for offline backup

</details>

**OLED wiring (I2C):** VCC → 3.3V (Pin 1), GND → GND (Pin 6), SDA → GPIO2 (Pin 3), SCL → GPIO3 (Pin 5).

The current software draws ZORO's face in the terminal (`( ^ _ ^ )`, `( T _ T )`, etc.). An SSD1306 driver will replace this on the robot.

---

## 🚀 Installation

### 1. Clone
```bash
git clone https://github.com/majumderswastik2020-dot/ZORO-AI-NER.git
cd ZORO-AI-NER
```

### 2. Install dependencies
```bash
python3 -m venv venv
source venv/bin/activate        # Windows: venv\Scripts\activate
pip install SpeechRecognition pyaudio pygame edge-tts groq
```

On Raspberry Pi / Linux, PyAudio needs system packages first:
```bash
sudo apt install portaudio19-dev python3-pyaudio flac
```

### 3. Set your Groq API key

Get a key from [console.groq.com](https://console.groq.com). **Never commit your key to GitHub.** Export it instead:

```bash
export GROQ_API_KEY="your_key_here"       # Windows PowerShell: $env:GROQ_API_KEY="your_key_here"
```

In the script, load it from the environment:
```python
GROQ_API_KEY = os.environ.get("GROQ_API_KEY")
client = Groq(api_key=GROQ_API_KEY)
```

### 4. Run
```bash
python zoro_ner_voice.py        # use your actual script filename
```

ZORO greets you aloud. Start talking, for example: *"play game"*.

---

## 🗂️ Data Files

All data is stored locally in `zoro_data/` as JSON:

| File | Contents |
|------|----------|
| `emotions.json` | Emotion levels, mood, history |
| `relationship.json` | Trust, respect, friendship, tier |
| `brain.json` | Learned names, recent conversation history |
| `game_scores.json` | Scores per game, level, total plays |
| `reminders.json` | Scheduled reminders |
| `sync_queue.json` | Records waiting to upload |
| `dreams.json`, `growth.json` | Companion personality state |
| `dashboard_export.json` | Caregiver report |

---

## ⚠️ Known Limitations

We list these openly so the prototype is judged fairly and so contributors know where to help.

- **Speech input is English-only.** The recognizer uses its default English setting, so Assamese or Bengali answers will not be understood yet. Per-language recognition codes are needed.
- **Game and chat prompts are spoken in English** (only the voice and cultural items change).
- **Voice depends on internet** (Google STT and Edge TTS), so "fully offline" currently covers logic and storage, not speech.
- **Sync is a stub.** `OfflineSyncEngine.sync()` clears the queue but does not upload to a server yet.
- **Emotion detection is basic.** It matches keywords (including some very short ones) and slang tuned for younger speakers, so moods can be inaccurate for elderly speech. It should be validated with clinicians.
- **Command matching is loose.** Words like "one", "stop", and "game" are matched as substrings, so a phrase like "someone" or "stop talking" may trigger a command accidentally.
- **Reminder time parsing** ignores AM/PM and falls back to 08:00 if the time is not understood.
- **Data is stored unencrypted** on the device, including recent conversation text.

---

## 🗺️ Roadmap

- [ ] Offline speech recognition (Vosk) and offline TTS (Piper / eSpeak-NG)
- [ ] Regional-language speech recognition and fully translated prompts
- [ ] Native Manipuri and Bodo voices or recorded audio
- [ ] Use emotion state to adjust game difficulty
- [ ] Real cloud sync and a web/mobile caregiver dashboard
- [ ] SMS/app alerts for missed medicines via the 4G module
- [ ] SSD1306 OLED animated eyes on the Raspberry Pi
- [ ] Encryption at rest and caregiver authentication
- [ ] Stricter, safer voice command matching
- [ ] Clinical validation and field pilots in NER care centres

---

## 🔐 Privacy and Disclaimer

ZORO handles sensitive health-related information. Data is stored locally, and chat text is sent to the Groq API (and voice audio to Google/Microsoft services) when online. Obtain consent from the patient's family or caregiver before use.

**ZORO is a supportive cognitive-engagement tool, not a medical device.** It does not diagnose, treat, or replace professional medical care.

---

## 👥 Team and License

| Name | Role |
|------|------|
| `<Your Name>` | `<Role>` |
| `<Friend's Name>` | `<Role>` |

Licensed under the **MIT License** (add a `LICENSE` file).

<p align="center">Made with ❤️ for the elders of North-East India</p>

## Authors
- majumderswastik2020-dot
- Dev-GameLegend
