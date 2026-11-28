---
type: fixed
issue: 2032
pr: 2105
date: 2026-11-28
box-skill: none
---

`mdstack route` now turns an `issue-assigned` record for a `crew:ready` item into the same builder-lead `build` handoff it sends a ready dependent, so `schedule decide` ranks and admits the build at once. Before, the record reached the builder lead as a `work` notice the scheduler could not rank, and no builder started until the coordinator handed the build off by hand. An item without `crew:ready` still gets a `work` event, and a `crew:solo` item still gets no builder handoff.
