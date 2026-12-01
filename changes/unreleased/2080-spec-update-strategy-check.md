---
type: changed
issue: 2080
pr: TBD
date: 2026-11-30
box-skill: none
---

Spec bookends remind the spec author to check update directions: the coordinator brief's spec-bookends policy now tells the author, before publishing a spec, to compare every direction it gives for updating a published change (merge-up, rebase, force-push) with the backend's declared update strategy and reword any that contradicts it. The M63 spec once told a parallel published change to rebase on conflict (#2033); review repaired it before merge. This is an authoring reminder, not a gate or linter.
