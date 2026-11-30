---
type: fixed
issue: 2150
pr: 2151
date: 2026-11-29
box-skill: none
---

Antigravity (agy) adapter: corrected to the values read on the real `agy` 1.5.20. The launch line passes the brief pointer as `-i <pointer>`, because `agy` refuses a positional prompt. It also trusts the assigned worktree for that session with `--settings '{"trustedWorkspaces": [...]}'`, because `--dangerously-skip-permissions` does not skip the trust screen. The login check runs `agy --log-file <temp> models` and reads only the auth method from that log; `agy` has no `auth status` subcommand. The idle composer glyph is `>`, the busy text is the `esc to cancel` footer, and the trust-screen pattern uses the real wording. `docs/specs/agy-runtime.md` §4 records the checked values.
