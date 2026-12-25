# Voice Selection & Acoustic Guide for Elvish TTS

Choosing the right Kokoro v1.0 voice makes a dramatic difference in how authentic **Quenya** and **Sindarin** sound. Because Tolkien modeled Elvish phonology around pure Mediterranean/Finnish-like monophthongs (`a, e, i, o, u`), clear vowel length (`á, é, í, ó, ú`), and trilled/tapped alveolar `r` (`ɾ`), **non-English Romance voices in `kokoro-multi-lang-v1_0` consistently outperform US English voices** even when fed identical raw IPA phonemes.

---

## 1. Quick Recommendations

| Use Case | Recommended Voice | API Shorthand | Why It Works Best |
| :--- | :--- | :--- | :--- |
| **Best Overall & Quenya** | **`ef_dora`** (Spanish, Female) | `dora` | Lowest phonetic distance (`1.333` PanPhon), cleanest monophthongs (`70.5 Hz` F2 drift), crisp alveolar tap `/ɾ/`, and clear velar `/x/`. |
| **Best Sindarin & Poetic Verse** | **`if_sara`** (Italian, Female) | `sara` | Lyrical Italian vowel purity (`77.0 Hz` F2 drift) and natural multi-clause verse flow; strong on Sindarin passages. |
| **Best English-Trained (RP)** | **`bf_emma`** (British, Female) | `emma` | Steady monophthongs (`73.0 Hz` F2 drift) and very clear dental fricatives (`/θ/`, `/ð/`), with minimal US diphthongization. |
| **Male Voices** | **`em_alex`** (Spanish) / **`im_nicola`** (Italian) / **`bm_george`** (UK) | `alex` / `nicola` / `george` | Same Romance monophthong & rhotic advantages in a lower register; `bm_george` or `bm_lewis` for British RP timbre. |
| **Sindarin Front-Rounded `y`** | **`ff_siwis`** (French, Female) | `siwis` | Trained natively on French `/y/` (the exact vowel quality of Sindarin `y` in *Ennyn*, *Eryn*). |

### Recommended Starting Commands

```bash
# Quenya poetic passage (ceremonial pacing at --speed 0.85)
./pronounce.py "Elen síla lúmenn’ omentielvo." ef_dora --language quenya --speed 0.85 --play

# Sindarin hymn verse
./pronounce.py "A Elbereth Gilthoniel, silivren penna míriel!" if_sara --language sindarin --speed 0.85 --play

# FastAPI /api/g2p request
curl -X POST http://127.0.0.1:8080/api/g2p \
  -H "Content-Type: application/json" \
  -d '{"text": "Namárië!", "voice": "ef_dora", "language": "quenya", "speed": 0.85}'
```

---

## 2. Why Romance & British Voices Outperform US English Voices

Even when `pronounce.py` injects exact raw IPA tokens (`--phonemes`), each Kokoro voice carries the **articulatory habits** of its training language in its 256-dimensional style vector:

1. **Monophthong Purity (F2 Formant Stability):**
   Tolkien explicitly warns against English off-glides (*The Lord of the Rings*, Appendix E). US English voices (`af_bella`, `af_sarah`, `am_adam`) naturally diphthongize mid vowels (`e → eɪ`, `o → oʊ`), producing measurably higher frame-to-frame F2 formant drift (`~97–109 Hz`) than Spanish (`ef_dora`, `70.5 Hz`), British RP (`bf_emma`, `73.0 Hz`), or Italian (`if_sara`, `77.0 Hz`).
2. **Alveolar Tap `/ɾ/` vs. American Flapping:**
   Fixed-voice A/B tests proved that sending alveolar tap `ɾ` instead of English approximant `ɹ` improves articulatory fidelity across **all 4 tested voices** (US, UK, Spanish, Italian). However, US English voices still treat `ɾ` after `d` (e.g., *Galadriel* `ɡaˈladɾiɛl`) as an American intervocalic *d/t*-flap (flattening `dɾ → d`), whereas Spanish, Italian, and British voices articulate `d` + tapped `ɾ` distinctly.
