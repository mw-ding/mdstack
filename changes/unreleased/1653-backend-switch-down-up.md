---
type: fixed
issue: 1653
pr: 2172
date: 2026-11-30
box-skill: none
---

A `session_backend` switch no longer strands the running crew: when the profile's backend has no session under the crew's name, `mdstack down` probes every other installed backend, names the one still running the crew and stops it there, and `mdstack up` refuses to start a second coordinator until it is stopped. `mdstack up` now reports `started` only when the backend reads window 0's pane as live after launch, closing what is left (unless the backend cannot probe it) and exiting 1 otherwise, and on herdr its attach line is `herdr workspace focus <id> && herdr` instead of a tmux command. Nothing restarts the shared herdr server or migrates a crew between hosts.
