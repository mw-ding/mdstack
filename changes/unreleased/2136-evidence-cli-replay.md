---
type: added
issue: 2136
pr: 2161
date: 2026-11-30
box-skill: none
---

`scripts/evidence-cli.py --replay` replays CLI captures as posted: it reads the live change record (the body plus builder-signed reviews, or plain markdown), keeps the latest header, `sh` and `text` pair per label, syntax-checks each `sh` block with `sh -n`, re-runs it at the header's cwd and prints one row per label with the recorded exit, replayed exit and match. It exits 1 naming any label whose exit differs or whose pair does not parse as posted, and refuses with exit 2, before anything runs, a capture sha that is not the checkout HEAD. Capture mode is unchanged. `docs/verification.md` and `scripts/README.md` describe it.
