# Elvish Pronunciation Guidance

This document outlines the rules of pronunciation and word accentuation for J.R.R. Tolkien’s Elvish languages (specifically **Quenya** and **Sindarin**), and describes how the `arda` library implements these rules programmatically.

---

## 1. Vowels and Diacritics

Elvish has both short and long vowels. The length and type of vowel are crucial because they directly affect which syllable receives stress.

### Short Vowels
Represented by standard lowercase letters: `a, e, i, o, u, y`.
* **Note on `y`**: In Sindarin, `y` represents a rounded front vowel like German `ü` or French `u`. In Quenya, `y` is typically a consonant (as in English *yes*).

### Long Vowels
Long vowels are marked by either an **acute accent** or a **circumflex**:
* **Acute Accent**: `á, é, í, ó, ú, ý` (denotes a long vowel, e.g., `andúne`).
* **Circumflex**: `â, ê, î, ô, û, ŷ` (often used in monosyllables to denote extra-long vowels, e.g., `dûn`).

### Diaeresis (The Dots: `ä, ë, ï, ö, ü`)
A **diaeresis** (two dots above a vowel) does **not** change the length of the vowel. Instead, it is a helper mark for English readers indicating that the vowel must be pronounced separately and is not silent or part of a diphthong:
* `ë` at the end of a word is fully pronounced (e.g., `Aulë` $\rightarrow$ `/ˈaʊ.lɛ/`, not silent `/l/`).
* `ea` and `eo` are not diphthongs but separate syllables; they are often written as `eä` and `eö` to clarify this (e.g., `Fëanor` $\rightarrow$ `/ˈfɛ.a.nɔr/`).

---

## 2. Diphthongs

A diphthong is a combination of two vowel sounds joined in a single syllable. In Elvish, only specific vowel combinations qualify as diphthongs. If a combination is not a diphthong, it splits into two separate syllables.

### Quenya Diphthongs
* `ai, ui, au`
* `oi, iu, eu`

### Sindarin Diphthongs
* `ai, ui, au`
* `ae, ei, oe`
* `aw` (specifically when it occurs at the end of a word or syllable)

*Any other vowel sequence (e.g., `ea`, `eo`, `ia`, `ua`) forms separate syllables.*

---

## 3. Consonants and Digraphs

Elvish uses several consonant spelling conventions (digraphs) that represent single phonetic sounds:
* `dh` $\rightarrow$ Represents the voiced dental fricative `/ð/` (as in English *then*).
* `th` $\rightarrow$ Represents the voiceless dental fricative `/θ/` (as in English *thin*).
* `ch` $\rightarrow$ Represents the voiceless velar fricative `/x/` (as in Scottish *loch* or German *Bach*).
* `ng` $\rightarrow$ Represents the velar nasal `/ŋ/` at the end of words (like *sing*). In the middle of words, it is usually pronounced `/ŋg/` (like *finger*).

---

## 4. The Rules of Word Stress (Accentuation)

Word stress in Elvish is highly predictable and determined by the number and length of syllables in a word.

```mermaid
flowchart TD
    Start([Input Word]) --> Count{Syllable Count?}
    Count -- 1 Syllable --> Mono[Stress the only syllable]
    Count -- 2 Syllables --> Pen[Stress the penultimate first syllable]
    Count -- 3+ Syllables --> CheckPen{Is penultimate syllable long?}
    
    CheckPen -- Yes: Closed or contains Long Vowel/Diphthong --> PenSt[Stress the penultimate syllable]
    CheckPen -- No: Open and contains Short Vowel --> Ante[Stress the antepenultimate third-to-last syllable]

    Mono --> End([Output Stressed Word])
    Pen --> End
    PenSt --> End
    Ante --> End
```

### Case 1: Monosyllables
Single-syllable words always receive the stress on their only syllable.
* Example: `dûn` $\rightarrow$ **`DÛN`**

### Case 2: Disyllables (Two Syllables)
Two-syllable words are always accented on the first (penultimate) syllable.
* Example: `Aulë` $\rightarrow$ **`AU.lë`**
* Example: `Elrond` $\rightarrow$ **`EL.rond`**

