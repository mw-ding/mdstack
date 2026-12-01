# Spec: release flow and live upgrade

**Status: built (M68, [#2180](https://github.com/mw-ding/mdstack/issues/2180));
every member landed, and the closing slice S1
([#2179](https://github.com/mw-ding/mdstack/issues/2179)) ran the acceptance ledger.**
Outcome, ledger summary and lessons:
[portable spec, M68 outcome](portable.md#m68-outcome-and-lessons).
This spec was the opening slice S0 ([#2178](https://github.com/mw-ding/mdstack/issues/2178)).
It records each member's settled design, its numbered acceptance criteria,
its named paths and the order between members that touch the same code.
Member statuses live in [portable spec, M68](portable.md#m68-release-flow-and-live-upgrade).
Plan-ok: [#985 c7301246343](https://github.com/mw-ding/mdstack/issues/985#issuecomment-7301246343).
Sources: each member's issue and its latest triage record, pinned to `main`
`502462f` (after M67, before the 8.5.0 cut #2177).

M68 takes four backlog cards: a live crew that never learns of a newer
release (#2171), a cut that landed but could not publish because the
merging crew was not the configured publisher (#2155), lead stalls on a
Claude Code safety dialog caused by a chained heredoc and `rm` (#2166), and
slice sizes found only at fix time (#2137). The fixes ship as 8.6.0 after
S1. Target environment: N/A; the work uses fakes and isolated fixtures.
Owner prerequisites: none.

This spec adds no permission, merge-gate rule, marker field, label or
verdict-contract change, and no `.github/workflows/**` change. A member that
finds it needs one stops and gets its own approval; a workflow change is
`crew:sensitive` and needs MD's per-change reason. P1's preflight refuses
only what `release.yml` would already refuse after landing; it relaxes no
release gate.

## 1. Members

Standard flavor, tier default. Estimates are changed lines excluding tests,
informational only, never a cap or a reason to split (#2133). Each member's
issue may add ACs; the ACs below are its minimum. Every member keeps the
repository rules: one PR, a `changes/` fragment, `check-repo.py`,
`check-changelog-pr.py` and the tests named for each changed script
([AGENTS.md](../../AGENTS.md)). A member that changes a template also runs
the render, parity, brief and bootstrap tests. Local test selection follows
the owner's affected-tests policy
([#985 c6763423100](https://github.com/mw-ding/mdstack/issues/985#issuecomment-6763423100));
PR CI runs the full suite.

| ID | Issue | Design and named paths | Estimate (informational) | Depends on |
|---|---|---|---|---|
| P1 | #2155 | Crew-side cut publisher preflight. `scripts/release-trigger.py` (`preflight`), `templates/policy/synthesizer/merge-gate.md`, `docs/release.md`, render fixtures | 60–120 | #2178 |
| D1 | #2166 | Body files written with the file tool, deleted by a separate simple command. New `templates/policy/shared/body-files.md`, the tmux and session role and lead templates that name a body file, render fixtures | 20–50 | #2178 |
| U1 | #2171 | Release detection, one wake per version, opt-in quiet-point upgrade. `environments/terminal/crew.d/{poll,upgrade,schedule}.py`, `core/crew-config.py`, `templates/runtimes/tmux/coordinator.md`, `docs/configuration/runtime-options.md`, `docs/runtimes/tmux.md`, `docs/release.md` (Update path) | 200–350 | #2178 |
| M1 | #2137 | Informational size meter at open and before each push. New `scripts/size-meter.py`, `scripts/README.md`, `templates/policy/builder/` (open and push steps), render fixtures | 60–110 | #2166 |
| S1 | #2179 | Status and tracker sync, acceptance ledger, M68 close | 50–100 | Every admitted member landed |

### Order between members

Start the two P1 repairs, P1 (#2155) and D1 (#2166), first.

- **D1 → M1 (builder brief render fixtures).** Both regenerate the builder
  brief fixtures. D1 is the P1 and lands first; M1 merges up and
  regenerates them.
- **P1** regenerates the synthesizer fixtures and **U1** the coordinator
  fixtures. Neither shares a code path with another member, so neither has
  a fixed order; a member landing after another that regenerated the same
  fixture merges up and regenerates it.
- These are conflict-avoidance orders, not logical dependencies. The member
  landing second merges up with the declared update strategy (merge the
  default branch into the published branch) and its builder resolves any
  conflict; a published branch is never rebased or force-pushed.

### Member ACs

- **P1 (#2155).** Problem: the 8.4.0 cut (#2153) merged, then publishing
  refused twice, once at the push actor check and once at the approval
  check, because the incoming crew's merging account and merge-ok author
  were not `RELEASE_OWNER`
  ([release-trigger.py:112](https://github.com/mw-ding/mdstack/blob/502462f1da70d67d657b13a583ac4e58e5878588/scripts/release-trigger.py#L112),
  [:135](https://github.com/mw-ding/mdstack/blob/502462f1da70d67d657b13a583ac4e58e5878588/scripts/release-trigger.py#L135)).
  Design: a new read-only `release-trigger.py preflight --pr <n>` mode, run
  by the synthesizer before it lands a release cut (an open PR whose
  `CHANGELOG.md` patch adds a version heading, as route already detects).
  It reads the `RELEASE_OWNER` repository variable, the login that will
  merge (`gh api user`), and the cut PR's reviews and comments. It reuses
  `approved()` for the owner merge-ok at the PR head and `release_issue()`
  for linkage. It prints one line naming the publisher (`RELEASE_OWNER`),
  the merging login, the merge-ok author and the coordinator identity
  (`CREW_IDENTITY`) that will publish. Exit 0 only when the variable is
  set, the merging login equals it, and `approved()` finds a merge-ok
  marker by it at the PR head (a release-delegation merge-ok included, as
  [release.md](../release.md#release-delegation) defines); otherwise exit 1 naming the mismatch and the fix (merge from the owner
  account, or have the owner record the merge-ok). The synthesizer's merge
  gate blocks the cut on exit 1 with `blocked: #<n> <head-sha>
  release-preflight` and reports the line to the coordinator. An unreadable
  variable is a refusal, never a pass. `release.yml` keeps its own checks
  unchanged.
  (1) Fixtures: matching publisher, merger and merge-ok author pass with the
  publishing coordinator named; a merging login that is not `RELEASE_OWNER`
  refuses; a merge-ok by another login, or at an earlier head, refuses;
  `RELEASE_OWNER` unset or unreadable refuses. (2) The existing `detect`,
  `actor`, `ci-gate`, `authorize` and `linkage` tests pass unchanged. (3) The rendered synthesizer brief runs the preflight
  for cut PRs only; a non-cut land renders and behaves as today.
  (4) `docs/release.md` Steps 2–3 name the preflight and its refusal.
  Tests: `test-release-trigger.py`, plus render, parity, brief and
  bootstrap tests.
- **D1 (#2166).** Problem: synthesizer lead `sam-lead` stalled on Claude
  Code's "Dangerous rm operation not ruled out" dialog after one command
  chained a heredoc body, `gh api` and `rm` of its `runs/*.gs.md` file
  (#2164); #1968 was the same shape in a builder. The dialog is a harness
  safety check and stays untouched; dialog reporting already shipped
  (#2055). Design: one shared policy fragment,
  `templates/policy/shared/body-files.md`, says: write a `--body-file` file
  with the harness's file-write tool, post it in one simple command, and
  delete it, when the brief says to, in a separate simple command that runs
  `rm` on that one literal path; never chain a heredoc, the post and `rm`
  in one shell command. Every tmux and session template that names a body
  file includes it, leads included
  ([synthesizer-lead.md:17](https://github.com/mw-ding/mdstack/blob/502462f1da70d67d657b13a583ac4e58e5878588/templates/runtimes/tmux/synthesizer-lead.md#L17),
  [coordinator.md:27](https://github.com/mw-ding/mdstack/blob/502462f1da70d67d657b13a583ac4e58e5878588/templates/runtimes/tmux/coordinator.md#L27)).
  No permission setting changes.
  (1) Every rendered tmux and session brief that names a body file carries
  the rule, the synthesizer lead and coordinator included. (2) No rendered
  brief contains a chained heredoc-plus-`rm` example; a fenced
  render-and-grep repro shows it. (3) The body-file locations are
  unchanged. Tests: render, parity, brief and bootstrap tests.
- **U1 (#2171).** Problem: the md-mt crew ran 8.1.0 for eight days while
  8.2.0–8.4.0 shipped. `mdstack upgrade` restarts window 0, so the
  coordinator cannot run it, and it waits only 300 s for passes in flight
  ([upgrade.py:39](https://github.com/mw-ding/mdstack/blob/502462f1da70d67d657b13a583ac4e58e5878588/environments/terminal/crew.d/upgrade.py#L39)).
  Settled design:
  - **Policy.** `runtime.options.auto_upgrade = "off" | "notify" | "apply"`,
    default `notify`, on `tmux` and `session`. `off` never checks.
    `apply` is tmux only; a session profile with `apply` is refused at
    validation, since a session upgrade needs a coordinator restart.
  - **Detect.** `mdstack poll` checks at most hourly, recording `checked_at`
    and the latest tag in `poll-state.json`. It uses the github source's
    latest release, as `upgrade --latest` and `doctor` do
    ([crew-install.py:102](https://github.com/mw-ding/mdstack/blob/502462f1da70d67d657b13a583ac4e58e5878588/scripts/crew-install.py#L102)).
    A non-github `[install]` source or a commit release id makes no query
    and no wake. A failed read is retried next hour, not a wake.
  - **Inform.** A latest tag above the running `VERSION` queues one
    `upgrade-available` record for the coordinator per version, deduplicated
    in `poll-state.json` across restarts. It carries `from`, `to` and
    `breaking=yes|no`. The coordinator reports once in owner chat and posts
    once on the control item.
  - **Breaking boundary.** `breaking=yes` when `to` changes the major
    number or the notes of any release between `from` and `to` carry a
    `**Breaking:**` entry. Unreadable notes count as `yes`. A `yes` release
    is never auto-applied under any mode; the coordinator posts an owner ask
    (owner profile: ask before Breaking).
  - **Quiet point and detached upgrade.** With `apply` and `breaking=no`,
    the coordinator runs `mdstack upgrade --version <to> --yes --detach`.
    `--detach` re-runs the upgrade in a new session, logging to
    `upgrade.log` under the state root, the way `handoff stopped` does
    ([handoff.py:494](https://github.com/mw-ding/mdstack/blob/502462f1da70d67d657b13a583ac4e58e5878588/environments/terminal/crew.d/handoff.py#L494)),
    so restarting window 0 does not kill it. The detached run writes a
    dispatch hold (`wake/upgrade.hold`) that the scheduler reads as "admit
    nothing new". It waits, bounded by `--wait-timeout`, for a quiet point:
    the existing `busy()` probe idle, no land lock, no open release cut, no
    handoff in progress and no project pause. It then runs the existing
    apply path (verify, reload with the coordinator last, re-arm the
    watcher;
    [upgrade.py:258–270](https://github.com/mw-ding/mdstack/blob/502462f1da70d67d657b13a583ac4e58e5878588/environments/terminal/crew.d/upgrade.py#L258-L270)),
    removes the hold on every exit path and queues `upgrade-done` with
    from and to. The coordinator records them on the control item.
  - **Recovery.** A failed fetch, verify or reload leaves the install and
    `releases/current` untouched (existing semantics). The detached run
    retries once at the next quiet point, then queues `upgrade-failed` with
    the log path; the coordinator escalates once. A wait timeout is a
    failure. The upgrade touches only the crew's own pinned state root
    (#2097).
  (1) A fake release source with a newer tag yields exactly one
  `upgrade-available` per version, none when current, and none again after a
  watcher restart. (2) `notify` never changes the install. (3) `apply` with
  a pass in flight defers until quiet, then upgrades; the coordinator comes
  back on the new brief, the watcher is re-armed, the hold is gone and
  dispatch resumes. (4) The detached run survives the window-0 restart in a
  fake tmux session. (5) A `**Breaking:**` entry or a major bump is not
  applied and an owner ask is posted; unreadable notes behave the same.
  (6) A failed fetch or verify leaves the install unchanged, retries once
  and escalates once; the hold is removed. (7) Docs: the option in
  `docs/configuration/runtime-options.md`, the tmux upgrade section in
  `docs/runtimes/tmux.md` and the Learn and Decide rows of
  [release.md](../release.md#update-path). Tests: `test-crew-poll.py`,
  `test-crew-upgrade.py`, `test-crew-schedule.py`, `test-crew-config.py`,
  plus render, parity, brief and bootstrap tests.
- **M1 (#2137).** Problem: a pack crew found size overages only at fix
  time. MD's #2133 policy settles that size is information, never a gate,
  and the coordinator's
  [disposition](https://github.com/mw-ding/mdstack/issues/2156#issuecomment-7290527291)
  accepted a meter only: no cap, no STOP threshold and no failing step.
  Design: a new read-only `scripts/size-meter.py --base <ref>` prints one
  line, `size: <n> changed non-test lines (<m> test) vs <merge-base-sha7>`,
  counting added plus removed physical lines from `git diff --numstat`
  against the merge base. Test paths are `dev/tests/**`, `tests/**`,
  `test/**`, `**/test_*.py`, `**/*_test.py` and `**/test-*.py`; data files
  count. Binary files count 0 and are listed. It exits 0 on any countable
  diff and 2 only on a bad base. The builder brief puts the line in the PR
  body at open and in each push's note. It is not part of
  `crew-precheck.py`
  ([STEPS](https://github.com/mw-ding/mdstack/blob/502462f1da70d67d657b13a583ac4e58e5878588/scripts/crew-precheck.py#L35))
  and adds no marker field; no reviewer, validator or gate reads it.
  (1) A fixture repository with source, test and data changes prints the
  expected counts, test paths excluded and data counted. (2) The meter
  exits 0 at any size; no cap or threshold input exists. (3) A bad base
  exits 2 with a message. (4) The rendered builder brief reports the line
  at open and before each push, and the reviewer brief is unchanged.
  Tests: `test-size-meter.py`, plus render, parity, brief and bootstrap
  tests.

## 2. Findings buffer bumps

S0 applies the three bumps accepted on
[#2173](https://github.com/mw-ding/mdstack/issues/2173#issuecomment-7300975780)
from the
[M67-close triage log](https://github.com/mw-ding/mdstack/issues/2173#issuecomment-7300948824),
each PR counted once and each repaired before merge:

| Row in [buffer.md](../findings/buffer.md) | Count | Added |
|---|---|---|
| Consumer reads part of a gate or action contract | 24 → 25 | #2172: a workspace with no readable coordinator pane satisfied `launched()` |
| Test or check bypasses the path production uses | 18 → 19 | #2165: a new `markers.read` operation left the personnel fake-host binding outside the targeted set |
| Evidence gate keyed on incidental prose | 4 → 5 | #2161: a `Proof` header inside fenced stdout replaced the real capture |

## 3. Closing slice

S1 records each member's PR and status in the portable-spec M68 table,
updates this spec's header and the affected runtime and README status
headers, runs every member AC's named test at the final SHA and lists
command, result and SHA in an acceptance ledger on #2179. Lessons record the
gap each card closed. A check that cannot run is recorded as not run, with
the reason. A member that is not landed is `dropped` with a recorded reason,
never silently deferred. Every admitted item is closed before M68 closes.

## 4. Not in M68

A size cap, STOP threshold or size-based gate (#2133), verdict family
aggregation and `known-limit` (#2139, needs MD's gate-contract approval),
any `.github/workflows/**` change, auto-applying a Breaking or major
release, upgrading another crew's root, owner-shell proofs (#1465, #1739),
remote owner channels (#1939), the research items #967, #1983 and #1967,
items held for MD (#1603, #732, #646), OD1, M25.2 and Grok Bot work.
