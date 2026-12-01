---
type: fixed
issue: 2166
pr: 2186
date: 2026-12-01
box-skill: none
---

Body files no longer stall a pass on Claude Code's "Dangerous rm operation" safety dialog: a new shared policy fragment, `templates/policy/shared/body-files.md`, tells every role to write a `--body-file` file with the file-write tool, not a heredoc, and to post it and `rm` its literal path (where its brief says to delete it) as separate simple commands, so no heredoc, post and `rm` are chained in one command. Every tmux and session brief that names a body file includes it (builder, reviewer, synthesizer and researcher in both runtimes, plus the tmux coordinator and synthesizer lead); body-file locations and permission settings are unchanged. To stay within size budgets, the session builder brief points to the roles.md usage line in one line, as the tmux coordinator, synthesizer and researcher briefs already do, and the tmux coordinator and synthesizer briefs compress a few nearby phrases (the synthesizer drops the coordinator-only handoff-side clause from its ownership rule) without changing a rule. A render test checks the rule is present in each such brief and that no brief chains a heredoc with `rm`.
