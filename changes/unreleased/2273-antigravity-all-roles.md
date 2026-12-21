---
type: added
issue: 2273
pr: 2296
date: 2026-12-21
box-skill: none
---

Antigravity for every role and the coordinator (M72 slice 2): the adapter drops its `ROLES` limit, so `antigravity/gemini-4-neon` is valid in every tier, flavor tier and `[engines.roles]` order, and `antigravity` as `engines.coordinator` or `fallback_engine`; validation still refuses another model, an effort-suffixed id and an unknown effort. A new `coordinator_argv` launches the coordinator on Neon at the default tier's effort. An adapter whose `coordinator_argv` takes `effort` now receives it from the core, and the adapter contract check (`actions/contract.py`) calls it the same way. With no `RESUME`, `mdstack up` and `mdstack restart` refuse a non-fresh `launch.resume` for it. Tests cover the coordinator, every lead and worker role, tier efforts, role-over-tier order, Codex fallback, reviewer independence and the refusals with no Claude executable on `PATH`.
