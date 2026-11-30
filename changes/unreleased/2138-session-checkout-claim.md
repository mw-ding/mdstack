---
type: fixed
issue: 2138
pr: 2164
date: 2026-11-30
box-skill: none
---

Session dispatch claims an assigned checkout: with `isolation = "assigned-checkout"`, the session coordinator brief runs `mdstack copy-claim acquire` before each dispatch, does not dispatch on exit 1 (which names the live holder), and releases only after the worker's final status line and the checkout's cleanup. `mdstack copy-claim` takes an optional `--host NAME`, so a checkout on another host gets its own claim keyed by host plus the supplied absolute path; omitting `--host` keeps today's key. Default `worktree` renders are unchanged.
