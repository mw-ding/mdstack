---
type: fixed
issue: 2212
pr: 2219
date: 2026-12-12
box-skill: none
---

A26 disables automatic watcher startup so its explicit scans retain control of the baseline poll. An integration test now runs the real A26 fixture through the attended driver's sandbox-only dry run.
