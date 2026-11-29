---
type: added
issue: 2117
pr: 2141
date: 2026-11-29
box-skill: none
---

The Antigravity (`agy`) adapter declares `COMPOSER` and `BUSY`, marked unverified (U1, U2) until the M66 live smoke, so `mdstack send` confirms a typed `inbox:` wake by the `agy` composer, the delivery worker axis reads an `agy` pane idle or busy, and `mdstack upgrade` waits out a busy `agy` pane. The glyph is distinct from every other adapter's, and the busy text never matches a dialog's "Esc to cancel". No turn-end guard or `coordinator_setup`: no coordinator runs on `agy`. Recorded idle, busy and plain `agy` pane fixtures back the tests, with a fake run that acks, heartbeats and writes `done:` for `mdstack status` to read.
