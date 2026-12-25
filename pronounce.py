#!/usr/bin/env python3
"""
Elvish Pronunciation Orchestrator
Ties together arda's Elvish linguistic syllabification/stress rules
with the high-fidelity kokoro-rs TTS engine using raw IPA injection.

Architecture (Layer 2):
- `elvish_to_canonical_ipa(word, language=None)` produces pure Tolkien Appendix E
  IPA (trilled `r`, velar `x`, voiceless `l̥`/`r̥`/`ʍ`/`ç`, `ph -> f`, Sindarin
  word-final `-f -> v`, Sindarin word-initial `i+V -> j`, hyphenated compounds).
- `adapt_ipa_for_engine(ipa, engine="kokoro", voice=None)` adapts canonical IPA
  for a target TTS engine's phoneme inventory and acoustic strengths (e.g. Kokoro
  alveolar tap `ɾ` and Kokoro-safe voiceless-liquid renderings).
"""

import json
import os
import re
import subprocess
import sys

__version__ = "1.2.0"

SUPPORTED_LANGUAGES = ("quenya", "sindarin")
SUPPORTED_ENGINES = ("kokoro", "piper", "canonical")

# Private-use sentinels preserve Appendix E digraphs across arda's syllabifier
# without colliding with Elvish orthography or vowel detection.
_PH_PLACEHOLDER = "\ue001"
_HY_PLACEHOLDER = "\ue002"
_INIT_I_PLACEHOLDER = "\ue003"
_CONS_Y_PLACEHOLDER = "\ue004"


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
# fall back to an explicit local checkout via the ARDA_PATH env var.
ARDA_PATH = os.environ.get("ARDA_PATH", "")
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

# List of all Elvish vowels (including accented and circumflex long vowels)
VOWELS_RE = re.compile(r"[aeiouyäëïöüÿáéíóúýâêîôûŷ]", re.IGNORECASE)
_HY_BEFORE_VOWEL_RE = re.compile(r"hy(?=[aeiouäëïöüáéíóúâêîôû])", re.IGNORECASE)
_INIT_I_BEFORE_VOWEL_RE = re.compile(r"^i(?=[aeouäëöüáéóúâêôû])", re.IGNORECASE)
_INIT_Y_BEFORE_VOWEL_RE = re.compile(r"^y(?=[aeiouäëïöüáéíóúâêîôû])", re.IGNORECASE)
_ANY_Y_BEFORE_VOWEL_RE = re.compile(r"y(?=[aeiouäëïöüáéíóúâêîôû])", re.IGNORECASE)

# Set of IPA vowel characters recognized by Kokoro
IPA_VOWELS = set("aeiouyøœæɑɐɒəɛɜɨɪɯɰʊʌɤ")

# Diphthong translation maps (split by language when language mode is supplied)
_COMMON_DIPHTHONGS = {
    "ai": "aɪ",
    "ui": "uɪ",
    "au": "aʊ",
}
_QUENYA_DIPHTHONGS = {
    "oi": "ɔɪ",
    "iu": "ju",  # iu pronounced like yu
    "eu": "eʊ",
}
_SINDARIN_DIPHTHONGS = {
    "ae": "aɪ",  # Sindarin ae is pronounced like ai
    "ei": "eɪ",
    "oe": "ɔɪ",  # Sindarin oe is pronounced like oi
}

# Full combined diphthong map (exported for vocab-coverage tests and reference)
DIPHTHONG_MAP = {
    **_COMMON_DIPHTHONGS,
    **_QUENYA_DIPHTHONGS,
    **_SINDARIN_DIPHTHONGS,
    "aw": "aʊ",  # Sindarin word-final aw
}

# Canonical Appendix E character map (trilled /r/, velar /x/)
CANONICAL_CHAR_MAP = {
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
    "χ": "x",  # Appendix E ch: voiceless velar fricative (German Bach / Scots loch)
    "ŋ": "ŋ",  # ng
    "c": "k",  # c is always pronounced k
    "g": "ɡ",  # g is always pronounced as IPA script g ɡ
    "r": "r",  # Canonical Appendix E trilled/tapped alveolar r
    "q": "k",  # q is k
}

# Kokoro-adapted character map (exported for vocab-coverage tests)
CHAR_MAP = {
    **CANONICAL_CHAR_MAP,
    "r": "ɾ",  # Alveolar tap outperforms ɹ across all Kokoro voices
}


