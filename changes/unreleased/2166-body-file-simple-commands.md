---
type: fixed
issue: 2166
pr: TBD
date: 2026-12-01
box-skill: none
---

Body files no longer stall a pass on Claude Code's "Dangerous rm operation" safety dialog: a new shared policy fragment, `templates/policy/shared/body-files.md`, tells every role to write a `--body-file` file with the harness's file-write tool, post it in one simple command, and delete it, where its brief says to, with a separate simple `rm` of that one literal path, never chaining a heredoc, the post and `rm` in one command. Every tmux and session brief that names a body file includes it (builder, reviewer, synthesizer and researcher in both runtimes, plus the tmux coordinator and synthesizer lead); body-file locations and permission settings are unchanged. A render test checks the rule is present in each such brief and that no brief chains a heredoc with `rm`.
