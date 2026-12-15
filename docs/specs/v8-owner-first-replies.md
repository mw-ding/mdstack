# Spec: owner-first coordinator replies

**Status: built (M70, [tracking #2244](https://github.com/mw-ding/mdstack/issues/2244));
every member landed, and the closing slice S1
([#2237](https://github.com/mw-ding/mdstack/issues/2237)) ran the acceptance ledger.**
Outcome, ledger summary and lessons:
[portable spec, M70 outcome](portable.md#m70-outcome-and-lessons).
This spec was the opening slice S0 ([#2232](https://github.com/mw-ding/mdstack/issues/2232)).
Member statuses live in
[portable spec, M70](portable.md#m70-owner-first-coordinator-replies).
Plan-ok and allocation: [#985 c7706226355](https://github.com/mw-ding/mdstack/issues/985#issuecomment-7706226355),
applying the [owner decision](https://github.com/mw-ding/mdstack/issues/985#issuecomment-7690101701).
Design source: [#2230 options](https://github.com/mw-ding/mdstack/issues/2230#issuecomment-7689517987).
Baseline: `main` at `d5cd8721dfa2e9c86edf07407c82d67a19fbf74d`.

M70 keeps the coordinator responsive while crew records accumulate. The
coordinator answers owner input first, the watcher delays non-urgent nudges,
and route retains informational records in a digest. GitHub stays the source
of authority. Ownership, live-state reads before action, holds, CI and every
merge gate remain in force. This spec settles implementation requirements;
S0 changes docs only. Target environment: isolated fixtures and fake clocks;
no owner-shell prerequisite. Standard flavor, default tier.

## 1. Members and order

| ID | Issue | Scope and named paths | Depends on |
|---|---|---|---|
| O1 | #2233 | Owner-first rule: `templates/runtimes/tmux/coordinator.md`, `templates/policy/coordinator/`, render fixtures and coordinator docs | #2232 |
| Q1 | #2234 | Owner-quiet window and input-draft check: `environments/terminal/crew.d/watch.py`, runtime-option schema/docs, coordinator stamp instruction and fixtures | #2232 |
| W1 | #2235 | Wake batching: `environments/terminal/crew.d/watch.py`, runtime-option schema/docs | #2232 |
| D1 | #2236 | Informational digest: `environments/terminal/crew.d/route.py`, watcher integration, tmux docs | #2232 |
| S1 | #2237 | Status sync, final acceptance ledger and M70 close | All four members landed |

O1, Q1, W1 and D1 may build in parallel after S0 merges. They share the
contracts below; overlapping watcher edits and render fixtures are integrated
by merging the default branch into the published branch and resolving any
conflicts. Never rebase or force-push a published branch. M71's watcher target
item #2239 builds on Q1 and W1; its S0 and briefs may proceed in parallel.
M70 ships as v8.8.0 after S1, without waiting for M71. Fragment PRs hold for
the v8.7.0 cut #2231; this is a landing constraint, not an implementation dependency.

Every member adds its changelog fragment and runs `check-repo.py`,
`check-changelog-pr.py` and the tests for its changed scripts via
`scripts/run-tests.py`. Template/fixture changes also run
`test-crew-render.py`, `test-render-parity.py`, `test-tmux-briefs.py` and
`test-crew-bootstrap.py`. Shared-plumbing changes run every test file per
[AGENTS.md](../../AGENTS.md). PR CI runs the full suite.

## 2. Shared contracts

### Urgent classes

This is the single normative list for the brief, quiet window, batching and
digest exclusions. O1 owns a shared coordinator policy fragment that renders
the list once; watcher classification and its tests must agree with it.
Other docs reference this list rather than define additional urgent classes.

| Class | Meaning |
|---|---|
| Main red | A confirmed red default branch requiring recovery; a PR's red CI alone is ordinary work |
| Dialog | A harness permission, trust or other blocking dialog requiring attention |
| Quota | A quota exhaustion, wait or fallback condition requiring intervention; informational recovery alone is ordinary work |
| Ask deadline | An open owner ask reaching its recorded deadline (`reason=ask`) |

Urgent records bypass the quiet window and batching hold only. They never
bypass the existing idle/busy, dialog, draft-input, ownership or pause guards.
Unknown record kinds remain actionable and wake through the ordinary path;
they are never silently treated as informational.

### Quiet window and batching

`runtime.options.owner_quiet` is a nonnegative integer number of seconds,
default `300`; `runtime.options.wake_hold` is a nonnegative integer number
of seconds, default `60`. Zero disables the corresponding delay. Expose
matching watcher overrides `--owner-quiet` and `--wake-hold`; an explicit
override wins over the profile. Invalid negative or noninteger values are
refused. Document both in `docs/configuration/runtime-options.md`.

At each owner turn the coordinator writes the current UTC Unix epoch seconds
as a single number plus newline to `<state>/wake/owner.ts`, before working
through wake records. Watcher-generated turns do not refresh it. A missing,
unreadable, malformed or future stamp imposes no owner delay. Updating a
valid stamp postpones ordinary nudges until the
new window expires. Queued records stay durable throughout the delay.

The batching clock starts at the first pending ordinary record, not the
latest arrival. More records join that batch without resetting its start.
Persist its start with watcher state so a restart does not restart the hold;
clear it when the pending batch is consumed. A later batch starts a new
clock. Routing and source scans continue while nudge delivery is delayed.

Ordinary delivery is eligible only after both `owner.ts + owner_quiet` and
`first_pending + wake_hold`, and the existing `--idle` condition, are
satisfied. The delays overlap; they are not added serially. Urgent arrivals
may deliver the queued batch at once when the existing guards allow it.
An owner draft blocks all typed nudges, however long the pane has been idle.
Probe the harness input line immediately before typing; nonempty input or
an unreadable/ambiguous input probe defers delivery, retaining the batch.

### Informational digest

D1 uses an explicit allowlist of semantic record classes. Classification
uses structured fields and relevant run identity/state, never a loose match
on arbitrary output text. These are the only new classes absorbed:

| Class | Required boundary |
|---|---|
| Sweep done | Successful `done:` from a triage-sweep researcher, with its durable report reference; other research completions and failures keep their existing relay |
| Main green | Confirmed default-branch recovery/success information; main red stays actionable |
| Release published | Publication success with version/reference; upgrade availability, Breaking decisions and publication failures stay actionable |
| Removed-run stale | Stale alert whose exact run identity is confirmed removed; a replacement with the same window name is never reaped or suppressed by it |
| Transient poll error | A recognized retryable source-read failure below the existing consecutive-failure escalation threshold; threshold-reaching `source-failing` remains actionable |

Record producers that need structured discriminators add them in D1, with
producer tests. Records that cannot be positively classified, unknown kinds,
failed reads needed for classification and every urgent class remain on the
existing actionable path. Absorption preserves existing required bookkeeping
and cleanup; it removes only the coordinator nudge for the informational result.

Append to `<state>/wake/digest.jsonl`, one JSON object per absorbed record:
`at` (UTC timestamp), `class` (the table's stable class identifier), `ref`
(report, item, version or exact run reference), and `record` (original wake
object). Use identifiers `sweep-done`, `main-green`, `release-published`,
`removed-run-stale`, `transient-poll-error`. Persist the digest entry before
consuming the queued record; a write failure retains the record for action.
Route's queue lock protects this transition. The file is local observation,
never authority or an owner decision record.

The file is readable on demand. At the next actionable wake, present a
compact summary of new entries (counts by class and references), alongside
the actionable records. Track the reported position so the same digest is
not repeatedly summarized after restart. Digest-only activity must not
trigger a nudge or create a self-sustaining backstop wake.

## 3. Numbered member acceptance criteria

The names below are acceptance scenarios to add to the named test files;
they are not claims that implementation tests already exist.

### O1 — owner-first rule (#2233)

1. The rendered tmux coordinator brief and coordinator policy require an
   answer to owner input before ordinary wake handling, with only §2's
   urgent exceptions. Test: `test-crew-render.py` owner-first policy scenario.
2. The coordinator acknowledges first and delegates owner tasks requiring
   more than a few tool calls to a background agent or Riley, then reports
   results. The shared urgent list appears once in the rendered brief.
   Tests: `test-tmux-briefs.py` owner-first ordering and single-list scenario,
   plus `test-render-parity.py` and `test-crew-bootstrap.py` updated fixtures.
3. Owner words retain existing verbatim recording and authority rules.
   Evidence: sentence comparison against the existing coordinator policy
   in the PR. Live Claude Code mid-turn delivery was already proven by the
   owner decision; no new spike is required.

### Q1 — owner-quiet window (#2234)

1. Profile defaults, CLI precedence, zero-disable and invalid values follow
   §2. Tests: `test-crew-config.py` owner-quiet option scenario and
   `test-crew-watch.py` owner-quiet overrides scenario.
2. A recent stamp defers ordinary nudges through 300 seconds by default;
   expiry permits delivery. New owner input refreshes the window, watcher
   turns do not. Missing/unreadable/malformed stamps preserve prior timing,
   and future stamps impose no delay. Test: `test-crew-watch.py`
   owner-stamp fake-clock scenarios; render tests verify the stamp instruction.
3. Each urgent class bypasses only the time delay. Busy panes, dialogs,
   nonempty owner drafts and ambiguous input probes receive no typed nudge.
   A cleared draft permits retained delivery. Test: `test-crew-watch.py`
   quiet-window urgent matrix and draft-input scenarios, using fake pane probes.

### W1 — wake batching (#2235)

1. The default hold is 60 seconds; configuration, override, zero and invalid
   values follow §2. Tests: `test-crew-config.py` wake-hold option scenario
   and `test-crew-watch.py` wake-hold overrides scenario.
2. A burst yields one delivered wake after the first pending record's hold;
   later arrivals do not extend it, restart retains its age, and a consumed
   batch resets the next clock. Test: `test-crew-watch.py` batching fake-clock
   and restart scenarios.
3. Quiet and hold deadlines overlap, `--idle` still applies, every urgent
   class bypasses both delays, and blocked delivery retains all records.
   Test: `test-crew-watch.py` combined quiet/hold/idle and urgent matrix.

### D1 — route digest (#2236)

1. Each allowlisted class is persisted with the §2 fields and no nudge.
   Actionable counterparts, unknown/malformed records and unconfirmed run
   identities remain actionable. Test: `test-crew-route.py` digest allowlist
   and negative-control matrix; `test-crew-poll.py` if poll records change.
2. A digest write failure consumes nothing. Existing bookkeeping still runs,
   and an old removed-run stale record cannot affect a replacement run.
   Test: `test-crew-route.py` digest write failure and run-identity scenarios.
3. Digest-only input makes no coordinator wake; the next real wake includes
   counts and references once, including after restart. Tests:
   `test-crew-watch.py` digest-only and next-wake scenarios and
   `test-crew-route.py` digest summary cursor scenario.

## 4. Closing slice and exclusions

S1 runs the member ACs at the final head and posts an acceptance ledger on
issue #2237 with each AC, command or comparison, result and SHA. Record a check
that could not run as not run with its reason. Update the status rows, this
header and affected docs to shipped behaviour, confirm every admitted issue
is closed, record lessons and close tracking #2244 and M70. The release cut
is a subsequent express pass for v8.8.0.

M71's front desk/dispatcher authority split, a new owner channel, a local
database as authority, a broad compact-digest replacement of protocol §6
live reads, latency metrics and SLOs, and removal of coordinator shell access
are outside M70. No merge-gate or verdict-marker contract changes are part
of this milestone.
