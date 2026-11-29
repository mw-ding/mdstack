---
type: added
issue: 2115
pr: 2135
date: 2026-11-28
box-skill: none
---

Antigravity (agy) harness adapter: a new `harnesses/antigravity/adapter.py` adds the `antigravity` engine (executable `agy`) with an interactive role launch (`--model`, `--effort`, `--add-dir` on the state directory, the brief by pointer only), `permission_mode = "bypass"` only (`auto` and `safe` are refused before a window opens), first-run, trust and sign-in dialogs and a fatal API error line that probe `ambiguous`, and a login check in `mdstack doctor` and `mdstack up` that passes on a signed-in Google (Pro) login or API-key or Cloud auth, naming the mode, and fails closed with a named cause otherwise. A generic `[engines.env]` profile table names the variables a role window of an engine receives: `mdstack spawn` and `mdstack restart` hand them to the window over tmux's stdin, never in argv, and refuse when one is unset. The agy runtime spec's auth mode moves to option 3 (Pro login plus the API-key or Cloud path). CLI values stay unverified until the M66 live smoke.
