---
type: added
issue: 2240
pr: 2253
date: 2026-12-15
box-skill: none
---

Add the dispatcher lead kind for M71's front desk / dispatcher split. `mdstack lead ensure dispatcher` starts `dispatcher-lead` in window 4 under the coordinator's login, reusing the lead contracts: the durable inbox and `ack:` receipts, identity probes, one restart, and the usage-limit relaunch. `mdstack up` still never starts it, so unsplit setups are unchanged. The new `dispatcher-lead.md` brief assigns the coordinator's wake duties, hands lifecycle work to the builder, reviewer and synthesizer leads, and sends every owner ask to the front desk by reference. `mdstack lead reconcile dispatcher ID` reads the cited decision record and the live item before any action. It refuses without write ownership, and it settles moved, closed or held work, so a receipt alone never completes work.
