# Elvish Pronunciation Workbook

Welcome to the Elvish Pronunciation Workbook! This interactive guide provides a set of famous Elvish phrases from J.R.R. Tolkien's works in both **Quenya** and **Sindarin**. 

You can use the custom `pronounce.py` script to syllabify these phrases, translate them into phonetic IPA tokens, generate high-fidelity audio using `kokoro-rs`, and play them instantly on your Mac.

---

## 1. Quick Start

To run any phrase from this workbook, open your terminal in this directory and execute:

```bash
# General syntax:
./pronounce.py "<phrase>" [voice_id_or_name] [--play]
```

* **Voice IDs**: `0` (default) to `509` (various voices from `voices.json`).
* **Voice Names**: e.g., `af_bella` (female), `am_michael` (male), `af_sarah`, etc.
* **`--play` Flag**: Uses the macOS native `afplay` command to play the generated `.wav` file immediately through your speakers.

---

## 2. The Practice Exercises

### Phrase 1: Frodo's Famous Greeting to the High Elves
> *"A star shines on the hour of our meeting."*

This is a formal and poetic Quenya greeting. It showcases vowel length distinction and typographic cleaning (removing the curly apostrophe).

* **Elvish**: `Elen síla lúmenn’ omentielvo`
* **Linguistic Breakdown**:
  * `Elen` (star): Stressed on the first syllable (**E**-len).
  * `síla` (shines): Stressed on the first syllable with a long `í` (**SÍ**-la).
  * `lúmenn’` (on the hour): A combination of *lúme* (hour) + adverbial suffix, stressed on the long `ú` (**LÚ**-menn).
  * `omentielvo` (of our meeting): Stressed on the penultimate closed syllable (**o-men-ti-EL-vo**).
* **Pronounce Command**:
  ```bash
  ./pronounce.py "Elen síla lúmenn’ omentielvo" af_bella --play
  ```
* **Expected IPA**: `ˈɛlɛn ˈsiːla ˈluːmɛnn ɔmɛntiˈɛlvɔ`

---

### Phrase 2: Galadriel's Farewell (Quenya)
> *"Farewell!" (Literally: "Towards goodness / Be well.")*

From the famous poem *Namárië* (Galadriel's Lament in Lórien). It is the longest Quenya text in *The Lord of the Rings*.

* **Elvish**: `Namárië`
* **Linguistic Breakdown**:
  * `na-` (prefix of movement towards).
  * `-mára-` (good).
  * `-ië` (abstract suffix of being).
  * Stressed on the penultimate long vowel `á` (**na-MÁ-ri-ë**).
  * *Note*: The final `ë` has a diaeresis to show it is a separate syllable and must be fully voiced (pronounced `/ɛ/`, not silent).
* **Pronounce Command**:
  ```bash
  ./pronounce.py Namárië af_sarah --play
  ```
* **Expected IPA**: `naˈmaːɾiɛ`

---

### Phrase 3: Gandalf's Command to the Doors of Moria (Sindarin)
> *"Hearken to the word of my tongue!"*

Gandalf shouts this phrase at the West-gate of Moria while trying to open the doors. It highlights the use of Sindarin's distinctive dental fricative `/θ/`.

* **Elvish**: `Lasto beth lammen`
* **Linguistic Breakdown**:
  * `Lasto` (listen/hearken): Stressed on the first syllable (**LAS-to**).
  * `beth` (word - lenited form of *peth*): Single syllable, fully stressed (**BEΘ**).
  * `lammen` (of my tongue): Stressed on the penultimate closed syllable (**LAM-men**).
* **Pronounce Command**:
  ```bash
  ./pronounce.py "Lasto beth lammen" am_adam --play
  ```
* **Expected IPA**: `ˈlastɔ ˈbɛθ ˈlammɛn`

---

### Phrase 4: The Battle Cry of Húrin (Quenya)
> *"Day shall come again!"*

Screamed by Húrin Thalion as he swung his great axe seventy times against the Orcs of Morgoth at the Battle of Unnumbered Tears (*Nirnaeth Arnoediad*).

* **Elvish**: `Aurë entuluva`
* **Linguistic Breakdown**:
  * `Aurë` (day/sunlight): Starts with the diphthong `au` (**AU-rë**).
  * `entuluva` (shall come again - future tense of *tul-* "to come" with prefix *en-* "again"): Stressed on the third-to-last syllable (**en-TU-lu-va**) because the penultimate syllable `lu` has a short vowel and is open.
* **Pronounce Command**:
  ```bash
  ./pronounce.py "Aurë entuluva" am_michael --play
  ```
* **Expected IPA**: `ˈaʊɾɛ ɛnˈtuluva`

---

### Phrase 5: Hymn to the Queen of Stars (Sindarin)
> *"O Elbereth, Star-kindler!"*

A sacred hymn sung by the High Elves of Rivendell to Varda, the Vala of the Stars. This showcases the voiceless dental fricative `/θ/` in both medial and final positions.

* **Elvish**: `A Elbereth Gilthoniel`
* **Linguistic Breakdown**:
  * `A` (O): Monosyllable, unaccented particles.
  * `Elbereth` (Star-queen): Stressed on the second syllable (**el-BE-reθ**). Ends in `/θ/`.
  * `Gilthoniel` (Star-kindler): Stressed on the long penultimate vowel (**gil-ΘO-ni-el**).
* **Pronounce Command**:
  ```bash
  ./pronounce.py "A Elbereth Gilthoniel" af_nicole --play
  ```
* **Expected IPA**: `ˈa ɛlˈbɛɾɛθ ɡilˈθɔniɛl`

---

## 3. Practice Notes

Try experimenting with different Kokoro voice profiles—our acoustic benchmarks show that non-English Romance voices (**`ef_dora`** for Quenya/overall, **`if_sara`** for Sindarin verse) produce purer Elvish monophthongs and cleaner alveolar taps than US English voices, while **`bf_emma`** is the strongest English-trained option. For poetic lines, try `--speed 0.85` for a slower ceremonial cadence. See [`voice_selection.md`](./voice_selection.md) for the full recommendation matrix and acoustic data.

To list all available voices in your system, run:
```bash
kokoro-cli voices
```
