# Migration Runbook — promote `pronouncing-elvish` to a standalone repo

This project is currently a subdirectory tracked inside the `eldamo-group`
monorepo. The plan is to extract it to its own repository at
`~/projects/pronouncing-elvish` **with history preserved**. This file documents
the procedure; nothing here has been executed yet.

## Status of prep (done in place)
- [x] Hardcoded paths parameterized (`ARDA_PATH`, `KOKORO_CLI_PATH` env vars;
      `arda` now imported normally with a path fallback).
- [x] `LICENSE` added (MIT) and `NOTICE.md` with `arda` / Kokoro / Eldamo
      attribution.
- [x] `pyproject.toml` added; `arda` pinned as a real dependency; console script
      `pronounce-elvish` exposed.
- [ ] Git extraction (below) — **requires explicit go-ahead.**

## Pre-flight checklist
1. Commit all current changes inside `eldamo-group` so the working tree is clean.
2. Confirm the binary audio artifacts are still gitignored (`*.wav`,
   `audio_outputs/`, `temp_audio/`) so they are not carried into history.
3. Verify the app still runs after the prep changes:
   ```bash
   ARDA_PATH=~/projects/eldamo-group/digital-jrrt/arda \
     python3 pronounce.py "Isildur"
   ```

## Option A — preserve history with `git subtree split` (recommended)
From the monorepo root:
```bash
cd ~/projects/eldamo-group

# 1. Create a branch containing only pronouncing-elvish history.
git subtree split --prefix=pronouncing-elvish -b split-pronouncing-elvish

# 2. Create the new standalone repo from that branch.
mkdir ~/projects/pronouncing-elvish
cd ~/projects/pronouncing-elvish
git init
git pull ~/projects/eldamo-group split-pronouncing-elvish

# 3. (Optional) point at a new remote and push.
# git remote add origin git@github.com:<org>/pronouncing-elvish.git
# git push -u origin main
```

## Option B — full history rewrite with `git filter-repo`
Use only if `subtree split` history is insufficient (e.g. you need renames
followed precisely):
```bash
git clone ~/projects/eldamo-group /tmp/pe-extract
cd /tmp/pe-extract
git filter-repo --path pronouncing-elvish/ --path-rename pronouncing-elvish/:
# then move /tmp/pe-extract to ~/projects/pronouncing-elvish
```

## Remove from the monorepo (after the new repo is verified)
```bash
cd ~/projects/eldamo-group
git rm -r pronouncing-elvish
git commit -m "chore: extract pronouncing-elvish to its own repository"
git branch -D split-pronouncing-elvish   # clean up the temp split branch
```

## Post-move follow-ups
- Update consumers that referenced the in-monorepo path:
  - `mithlond-web` audio guide (any build/deploy that shells into this dir).
  - `eldamo-linguistics` docs links (`CORPUS_ANALYSIS_METHODS.md` §7,
    `REVIEW_FINDINGS.md` F-21/F-22) — repoint to the new location.
- Decide how downstreams depend on it: HTTP (the FastAPI `g2p_service`) or as a
  pip package (`pip install pronouncing-elvish` once published).
- Add CI: lint + a smoke test of `elvish_to_kokoro_ipa` (no TTS binary needed)
  and, ideally, the `arda` oracle test (drives `arda/pron_test.rst`).
