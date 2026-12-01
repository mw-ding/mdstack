# Spec: crew lifecycle reliability, checkout claims and evidence replay

**Status: built (M67, [#2159](https://github.com/mw-ding/mdstack/issues/2159));
every member landed, and the closing slice S1
([#2158](https://github.com/mw-ding/mdstack/issues/2158)) ran the acceptance ledger.**
Outcome, ledger summary and lessons:
[portable spec, M67 outcome](portable.md#m67-outcome-and-lessons).
This spec was the opening slice S0 ([#2157](https://github.com/mw-ding/mdstack/issues/2157)).
It records each member's settled fix, its numbered acceptance criteria, its
named paths and the order between members that touch the same code. Member
statuses live in [portable spec, M67](portable.md#m67-crew-lifecycle-reliability-checkout-claims-and-evidence-replay).
Plan-ok: [#985 c7290409779](https://github.com/mw-ding/mdstack/issues/985#issuecomment-7290409779).
Source: [Riley's proposal on #2154](https://github.com/mw-ding/mdstack/issues/2154#issuecomment-7290218242),
pinned to `main` `27708a8` (v8.4.0).

M67 takes nine open backlog cards: a lead restart that a failed launch
spends, a CI-fix note signed for the wrong round, a crew root that leaks
between crews on one server, a kill refused on the crew's own temp file, a
backend switch that loses the prior crew, session dispatch onto a checkout
another run holds, posted CLI captures that nobody replays, and two
authoring reminders whose incidents were already repaired. The fixes ship
as 8.5.0 after S1. Target environment: N/A; the work uses fake backends and
isolated fixtures. Owner prerequisites: none.

This spec adds no permission, merge-gate rule, marker field, label or
verdict-contract change. A member that finds it needs one stops and gets
its own approval. Replay (E1) supplies evidence, not approval.

## 1. Members

Standard flavor, tier default. Sizes are changed lines excluding tests, a
planning range, not a limit (#2133). Each member's issue may add ACs; the
ACs below are its minimum. Every member keeps the repository rules: one PR,
a `changes/` fragment, `check-repo.py`, `check-changelog-pr.py` and the
tests named for each changed script ([AGENTS.md](../../AGENTS.md)). A member
that changes a template also runs the render, parity, brief and bootstrap
tests. Local test selection follows the owner's affected-tests policy
([#985 c6763423100](https://github.com/mw-ding/mdstack/issues/985#issuecomment-6763423100)):
a diff touching `_shared.py` runs the tests of the affected components and
their dependents, not every test; PR CI runs the full suite.

| ID | Issue | Fix and named paths | Size | Depends on |
|---|---|---|---|---|
| L1 | #2096 | A failed window creation does not spend the lead's crash restart. `environments/terminal/crew.d/lead.py` | 30–70 | #2157 |
| B1 | #2125 | Builder reads the latest verdict or reset before signing a CI fix round. `templates/policy/builder/fix-rounds.md`, render fixtures | 20–50 | #2157 |
| L2 | #2097 | Coordinator and role launches pin the resolved crew root. `environments/terminal/crew.d/up.py`, `_shared.py` (`window_env`) | 35–80 | #2096 |
| L3 | #2100 | Kill ignores the crew's own temp file; an item-less discard is recorded before removal. `_shared.py`, `kill.py`, `docs/runtimes/tmux.md` | 50–100 | #2097 |
| L4 | #1653 | A backend switch finds and stops the prior crew; launch is verified before success. `up.py`, `down.py`, `environments/terminal/sessions/herdr/adapter.py`, `docs/runtimes/session-backends.md` | 120–220 | #2097, #2100 |
| C1 | #2138 | Session dispatch acquires and releases an assigned-checkout claim; optional host-qualified keys. `environments/terminal/copy-claim.py`, `environments/terminal/crew.d/copy-claim.py`, `templates/runtimes/session/coordinator.md`, `docs/runtimes/session.md`, `docs/runtimes/multi-device.md` | 80–150 | #2157 |
| E1 | #2136 | `evidence-cli.py --replay` re-runs posted captures and compares exits. `scripts/evidence-cli.py`, `scripts/README.md`, `docs/verification.md` | 120–220 | #2157 |
| D1 | #2073 | Adding-harness checklist links the A19 ledger. `docs/runtimes/harness-adapters.md` (Adding a harness); `docs/campaign-scenarios/A19.md` only if the link needs it | 10–25 | #2157 |
| B2 | #2080 | Spec authoring compares each update direction with the declared strategy. `templates/policy/coordinator/spec-bookends.md`, render fixtures | 10–30 | #2125 |
| S1 | #2158 | Status and tracker sync, acceptance ledger, M67 close | 50–100 | Every admitted member landed |

### Order between members

Start the two P1 repairs, L1 (#2096) and B1 (#2125), first.

- **L1 → L2 → L3 → L4 (lead, launch and cleanup).** These share the lead
  launch, `up.py` launch environment, `_shared.py` cleanup and `down.py`
  paths. L1 is the P1 and lands first; each later member merges up onto the
  one before.
- **B1 → B2 (brief render fixtures).** Both regenerate the same builder and
  coordinator brief fixtures. B1 is the P1 and lands first; B2 merges up and
  regenerates the fixtures.
- **C1, E1 and D1** share no path with another member and have no fixed
  order. C1 regenerates session coordinator fixtures; if it lands after B1
  or B2 it merges up and regenerates them.
- These are conflict-avoidance orders, not logical dependencies. The member
  landing second merges up with the declared update strategy and its
  builder resolves any conflict; a published branch is never rebased or
  force-pushed.

### Member ACs

- **L1 (#2096).** Fix: the lead record that counts restarts is published
  only after the window launch succeeds, so a failed `new_window` (for
  example, no tmux server) leaves the prior restart count unchanged. Today
  `save_record()` runs before the launch
  ([lead.py:164](https://github.com/mw-ding/mdstack/blob/27708a80ce038303df354de2a9e3bb76eba540d3/environments/terminal/crew.d/lead.py#L164)).
  (1) A test makes `new_window` fail; the restart count is unchanged and a
  following healthy launch succeeds. (2) A crash replacement that launches
  consumes exactly one restart. (3) Inbox and worker records survive, and
  #2143's quota-relaunch accounting is unchanged.
  Test: `test-crew-lead.py`.
- **B1 (#2125).** Fix: before signing a `CI fix` note, the builder brief
  renders an explicit live read of the latest verdict and round reset, and
  a round-selection rule: round 0 only when the current epoch has no
  verdict; after an approval or changes verdict, that verdict's round; a
  reset follows the existing route contract. The route admission check
  already requires that round
  ([route.py:405](https://github.com/mw-ding/mdstack/blob/27708a80ce038303df354de2a9e3bb76eba540d3/environments/terminal/crew.d/route.py#L405));
  it is unchanged. (1) Fixtures cover an initial CI red, a CI red after a
  round-1 pass, and a reset. (2) Admission still refuses a wrongly signed
  round. Tests: `test-crew-route.py`, plus render, parity, brief and
  bootstrap tests.
- **L2 (#2097).** Fix: `up.py` and `window_env` in `_shared.py` put the
  resolved crew root into the coordinator, lead and worker launch
  environments, and keep an intentional caller override. (1) A shared-server
  fixture with crews rooted at A and B launches each coordinator, lead and
  worker with its own resolved root. (2) An intentional caller root override
  still works. (3) `core/crew-config.py` override precedence stays as
  documented
  ([crew-config.py:1690](https://github.com/mw-ding/mdstack/blob/27708a80ce038303df354de2a9e3bb76eba540d3/core/crew-config.py#L1690)).
  Tests: `test-crew-up.py`, `test-session-adapters.py`.
- **L3 (#2100).** Fix: `unlanded()` ignores exactly the generated
  `.crew-resolved-config.tmp` when deciding unlanded work, and an item-less
  `mdstack kill --discard --reason` writes an append-only audit record under
  the crew's state root before removal. (1) A run dirty only with
  `.crew-resolved-config.tmp` cleans up. (2) Another untracked file, or an
  unpushed commit, still blocks an ordinary kill (negative control). (3) An
  item-less `--discard --reason` writes the record before cleanup; a failed
  write retains the run. (4) Today's PR or issue discard audit and retained
  validation behaviour are unchanged. Tests: `test-crew-kill.py`,
  `test-crew-down.py`.
- **L4 (#1653).** Fix: after the profile's backend changes, `down` detects
  and stops the prior crew on its actual backend, and `up` refuses to start
  a second coordinator while that crew lives. `up` uses the selected
  backend's attach hint and verifies the coordinator launched before it
  reports success. (1) With a live tmux crew and a profile switched to
  herdr, `down` finds and stops the tmux crew, and `up` cannot create a
  second coordinator while it lives. (2) A fake herdr launch that exits or
  loses its workspace returns failure with no "started" report. (3) A
  healthy herdr launch prints a usable herdr attach instruction. (4) The
  same-backend path still works. No automatic shared-server restart or host
  migration. Tests: `test-crew-up.py`, `test-crew-down.py`,
  `test-session-adapters.py`.
- **C1 (#2138).** Fix: the session coordinator brief's `assigned-checkout`
  block renders `mdstack copy-claim acquire --path <checkout> --run <run-id>
  --item <item>` before dispatch, does not dispatch on exit 1, and releases
  after the worker's final status line and cleanup. `copy-claim` takes an
  optional `--host <name>`; the key becomes host plus path, with the same
  atomic publish, holder-only release and no reclaim by age. For an explicit
  remote host, the claim uses the supplied canonical absolute path, not one
  resolved on the coordinator's host. (1) A profile with `assigned-checkout`
  renders the acquire and release steps; default `worktree` renders are
  byte-identical. (2) A second acquire of the same host and path by another
  run exits 1 and names the holder; the holder's re-acquire is a no-op.
  (3) `--host a` and `--host b` with the same path are separate claims;
  omitting `--host` keeps today's key. (4) Completion alone does not release
  a checkout still awaiting cleanup. Tests: `test-crew-copy-claim.py`, plus
  render, parity, brief and bootstrap tests.
- **E1 (#2136).** Fix: `evidence-cli.py --replay` reads the live change
  record (the body plus builder-signed narrative records, in the existing
  record envelope), parses each header, `sh` and `text` pair, syntax-checks
  each posted `sh` block, re-runs it in a checkout at the stated SHA with
  the header's cwd and fence lengths honoured, and prints one row per label:
  recorded exit, replayed exit, match. Replay is an explicit invocation.
  Optional stdout and stderr comparison is deferred. (1) All exits match:
  exit 0, one row per label. (2) A differing exit, or a block that does not
  parse as posted (for example a mangled heredoc): exit 1 naming the label.
  (3) A capture SHA that is not the checkout HEAD is refused with exit 2
  before anything runs. (4) Capture-mode output is byte-identical.
  Test: `test-evidence-cli.py`.
- **D1 (#2073).** Fix: the omission itself was repaired in #2055; the
  [Adding a harness](../runtimes/harness-adapters.md#adding-a-harness)
  checklist gains a step linking the A19 adapter ledger and requiring the
  declared-row change and its oracle, default and gap coverage in the same
  change. No new adapter behaviour. (1) The checklist carries the step and
  link. (2) The existing equality check in
  [a19/replay.py](https://github.com/mw-ding/mdstack/blob/27708a80ce038303df354de2a9e3bb76eba540d3/dev/tests/scripts/fixtures/campaign/a19/replay.py#L80)
  is unchanged and passes. Checks: repository checks and the existing A19
  coverage.
- **B2 (#2080).** Fix: the bad M63 sentence was repaired; the spec-bookends
  policy tells a spec author to compare every published-change update
  direction with the backend-declared update strategy before publishing.
  This is an authoring reminder, not a gate or a regex linter. (1) The
  rendered coordinator brief carries the comparison. (2) The corrected M63
  example in [v8-reliability.md](v8-reliability.md) is unchanged. Tests:
  render, parity, brief and bootstrap tests.

## 2. Closing slice

S1 records each member's PR and status in the portable-spec M67 table,
updates this spec's header and the affected runtime and README status
headers, runs every member AC's named test at the final SHA and lists
command, result and SHA in an acceptance ledger on #2158. Lessons record the
gap each card closed. A check that cannot run is recorded as not run, with
the reason. A member that is not landed is `dropped` with a recorded reason,
never silently deferred. Every admitted item is closed before M67 closes.

## 3. Not in M67

The size meter and cap gating (#2137), verdict family aggregation and
`known-limit` (#2139), owner-shell proofs (#1465, #1739), the provider-policy
fallback decision OD1 from
[M65](v8-crew-reliability.md#3-not-in-m65), any permission, gate or
verdict-contract change, automatic shared-server restart or host migration,
and Grok Bot work.
