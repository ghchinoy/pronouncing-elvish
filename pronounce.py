#!/usr/bin/env python3
"""
Elvish Pronunciation Orchestrator
Ties together arda's Elvish linguistic syllabification/stress rules
with the high-fidelity kokoro-rs TTS engine using raw IPA injection.
"""

import json
import os
import re
import subprocess
import sys

__version__ = "1.2.0"


def load_overrides() -> dict[str, str]:
    """Loads custom phoneme overrides from overrides.json if it exists."""
    overrides_path = os.environ.get(
        "OVERRIDES_PATH",
        os.path.join(os.path.dirname(os.path.abspath(__file__)), "overrides.json"),
    )
    if os.path.exists(overrides_path):
        try:
            with open(overrides_path, encoding="utf-8") as f:
                data = json.load(f)
            if isinstance(data, dict):
                return {str(k).strip().lower(): str(v) for k, v in data.items()}
        except (OSError, json.JSONDecodeError, ValueError, AttributeError) as e:
            sys.stderr.write(
                f"Warning: Failed to load overrides from {overrides_path}: {e}\n"
            )
    return {}


# Load overrides at module level
OVERRIDES = load_overrides()

# Resolve the arda package. Prefer a normally-installed `arda` (pip / editable);
# fall back to the in-workspace checkout via the ARDA_PATH env var.
ARDA_PATH = os.environ.get(
    "ARDA_PATH",
    os.path.expanduser("~/projects/eldamo-group/digital-jrrt/arda"),
)
try:
    from arda.pron import display_word, syllabify
except ImportError:
    if ARDA_PATH and ARDA_PATH not in sys.path:
        sys.path.insert(0, ARDA_PATH)
    try:
        from arda.pron import display_word, syllabify
    except ImportError:
        print(
            "\033[31mError: Could not import arda.pron. Install the 'arda' package "
            "(pip install arda) or set ARDA_PATH to a local checkout.\033[0m"
        )
        sys.exit(1)

# List of all Elvish vowels (including accented ones)
VOWELS_RE = re.compile(r"[aeiouyäëïöüÿáéíóúýâêîôûŷ]", re.IGNORECASE)

# Set of IPA vowel characters recognized by Kokoro
IPA_VOWELS = set("aeiouyøœæɑɐɒəɛɜɨɪɯɰʊʌɤ")

# Simple consonant & vowel translation maps
DIPHTHONG_MAP = {
    "ai": "aɪ",
    "ae": "aɪ",  # Sindarin ae is pronounced like ai
    "ei": "eɪ",
    "oe": "ɔɪ",  # Sindarin oe is pronounced like oi
    "oi": "ɔɪ",
    "ui": "uɪ",
    "au": "aʊ",
    "aw": "aʊ",  # aw is pronounced like au
    "eu": "eʊ",
    "iu": "ju",  # iu pronounced like yu
}

CHAR_MAP = {
    "a": "a",
    "ä": "a",
    "e": "ɛ",
    "ë": "ɛ",
    "i": "i",
    "ï": "i",
    "o": "ɔ",
    "ö": "ɔ",
    "u": "u",
    "ü": "u",
    "y": "y",  # Default to vowel y (German ü sound)
    "á": "aː",
    "â": "aː",
    "é": "eː",
    "ê": "eː",
    "í": "iː",
    "î": "iː",
    "ó": "oː",
    "ô": "oː",
    "ú": "uː",
    "û": "uː",
    "ý": "yː",
    "ŷ": "yː",
    "ð": "ð",  # dh
    "θ": "θ",  # th
    "χ": "χ",  # ch
    "ŋ": "ŋ",  # ng
    "c": "k",  # c is always pronounced k
    "g": "ɡ",  # g is always pronounced as IPA script g ɡ
    "r": "ɹ",  # r is alveolar approximant/tap
    "q": "k",  # q is k
}


