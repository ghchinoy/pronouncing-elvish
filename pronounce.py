#!/usr/bin/env python3
"""
Elvish Pronunciation Orchestrator
Ties together arda's Elvish linguistic syllabification/stress rules
with the high-fidelity kokoro-rs TTS engine using raw IPA injection.
"""

import sys
import os
import re
import subprocess

# Resolve the arda package. Prefer a normally-installed `arda` (pip / editable);
# fall back to the in-workspace checkout via the ARDA_PATH env var (default keeps
# current behaviour for existing setups).
ARDA_PATH = os.environ.get(
    "ARDA_PATH", "/Users/ghchinoy/projects/eldamo-group/digital-jrrt/arda"
)
try:
    from arda.pron import syllabify, display_word
except ImportError:
    if ARDA_PATH and ARDA_PATH not in sys.path:
        sys.path.insert(0, ARDA_PATH)
    try:
        from arda.pron import syllabify, display_word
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

def elvish_to_kokoro_ipa(word: str) -> str:
    """
    Translates an Elvish word into raw Kokoro-compatible IPA phonemes,
    preserving correct syllable stress positions.
    """
    # Get the official syllabified structure from arda.pron
    # E.g., "Isildur" -> ['i', 'SIL', 'dur']
    syllables = syllabify(word)
    
    ipa_syllables = []
    
    # Simple consonant & vowel translation maps
    diphthong_map = {
        'ai': 'aɪ',
        'ae': 'aɪ',  # Sindarin ae is pronounced like ai
        'ei': 'eɪ',
        'oe': 'ɔɪ',  # Sindarin oe is pronounced like oi
        'oi': 'ɔɪ',
        'ui': 'uɪ',
        'au': 'aʊ',
        'aw': 'aʊ',  # aw is pronounced like au
        'eu': 'eʊ',
        'iu': 'ju',  # iu pronounced like yu
    }
    
    char_map = {
        'a': 'a', 'ä': 'a',
        'e': 'ɛ', 'ë': 'ɛ',
        'i': 'i', 'ï': 'i',
        'o': 'ɔ', 'ö': 'ɔ',
        'u': 'u', 'ü': 'u',
        'y': 'y',     # Default to vowel y (German ü sound)
        'á': 'aː', 'â': 'aː',
        'é': 'eː', 'ê': 'eː',
        'í': 'iː', 'î': 'iː',
        'ó': 'oː', 'ô': 'oː',
        'ú': 'uː', 'û': 'uː',
        'ý': 'yː', 'ŷ': 'yː',
        'ð': 'ð',     # dh
        'θ': 'θ',     # th
        'χ': 'χ',     # ch
        'ŋ': 'ŋ',     # ng
        'c': 'k',     # c is always pronounced k
        'r': 'ɹ',     # r is alveolar approximant/tap
        'q': 'k',     # q is k
    }
    
    for syllable in syllables:
        is_stressed = (syllable.lower() != syllable)
        s = syllable.lower()
        
        # 1. Map Diphthongs
        for dip, ipa in diphthong_map.items():
            s = s.replace(dip, ipa)
            
        # 2. Map single characters and clusters
        mapped_chars = []
        i = 0
        n = len(s)
        while i < n:
            # Check for Quenya 'qu'
            if s[i:i+2] == 'qu':
                mapped_chars.append('kw')
                i += 2
                continue
                
            c = s[i]
            
            # Handle 'y' as a consonant /j/ if followed by a vowel in the original word context
            if c == 'y':
                # Check if 'y' acts as a consonant (followed by any vowel)
                # We can check if there are any subsequent vowels in this syllable or if
                # 'y' is followed by a vowel in the input word at large.
                # Since 'y' as a vowel is never followed by another vowel in Elvish,
                # if there is any vowel character following 'y', it is consonantal /j/.
                original_index = word.lower().find(s) + i
                has_next_vowel = False
                if original_index != -1 and original_index + 1 < len(word):
                    next_char = word[original_index + 1]
                    if VOWELS_RE.match(next_char):
                        has_next_vowel = True
                
                if has_next_vowel or any(vc in IPA_VOWELS for vc in s[i+1:]):
                    mapped_chars.append('j')
                else:
                    mapped_chars.append('y')
            elif c in char_map:
                mapped_chars.append(char_map[c])
            else:
                mapped_chars.append(c)
            i += 1
            
        s_ipa = "".join(mapped_chars)
        
        # 3. Add primary stress mark 'ˈ' at the very beginning of the stressed syllable (preceding onset consonants)
        if is_stressed:
            s_ipa = 'ˈ' + s_ipa
                
        ipa_syllables.append(s_ipa)
        
    return "".join(ipa_syllables)

def main():
    if len(sys.argv) < 2:
        print("\033[1;36mElvish Pronunciation Orchestrator\033[0m")
        print("Usage:")
        print("  python3 pronounce.py <word_or_phrase> [voice_id/name] [--play]")
        print("\nExamples:")
        print("  python3 pronounce.py Isildur")
        print("  python3 pronounce.py Eärendil 0 --play")
        print("  python3 pronounce.py \"Elentári\" af_bella --play")
        sys.exit(0)
        
    input_text = sys.argv[1]
    
    # Parse voice and play arguments
    voice = "0"
    play_audio = False
    
    args = sys.argv[2:]
    for arg in args:
        if arg == "--play":
            play_audio = True
        elif not arg.startswith("-"):
            voice = arg

    # Clean input text (handling multiple words)
    words = input_text.split()
    translated_words = []
    syllable_displays = []
    
    for word in words:
        # Strip punctuation
        clean_word = re.sub(r"[^\wäëïöüÿáéíóúýâêîôûŷ]", "", word)
        if not clean_word:
            continue
        try:
            syllables = syllabify(clean_word)
            syllable_displays.append(display_word(syllables))
            ipa = elvish_to_kokoro_ipa(clean_word)
            translated_words.append(ipa)
        except Exception as e:
            print(f"\033[33mWarning: Could not process '{word}': {e}\033[0m")
            translated_words.append(word)
            
    phoneme_string = " ".join(translated_words)
    syllables_string = "  ".join(syllable_displays)
    
    print("\033[1;34m--- Elvish Linguistic Analysis ---\033[0m")
    print(f"Input:     {input_text}")
    print(f"Syllables: {syllables_string}")
    print(f"Phonemes:  \033[1;32m{phoneme_string}\033[0m")
    print("\033[1;34m----------------------------------\033[0m")
    
    # Orchestrate with kokoro-cli (path configurable via KOKORO_CLI_PATH)
    kokoro_cli_path = os.environ.get(
        "KOKORO_CLI_PATH",
        "/Users/ghchinoy/projects/kokoro-rs/target/release/kokoro-cli",
    )
    if not os.path.exists(kokoro_cli_path):
        print(f"\033[31mError: Compiled kokoro-cli not found at {kokoro_cli_path}\033[0m")
        print("Please build kokoro-rs first.")
        sys.exit(1)
        
    output_filename = f"{clean_word.lower()}_pronounce.wav"
    
    cmd = [
        kokoro_cli_path,
        "speak",
        phoneme_string,
        "--phonemes",
        "--voice", voice,
        "--out", output_filename
    ]
    
    print(f"Generating audio with Kokoro TTS (Voice: {voice})...")
    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode != 0:
        print("\033[31mError generating audio:\033[0m")
        print(result.stderr)
        sys.exit(1)
        
    print(f"\033[32mSuccess! Audio saved to {output_filename}\033[0m")
    
    if play_audio:
        print("Playing audio...")
        subprocess.run(["afplay", output_filename])

if __name__ == "__main__":
    main()
