---
type: fixed
issue: 2089
pr: 2108
date: 2026-11-28
box-skill: none
---

A Codex run stopped by its provider no longer sits idle until a stale escalation. A provider policy block (`■` with `403 … Forbidden`, `content policy` or `temporarily blocked`) is now a fatal line: the watcher escalates on the next scan with a `dialog` wake carrying `class: fatal-error` and that line, and the run neither restarts nor moves to another engine (engine fallback after a block stays owner decision OD1). A transport error (`stream disconnected`, `transport error`, `connection reset`) as the last line above an idle composer wakes once per run as `transport` with action restart, and `mdstack restart` relaunches it once, in place, on the same engine (a clean run too, so engine order never re-picks it); a second failure escalates. Adapters gain an optional `TRANSPORT` pattern.
