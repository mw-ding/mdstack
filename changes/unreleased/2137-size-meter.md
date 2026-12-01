---
type: added
issue: 2137
pr: 2188
date: 2026-12-01
box-skill: none
---

A new read-only `scripts/size-meter.py --base <ref>` prints one informational line, `size: <n> changed non-test lines (<m> test) vs <merge-base-sha7>`, from `git diff --numstat -M` against the merge base: test paths (`dev/tests/**`, `tests/**`, `test/**`, `test_*.py`, `*_test.py`, `test-*.py`) count separately, data files count, and binary files count 0 and are listed. It exits 0 at any size and 2 on a bad base, and has no cap or threshold. The tmux and session builder briefs run it before opening and before each push and paste its line in the PR body and each push's note. It is not a `crew-precheck.py` step, adds no marker field, and no reviewer, validator or gate reads it (#2133); the reviewer brief is unchanged.