### Case 3: Polysyllables (Three or More Syllables)
For words with three or more syllables, the stress depends on the weight of the **penultimate (second-to-last)** syllable:

1. **Stressed on the Penultimate** if the penultimate syllable is **long**. A syllable is long if:
   * It contains a long vowel (with an acute accent, e.g., `andúne`).
   * It contains a diphthong.
   * It is "closed" by ending in a consonant or consonant cluster (e.g., `Eärendil`, `Isildur`, `silivren`).
   * *Examples*:
     * `andúne` $\rightarrow$ `an.DÚ.ne` (long vowel `ú`)
     * `Isildur` $\rightarrow$ `i.SIL.dur` (closed by consonant `l`)
     * `Eärendil` $\rightarrow$ `e.ä.REN.dil` (closed by consonant `n`)

2. **Stressed on the Antepenultimate (third-to-last)** if the penultimate syllable is **short** (ends in a short vowel with no following consonant cluster).
   * *Examples*:
     * `Aragorn` $\rightarrow$ `A.ra.gorn` (penultimate `ra` is short/open)
     * `Tinúviel` $\rightarrow$ `ti.NÚ.vi.el` (penultimate `vi` is short/open)
     * `Fëanor` $\rightarrow$ `FË.a.nor` (penultimate `a` is short/open)

---

## 5. How `arda.pron` Implements These Rules

The `arda.pron` module automates this linguistic analysis using regular expressions and a state-machine scanner.

### Step 1: Pre-processing and Phonetic Mapping
Before splitting into syllables, the module translates digraphs to single phonetic characters so they are not incorrectly treated as consonant clusters:
```python
word = re.sub("dh", "ð", word)
word = re.sub("th", "θ", word)
word = re.sub("ch", "χ", word)
word = re.sub("ng(?=.)", "ŋg", word)
word = re.sub("ng", "ŋ", word)
```

### Step 2: Right-to-Left Syllable Parsing
A state machine scans the word from right to left (end to beginning). It builds syllables by finding vowels first, then scanning backwards for diphthong partnerships, and finally attaching preceding consonants as onset clusters (e.g., `gl` in `ringló`).

### Step 3: Weight Analysis and Stress Capitalization
Once the syllables list is generated, the module evaluates its length and applies the stress rules:
```python
if len(result) == 1:
    result[-1] = result[-1].upper()
elif len(result) == 2:
    result[-2] = result[-2].upper()
elif not is_short_vowel(result[-2][-1]):
    # Penultimate syllable is long (either ends in consonant or has long vowel/diphthong)
    result[-2] = result[-2].upper()
else:
    # Penultimate is short/open, accent falls on antepenultimate
    result[-3] = result[-3].upper()
```

---

## 6. G2P Adaptation and TTS Synthesis Pipeline

While the `arda` library generates phonetically accurate standard IPA for J.R.R. Tolkien's Elvish, modern neural text-to-speech models like **Kokoro** are trained primarily on English speech patterns and expect a specific, English-centric IPA vocabulary (often referred to as **GP2 IPA**).

To bridge this gap, our G2P adapter (`pronounce.py` via `elvish_to_kokoro_ipa()`) chains `arda`'s phonetic output into a speech-optimized format.

### Chaining Pipeline

Below is the conceptual flow of how written Elvish orthography is analyzed, transformed, and spoken:

![Elvish Pronunciation and G2P/TTS Synthesis Pipeline](pronunciation_pipeline.webp)

### Key Differences: Standard IPA vs. Kokoro GP2 IPA

