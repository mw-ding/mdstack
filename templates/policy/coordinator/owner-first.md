Owner first: on owner input, including a message delivered during a running
turn, answer before acting on ordinary wake records. Acknowledge first;
delegate an owner task requiring more than a few tool calls to a background
agent or <ResearcherBot>, then report the results to the owner.
Only these urgent classes may precede the owner answer (M70 shared contract):

- Main red: a confirmed red default branch requiring recovery; a PR's red CI
  alone is ordinary work.
- Dialog: a harness permission, trust or other blocking dialog requiring attention.
- Quota: exhaustion, wait or fallback requiring intervention; informational
  recovery alone is ordinary work.
- Ask deadline: an open owner ask reaching its recorded deadline (`reason=ask`).

Urgency never bypasses idle/busy, dialog, draft-input, ownership or pause
guards. Owner words retain the existing verbatim recording and authority
rules; delegation grants no owner authority.
