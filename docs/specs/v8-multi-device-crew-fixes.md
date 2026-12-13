# Spec: multi-device crew fixes

Status: built (M69, [#2208](https://github.com/mw-ding/mdstack/issues/2208));
every member landed, and the closing slice S1
([#2207](https://github.com/mw-ding/mdstack/issues/2207)) ran the acceptance ledger.
Outcome, ledger summary and lessons:
[portable spec, M69 outcome](portable.md#m69-outcome-and-lessons).
Opening slice S0: #2206; closing status-sync slice S1: #2207.
Plan-ok: [#985 c7465740448](https://github.com/mw-ding/mdstack/issues/985#issuecomment-7465740448).
Sources: the live member issues below, including the #2206 scope amendments,
at `main` `c6da3439`. Member statuses live in
[portable spec, M69](portable.md#m69-multi-device-crew-fixes).

M69 repairs role-host readiness and dispatch, the paused coordinator guard,
and the docs-pass and attended-rehearsal blockers found in #2201 and #2202.
S0 changes documentation only; the designs below are implemented by members.
No ownership permission, merge gate, marker contract or credential transport
changes. Each change still needs independent review, green CI and the
owner's per-change merge-ok; the plan-ok grants no merge permission.

## 1. Members and order

All members wait for S0 to merge. Standard flavor, tier default; one PR and
a changelog fragment per issue. Run `check-repo.py`, `check-changelog-pr.py`
and the named tests below through `scripts/run-tests.py`. Template or fixture
changes also run `test-crew-render.py`, `test-render-parity.py`,
`test-tmux-briefs.py` and `test-crew-bootstrap.py`; shared plumbing changes
run every `dev/tests/*/test-*.py` locally ([AGENTS.md](../../AGENTS.md)).
PR CI runs the full suite. Tests use fakes and disposable sandboxes; no
owner login, real-channel send or live handoff is required by these fixes.

| ID | Issue | Settled design and named paths | Depends on |
|---|---|---|---|
| L1 | #2204 | Runner-session login probes; `environments/terminal/remote/crew-remote.py`, host OS adapters, `docs/runtimes/multi-device.md` | #2206 |
| P1 | #2205 | Optional ordered placement; `core/crew-config.py`, `environments/terminal/crew.d/_placement.py`, `docs/profile.md`, multi-device binding | #2206 |
| G1 | #2200 | Paused project permits turn end; `environments/terminal/crew.d/guard.py` | #2206 |
| R1 | #2209 | Host-readable ownership profile and remote heartbeat instructions; remote spawn, builder/reviewer templates, multi-device binding | #2206 |
| D1 | #2211 | Team docs opt-in and docs-log label; `core/crew-config.py`, researcher template, `docs/profile.md` | #2206 |
| A1 | #2212 | A26 baseline compatible with persistent watcher; `dev/tests/scripts/fixtures/campaign/A26.json`, attended-driver tests | #2206 |
| W1 | #2213 | Safe walkthrough cleanup and trust step; `docs/guides/getting-started.md`, `docs/handoff.md` | #2206 |
| K1 | #2210 | Claude Code run copy skips its added-folder prompt; `harnesses/claude-code/adapter.py`, `environments/terminal/crew.d/spawn.py`, `restart.py`, `docs/runtimes/tmux.md`, `docs/runtimes/harness-adapters.md` | #2206 |
| S1 | #2207 | Final acceptance ledger, statuses, headers, settled questions, lessons and tracker sync | Every admitted member landed |

There is no semantic dependency between the eight fixes. P1 and D1 both
touch config; L1 and R1 both touch remote spawn infrastructure. Coordinate
overlap, but do not hold dispatch solely for it. The later published branch
merges the default branch and resolves conflicts; never rebase or force-push
a published branch. S1 runs each member's named AC checks at the final head,
records the results, regenerates the lessons index, updates affected Status
and Built headers, and confirms all landed or superseded items are closed
before closing M69. Release follows S1 as a separate minor-release cut.

## 2. Settled designs and acceptance criteria

### L1: runner-session login probes (#2204)

The runner executes read-only harness login-status probes in its own
account session (`gui/<uid>` on macOS), using a runner request/result read
by `check`, rather than invoking engine probes in the SSH entrypoint.
Return status only, never credential contents. Bind the result to the
current request and declared engines; absent, stale or unreadable runner
results are `unverified`, never evidence that a person must log in.

1. `test-crew-remote.py` proves a macOS runner-side successful login is
   reported logged in even when the SSH-side fake cannot see the keychain;
   an actual runner-side missing login still requests the human login step.
2. The same test proves a down runner or unavailable result reports engine
   rows `unverified`, not `human`, and cannot make the host ready.
3. Update multi-device binding **Host readiness** check 6, **Login locations**
   and **Host OS adapters** Engine logins row to name the runner probe and
   fallback. `check-repo.py` checks links and anchors.

### P1: ordered placement (#2205)

Add `placement.mode = "least-loaded" | "ordered"`, default `least-loaded`,
in project profiles and `[team.placement]`. Only Placement step 6 changes:
`ordered` selects the first eligible candidate in step 4's existing order.
With `needs`, matching hosts retain affinity order, then the rest by name;
nonmatching hosts remain excluded. Engine selection in step 5, role and
capability filters, overrides, queue reasons and primary-only roles stay
unchanged. Coordinator, researcher and synthesizer remain on the primary.

1. `test-crew-config.py` and `test-crew-team.py` cover both accepted values,
   the default and rejection of other values in project and team forms.
2. `test-crew-placement.py` covers a role host below cap being selected;
   at cap, unreachable, unready, missing engine and missing role each fall
   through to the next host. All ineligible queues with per-host reasons;
   overrides and existing `least-loaded` fixtures retain their results.
   Include the optional `needs` candidate-order fixture described above.
3. Document the key in `docs/profile.md` and the multi-device binding's
   Host inventory key table and Placement step 6; `check-repo.py` passes.

### G1: paused coordinator turn-end guard (#2200)

In `guard.py run()`, allow the turn end when existing `paused(state)`
reports a project pause, beside the read-only ownership early return.
Unreadable pause state retains today's busy/watcher checks.

1. `test-crew-guard.py`: paused + records + no watcher allows turn end.
2. The same test: unpaused + records + no watcher still blocks, and an
   unreadable pause state preserves that result. Existing hook-cycle and
   watcher-lock cases remain unchanged.

### R1: remote ownership and heartbeat (#2209)

Choose option (a): remote spawn writes a validated, host-readable project
profile under the run's host state and sets `CREW_PROJECT` to it. Carry the
resolved repo/control-item, authorized identities and owning runtime name
and instance; map state paths to the host. Send no credentials or primary
filesystem dependencies. This is configuration, never a cached permission:
the ordinary ownership command still re-reads the live control item before
each push, post, label and land, refusing unreadable or moved ownership.
Remote briefs omit `action heartbeat` with an explicit reason: the claim
is primary-owned; remote status/liveness is collected by the existing pull
and probe path. Local heartbeat instructions stay unchanged.

1. `test-crew-remote.py` exercises the remote spawn path and its resulting
   `CREW_PROJECT`: the ownership entry point permits writes while the
   primary runtime owns the repo, then refuses after a fake handoff moves
   ownership away. An unreadable control item refuses too.
2. Render/brief tests prove remote briefs omit the unsupported heartbeat
   command with the reason above, while local briefs retain it.
3. Replace the multi-device binding's **Remote run lifecycle** follow-up
   sentence with the profile, live-read and heartbeat behaviour;
   `check-repo.py` passes.

### D1: team docs opt-in (#2211)

Accept both `[team.docs]` defaults and a per-repo `docs` table, resolving to
the existing `docs.*` keys. Per-repo keys override team defaults with the
normal team/repo precedence; unknown docs subkeys still fail validation.
The docs-pass log issue create command adds `--label docs:log`.

1. `test-crew-config.py` and `test-crew-team.py` cover both forms, precedence,
   and unknown-subkey rejection; top-level `[docs]` in a team file remains
   invalid. `docs/profile.md` Team files documents the accepted forms.
2. `test-crew-spawn.py` proves `spawn researcher --docs-pass` accepts a
   team file with docs enabled, using fake engine/forge dependencies.
3. Render/brief tests assert the researcher docs-log create command carries
   `--label docs:log`; `check-repo.py` passes.

### A1: A26 persistent-watcher baseline (#2212)

Read the durable `poll-state.json` baseline in step 1 after the initial
poll, whether the persistent watcher or the step's explicit poll wrote it.
Assert its empty PR baseline rather than grepping one invocation's stdout.
Later steps retain their pause, resume and handled-head intent unchanged.
All execution stays inside the campaign sandbox.

1. `test-campaign-attended.py` runs the real `A26.json` through the attended
   driver in `--dry-run` with stub engines, including baseline step 1.
2. Run the crew-only rehearsal twice consecutively at the fix head and
   paste both results on #2212; later steps retain their existing intent.

### W1: walkthrough and handoff wording (#2213)

Save the walkthrough's temporary root in a dedicated variable and guard
cleanup with a `case` matching its generated temporary prefix before delete.
Never target `$HOME`. Add the Claude Code worktree-root trust step, linked
to the tmux binding's rule. In handoff Risks, replace `mdstack_version`
with the manifest's actual `eng_crew_version` field.

1. Reviewer reading confirms cleanup refuses an unset or real-home path.
2. Reviewer reading confirms the one-time worktree-root trust command and
   its link to the tmux rule are present.
3. `check-repo.py` passes; reviewer reading confirms the handoff field name
   matches the manifest example. No runtime behaviour is changed by W1.

### K1: Claude Code added-folder prompt (#2210)

Claude Code 2.1.332 stops a builder launch at `Adding a new directory:
<copy>` (default `No, exit`) when the `--add-dir` run copy has no trust
record. The copy is its own repository, so trust on the stable
`paths.worktree_root` never covers it. In the 2.1.332 binary, the only
per-process setting that skips the prompt is `CLAUDE_CODE_SANDBOXED=1`;
`--settings` and `permissions.additionalDirectories` do not. The adapter
declares `role_env(wt)`, which returns that variable only when `role_argv`
adds a run copy by `--add-dir`. Local spawn and restart merge it into that
window's environment, never argv and never user-level config. Its side
effect, that the process treats every folder as trusted, is documented in
the tmux binding. The adapter's `PROMPTS` also gains `Adding a new
directory:` over `Enter to confirm · Esc to cancel`, so a window still
parked on it probes `ambiguous` and the watcher raises a `dialog` wake.
Remote launches start in the copy itself and are unchanged.

1. `test-harness-adapters.py`: `role_env` returns the variable for a run copy
   and nothing for a linked worktree; other adapters declare none.
2. `test-crew-spawn.py` and `test-crew-restart.py`: a Claude Code builder
   window carries `CLAUDE_CODE_SANDBOXED=1`, while Codex windows and linked
   reviewer worktrees do not.
3. `test-crew-status.py` and `test-crew-watch.py`: the captured
   `claude-add-dir` screen probes `ambiguous` and wakes as `dialog`.
4. The tmux binding's Confinement and dialog list, and the Claude Code
   adapter rows, name the setting and its side effect; `check-repo.py` passes.
