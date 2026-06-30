import sys
import os
import re
import subprocess
import uuid
from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from pydantic import BaseModel

# Ensure we can import pronounce and arda packages
PRONOUNCING_ELVISH_PATH = os.environ.get("PRONOUNCING_ELVISH_PATH", "/Users/ghchinoy/projects/pronouncing-elvish")
ARDA_PATH = os.environ.get("ARDA_PATH", "/Users/ghchinoy/projects/eldamo-group/digital-jrrt/arda")

if PRONOUNCING_ELVISH_PATH not in sys.path:
    sys.path.insert(0, PRONOUNCING_ELVISH_PATH)
if ARDA_PATH not in sys.path:
    sys.path.insert(0, ARDA_PATH)

try:
    from arda.pron import syllabify, display_word
    from pronounce import elvish_to_kokoro_ipa
except ImportError as e:
    print(f"Error: Could not import dependencies: {e}", file=sys.stderr)
    raise RuntimeError(f"Dependency import failed: {e}")

# Setup temporary audio cache directory
AUDIO_CACHE_DIR = os.environ.get("AUDIO_CACHE_DIR", os.path.join(PRONOUNCING_ELVISH_PATH, "temp_audio"))
os.makedirs(AUDIO_CACHE_DIR, exist_ok=True)

app = FastAPI(
    title="Elvish G2P & TTS API",
    description="A microservice converting Elvish orthography into IPA and synthesizing speech via local kokoro-cli",
    version="1.1.0"
)

# CORS — restrict to the authorised callers.
# Production: www.mithlond.com (Firebase Hosting), lhongant.mithlond.com (primary
# G2P domain), lhon.mithlond.com (alias), candir.mithlond.com (Eldamo A2A/MCP).
# Local dev: localhost on any port (regex covers the variable port uvicorn uses).
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "https://www.mithlond.com",
        "https://lhongant.mithlond.com",
        "https://lhon.mithlond.com",
        "https://candir.mithlond.com",
    ],
    allow_origin_regex=r"http://(localhost|127\.0\.0\.1)(:\d+)?",
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

class G2PRequest(BaseModel):
    text: str
    voice: str = "af_sarah"  # Default voice
    speed: float = 1.0       # Default speed

class G2PResponse(BaseModel):
    status: str
    clean_text: str
    syllables: str
    phonemes: str
    audio_url: str

@app.post("/api/g2p", response_model=G2PResponse)
async def convert_g2p(request: G2PRequest):
    input_text = request.text.strip()
    if not input_text:
        raise HTTPException(status_code=400, detail="Input text cannot be empty")

    voice = request.voice.strip()
    # Map friendly voice names to kokoro index or string if needed
    voice_map = {
        "sarah": "af_sarah",
        "bella": "af_bella",
        "adam": "am_adam",
        "michael": "am_michael",
        "nicole": "af_nicole"
    }
    voice_id = voice_map.get(voice.lower(), voice)

    words = input_text.split()
    translated_words = []
    syllable_displays = []

    for word in words:
        # Match leading punctuation, core elvish word, and trailing punctuation
        # Elvish word characters include letters and standard accents: \w and äëïöüÿáéíóúýâêîôûŷ
        match = re.match(
            r"^([^\wäëïöüÿáéíóúýâêîôûŷ]*)([\wäëïöüÿáéíóúýâêîôûŷ]+(?:-[\wäëïöüÿáéíóúýâêîôûŷ]+)*)?([^\wäëïöüÿáéíóúýâêîôûŷ]*)$",
            word,
            re.IGNORECASE
        )
        
        if match:
            leading = match.group(1) or ""
            clean_word = match.group(2) or ""
            trailing = match.group(3) or ""
        else:
            leading = ""
            clean_word = re.sub(r"[^\wäëïöüÿáéíóúýâêîôûŷ]", "", word)
            trailing = ""

        if not clean_word:
            # If there's no word character (e.g. just punctuation like "..."),
            # map it directly to both displays if it has speech-affecting symbols
            speech_punc = re.sub(r"[^\.,!\?;:\-—]", "", word)
            if speech_punc:
                translated_words.append(speech_punc)
            syllable_displays.append(word)
            continue

        try:
            # Syllabify the clean core word
            syllables = syllabify(clean_word)
            syll_disp = display_word(syllables)
            
            # Map Elvish core word to Kokoro IPA phonemes
            ipa = elvish_to_kokoro_ipa(clean_word)
            
            # Filter leading/trailing punctuation for phonemes (only speech-affecting)
            speech_leading = re.sub(r"[^\.,!\?;:\-—]", "", leading)
            speech_trailing = re.sub(r"[^\.,!\?;:\-—]", "", trailing)
            
            # Attach to phonemes
            translated_words.append(f"{speech_leading}{ipa}{speech_trailing}")
            
            # Keep full punctuation for syllables display
            syllable_displays.append(f"{leading}{syll_disp}{trailing}")
            
        except Exception as e:
            import sys
            sys.stderr.write(f"Warning: Could not process '{word}': {e}\n")
            # Fallback
            speech_punc_word = re.sub(r"[^\w\.,!\?;:\-—]", "", word)
            translated_words.append(speech_punc_word or word)
            syllable_displays.append(word)

    phoneme_string = " ".join(translated_words)
    syllables_string = "  ".join(syllable_displays)

    # Generate Audio via kokoro-cli
    kokoro_cli_path = os.environ.get("KOKORO_CLI_PATH", "/Users/ghchinoy/projects/kokoro-rs/target/release/kokoro-cli")
    if not os.path.exists(kokoro_cli_path):
        raise HTTPException(
            status_code=500, 
            detail=f"Synthesizer engine not found at {kokoro_cli_path}. Please build kokoro-rs or configure KOKORO_CLI_PATH."
        )

    # Generate a unique cached filename for this specific request
    file_id = f"{uuid.uuid4().hex}"
    audio_filename = f"{file_id}.wav"
    audio_filepath = os.path.join(AUDIO_CACHE_DIR, audio_filename)

    # Clamp speed between 0.5 and 2.0 for safety
    speed_val = max(0.5, min(request.speed, 2.0))

    # Run the compiled Rust kokoro-cli speak command with raw phonemes
    cmd = [
        kokoro_cli_path,
        "speak",
        phoneme_string,
        "--phonemes",
        "--voice", voice_id,
        "--speed", str(speed_val),
        "--out", audio_filepath
    ]

    try:
        result = subprocess.run(cmd, capture_output=True, text=True, check=True)
    except subprocess.CalledProcessError as e:
        print(f"Error in kokoro-cli: {e.stderr}", file=sys.stderr)
        raise HTTPException(
            status_code=500,
            detail=f"TTS Synthesis failed: {e.stderr}"
        )

    # Generate local URL to serve the compiled wav file
    audio_url = f"/api/audio/{audio_filename}"

    return G2PResponse(
        status="success",
        clean_text=input_text,
        syllables=syllables_string,
        phonemes=phoneme_string,
        audio_url=audio_url
    )

@app.get("/api/audio/{filename}")
async def get_audio(filename: str):
    filepath = os.path.join(AUDIO_CACHE_DIR, filename)
    if not os.path.exists(filepath):
        raise HTTPException(status_code=404, detail="Audio file not found or expired")
    return FileResponse(filepath, media_type="audio/wav")

@app.get("/health")
async def health_check():
    return {"status": "healthy", "service": "elvish-g2p-tts-api"}
