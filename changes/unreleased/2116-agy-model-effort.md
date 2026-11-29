---
type: added
issue: 2116
pr: 2142
date: 2026-11-29
box-skill: none
---

Antigravity model and effort mapping: an order names the base model `antigravity/gemini-4-neon` and the tier's effort passes through as `--effort`. Two new optional adapter fields, `MODELS` and `ROLES`, let config validation refuse an unknown model or an effort-suffixed id such as `gemini-4-neon-xhigh` (naming the known models), and an engine limited to some roles anywhere but those roles' `[engines.roles]` orders: a tier order, a flavor's tier order, `fallback_engine`, `engines.coordinator` or another role's order. Antigravity declares the reviewer and researcher roles, and counts as an engine distinct from Claude Code and Codex for reviewer selection.
