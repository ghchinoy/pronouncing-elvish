# 🌟 Pronouncing Elvish: G2P & Speech Synthesis Suite

An advanced, offline speech synthesis system designed to pronounce J.R.R. Tolkien’s Elvish languages (**Quenya** and **Sindarin**) with high linguistic fidelity. 

This project bridges the gap between Tolkien’s complex phonology and modern neural Text-To-Speech (TTS) by combining the **Arda Linguistic Parser** with the high-performance **`kokoro-rs`** neural synthesis engine. Through custom Grapheme-to-Phoneme (G2P) mappings and stress-alignment rules, it generates beautiful, spoken Elvish in high-fidelity `.wav` audio.

---

## 🗺️ Architectural Pipeline

The system processes Elvish text through three distinct layers, transforming raw orthography into fluent, spoken syllables:

![Pronunciation Pipeline](./pronunciation_pipeline.webp)

1. **Linguistic Parsing (`arda` package):** Word tokenization, character-by-character syllable segmentation, and calculation of stress (penultimate vs. antepenultimate accentuation).
2. **Phonetic Conversion (`pronounce.py`):** Maps Elvish characters and digraphs (such as `dh`, `th`, `ch`, `ng`) into IPA symbols, aligns the stress mark (`ˈ`) before onset consonants, and formats them for the synthesizer.
3. **Neural Synthesis (`kokoro-cli`):** Streams raw IPA phonemes into the local Rust-compiled Kokoro engine, producing studio-grade audio output.

---

## 📂 File Directory & Overview

| File / Folder | Purpose |
| :--- | :--- |
| [**`pronounce.py`**](file:///Users/ghchinoy/projects/eldamo-group/pronouncing-elvish/pronounce.py) | **Main CLI Tool.** Ties together the linguistic parser with the audio generator, prints IPA representations, and speaks the input word or phrase. |
| [**`g2p_service.py`**](file:///Users/ghchinoy/projects/eldamo-group/pronouncing-elvish/g2p_service.py) | **FastAPI Server.** Microservice API that exposes syllable parsing and text-to-speech audio synthesis over HTTP/REST endpoints. |
| [**`elvish_workbook.md`**](file:///Users/ghchinoy/projects/eldamo-group/pronouncing-elvish/elvish_workbook.md) | **Interactive Practice Guide.** Contains pre-curated phrases (e.g., Galadriel's Farewell, Frodo's greeting) complete with linguistic breakdowns and terminal commands. |
| [**`pronunciation_guidance.md`**](file:///Users/ghchinoy/projects/eldamo-group/pronouncing-elvish/pronunciation_guidance.md) | **Pronunciation Specification.** Exhaustive breakdown of Quenya & Sindarin phonetic rules, vowels, diphthongs, and the algorithm used for stress computation. |
| [**`using_arda.md`**](file:///Users/ghchinoy/projects/eldamo-group/pronouncing-elvish/using_arda.md) | **API Reference.** Practical documentation for the underlying `arda` package, covering Shire Calendars, chronological calculations, and the phonetics API. |
| **`Dockerfile`** | **Multi-stage Docker Build.** Automatically compiles the Rust `kokoro-cli` engine and packages the Python FastAPI service into a lightweight production container. |
| **`requirements.txt`** | Python library dependencies for the FastAPI microservice (`fastapi`, `uvicorn`, `pydantic`). |
| **`audio_outputs/`** | Default directory for CLI-generated spoken `.wav` files (automatically git-ignored). |
| **`temp_audio/`** | Temporary directory where the FastAPI web server caches synthesized files (automatically git-ignored). |

---

## 🛠️ Setup & Installation

### 1. Prerequisites
Ensure you have the following installed on your machine:
* **Python 3.11+**
* **Rust & Cargo** (for building the synthesis engine)
* **FFmpeg** (required by the audio driver)

### 2. Build the Kokoro Synthesis Engine
This project requires a compiled binary of `kokoro-rs`. Clone the repository and compile the CLI tool in release mode:

```bash
# Clone the repository
git clone https://github.com/huggingface/kokoro-rs.git
cd kokoro-rs

# Compile the CLI
cargo build --release
```

Once built, verify you can access the binary at: `/Users/ghchinoy/projects/kokoro-rs/target/release/kokoro-cli` or set its path in your environment variables.

### 3. Install Python Dependencies
Set up your virtual environment and install the required service packages:

```bash
cd /Users/ghchinoy/projects/eldamo-group/pronouncing-elvish

# Create a virtual environment and install dependencies
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

---

## 🚀 Usage Guide

### 1. Command-Line Interface (`pronounce.py`)
Translate and synthesize any Elvish phrase directly from your terminal.

```bash
./pronounce.py "<elvish_text>" [voice_id_or_name] [--play]
```

* **`--play`**: (macOS only) Automatically plays back the generated audio through your default speakers using `afplay`.
* **Voices**: Supports built-in Kokoro voice names (e.g. `af_sarah`, `af_bella`, `am_adam`, `am_michael`) or numerical voice IDs.

#### Examples:
```bash
# Analyze and generate audio for Eärendil
./pronounce.py "Eärendil" af_bella --play

# Speak Frodo's famous greeting to the High Elves
./pronounce.py "Elen síla lúmenn’ omentielvo" af_sarah --play
```

---

### 2. Running the FastAPI Web API (`g2p_service.py`)
You can spin up a local microservice to handle phoneme parsing and speech generation over HTTP.

```bash
# Make sure your virtual environment is active
uvicorn g2p_service:app --reload --host 127.0.0.1 --port 8080
```

#### API Endpoints:
* **`GET /health`**: Returns the health status of the service.
* **`POST /api/g2p`**: Converts Elvish orthography to IPA phonemes, outputs the syllable breakdowns, and returns a URL to retrieve the synthesized audio.
  
  **Request Payload:**
  ```json
  {
    "text": "Namárië",
    "voice": "sarah"
  }
  ```

  **Response Output:**
  ```json
  {
    "status": "success",
    "clean_text": "Namárië",
    "syllables": "na.MÁ.ri.ë",
    "phonemes": "namˈaːɹiɛ",
    "audio_url": "/api/audio/3c1427a97940c906718b321.wav"
  }
  ```

* **`GET /api/audio/{filename}`**: Serves the generated `.wav` audio stream.

---

### 3. Run with Docker
The provided Dockerfile handles compilation of the Rust engine, setup of Python packages, and mounting of dependencies automatically.

```bash
# Build the container
docker build -t pronouncing-elvish .

# Run the container
docker run -p 8080:8080 pronouncing-elvish
```

---

## 🧹 Git & Cleanliness Policies
To maintain a clean repository structure, this folder is configured to prevent temporary or synthesized audio artifacts from being checked into Git:
* **Recursive Wildcard Protection**: All `.wav` files are caught and ignored by local and global rules (`*.wav`).
* **Dedicated Output Directories**: Both `audio_outputs/` (CLI) and `temp_audio/` (API cache) are explicitly declared in the `.gitignore` so they are never staged.
* **No Cache Pollution**: Python cache (`__pycache__/`) and virtual environment (`.venv/`) folders are fully ignored.
