---
type: fixed
issue: 2274
pr: 2304
date: 2026-12-21
box-skill: none
---

Antigravity usage limits recover the way Codex's do (M72 slice 3). A session stopped again on its fallback engine now keeps the earlier account's quota record, as `quota/<window>-<account>.json`, until that reset. Before, a worker that went from Neon to Codex and then hit Codex's limit overwrote its record, so the next spawn could pick Neon again before Neon's reset. When no engine is left, `mdstack restart` names the record's reset in its refusal. Tests cover agy's own stop line against tool output, diffs, quotes, retries and fatal errors; a named-zone reset and the unknown-reset probe; a lead and a worker falling back from Neon to Codex; both engines out with one wake, then a single resume on Neon at its reset; records and watcher dedupe kept across restarts; and replay of only the inbox id that has no receipt, never a completed one.
