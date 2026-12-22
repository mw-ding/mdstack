# Spec: all-role Antigravity and shared host engine policy

**Status: design (M72, #2271); opening slice #2272.** This document is
documentation only. Implementation and host proof remain pending in the table
below. It extends [M66](agy-runtime.md), whose reviewer/researcher support is
already built; it does not retroactively broaden that milestone's claims.

Authority: the [approved M72 plan](https://github.com/mw-ding/mdstack/issues/2271#issuecomment-7878511935).
Target: `antigravity/gemini-4-neon` first, Codex second, with no Claude Code
dependency. Keep current host placement, authorization, independent review,
local logins and landing gates. Pilot #10 and site #9 stay held. This spec
grants no device execution, release, sensitive-path override or new remote
role privilege.

## 1. Current behavior and gaps

Source audit at `7b4d06a54265df86880f0035b13dcb14cc1e9b62`:

| Area | Current behavior | M72 gap |
|---|---|---|
| Worker selection | `spawn.py:engine_order` uses `engines.roles.<role>.order` when present, otherwise the selected tier's order; tier still supplies effort. Local selection filters missing executables; reviewer selection excludes every actual builder engine. With a host inventory, placement checks declared host engines | All-role Neon-first orders are currently invalid; independence may exhaust the two-engine order |
| Coordinator | `_shared.py:coordinator_harness` calls the selected adapter's `coordinator_argv`; `engines.coordinator` is a separate engine selector, with no tier model/effort arguments in that adapter contract | Antigravity has no coordinator launcher, setup or resume verb |
| Leads | `lead.py:launch` uses the default tier via `pick_engine`, without a worker role override; fallback also uses that tier | All-role means builder, reviewer, synthesizer and dispatcher leads as well as worker sessions; leads do not inherit their workers' override |
| Validation | `core/crew-config.py:engine_refusal` reads adapter `MODELS` and `ROLES`. Antigravity permits only reviewer/researcher role orders, only `gemini-4-neon`; tier orders, other roles and `fallback_engine` fail. Coordinator choices require a coordinator adapter | Broaden capability declarations and validation together, retaining invalid-model and permission refusals |
| Fallback setting | `engines.fallback_engine` is validated, rendered into briefs and included in doctor/up checks. Worker quota restart actually chooses from the role/tier order | Do not describe this engine-only setting as a second model order or an automatic quota override |
| Adapter | `harnesses/antigravity/adapter.py` launches `agy --model <model> --effort <effort> --add-dir <state> --settings <session trust> <flags> -i <pointer>`; bypass only | All-role lifecycle and coordinator wake/restart proof are missing; auto/safe remain refused |
| Quota | Adapter quota/transient patterns feed generic probing. `_quota.py`, `watch.py`, `restart.py` and `lead.py` persist resets, filter exhausted engines, retain work and resume leads | Antigravity quota/error strings came from binary strings, not a live quota event; coordinator and remote recovery need explicit coverage |
| Remote launch | Primary selection sends engine/model/effort, permission mode, brief, verdict files, identity and ownership inputs through `_remote.py:spawn`. `crew-remote.py:spawn` launches that tuple on the role host | Selected launch values already travel; copying an entire primary config is unnecessary |
| Remote config | `ownership_profile` creates a host-local `CREW_PROJECT` with ownership inputs and host-local paths, validated before install. It carries no engine policy; other keys resolve from host defaults | A remote CLI resolving that project can see different orders/fallback than the primary; launch-tuple delivery alone does not prove policy agreement |
| Credentials | Remote transport uses the hardened forced-command protocol. Engine logins are checked in the host runner's account; the ownership subset excludes credentials | Shared policy must never become credential distribution |

The current placement function permits remote builders and reviewers only.
Coordinator, researcher, synthesizer and leads remain on the primary. Its
candidate host, capability, readiness, capacity and override rules remain
authoritative; an engine policy cannot make an unready host ready.

M66 live facts apply only to the recorded `agy` 1.5.20 smoke on mbp2018:
interactive `-i`, exact workspace trust, state-directory writes, composer
`>` and busy footer were verified. Welcome/sign-in, fatal/retry/quota text,
API-key/Cloud auth methods and token accounting remain declared gaps
([M66 facts](agy-runtime.md#4-open-facts-on-the-real-cli)). No machine-readable
usage reader exists: retain `tokens n/a`, never infer counts. No Antigravity
transport-error classifier or native conversation-resume support is claimed.

## 2. Selection and compatibility contract

1. Resolve existing config layers on the primary, preserving per-key
   provenance and repo overrides of team policy. For a worker, an explicit
   role order replaces the tier order completely; the tier supplies effort.
   Leads keep the default tier order. Do not add new role-override keys for
   leads as part of this milestone.
2. The target profile puts Neon then `codex/gpt-6.1-sol` in each tier and
   configured worker role order, chooses `antigravity` for the coordinator
   and `codex` for `fallback_engine`. This is an opt-in operational profile,
   not a rewrite of shipped defaults. Validation must also accept
   `fallback_engine = "antigravity"` after capability support lands, though
   that is not the target's fallback choice.
3. Add an Antigravity coordinator launcher using `gemini-4-neon` and the
   default tier effort; its existing engine-only selector stays compatible.
   Fresh launch and typed wake are required. If native resume remains
   unsupported, reject non-fresh resume explicitly and reconstruct work
   from durable inbox/status records; never pretend to restore a conversation.
4. Filter orders through existing engine availability, host capability,
   quota, permission/confinement, billing and reviewer-independence rules.
   Engine fallback never changes host authorization, role scope, head or
   ownership. Preserve placement's existing engine/host ordering: an unready
   host does not authorize a silent placement-policy rewrite.
5. Quota fallback walks the effective role/tier order, skipping exhausted or
   ineligible engines. `fallback_engine` remains the declared engine fallback
   for the brief/control path; it neither prepends to nor bypasses that order.
   A selected fallback must have an eligible model in the applicable order;
   otherwise report no eligible route. A coordinator recovering to Codex uses
   the established coordinator launch contract, without inventing model flags.
6. Keep the reviewer independent of every actual builder engine. With Neon
   and Codex both used by the builder, no independent engine may remain:
   wait or use the existing recorded diversity-waiver path, never silently
   choose the same engine or introduce a Claude dependency.
7. Accept all existing supported roles, tiers and orders under the expanded
   capability declaration. Reject unknown roles/models, suffixed Neon model
   ids, invalid effort, unsupported permission/resume modes and unavailable
   combinations before launch. Adapter discovery remains generic; no core
   harness-name special case. Existing profiles and older run records retain
   their current semantics, including records without new policy metadata.

## 3. Quota and durable recovery

Reuse the Codex recovery machinery, with adapter-specific recognition. A
genuine harness stop line transitions `running → quota-wait`; incidental
tool output, quotations, diff text, retrying 429/5xx and fatal/policy errors
must not trigger quota fallback. Fatal/policy stops retain their existing
handling; switching engines is not a way around them.

| State/event | Required result |
|---|---|
| Genuine quota with reset | Persist detection, account/engine, reset and execution identity; exclude that account until reset; try the next eligible engine once |
| No readable reset | Preserve the existing 15-minute first probe, doubling backoff and five-hour unknown-reset bound in `_quota.py`; do not invent a provider reset |
| Other sessions share the exhausted account | Mark them consistently within the existing account scope; do not broaden a local account assumption across independent host logins |
| No eligible fallback | Durable wait/escalation with the exhaustion reason and next retry/reset; no restart loop, new claim or duplicate task |
| Reset or retry due | Resume once from the persisted pending work, respecting current head, holds, ownership and readiness |
| Watcher, coordinator, lead or runner restarts | Reload quota and pending-delivery records, retain retry timing and suppress duplicate fallback/resume events |

Worker recovery preserves worktree (including dirty work), head, claim,
inbox, acknowledgements and completed work; an execution generation may
change as the current runtime requires. Leads/coordinator keep their durable
inbox and status. Deliver unfinished work by stable message ID, with existing
ack/done receipts; restart after receipt loss must not execute completed
work again. Tests must include the interruption between delivery and receipt,
not just an ordinary restart after success.

Remote stops must feed the same decision on the primary using redacted,
typed quota/reset information; account exhaustion is scoped to the actual
host/login boundary. Do not copy raw pane text or propagate one host's local
login state as another host's quota. Slice 3 must establish the local path;
slices 4–5 cover the remote path and its compatibility constraints.

## 4. Shared engine policy across hosts

Choose primary resolution, reusing the working launch-tuple transport. Slice
4 first traces fresh spawn, retained restart, clean respawn and remote
`CREW_PROJECT` reads end to end. It must demonstrate which consumers need the
effective policy before adding transport fields. A second independently
maintained remote engine config is not the authority.

Carry a validated, versioned, non-secret engine-policy subset with the
existing request when needed for host-local CLI resolution: coordinator
engine, tier orders/efforts, role orders, fallback engine and configured
environment-variable names. Include policy revision and source-layer
provenance. Install atomically beside the host-local ownership profile;
keep host paths, identity checks, capabilities, local logins and authorization
separate. The remote project must resolve the same effective engine keys as
the primary for that request. No primary paths or credential values travel.

Before launch/relaunch compare the requested tuple, resolved policy revision
and host adapter/version/capabilities. Refuse unsupported schema, mismatched
tuple or stale policy instead of silently using host defaults. An older
host without this contract is incompatible for M72 policy execution; preserve
the existing version/readiness refusal. Ordinary existing profiles without
the feature keep their established transport behavior. A disconnected host
cannot receive a new policy or be re-placed just to evade the refusal.

Running sessions retain the policy revision recorded at launch. New spawn
and restart re-resolve primary policy; a revision change is explicit in the
run record and refreshes the host-local subset before execution. Do not
rewrite the engine identity of an already running session. Restart must
retain completed-work receipts across a policy change.

Drift diagnostics report host alias, role, tier, expected/observed policy
revision, differing key names, engine/model/effort, provenance and a concise
refusal reason. Allowlist those fields: omit raw config, environment values,
auth output, account identifiers, private paths and pane captures. Environment
names may travel; each host obtains their values locally. A missing local
login or required variable is an actionable readiness failure, never a
request to copy credentials from the primary.

## 5. Observed environment and owner prerequisites

Snapshot: 2026-12-19 PT, from the primary's resolved team/repo config, this
builder's run record and the dated tracker preflight; no device command was
run for this spec. Declared capability is not installation/login proof.

| Fact | Observed basis | Readiness |
|---|---|---|
| Primary mini | Config declares macOS/arm64 and Claude Code, Codex, Antigravity capabilities; this build runs on Codex, deep/high | Exact OS version, current `agy` build/login and all-role Neon execution still need dated slice-5 evidence |
| Effective engine policy | Coordinator, all tiers, builder and synthesizer use Codex; reviewer/researcher orders are Neon then Codex; fallback Codex, permission bypass, least-loaded placement | Snapshot only; target policy is not applied by #2272 |
| MBP | Config declares macOS/x86_64, builder/reviewer roles, three engine capabilities; historical M66 smoke used `agy` 1.5.20 | Blocked: current OS, CLI versions, local login/auth, quotas, runner and mirror readiness are unverified |
| Version preflight | [Dec 19 record](https://github.com/mw-ding/mdstack/issues/2201#issuecomment-7878513166): primary v8.7.0 refused remote v8.6.0 | Blocked until owner-local baseline upgrade and dated matching-version check; M72 proof additionally needs matching M72 builds |
| Placement | Config affinity lists MBP then mini; this builder's run records `mbp2018: not ready` and mini placement | Preserve the inventory and current mode; no remote execution inferred |

The owner performs any required local install/login and the restricted-host
upgrade in #2201; the crew key cannot change its forced command or restart
launchd. Phase 3 is already authorized in that record, subject to readiness.
Do not ask again merely to run an authorized ready phase. After the v8.7.0
baseline matches, obtain dated matching M72 source/build identifiers before
the M72 proof. Use approved local login or locally supplied billed API/Cloud
credentials; M66's API/Cloud gaps remain until separately demonstrated. No
install, login, paid credential change or device run occurs in slice 1.
The owner runs these steps with the
[Neon-first host proof runbook](../runbooks/neon-host-proof.md) and its
`harnesses/antigravity/host-proof.py` helper (#2309).

## 6. Members, acceptance and status strategy

Every implementation slice waits for slice 1 to merge. Status cells describe
source delivery separately from rollout/proof; no row becomes done from a
design statement. All existing holds remain in force.

| Slice | Issue | Deliverable and acceptance | Depends on | Status |
|---|---|---|---|---|
| 1 | #2272 | This spec: current audit, precedence, quota, shared policy, environment blockers, rollback and test/status plan | Approved #2271 plan | in review when PR opens |
| 2 | #2273 | All-role adapter and validation; coordinator, workers and leads launch, wake, ack and restart without Claude; invalid combinations refuse | #2272 merged | pending |
| 3 | #2274 | Codex-equivalent quota recognition, resets, fallback, exhaustion and durable recovery with exactly-once work delivery | #2273 | pending |
| 4 | #2275 | Audit and reuse primary-to-host transport; effective policy agreement, override precedence, compatibility, drift and redacted refusal tests | #2272 merged | pending |
| 5 | #2276 | Dated local/remote Neon-first proof and forced remote completion through independent review and primary landing; redacted evidence/rollback, with #2201 baseline/Phase 3 tracked there | #2273–#2275 and platform readiness | blocked on prerequisites |
| 6 | #2277 | Acceptance ledger, operational docs, settled questions, lessons, issue reconciliation and status sync | #2272–#2276 | pending |

Minimum test matrix (use the named existing suites through
`scripts/run-tests.py`; extend them or name a focused new suite in the slice):

| Slice | Positive and negative coverage | Existing suites to extend |
|---|---|---|
| 2 | Every role/lead, three tier efforts, role override vs tier, coordinator fresh/restart/wake, Antigravity fallback setting, existing roles and Codex fallback with Claude executable absent; unknown/suffixed model, invalid role/mode/resume fail before launch | `test-crew-antigravity.py`, `test-harness-adapters.py`, `test-agy-e2e.py`, `test-crew-config.py`, `test-crew-spawn.py`, `test-crew-send.py`, `test-crew-up.py`, `test-crew-lead.py`, `test-crew-restart.py` |
| 3 | Genuine quota vs quoted/diff/tool text, transient/fatal distinction, explicit/unknown reset and timezone, Neon→Codex, all engines exhausted, account isolation, persistent recovery and delivery/receipt interruption replay | `test-crew-quota.py`, `test-crew-watch.py`, `test-crew-restart.py`, `test-crew-lead.py`, Antigravity suites |
| 4 | Team/repo and role/tier overrides agree locally/remotely; fresh and retained runs; stale revision, unavailable engine, capability/schema/build mismatch, outage, rollback; sentinel secrets absent from transport and diagnostics | `test-crew-config.py`, `test-crew-remote.py`, `test-crew-placement.py`, `test-crew-spawn.py`, `test-crew-restart.py` |
| 5 | Real versions/auth and effective policy on both machines; all configured roles on authorized hosts, forced remote builder completion, status/ack, review independence and primary landing, no Claude; negative readiness and drift refusal | Dated CLI captures on #2276 and #2201; fakes alone cannot satisfy this row |
| 6 | Each member AC links to its landed PR/head and evidence or an explicit unresolved blocker; source, released version and deployed host status distinguished | `check-repo.py`, changelog guard and applicable documentation checks |

Each slice also follows [repository check selection](../../AGENTS.md): guards
always, full local test set for shared plumbing, render/parity/bootstrap tests
for templates/fixtures; PR CI runs the full suite. New or changed guards need
captured fail-then-pass shipped-entry-point proof. Slice 1 has docs-only N/A
runtime evidence, and cannot satisfy slice 5 by inspection.

Slice 6 updates this table, README Status and affected runtime/binding
headers only as supported by evidence, and reconciles landed/superseded
issues. It records lessons and unresolved CLI gaps. Do not close M72 with
an unfinished member or silently defer blocked MBP proof. Update published
branches with the backend's declared merge strategy (merge-up for this
project), never rebase or force-push a shared branch.

## 7. Rollback and settled decisions

Rollback restores the previously recorded primary engine policy (Codex-only
is the current operational baseline), validates/resolves it and refreshes the
host-local policy subset for subsequent launches. Stop admitting new Neon
runs while draining or explicitly recovering existing ones through the
normal lifecycle. Preserve worktrees, claims, inbox IDs, receipts, quota
records and actual-engine attribution. Never restart completed work. An
unready/incompatible host stays unavailable; rollback does not downgrade its
forced command or bypass version checks. Software rollback uses a known
compatible installed build on both ends, with owner-local host steps where
required; do not mix a new policy envelope with an older runner.

Decisions settled here: all-role capability includes leads and coordinator;
worker role overrides replace tier orders but not effort; leads retain the
default tier; primary resolution reuses launch transport and adds only the
needed non-secret policy subset; local auth and placement stay local to
their existing authority. No new permission modes, native resume, token
reader, remote role privilege or Claude requirement is introduced.

Open facts, not permission to guess: current MBP platform/login/build
readiness (#2201/#2276), live quota/reset/error strings (#2274/#2276), and
end-to-end remote policy consumer needs (#2275 audit). Record each as
verified, corrected or still blocked/gapped with dated evidence at closeout.