def normalize_language(language: str | None) -> str | None:
    """Validate and normalize optional Elvish language mode ('quenya' | 'sindarin')."""
    if language is None:
        return None
    normalized = language.strip().lower()
    if not normalized:
        return None
    if normalized not in SUPPORTED_LANGUAGES:
        allowed = ", ".join(SUPPORTED_LANGUAGES)
        raise ValueError(
            f"Unsupported language {language!r}. Expected one of: {allowed}"
        )
    return normalized


def _diphthongs_for_language(language: str | None) -> dict[str, str]:
    """Return active non-final diphthong mappings for the chosen language mode."""
    if language == "quenya":
        return {**_COMMON_DIPHTHONGS, **_QUENYA_DIPHTHONGS}
    if language == "sindarin":
        return {**_COMMON_DIPHTHONGS, **_SINDARIN_DIPHTHONGS}
    return {**_COMMON_DIPHTHONGS, **_QUENYA_DIPHTHONGS, **_SINDARIN_DIPHTHONGS}


def _call_arda_syllabify(word: str, language: str | None = None) -> list[str]:
    """Call arda.pron.syllabify with language support, falling back cleanly if older."""
    try:
        return list(syllabify(word, language=language))
    except TypeError:
        return list(syllabify(word))


def _restore_display_syllable(syllable: str) -> str:
    """Restore pre-syllabification digraph sentinels for human-readable syllable display."""
    is_stressed = syllable.lower() != syllable
    ph = "PH" if is_stressed else "ph"
    hy = "HY" if is_stressed else "hy"
    init_i = "I" if is_stressed else "i"
    cons_y = "Y" if is_stressed else "y"
    return (
        syllable.replace(_PH_PLACEHOLDER, ph)
        .replace(_HY_PLACEHOLDER, hy)
        .replace(_INIT_I_PLACEHOLDER, init_i)
        .replace(_CONS_Y_PLACEHOLDER, cons_y)
    )


def _syllabify_single_word(
    word: str, language: str | None = None
) -> tuple[list[str], list[str]]:
    """Syllabify one non-hyphenated word while preserving Appendix E digraphs.

    Returns (raw_syllables_with_sentinels, display_syllables).
    """
    prepped = word.lower()
    prepped = prepped.replace("ph", _PH_PLACEHOLDER)
    prepped = _HY_BEFORE_VOWEL_RE.sub(_HY_PLACEHOLDER, prepped)
    if language == "quenya":
        prepped = _ANY_Y_BEFORE_VOWEL_RE.sub(_CONS_Y_PLACEHOLDER, prepped)
    elif language is None:
        prepped = _INIT_Y_BEFORE_VOWEL_RE.sub(_CONS_Y_PLACEHOLDER, prepped)
    if language != "quenya":
        prepped = _INIT_I_BEFORE_VOWEL_RE.sub(_INIT_I_PLACEHOLDER, prepped)

    raw_syllables = _call_arda_syllabify(prepped, language=language)
    display_syllables = [_restore_display_syllable(s) for s in raw_syllables]
    return raw_syllables, display_syllables


_COMPOUND_SEP_RE = re.compile(r"([-'\u2019])")


def syllabify_elvish(word: str, language: str | None = None) -> str:
    """Return dot-separated stressed syllable display, handling compounds and elisions."""
    lang = normalize_language(language)
    if _COMPOUND_SEP_RE.search(word):
        tokens = _COMPOUND_SEP_RE.split(word)
        out: list[str] = []
        for tok in tokens:
            if not tok:
                continue
            if _COMPOUND_SEP_RE.fullmatch(tok):
                out.append(tok)
            else:
                out.append(display_word(_syllabify_single_word(tok, language=lang)[1]))
        return "".join(out)
    _, display_syllables = _syllabify_single_word(word, language=lang)
    return display_word(display_syllables)


def adapt_ipa_for_engine(
    ipa: str, engine: str = "kokoro", voice: str | None = None
) -> str:
    """Adapt canonical Tolkien Appendix E IPA for a specific TTS engine.

    Args:
        ipa: Canonical Appendix E IPA string.
        engine: Target engine ('kokoro', 'piper', or 'canonical').
        voice: Optional voice identifier reserved for voice-specific overrides.
    """
    _ = voice
    eng = engine.strip().lower()
    if eng not in SUPPORTED_ENGINES:
        allowed = ", ".join(SUPPORTED_ENGINES)
        raise ValueError(f"Unsupported engine {engine!r}. Expected one of: {allowed}")

    if eng == "canonical":
        return ipa

    if eng == "kokoro":
        # Replace canonical symbols absent from Kokoro's tokens.txt or shown in
        # fixed-voice A/B tests to synthesize more faithfully across voices.
        adapted = (
            ipa.replace("l̥", "lh")
            .replace("r̥", "ɾh")
            .replace("ʍ", "hw")
            .replace("χ", "x")
            .replace("r", "ɾ")
        )
        return adapted

    # Piper phoneme_id_map supports 'r', 'ɾ', 'x', 'ç', 'θ', 'ð', 'ŋ' directly.
    return ipa.replace("l̥", "lh").replace("r̥", "rh").replace("ʍ", "hw")


