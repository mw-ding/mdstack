---
type: added
issue: 2309
pr: 2311
date: 2026-12-21
box-skill: none
---

Add the owner runbook `docs/runbooks/neon-host-proof.md` and its helper `harnesses/antigravity/host-proof.py` for the M72 Neon-first host proof (#2276). The helper refuses, naming the fix, on a version mismatch, a missing or signed-out `agy` or an unreachable role host. It prints dated, redacted host facts, checks that every role and tier order is Neon then Codex with Claude absent, and reads only.
