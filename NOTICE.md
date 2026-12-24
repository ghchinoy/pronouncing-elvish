# Third-Party Notices & Attribution

`pronouncing-elvish` builds on the following third-party components. Their
licenses and attributions are retained here and must be preserved in any
distribution or derivative work.

## arda (Digital Tolkien Project)
- **Author:** James Tauber
- **Source:** https://github.com/digitaltolkien/arda
- **Temporary Fork Pin:** https://github.com/ghchinoy/arda (`elvish-fixes` branch, tracking [digitaltolkien/arda#5](https://github.com/digitaltolkien/arda/issues/5))
- **License:** MIT (© 2022–2025 Digital Tolkien Project)
- **Use here:** Elvish word syllabification and classical stress assignment
  (`arda.pron`). This project consumes `arda` as an external dependency; it is
  not vendored. The `arda` MIT license and upstream attribution apply to both
  upstream and the temporary fork pin.

## kokoro-rs (`kokoro-cli`)
- **Author:** G. H. Chinoy
- **Source:** https://github.com/ghchinoy/kokoro-rs
- **License:** Dual-licensed under MIT OR Apache-2.0
- **Use here:** Native Rust neural text-to-speech CLI (`kokoro-cli`), invoked as
  an external process for raw IPA phoneme synthesis.

## Kokoro-82M & sherpa-onnx Model Archive
- **Model:** [hexgrad/Kokoro-82M](https://huggingface.co/hexgrad/Kokoro-82M) (Apache-2.0)
- **ONNX Packaging:** [k2-fsa/sherpa-onnx](https://github.com/k2-fsa/sherpa-onnx) `tts-models` (`kokoro-multi-lang-v1_0.tar.bz2`, Apache-2.0)
- **Use here:** Neural acoustic model weights downloaded and SHA-256 verified at
  Docker image build time (not committed to this repository).

## Eldamo (data, where applicable)
- **Author:** Paul Strack
- **Source:** https://eldamo.org
- **Use here:** Where Elvish vocabulary/etymology is referenced for linguistic
  examples or downstream pipelines, it derives from the Eldamo lexicon. Eldamo
  content is licensed CC BY-NC-SA; respect those terms for data reuse.

## Tolkien Linguistic Reference Note
- Phonological rules implemented here are based on J.R.R. Tolkien's published
  pronunciation notes (notably *The Lord of the Rings*, Appendix E). This is an
  independent, non-commercial educational and linguistic software project and is
  not affiliated with or endorsed by the Tolkien Estate.