def elvish_to_kokoro_ipa(word: str) -> str:
    """
    Translates an Elvish word into raw Kokoro-compatible IPA phonemes,
    preserving correct syllable stress positions.
    """
    # 0. Check custom overrides
    normalized_key = word.strip().lower()
    if normalized_key in OVERRIDES:
        return OVERRIDES[normalized_key]

    # Get the official syllabified structure from arda.pron
    # E.g., "Isildur" -> ['i', 'SIL', 'dur']
    syllables = syllabify(word)

    ipa_syllables = []
    idx = 0
    for syllable in syllables:
        is_stressed = syllable.lower() != syllable
        s = syllable.lower()

        # 1. Map Diphthongs
        for dip, ipa in DIPHTHONG_MAP.items():
            s = s.replace(dip, ipa)

        # 2. Map single characters and clusters
        mapped_chars = []
        i = 0
        n = len(s)
        while i < n:
            # Check for Quenya 'qu'
            if s[i : i + 2] == "qu":
                mapped_chars.append("kw")
                i += 2
                continue

            c = s[i]

            # Handle 'y' as a consonant /j/ if followed by a vowel in the original word context
            if c == "y":
                # Check if 'y' acts as a consonant (followed by any vowel)
                # We can check if there are any subsequent vowels in this syllable or if
                # 'y' is followed by a vowel in the input word at large.
                # Since 'y' as a vowel is never followed by another vowel in Elvish,
                # if there is any vowel character following 'y', it is consonantal /j/.
                original_index = idx + i
                has_next_vowel = False
                if original_index + 1 < len(word):
                    next_char = word[original_index + 1]
                    if VOWELS_RE.match(next_char):
                        has_next_vowel = True

                if has_next_vowel or any(vc in IPA_VOWELS for vc in s[i + 1 :]):
                    mapped_chars.append("j")
                else:
                    mapped_chars.append("y")
            elif c in CHAR_MAP:
                mapped_chars.append(CHAR_MAP[c])
            else:
                mapped_chars.append(c)
            i += 1

        s_ipa = "".join(mapped_chars)

        # 3. Add primary stress mark 'ˈ' at the very beginning of the stressed syllable (preceding onset consonants)
        if is_stressed:
            s_ipa = "ˈ" + s_ipa

        ipa_syllables.append(s_ipa)
        idx += len(syllable)

    return "".join(ipa_syllables)