3. **Velar Fricative `/x/` (`ch` in *Bragollach*, *Carcharoth*):**
   Spanish (`ef_dora`, `em_alex`) is trained natively on velar `/x/` (*jota*), producing crisp medial and onset `/x/` without collapsing to `/h/` or `/s/`.
4. **Word Boundaries & Punctuation (`kokoro-rs >= v0.2.2`):**
   Starting in `kokoro-rs v0.2.2`, Kokoro's word-boundary space token (ID `16`) is preserved during `--phonemes` synthesis, allowing commas (`,`), periods (`.`), colons (`:`), and em-dashes (`—`) to breathe naturally across multi-clause sentences.

---

## 3. Objective Acoustic Benchmark Summary

Measured across our 16-sentence attested Quenya & Sindarin corpus ([`tests/corpus_sentences.json`](../tests/corpus_sentences.json)) using `kokoro-rs v0.2.2` at `speed=1.0` (`0` clipped samples across all 64 synthesized WAVs), evaluated via universal IPA phone recognition (Allosaurus) + PanPhon articulatory feature edit distance + Praat voiced formant tracking:

| Voice | Language | Mean PanPhon Distance ↓ | Mean F2 Drift ↓ (Monophthong) | Natural Cadence (`speed=1.0`) | Mean Sentence Duration |
| :--- | :--- | ---: | ---: | ---: | ---: |
| **`ef_dora`** | Spanish | **`1.333`** | **`70.5 Hz`** | `5.60 syl/s` | `3.94 s` |
| **`if_sara`** | Italian | `1.499` | `77.0 Hz` | `5.94 syl/s` | `3.72 s` |
| **`af_bella`** | English (US) | `1.641` | `96.8 Hz` | `4.86 syl/s` | `4.67 s` |
| **`bf_emma`** | English (UK) | `1.642` | `73.0 Hz` | `5.32 syl/s` | `4.18 s` |

*Lower PanPhon distance indicates closer acoustic alignment with target Appendix E IPA; lower F2 drift indicates purer, less diphthongized vowels.*

---

## 4. Pacing & Expressiveness Tips

- **Dictionary / Single Words (`--speed 1.0`):** Default speed works well for individual names and short phrases (`Isildur`, `Caradhras`, `Galadriel`).
- **Ceremonial / Poetic Verse (`--speed 0.85`):** At `1.0`, full multi-clause sentences run around `5.3–5.9 syl/s`. Lowering `--speed` to `0.85` gives hymns and oaths (*Namárië*, *A Elbereth Gilthoniel*, *Oath of Elendil*) a slower, more solemn cadence.
- **Explicit Language Mode (`--language quenya | sindarin`):** Always specify `--language` on full sentences so Quenya hiatus (`Belegaer`, `yéni`, `enyalien`) and Sindarin diphthongs / final `-f → v` (`Na-chaered`, `nef`, `Ioreth`) are disambiguated cleanly.
- **Punctuation Matters:** Include commas, colons, periods, and em-dashes in multi-clause inputs—`pronounce.py` preserves speech-affecting punctuation (`, . ! ? ; : —`) and passes it through to Kokoro for clause-level pauses.

---

## 5. Auditioning Voices Locally

List every voice packaged in your local Kokoro v1.0 model:

```bash
kokoro-cli voices
```

To compare multiple voices blind on the same phrases, use the built-in loudness-normalized (`-16 LUFS`) bake-off generator in [`tools/bakeoff/`](../tools/bakeoff/README.md):

```bash
python3 tools/bakeoff/generate_bakeoff.py
```

*Note: Human SME blind listening evaluations and future Kokoro style-vector voice blending experiments (e.g., interpolating `ef_dora` with `bf_emma` or `if_sara`) are actively tracked in the project roadmap and may further refine these defaults.*
