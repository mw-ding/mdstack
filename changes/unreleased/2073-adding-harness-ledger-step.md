---
type: changed
issue: 2073
pr: 2162
date: 2026-11-30
box-skill: none
---

Adding-harness checklist links the A19 adapter ledger: the "Adding a harness" steps in `docs/runtimes/harness-adapters.md` now say that a new adapter, or a new row in the adapter modules table, adds its `a19/ledger.json` oracle, default or gap entries in the same change, since A19's replay refuses a ledger that names more or fewer rows than are declared. Two such omissions (#2055, #2140) were caught only by CI. No adapter behaviour or A19 check changes.
