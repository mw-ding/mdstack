---
type: fixed
issue: 2210
pr: 2225
date: 2026-12-13
box-skill: none
---

A Claude Code builder no longer parks at launch on Claude Code 2.1.332's "Adding a new directory" prompt for its `--add-dir` run copy. Local spawn and restart set `CLAUDE_CODE_SANDBOXED=1` in that window's environment only, through the adapter's new `role_env`; no user-level config is written. As a side effect, that process treats every folder as trusted, which the tmux binding documents. The prompt now also probes `ambiguous`, so a window still parked on it raises a `dialog` wake.