| Phonetic Feature | Standard Tolkien IPA | Kokoro GP2 IPA Equivalent | Rationale |
| :--- | :--- | :--- | :--- |
| **Rolled R** | `/r/` (trilled/tapped) | `/ɾ/` (alveolar tap) | Fixed-voice acoustic A/B tests across US, UK, Spanish, and Italian Kokoro voices showed `/ɾ/` eliminates rhotic drops and improves articulatory fidelity over English `/ɹ/` on every voice. |
| **Dental Fricatives** | `/ð/` (`dh`), `/θ/` (`th`) | `/ð/`, `/θ/` | Natively supported. |
| **Velar Fricatives** | `/x/` (`ch` as in *loch*) | `/x/` | Matches Tolkien's Appendix E velar `/x/` and outperforms uvular `/χ/` in Kokoro synthesis. |
| **Voiceless Onsets** | `/l̥/` (`lh`), `/r̥/` (`rh`), `/ʍ/` (`hw`), `/ç/` (`hy`) | `lh`, `ɾh`, `hw`, `ç` | `ç` is natively supported in Kokoro's vocabulary; `l̥`/`r̥`/`ʍ` are adapted by `adapt_ipa_for_engine(..., engine="kokoro")` into Kokoro-safe sequences. |
| **Stress Mark Placement** | Precedes entire syllable onset: `gilˈθɔniɛl` | Precedes entire syllable onset: `gilˈθɔniɛl` | In earlier versions, stress marks incorrectly preceded the vowel nuclei (`gilθˈɔniɛl`). Moving `ˈ` before the onset consonants ensures the correct starting pitch and natural emphasis. |

### Pipeline Diagram Source (Graphviz DOT)
To regenerate or edit the pipeline diagram, save the following source to a `.dot` file and run:
`dot -Twebp pronunciation_pipeline.dot -o pronunciation_pipeline.webp`

```dot
digraph G {
    fontname="Helvetica,Arial,sans-serif";
    node [fontname="Helvetica,Arial,sans-serif"; style="filled,rounded"; shape=box; color="#2C3E50"; fillcolor="#F8F9F9"; fontcolor="#2C3E50"; penwidth=2];
    edge [fontname="Helvetica,Arial,sans-serif"; color="#2980B9"; penwidth=2; arrowsize=1];
    bgcolor="transparent";
    
    // Nodes
    Orthography [label="Elvish Orthography\ne.g., 'Elbereth'"; fillcolor="#EBF5FB"; color="#2980B9"; fontcolor="#1B4F72"; shape=doubleoctagon];
    
    subgraph cluster_arda {
        label="Arda Linguistic Parser\n(Tolkien's Rules)";
        style="filled,dashed";
        color="#27AE60";
        fillcolor="#E8F8F5";
        fontcolor="#196F3D";
        
        Syllables [label="Syllable Segmenter\n'El' - 'be' - 'reth'"];
        StressRule [label="Syllabic Stress Engine\n(Penultimate vs. Antepenultimate)\n[EL.be.reθ]"];
        StandardIPA [label="Standard IPA Generator\n'ˈɛlbɛrɛθ'"];
        
        Syllables -> StressRule -> StandardIPA;
    }
    
    subgraph cluster_g2p {
        label="G2P Adapter (pronounce.py)";
        style="filled,dashed";
        color="#D35400";
        fillcolor="#FDF2E9";
        fontcolor="#7E5109";
        
        StressAlignment [label="Onset Stress Alignment\n(Move 'ˈ' before onset consonant)\n'ˈɛlbɛɹɛθ'"];
        PhonemeMapping [label="Kokoro-GP2 Phoneme Map\n(e.g., [r] -> [ɹ], [χ] -> [x])"];
        GP2_IPA [label="Kokoro GP2 IPA\n'ˈɛlbɛɹɛθ'"];
        
        StressAlignment -> PhonemeMapping -> GP2_IPA;
    }
    
    subgraph cluster_tts {
        label="Speech Engine (kokoro-rs)";
        style="filled,dashed";
        color="#8E44AD";
        fillcolor="#F5EEF8";
        fontcolor="#4A235A";
        
        KokoroEngine [label="Kokoro Neural Synthesis\n(Direct IPA Reading)"];
        AudioWav [label="Beautiful Audio\ne.g., 'elbereth.wav'"; fillcolor="#F4ECF7"; color="#8E44AD"; fontcolor="#4A235A"; shape=cylinder];
        
        KokoroEngine -> AudioWav;
    }
    
    // Connections
    Orthography -> Syllables [label="1. Input Text"];
    StandardIPA -> StressAlignment [label="2. Standard IPA"];
    GP2_IPA -> KokoroEngine [label="3. Raw GP2 Phonemes"];
}
```

```
