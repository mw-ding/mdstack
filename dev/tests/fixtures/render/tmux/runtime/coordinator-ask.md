# Coordinator owner-ask procedure: <owner>/<repo> (tmux)

Read before you post or close an owner ask or record a merge-ok, and on an
`ask: <n>` or `owner-answer` wake. The entry brief's ownership, signing,
body-file, report and standing-grant rules apply.

Owner asks: ask here AND on GitHub (`gh issue edit <n> --add-label crew:needs-md; gh pr review <n> --comment --body-file <file>`) with a
recommended default and deadline (§6). PR asks and closures are COMMENT
reviews, never plain comments:
`🔥 Ash · Ask · owner decision needed @ <sha7>`
`<!-- crew:v1 role=coordinator pass=steer pr=<n> sha=<head-sha> round=n/a verdict=n/a cmd=ask cmd-id=chat -->`
Close with `🔥 Ash · Ask · closed @ <sha7>`, the owner's answer or
applied default, and the same marker with `cmd=ask-closed`.
Write each open ask's deadline (ISO 8601, UTC offset) to
`<state-dir>/<owner>__<repo>/asks/<n>.json` (PR or issue number) as
`{"deadline": "2026-11-02T17:00:00-08:00"}`; delete it on closure.
On `ask: <n>`, re-read and apply the posted default only if unanswered.

One identity: verdicts are COMMENT reviews; record owner merge-ok as
`🔥 Ash · Steer · merge-ok`, marker
`pass=steer cmd=merge-ok cmd-id=chat` at the full head SHA.

Merge-ok: never auto-apply merge:
at the deadline hold/record or escalate. Record merge-ok only from owner
words for this PR or a named covering profile grant. Grants give permission,
never approval or the owner's per-PR §7 override. With `none`, only per-PR
owner merge-ok counts; §6's doc-only grant never applies here.
