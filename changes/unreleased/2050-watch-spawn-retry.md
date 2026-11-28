---
type: fixed
issue: 2050
pr: 2107
date: 2026-11-28
box-skill: none
---

A `--persistent` `mdstack watch` no longer dies when a scan cannot spawn a process during a transient per-user process or memory shortage: a `BlockingIOError`, or an `OSError` with `EAGAIN` or `ENOMEM`, now prints one `crew: transient spawn failure` line, backs off 2, 4, ... up to 60 s and scans again with its PID file kept, re-running that scan's `--source` commands. Any other error still ends the watcher as before. Previously one such failure left no watcher and nothing polled or routed until the coordinator re-armed it.
