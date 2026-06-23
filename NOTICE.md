# Third-Party Notices & Attribution

`pronouncing-elvish` builds on the following third-party components. Their
licenses and attributions are retained here and must be preserved in any
distribution or derivative work.

## arda (Digital Tolkien Project)
- **Author:** James Tauber
- **Source:** https://github.com/digitaltolkien/arda
- **License:** MIT (© 2022–2023 Digital Tolkien Project)
- **Use here:** Elvish word syllabification and classical stress assignment
  (`arda.pron`). This project consumes `arda` as an external dependency; it is
  not vendored. The `arda` license applies to that package.

## Kokoro (kokoro-rs)
- **Source:** https://github.com/huggingface/kokoro-rs
- **Use here:** Neural text-to-speech synthesis via the compiled `kokoro-cli`
  binary, invoked as an external process. Refer to the upstream project for its
  license and model terms.

## Eldamo (data, where applicable)
- **Author:** Paul Strack
- **Source:** https://eldamo.org
- **Use here:** Where Elvish vocabulary/etymology is sourced for examples or
  downstream pipelines, it derives from the Eldamo lexicon. Eldamo content is
  licensed CC BY-NC-SA; respect those terms for data reuse.
