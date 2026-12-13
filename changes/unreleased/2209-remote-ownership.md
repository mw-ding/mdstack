---
type: fixed
issue: 2209
pr: 2220
date: 2026-12-12
box-skill: none
---

Remote role runs receive a validated host-local project profile so their
ownership guard reads the live control item and refuses after a handoff or
failed read. Remote builder briefs omit the unsupported primary claim
heartbeat command; status and liveness use the existing pull and probe path.
