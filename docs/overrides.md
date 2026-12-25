# Phoneme Overrides Governance & Customization Guide

[`overrides.json`](../overrides.json) provides a lightweight, deterministic word-level escape hatch applied **before** rule-based syllabification and G2P conversion in [`pronounce.py`](../pronounce.py). Keeping this file lean, well-cited, and strictly codepoint-verified ensures accurate pronunciation of irregular names without masking systematic linguistic bugs.

---

## 1. Decision Tree: Override vs. Systematic Rule Fix

Before adding a word to `overrides.json`, follow this decision tree:

```mermaid
flowchart TD
    Start([Word mispronounced?]) --> Q1{Is it an Elvish word following a systematic Appendix E rule?}
    Q1 -- Yes: Syllabification / stress bug --> FixL1["Fix Layer 1: arda (upstream PR / fork pin)"]
    Q1 -- Yes: Digraph / contextual phoneme rule --> FixL2["Fix Layer 2: pronounce.py (add rule + tests)"]
    Q1 -- No: True lexical exception / non-Elvish loanword --> AddOvr["Add to overrides.json + cite source + add regression test"]
```

**Add to `overrides.json` when the word is:**
- A **non-Elvish loanword** whose stress or phonology differs from Quenya/Sindarin rules (e.g., Adûnaic *Pharazôn* with final stress `faɾaˈzoːn`).
- A **compound or archaic lexical stress exception** that cannot be inferred purely from orthography (e.g., Sindarin *Elbereth* `ɛlˈbɛɾɛθ`, *Annûn* `anˈnuːn`, *Udûn* `uˈduːn`).
- A **temporary, tracked workaround** for a verified upstream `arda` bug (retire the override as soon as the rule is fixed!).

**Do NOT add to `overrides.json` when:**
- A systematic Appendix E rule handles an entire class of words (e.g., `ph → f`, Sindarin final `-f → v`, initial `i+V → j`, Quenya `qu → kw`, hyphenated compounds, Quenya consonantal `y`). Fixing the rule once benefits hundreds of words.

---

## 2. End-User Customization

You can override pronunciations at three scopes without modifying repository files:

### A. Custom Override File (`OVERRIDES_PATH`)
Point `OVERRIDES_PATH` at your own JSON dictionary (lowercase keys → Kokoro-compatible IPA strings):

```bash
export OVERRIDES_PATH=/path/to/my_overrides.json
python3 pronounce.py "Elbereth" ef_dora --play
```

### B. One-Off CLI Override (`--override-ipa`)
```bash
python3 pronounce.py "Isildur" ef_dora --override-ipa "iˈsilduɾ" --play
```

### C. Per-Request FastAPI Override (`override_phonemes`)
```bash
curl -X POST http://127.0.0.1:8080/api/g2p \
  -H "Content-Type: application/json" \
  -d '{
    "text": "Elbereth",
    "voice": "ef_dora",
    "override_phonemes": "ɛlˈbɛɾɛθ"
  }'
```

---

## 3. Contributor Checklist for `overrides.json`

When proposing a new entry in [`overrides.json`](../overrides.json):

1. **Cite the linguistic source** in your PR and in Section 4 below (e.g., *The Lord of the Rings* Appendix E, *Parma Eldalamberon*, *Vinyar Tengwar*, or [Eldamo](https://eldamo.org)).
2. **Use exact Unicode IPA codepoints** matching Kokoro's token vocabulary (`tokens.txt`):

| Sound | Required Character | Unicode | Avoid |
| :--- | :---: | :---: | :--- |
| Hard *g* | `ɡ` | `U+0261` | ASCII `g` (`U+0067`) |
| Alveolar tap *r* | `ɾ` | `U+027E` | English approximant `ɹ` (`U+0279`) |
| Primary stress | `ˈ` | `U+02C8` | ASCII apostrophe `'` |
| Long vowel mark | `ː` | `U+02D0` | ASCII colon `:` |
| Open-mid *e* / *o* | `ɛ` / `ɔ` | `U+025B` / `U+0254` | Plain `e` / `o` |
| Dental fricatives (`th` / `dh`) | `θ` / `ð` | `U+03B8` / `U+00F0` | `th` / `dh` |
| Velar fricative (`ch`) | `x` | `U+0078` | Uvular `χ` (`U+03C7`) |
| Velar nasal (`ng`) | `ŋ` | `U+014B` | `ng` |

3. **Keep keys lowercase, trimmed, and alphabetically sorted** (enforced automatically by `tests/test_proper_noun_corpus.py::test_overrides_json_hygiene`).
4. **Add the word to [`tests/corpus_proper_nouns.json`](../tests/corpus_proper_nouns.json)** with both canonical and Kokoro IPA expectations.
5. **Run full validation before committing:**
   ```bash
   .venv/bin/pytest tests/test_vocab_coverage.py tests/test_proper_noun_corpus.py tests/test_g2p_smoke.py -v
   ```

---

## 4. Shipped `overrides.json` Provenance Table

| Key | Kokoro IPA | Canonical IPA | Language | Rationale & Citation |
| :--- | :--- | :--- | :--- | :--- |
| `annûn` | `anˈnuːn` | `anˈnuːn` | Sindarin | Compound (*an-NÛN*, "sunset/west") carrying final stress on its circumflexed root syllable; two-syllable default stresses the first syllable. (*LotR* Appendix E; Eldamo *annûn*.) |
| `elbereth` | `ɛlˈbɛɾɛθ` | `ɛlˈbɛrɛθ` | Sindarin | Lexical penultimate stress (*el-BE-reθ*) despite an open short penult; Tolkien's published hymn scansion (*A Elbereth Gilthoniel*) and archival reading stress the second syllable. (*LotR* II.1; Eldamo *Elbereth*.) |
| `pharazôn` | `faɾaˈzoːn` | `faraˈzoːn` | Adûnaic | Non-Elvish Númenórean royal name (*Ar-Pharazôn*, "the Golden") with Adûnaic final-syllable stress on long `ô` rather than Elvish antepenultimate stress. (*LotR* Appendix A & E; *Sauron Defeated*.) |
| `udûn` | `uˈduːn` | `uˈduːn` | Sindarin | Compound (*u-DÛN*, "dark/deep valley") stressed on its final circumflexed syllable rather than the prefix `u-`. (*LotR* Appendix E; Eldamo *Udûn*.) |

### Retired Overrides (Now Handled Natively)
Earlier releases carried temporary workarounds for `barad-dûr`, `fladrif`, `ioreth`, `lhongant`, `nindalf`, `quenta`, `quenya`, `thranduil`, `valaina`, and `valaquenta`. All ten were retired after fixing their underlying rules in `ghchinoy/arda@elvish-fixes` (circumflexes, Quenya `qu`, leading onset clusters, heavy diphthong penults) and `pronounce.py` (hyphenated compounds, `ph → f`, Sindarin word-final `-f → v`, word-initial `i+V → j`), and all ten remain locked in our regression corpus.
