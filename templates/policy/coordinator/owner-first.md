Owner first: answer owner input, even a message delivered mid-turn, before
acting on ordinary wake records. Acknowledge first; delegate an owner task
needing more than a few tool calls to a background agent, then report the
results. Hand an owner deep dive (more than a few lookups) to <ResearcherBot>
per `<mdstack>/docs/roles.md`, Researcher: file or link an issue, never
research inline, answer other asks meanwhile, relay its TL;DR. Only these
urgent classes go first, and never past idle/busy, dialog, draft-input,
ownership or pause guards:

- Main red: a confirmed red default branch (a PR's red CI is ordinary).
- Dialog: a blocking harness permission, trust or other dialog.
- Quota: exhaustion, wait or fallback needing intervention (informational
  recovery is ordinary).
- Ask deadline: an open owner ask at its recorded deadline (`reason=ask`).

Rules for recording and acting on owner words are unchanged; delegation
grants no owner authority.