def elvish_to_canonical_ipa(word: str, language: str | None = None) -> str:
    """Translate an Elvish word into canonical Tolkien Appendix E IPA."""
    lang = normalize_language(language)

    # 0. Check custom overrides (normalize Kokoro tap 'ɾ' back to canonical 'r')
    normalized_key = word.strip().lower()
    if normalized_key in OVERRIDES:
        return OVERRIDES[normalized_key].replace("ɾ", "r")

    # Handle hyphenated compounds and internal apostrophe elisions (e.g., Barad-dûr, Aglar’ni)
    if _COMPOUND_SEP_RE.search(word):
        parts = [
            elvish_to_canonical_ipa(part, language=lang)
            for part in _COMPOUND_SEP_RE.split(word)
            if part and not _COMPOUND_SEP_RE.fullmatch(part)
        ]
        return " ".join(p for p in parts if p)

    raw_syllables, display_syllables = _syllabify_single_word(word, language=lang)
    diphthong_map = _diphthongs_for_language(lang)

    ipa_syllables: list[str] = []
    idx = 0
    total_syllables = len(raw_syllables)

    for syl_idx, (syllable, disp_syl) in enumerate(
        zip(raw_syllables, display_syllables, strict=True)
    ):
        is_stressed = syllable.lower() != syllable
        is_first = syl_idx == 0
        is_last = syl_idx == total_syllables - 1
        s = syllable.lower()

        # 1. Map Diphthongs (plus Sindarin word-final 'aw')
        for dip, ipa in diphthong_map.items():
            s = s.replace(dip, ipa)
        if is_last and lang != "quenya" and s.endswith("aw"):
            s = s[:-2] + "aʊ"

        # 2. Map digraphs, contextual rules, and single characters
        mapped_chars: list[str] = []
        i = 0
        n = len(s)
        while i < n:
            # Quenya 'qu' -> /kw/
            if s[i : i + 2] == "qu":
                mapped_chars.append("kw")
                i += 2
                continue

            # Voiceless onset liquids/glides (Appendix E)
            if is_first and i == 0 and s[i : i + 2] == "lh":
                mapped_chars.append("l̥")
                i += 2
                continue
            if is_first and i == 0 and s[i : i + 2] == "rh":
                mapped_chars.append("r̥")
                i += 2
                continue
            if i == 0 and s[i : i + 2] == "hw":
                mapped_chars.append("ʍ")
                i += 2
                continue

            c = s[i]

            if c == _PH_PLACEHOLDER:
                mapped_chars.append("f")
                i += 1
                continue
            if c == _HY_PLACEHOLDER:
                mapped_chars.append("ç")
                i += 1
                continue
            if c == _INIT_I_PLACEHOLDER or c == _CONS_Y_PLACEHOLDER:
                mapped_chars.append("j")
                i += 1
                continue

            # Sindarin word-final single -f -> /v/ (e.g. Nindalf, Fladrif)
            if (
                c == "f"
                and is_last
                and i == n - 1
                and lang != "quenya"
                and not (i > 0 and s[i - 1] == "f")
            ):
                mapped_chars.append("v")
                i += 1
                continue

            # Handle 'y' as a consonant /j/ if followed by a vowel in the word context
            if c == "y":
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
            elif c in CANONICAL_CHAR_MAP:
                mapped_chars.append(CANONICAL_CHAR_MAP[c])
            else:
                mapped_chars.append(c)
            i += 1

        s_ipa = "".join(mapped_chars)

        # 3. Add primary stress mark 'ˈ' at the very beginning of the stressed syllable
        if is_stressed:
            s_ipa = "ˈ" + s_ipa

        ipa_syllables.append(s_ipa)
        idx += len(disp_syl)

    return "".join(ipa_syllables)


def elvish_to_kokoro_ipa(
    word: str, language: str | None = None, voice: str | None = None
) -> str:
    """Translate an Elvish word into Kokoro-compatible IPA phonemes."""
    # Exact Kokoro overrides take direct precedence without modification
    normalized_key = word.strip().lower()
    if normalized_key in OVERRIDES:
        return OVERRIDES[normalized_key]

    canonical = elvish_to_canonical_ipa(word, language=language)
    return adapt_ipa_for_engine(canonical, engine="kokoro", voice=voice)