def process_word(word: str) -> tuple[str, str]:
    """
    Processes a single Elvish word, extracting leading/trailing punctuation,
    converting the core word into Kokoro-compatible IPA phonemes, and
    preserving speech-affecting punctuation.

    Returns a tuple of (phoneme_string, syllable_display).
    """
    # Match leading punctuation, core elvish word, and trailing punctuation
    match = re.match(
        r"^([^\wäëïöüÿáéíóúýâêîôûŷ]*)([\wäëïöüÿáéíóúýâêîôûŷ]+(?:-[\wäëïöüÿáéíóúýâêîôûŷ]+)*)?([^\wäëïöüÿáéíóúýâêîôûŷ]*)$",
        word,
        re.IGNORECASE,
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
        speech_punc = re.sub(r"[^\.,!\?;:\-—]", "", word)
        return speech_punc, word

    try:
        # Syllabify the clean core word
        syllables = syllabify(clean_word)
        syll_disp = display_word(syllables)

        # Map Elvish core word to Kokoro IPA phonemes
        ipa = elvish_to_kokoro_ipa(clean_word)

        # Filter leading/trailing punctuation for phonemes (only speech-affecting)
        speech_leading = re.sub(r"[^\.,!\?;:\-—]", "", leading)
        speech_trailing = re.sub(r"[^\.,!\?;:\-—]", "", trailing)

        return (
            f"{speech_leading}{ipa}{speech_trailing}",
            f"{leading}{syll_disp}{trailing}",
        )

    except Exception as e:  # noqa: BLE001 — isolate unexpected third-party arda.pron errors per word
        sys.stderr.write(f"Warning: Could not process '{word}': {e}\n")
        speech_punc_word = re.sub(r"[^\w\.,!\?;:\-—]", "", word)
        return speech_punc_word or word, word


def main():
    if len(sys.argv) < 2:
        print("\033[1;36mElvish Pronunciation Orchestrator\033[0m")
        print("Usage:")
        print(
            "  python3 pronounce.py <word_or_phrase> [voice_id/name] [--play] [--phonemes-only | --dry-run] [--override-ipa <ipa>]"
        )
        print("\nExamples:")
        print("  python3 pronounce.py Isildur")
        print("  python3 pronounce.py Eärendil 0 --play")
        print('  python3 pronounce.py "Elentári" af_bella --play')
        print('  python3 pronounce.py "Isildur" --phonemes-only')
        print('  python3 pronounce.py "Isildur" --override-ipa "iˈsilduɹ"')
        sys.exit(0)

    input_text = sys.argv[1]

    # Parse CLI arguments
    voice = "0"
    play_audio = False
    phonemes_only = False
    override_ipa = None

    args = sys.argv[2:]
    idx = 0
    while idx < len(args):
        arg = args[idx]
        if arg == "--play":
            play_audio = True
        elif arg in ("--phonemes-only", "--dry-run"):
            phonemes_only = True
        elif arg == "--override-ipa":
            if idx + 1 < len(args):
                override_ipa = args[idx + 1]
                idx += 1
            else:
                print(
                    "\033[31mError: --override-ipa requires an IPA string argument.\033[0m"
                )
                sys.exit(1)
        elif not arg.startswith("-"):
            voice = arg
        idx += 1

    # Split words for filename naming
    words = input_text.split()

    if override_ipa is not None:
        phoneme_string = override_ipa
        syllables_string = "N/A (Overridden)"
    else:
        # Clean input text (handling multiple words)
        translated_words = []
        syllable_displays = []

        for word in words:
            ipa, syll_disp = process_word(word)
            if ipa:
                translated_words.append(ipa)
            if syll_disp:
                syllable_displays.append(syll_disp)

        phoneme_string = " ".join(translated_words)
        syllables_string = "  ".join(syllable_displays)

    print("\033[1;34m--- Elvish Linguistic Analysis ---\033[0m")
    print(f"Input:     {input_text}")
    print(f"Syllables: {syllables_string}")
    print(f"Phonemes:  \033[1;32m{phoneme_string}\033[0m")
    print("\033[1;34m----------------------------------\033[0m")

    if phonemes_only:
        sys.exit(0)

    # Orchestrate with kokoro-cli (path configurable via KOKORO_CLI_PATH)
    kokoro_cli_path = os.environ.get(
        "KOKORO_CLI_PATH",
        os.path.expanduser("~/projects/kokoro-rs/target/release/kokoro-cli"),
    )
    if not os.path.exists(kokoro_cli_path):
        print(
            f"\033[31mError: Compiled kokoro-cli not found at {kokoro_cli_path}\033[0m"
        )
        print("Please build kokoro-rs first.")
        sys.exit(1)

    output_dir = "audio_outputs"
    os.makedirs(output_dir, exist_ok=True)

    clean_name = re.sub(r"[^\w]", "", words[-1].lower()) if words else "elvish"
    output_filename = os.path.join(output_dir, f"{clean_name}_pronounce.wav")

    cmd = [
        kokoro_cli_path,
        "speak",
        "--phonemes",
        "--voice",
        voice,
        "--out",
        output_filename,
        "--",
        phoneme_string,
    ]

    print(f"Generating audio with Kokoro TTS (Voice: {voice})...")
    result = subprocess.run(
        cmd, check=False, capture_output=True, text=True, timeout=45
    )
    if result.returncode != 0:
        print("\033[31mError generating audio:\033[0m")
        print(result.stderr)
        sys.exit(1)

    print(f"\033[32mSuccess! Audio saved to {output_filename}\033[0m")

    if play_audio:
        print("Playing audio...")
        subprocess.run(["afplay", output_filename], check=False)


if __name__ == "__main__":
    main()
