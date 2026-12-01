---
type: changed
issue: 2080
pr: 2170
date: 2026-11-30
box-skill: none
---

Spec authors check update directions against the declared strategy: the Spec bookends rule in `docs/roles.md` now tells the author, before publishing a spec, to compare every direction it gives for updating a published change (merge-up, rebase, force-push) with the backend's declared update strategy (`merge` by default) and reword any that contradicts it. The coordinator brief's spec-bookends line carries a short form, "Check specs vs the declared update strategy." To keep the tmux coordinator brief within its 15,360-byte headroom, the bookends line says "statuses" for "Status cells, headers" (roles.md keeps the full list), and the land route drops ", including CI green at head", which "every §7 gate" already covers. The M63 spec once told a parallel published change to rebase on conflict (#2033); review repaired it before merge. This is an authoring reminder, not a gate or linter.
