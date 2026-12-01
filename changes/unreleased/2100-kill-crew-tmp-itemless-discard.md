---
type: fixed
issue: 2100
pr: 2169
date: 2026-11-30
box-skill: none
---

`mdstack kill` no longer counts the crew's own untracked `.crew-resolved-config.tmp` at the worktree root as unlanded work, so a run dirty only with that file cleans up; any other untracked file, including one with that name in a subdirectory, and any unpushed commit still block. An item-less run such as `riley-sweep` can now be discarded: `--discard --reason` appends the reason and the unlanded list to `<state>/discards.jsonl` before removal. If that write fails, the run is kept. PR and issue discards still post on the item as before.
