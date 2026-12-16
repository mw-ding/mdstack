# Spec: front desk / dispatcher split

Status: built (M71, [tracking #2245](https://github.com/mw-ding/mdstack/issues/2245));
every member landed, and the closing slice S1
([#2243](https://github.com/mw-ding/mdstack/issues/2243)) ran the acceptance ledger.
Outcome, ledger summary and lessons:
[portable spec, M71 outcome](portable.md#m71-outcome-and-lessons).
Opening slice S0: #2238; closing status-sync slice S1: #2243.
Plan-ok: [#985 c7690101701](https://github.com/mw-ding/mdstack/issues/985#issuecomment-7690101701).
Design sources: [role split](https://github.com/mw-ding/mdstack/issues/2230#issuecomment-7689277522)
and [owner-first options](https://github.com/mw-ding/mdstack/issues/2230#issuecomment-7689517987).
Member statuses live in [portable spec, M71](portable.md#m71-front-desk-dispatcher-split).

M71 separates owner conversation from crew wake handling into two harness
sessions. S0 specifies the split only; the members below implement it.
GitHub remains the durable record across restarts and hosts. Ownership,
holds, flavors, caps, independent review, CI and the synthesizer's sole
landing authority remain governed by the [protocol](../protocol.md).
Plan-ok supplies no merge permission; each PR needs the owner's merge-ok.

## 1. Members and order

| ID | Issue | Scope | Depends on |
|---|---|---|---|
| S0 | #2238 | Authority, channel, recovery and member acceptance criteria | Owner plan-ok |
| W1 | #2239 | Configurable watcher wake target | #2238; M70 owner-quiet and batching items #2234, #2235 |
| D1 | #2240 | Dispatcher lead lifecycle, inbox and wake-duty brief | #2238 |
| F1 | #2241 | Owner-facing front-desk coordinator brief | #2238 |
| I1 | #2242 | Render, bootstrap, runtime docs and channel tests | #2238; integrates W1, D1 and F1 before acceptance |
| S1 | #2243 | Acceptance ledger, status and tracker sync | Every admitted member landed |

All members use standard flavor and tier default. After S0, the four
implementation items may build in parallel; W1 additionally waits for the
M70 watcher prerequisites. I1 can prepare its integration work in parallel,
but proves the integrated split before handoff. Shared-file overlap alone
does not serialize dispatch. Published branches update by merging the
default branch, never rebasing or force-pushing.

M70 ships as v8.8.0 without waiting for M71. M71 ships in the following
release; S1 completes the milestone, not a release cut. Fragment PRs retain
the recorded cut freeze while the v8.7.0 cut (#2231) is open.

## 2. Authority boundary

The front desk keeps the coordinator identity (Ash) and window 0. The
dispatcher is a separate long-lived lead session on the primary host.
One front desk may serve multiple crews, with one dispatcher per crew;
each handoff carries its project/repo context and is checked independently.

| Actor | Owns | Hands off / restrictions |
|---|---|---|
| Front desk | Owner chat, live read-only status answers, verbatim owner-word records on the control item, issue filing, deep-dive requests to Riley, relaying asks, escalations and results | Steers the dispatcher through durable references; does not drain, route, dispatch workers or command pool leads |
| Dispatcher | Wake handling, drain/route judgement, blocked/failed/stale events, red CI, findings, fix and merge-up handoffs, close-out, triage and incident execution under recorded policy, ben/vera/sam-lead handoffs | Applies recorded owner decisions and standing policy; never asks the owner directly, records owner words or treats chat/inbox text as owner authorization |
| Pool leads and synthesizer | Their existing lifecycle, pass scheduling and land duties | Keep their existing gates and caps; dispatcher handoff grants no new authority |

Only the front desk records owner words verbatim on the configured control
item (#985 in this project). The dispatcher may cite that record when
applying a decision, but cannot manufacture, paraphrase into authority or
extend it. Missing or ambiguous authority becomes an ask to the front desk.
The front desk follows the existing owner-communication and ask rules,
including GitHub recording, deadlines/defaults where applicable and the
special permission rules that prohibit automatic merge grants.

In split mode, every watcher nudge goes to the dispatcher, including urgent
classes. Window 0 receives owner messages and explicit front-desk handoffs,
never `wake: watcher`. Front-desk status answers re-read the relevant live
records. Longer owner tasks are acknowledged first and handed to Riley or
the dispatcher according to their role, keeping owner chat responsive.

## 3. Durable handoffs and asks

Reuse the lead reference inbox, message ids, context envelope and append-only
`ack:` receipts described in [tmux recorded handoffs](../runtimes/tmux.md#recorded-handoffs-and-single-consumers).
The dispatcher uses `lead ensure`, inbox replay and quota fallback like
other leads. No second work queue or chat transcript becomes an authority.

Front desk → dispatcher: record the decision or request on GitHub first,
then hand off its URL with the project/repo, item/change, full head SHA and
round where applicable. The dispatcher acknowledges receipt and re-reads
the referenced live state before acting. It alone directs the pool leads.

Dispatcher → front desk: post a signed ask/escalation on the relevant GitHub
item with the evidence, consequence, recommended choice and any applicable
deadline/default; enqueue only its reference and context in the front-desk
inbox. This is an explicit handoff, not a watcher nudge. The front desk
acknowledges receipt, reads the ask, and relays it in owner chat. It records
the owner's answer verbatim on the control item, links it to the ask, and
hands that record back to the dispatcher. An unanswered ask stays pending;
only an already authorized default may take effect under existing rules.
Results follow the same reference-only return path for the front desk to relay.

An `ack:` proves receipt only. The sender retains unacknowledged messages
for replay with the same id. Work completes only when matching GitHub
output exists or a live read proves it obsolete. A moved head, completed
request or hold is reconciled before action; retries must not duplicate a
decision, owner ask, worker dispatch or result. Wrong-project or unreadable
context stops that action and reports the blocker.

## 4. Ownership and restarts

Both sessions obey the same live ownership record. Re-check before every
write and dispatch; loss or unreadable ownership permits read/report only.
Adding a dispatcher does not transfer repo ownership. Existing handoff and
takeover procedures remain the way to move crews; neither session can grant
the other permission through an inbox message.

Either session can restart without the other's transcript. The front desk
rebuilds pending asks, owner decisions and results from GitHub and reconciles
its durable inbox/receipts before relaying anything. The dispatcher re-reads
GitHub heads, holds, decisions and output markers, then reconciles its lead
queue, in-flight work, receipts and actual worker identities before replay.
Local records retain delivery state, not permission. If local delivery
state is lost, reconstruct pending work from GitHub and deduplicate against
the current outputs and workers before acting.

A missing dispatcher leaves wakes pending for lead recovery; it never
redirects them to the front desk. A missing front desk leaves owner asks
pending on GitHub and in its inbox; the dispatcher continues only work
covered by recorded authority. Lead supervision retains its existing
identity probes, one-restart limit and ambiguous/second-failure escalation;
recovery never clears holds or resets rounds.

## 5. Numbered acceptance criteria

### S0: opening spec (#2238)

1. This spec settles the authority boundary, both handoff directions and
   recovery without transcript authority, with numbered ACs for every member.
2. The docs index, deliverables manifest and portable M71 status table link
   this spec; `check-repo.py` and `check-changelog-pr.py` pass.

### W1: watcher target (#2239)

1. A configurable watcher target defaults to today's coordinator window;
   configuring the dispatcher sends every nudge there and none to window 0.
2. `test-crew-watch.py` covers default and configured delivery, a missing
   target retaining pending work, and M70 quiet-window, draft and batching
   behavior at the selected target. Target failure never falls back to 0.

### D1: dispatcher lead (#2240)

1. `lead ensure` supports the dispatcher with the existing durable inbox,
   `ack:`, identity checks, restart and engine/quota fallback contracts.
   `test-crew-lead.py` covers ensure, replay and recovery without duplicates.
2. Its brief assigns the wake duties in section 2, hands lifecycle work to
   ben/vera/sam-lead, and routes every owner ask through section 3.
3. Tests with fake GitHub state prove an owner-decision reference is read
   before action, stale or held work is reconciled, and loss of ownership
   stops writes/dispatch. Receipt alone never completes work.

### F1: front-desk brief (#2241)

1. The brief keeps Ash/window 0 owner-facing, prohibits watcher wakes and
   drain/route/pool dispatch, and assigns the front-desk duties in section 2.
2. The brief makes it sole verbatim owner-word recorder, requires the
   dispatcher ask/answer references in section 3 and live status reads, and
   explains restart from GitHub without copying authorization from chat.
3. `test-tmux-briefs.py` and render tests assert these boundaries and the
   dispatcher handoff instructions in both briefs.

### I1: integration (#2242)

1. Renderer and bootstrap produce/install both briefs and ensure the
   dispatcher lead in split mode. Defaults preserve the existing unsplit
   setup; split configuration directs watcher wakes away from window 0.
2. `test-crew-render.py`, `test-render-parity.py`, `test-tmux-briefs.py` and
   `test-crew-bootstrap.py` cover both setups. Channel tests exercise a
   dispatcher ask → front-desk receipt → recorded answer → dispatcher action
   using fakes, plus lost receipt/replay and independent session restarts.
   They assert no duplicate action or direct dispatcher-to-owner ask.
3. Update tmux runtime and multi-device docs with authority, primary-host
   placement, channel, ownership and recovery. `check-repo.py` passes.

### S1: closing sync (#2243)

1. After all admitted members land, run their named acceptance checks at the
   final head and publish the acceptance ledger on the change record.
2. Sync this spec's Status, portable member statuses, affected doc/runtime
   headers, settled questions and lessons; confirm landed or superseded
   issues are closed, then close the tracker and milestone.

Each build runs the targeted local set in [AGENTS.md](../../AGENTS.md),
including the four render/parity/bootstrap tests for templates or fixtures
and the full local suite for shared plumbing. Run test files through
`scripts/run-tests.py`; PR CI runs the full suite. No live owner messages,
real-channel sends or owner-shell resources are required for these checks.
