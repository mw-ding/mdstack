---
type: fixed
issue: 2081
pr: 2104
date: 2026-11-28
box-skill: none
---

Poll's owner-answer count skips crew role posts: a comment or review from an owner login counts only when it carries no crew signature line and no `crew:v1` marker. Where the profile's owners include the crew's own posting login, the crew's signed posts on a parked item no longer wake the coordinator with a false `owner-answer`; an unsigned comment from that shared login still counts.