def process_word(
    word: str,
    language: str | None = None,
    engine: str = "kokoro",
    voice: str | None = None,
) -> tuple[str, str]:
    """
    Process a single Elvish word, extracting leading/trailing punctuation,
    converting the core word into target-engine IPA phonemes, and preserving
    speech-affecting punctuation.

    Returns a tuple of (phoneme_string, syllable_display).
    """
    lang = normalize_language(language)

    # Match leading punctuation, core elvish word (incl. compounds/elisions), and trailing punctuation
    match = re.match(
        r"^([^\wäëïöüÿáéíóúýâêîôûŷ]*)([\wäëïöüÿáéíóúýâêîôûŷ]+(?:[-'\u2019][\wäëïöüÿáéíóúýâêîôûŷ]+)*)?([^\wäëïöüÿáéíóúýâêîôûŷ]*)$",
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
        syll_disp = syllabify_elvish(clean_word, language=lang)

        if engine.strip().lower() == "kokoro":
            ipa = elvish_to_kokoro_ipa(clean_word, language=lang, voice=voice)
        else:
            canonical = elvish_to_canonical_ipa(clean_word, language=lang)
            ipa = adapt_ipa_for_engine(canonical, engine=engine, voice=voice)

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
            "  python3 pronounce.py <word_or_phrase> [voice_id/name] [--voice <voice>] [--speed <0.5..2.0>] [--language <quenya|sindarin>] [--canonical] [--play] [--phonemes-only | --dry-run] [--override-ipa <ipa>]"
        )
        print("\nExamples:")
        print("  python3 pronounce.py Isildur")
        print("  python3 pronounce.py Eärendil ef_dora --play")
        print(
            '  python3 pronounce.py "Elentári" ef_dora --language quenya --speed 0.85 --play'
        )
        print('  python3 pronounce.py "Belegaer" --language sindarin --phonemes-only')
        print('  python3 pronounce.py "Isildur" --override-ipa "iˈsilduɾ"')
        sys.exit(0)

    input_text = sys.argv[1]

    # Parse CLI arguments
    voice = "0"
    speed = 1.0
    language: str | None = None
    show_canonical = False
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
        elif arg == "--canonical":
            show_canonical = True
        elif arg == "--voice":
            if idx + 1 < len(args):
                voice = args[idx + 1]
                idx += 1
            else:
                print("\033[31mError: --voice requires a voice argument.\033[0m")
                sys.exit(1)
        elif arg == "--speed":
            if idx + 1 < len(args):
                try:
                    raw_speed = float(args[idx + 1])
                except ValueError:
                    print(
                        "\033[31mError: --speed must be a numeric value (0.5–2.0).\033[0m"
                    )
                    sys.exit(1)
                if not (0.5 <= raw_speed <= 2.0):
                    print("\033[31mError: --speed must be between 0.5 and 2.0.\033[0m")
                    sys.exit(1)
                speed = raw_speed
                idx += 1
            else:
                print("\033[31mError: --speed requires a numeric argument.\033[0m")
                sys.exit(1)
        elif arg == "--language":
            if idx + 1 < len(args):
                try:
                    language = normalize_language(args[idx + 1])
                except ValueError as e:
                    print(f"\033[31mError: {e}\033[0m")
                    sys.exit(1)
                idx += 1
            else:
                print(
                    "\033[31mError: --language requires 'quenya' or 'sindarin'.\033[0m"
                )
                sys.exit(1)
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
    canonical_string: str | None = None

    if override_ipa is not None:
        phoneme_string = override_ipa
        syllables_string = "N/A (Overridden)"
    else:
        translated_words = []
        canonical_words = []
        syllable_displays = []

        for word in words:
            ipa, syll_disp = process_word(
                word, language=language, engine="kokoro", voice=voice
            )
            if ipa:
                translated_words.append(ipa)
            if syll_disp:
                syllable_displays.append(syll_disp)
            if show_canonical:
                c_ipa, _ = process_word(word, language=language, engine="canonical")
                if c_ipa:
                    canonical_words.append(c_ipa)

        phoneme_string = " ".join(translated_words)
        syllables_string = "  ".join(syllable_displays)
        if show_canonical:
            canonical_string = " ".join(canonical_words)

    print("\033[1;34m--- Elvish Linguistic Analysis ---\033[0m")
    print(f"Input:     {input_text}")
    if language:
        print(f"Language:  {language}")
    print(f"Syllables: {syllables_string}")
    if canonical_string is not None:
        print(f"Canonical: {canonical_string}")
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
        "--speed",
        f"{speed:.2f}",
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
