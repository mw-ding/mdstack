---
type: fixed
issue: 2125
pr: 2165
date: 2026-11-30
box-skill: none
---

Builder fix procedure: before signing a `CI fix` note, the builder reads the PR's markers live and takes `round=` from the newest signed verdict, or 0 when there is none or a newer coordinator `cmd=resume|cutover` reset. On #2110 a CI fix after a round-1 pass was signed round 0, review admission refused it, and the PR sat held about 20 minutes until a manual re-sign. Route admission is unchanged; new route tests replay that refusal and the re-signed admission, and admit a round-0 CI fix after a reset. To keep the session builder brief inside its 16384-byte budget, its body and scratch file line is merged and the step-summary line drops the summary path observe.md already gives, with no rule change.
