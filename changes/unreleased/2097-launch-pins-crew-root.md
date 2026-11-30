---
type: fixed
issue: 2097
pr: 2167
date: 2026-11-30
box-skill: none
---

Every crew launch now pins its own resolved root. With two crews on one tmux
server, a `CREW_ROOT` the second crew left in the server's global environment
reached the first crew's window 0, so its commands read state under the other
root: `drain` and `route` read an empty directory and `lead ensure` exited 1
with no message. `mdstack up` now exports `CREW_ROOT` set to the crew's
resolved `paths.root` (else `$CREW_ROOT` or `~/.mdstack`) on window 0's
command, and every lead and worker window passes it with `-e`. A `CREW_ROOT`
set by the caller of `mdstack up` still overrides `paths.root` as before, and
`core/crew-config.py` precedence is unchanged.
