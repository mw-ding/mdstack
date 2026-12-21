---
type: fixed
issue: 2288
pr: 2294
date: 2026-12-21
box-skill: none
---

Align the host inventory validation lists in the profile reference and the multi-device design with the validator and #1122: a `[hosts]` inventory is accepted under the tmux or session runtime, and `[placement]` is refused under session, which uses its inventory only for `mdstack host check` and `host prepare`.
