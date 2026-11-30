# Spec: Antigravity (agy) crew runtime

**Status: built (M66, [#2112](https://github.com/mw-ding/mdstack/issues/2112));
every member landed, and the closing slice S1
([#2121](https://github.com/mw-ding/mdstack/issues/2121)) ran the acceptance
ledger and the live smoke on `agy` 1.5.20.** Outcome, ledger summary and
lessons: [portable spec, M66 outcome](portable.md#m66-outcome-and-lessons);
the settled real-CLI facts: [§4](#4-open-facts-on-the-real-cli).
This spec was the opening slice S0 ([#2114](https://github.com/mw-ding/mdstack/issues/2114)).
It records the engine id, the auth mode, each member's settled design and
numbered acceptance criteria, the roles that may use the engine, the
real-CLI facts still to verify, and the order between members that share
code. Member statuses live in
[portable spec, M66](portable.md#m66-antigravity-agy-crew-runtime). Plan-ok:
[#2112 c7247418072](https://github.com/mw-ding/mdstack/issues/2112#issuecomment-7247418072)
([#985 c7247414500](https://github.com/mw-ding/mdstack/issues/985#issuecomment-7247414500)).

M66 adds the Google Antigravity CLI (`agy`) as a crew engine, so a reviewer
or researcher can run on Gemini 4 Neon beside Claude Code and Codex. The
design follows [harness adapters](../runtimes/harness-adapters.md): one
`harnesses/antigravity/adapter.py`, and no core edit that names the harness.
Target environment: N/A for every build member, which runs against a fake
`agy` CLI. The real CLI is exercised once, by the owner-shell live smoke at
S1.

This spec adds no merge-gate rule, marker field, label or validation
eligibility change, and it changes no default tier order. A member that finds
it needs one stops and gets its own approval.

## 1. Engine and auth

- **Engine id:** `antigravity`. **Executable:** `agy`. **Title:** `Antigravity`.
  The id names the product, not the binary, as `claude-code` does.
- **Auth mode:** option 3, the owner change on
  [#2112](https://github.com/mw-ding/mdstack/issues/2112#issuecomment-7251540416)
  ([#985 c7251540199](https://github.com/mw-ding/mdstack/issues/985#issuecomment-7251540199)),
  which supersedes option 2 on
  [#2113](https://github.com/mw-ding/mdstack/issues/2113#issuecomment-7247418445).
  Crew sessions on mbp2018 run the local `agy` on MD's Google AI Pro login,
  and the Gemini API key or Google Cloud pay-as-you-go path stays supported.
  Google's consumer-plan terms call wrapping `agy` in third-party agents
  unsupported and a possible cause of account suspension; running on the Pro
  login is MD's call.
- **Login check:** passes when `agy` reports either a signed-in Google (Pro)
  login or API-key or Cloud credentials, and names the active mode. It fails
  closed, with a message naming the cause, only when `agy` is not signed in,
  when the auth state cannot be read, or when the reported API-key or Cloud
  mode has a named variable unset.
- **Key source:** the profile names the environment variables by name only,
  in a new generic `[engines.env]` table: `antigravity = ["GEMINI_API_KEY"]`
  for the API key, or the Cloud variables U14 confirms. Values come only from
  the environment `mdstack up` or `mdstack spawn` runs in. This maps onto the
  existing secret rules in
  [harness adapters](../runtimes/harness-adapters.md#adapter-modules): like
  `GH_TOKEN`, a value never reaches argv (no `-e NAME=value`, no `--api-key`),
  a brief, a log, a status line, a pane capture or the repository. Like
  `slack_webhook_env` ([runtime options](../configuration/runtime-options.md)),
  the profile carries the name, never the value.
- **Billing:** the hard rules forbid routing a private repository to a
  free-credit provider ([roles.md](../roles.md#hard-rules)). The Gemini API
  free tier is one, and the adapter cannot tell a billed key from a free one.
  A billed key or Cloud project is therefore an owner prerequisite, shown by
  `mdstack doctor` as a human step, and the adapter sets no `CONTRIBUTOR_TIER`.

## 2. Roles and engine independence

- **Roles:** reviewer and researcher only, as an extra engine in their
  `[engines.roles]` orders. Builders, the synthesizer, role leads and the
  coordinator stay on Claude Code and Codex until a real-engine proof passes.
- **Enforcement:** the adapter declares `ROLES = ("reviewer", "researcher")`.
  Config validation refuses an `antigravity/<model>` entry in a tier order,
  in `fallback_engine`, in `engines.coordinator` or in another role's order,
  naming the allowed roles. The adapter declares no `coordinator_argv`, so it
  is not a coordinator choice.
- **Independence:** `antigravity` is an engine distinct from `claude-code`
  and `codex`. A reviewer on it satisfies the
  [reviewer engine rule](../roles.md#reviewer-engine-selection) for a round
  that Claude Code or Codex built, and the engine-disagreement re-check. The
  [actual builder engine](../roles.md#actual-builder-engine) rule is
  unchanged; no builder runs on `antigravity` in M66.
- **Defaults:** no shipped profile (`profiles/*.toml`) names `antigravity`.
  A crew opts in by adding it to its reviewer or researcher order after S1.

## 3. Members

Standard flavor, tier default. Sizes are changed lines excluding tests, a
planning range, not a limit. Each member keeps the repository rules: one PR,
a `changes/` fragment, `check-repo.py`, `check-changelog-pr.py` and the tests
named for each changed script ([AGENTS.md](../../AGENTS.md)). A member that
changes shared plumbing or a template also runs the dependent tests.

| ID | Issue | Design and named paths | Size | Depends on |
|---|---|---|---|---|
| G1 | #2115 | Adapter: launch, permissions, login, dialogs, foreground process, key forwarding. `harnesses/antigravity/adapter.py`, `crew-config.py`, `_shared.py` | 120–200 | #2114 |
| G2 | #2116 | Model and effort mapping, role restriction, unknown-model refusal. Adapter, `crew-config.py` | 40–90 | #2115 |
| G3 | #2117 | Wake, idle and busy detection, status writes. Adapter | 30–70 | #2115 |
| G4 | #2118 | Usage-limit, transient-error and session-usage readout. Adapter | 50–110 | #2115 |
| G5 | #2119 | Runtime docs. `harness-adapters.md`, `runtimes/README.md`, `tmux.md`, `profile.md`, `runtime-options.md`, `roles.md` | 60–120 | #2115–#2118 |
| G6 | #2120 | Fake `agy` CLI and end-to-end tests; opt-in live smoke script | 80–160 tests | #2115–#2118 |
| S1 | #2121 | Status sync, live smoke, acceptance ledger, M66 close | 60–120 | Every admitted member landed |

Fields below are the [module fields](../runtimes/harness-adapters.md#adapter-modules).
A value marked (U*n*) depends on an open fact in §4: the member ships it
with that mark in the adapter docstring and the docs, and S1 confirms,
corrects or downgrades it to a declared gap.

### G1: adapter (#2115)

Fields: `EXECUTABLE = "agy"`, `TITLE`, `ENGINE_RANK` after the existing
adapters, no `LAUNCH_RANK`; `LOGIN_STATUS` and `host_checks()`;
`PERMISSION`, `PERMISSION_REFUSAL`; `role_argv`; `PROMPTS`, `FATAL`;
`PROCESS` or `foreground_tty` if needed.

- **Launch:** `role_argv` returns
  `agy --model <model> --effort <effort> --add-dir <state-dir>/<owner>__<repo> --settings '{"trustedWorkspaces": ["<worktree>"]}' <mode-flags> -i <pointer>`
  (U10, U12, U13), in the assigned worktree, the brief by pointer only.
  `--settings` trusts the worktree for that session only and is never saved
  (U9, U11); `-i` carries the pointer, since `agy` refuses a positional
  prompt (#2150).
  No `coordinator_argv` and no `RESUME` (§2).
- **Permissions:** `bypass` maps to `--dangerously-skip-permissions` (U11).
  `auto` and `safe` are refused with a message naming bypass, as Pi, Cursor
  and Muse do. Mapping them to `--mode accept-edits` and `--sandbox` is a
  follow-up after the live proof shows those modes can write `$CREW_STATUS`.
  `--mode plan` is never used: a plan-mode run cannot write state.
- **Login:** `host_checks()` runs `agy --log-file <temp> models` (U7) and
  reads the auth method from that log, then
  passes on a Google (Pro) login or on the API-key or Cloud method, naming
  the mode. A signed-out `agy`, unreadable output, or an unset variable in
  the reported API-key or Cloud mode fails, naming the cause; neither the
  output nor a value is printed.
- **Key forwarding:** a generic `[engines.env]` table in `crew-config.py`
  (names only; any engine may use it, none is named in core). Spawn and
  restart hand each named variable to the role window without putting its
  value in any argv, and refuse to launch when one is unset.
- **Dialogs:** `PROMPTS` pairs for the first-run, workspace-trust and
  sign-in screens (U9), so a run waiting at one probes `ambiguous`; `FATAL`
  for `agy`'s fatal API error line (U4). No dialog is answered automatically.
- **Process:** `agy`, or the resolved executable's basename at spawn (U6). A
  generic `node` probes `ambiguous`.

ACs: (1) A unit test asserts the exact `role_argv` for one model and effort,
with the pointer last and no secret-looking argument. (2) `auto` and `safe`
are refused by `mdstack spawn` before a window opens, with the message.
(3) The login check passes on a fake reporting Pro login and on a fake
reporting API-key auth, and fails with a named cause on a signed-out fake,
on unreadable output and on an unset variable in API-key mode (negative
controls). (4) A spawn test with a sentinel
value in the named variable finds it in the window's environment and in no
recorded argv, brief, log or status line; with the variable unset, spawn
refuses. (5) Each `PROMPTS` fixture probes `ambiguous`, never `alive`.
(6) `crew-harness.py` discovers the adapter; no core module names
`antigravity` or `agy`.

### G2: model and effort mapping (#2116)

- **Form:** `--model <base model>` plus `--effort <effort>`, where the order
  names the base model, `antigravity/gemini-4-neon`. #2112 lists both
  `--effort` and effort-suffixed ids; `--effort` keeps one model id per
  order entry, as Claude Code and Codex do (U10).
- **Efforts:** the profile's `low`, `medium` and `high` pass through
  unchanged; `agy`'s extra `xhigh` is not reachable from the profile in M66.
- **Models:** the adapter declares `MODELS = ("gemini-4-neon",)`. Config
  validation refuses an unknown model, or an effort-suffixed id such as
  `gemini-4-neon-xhigh`, naming the known models.
- **Role restriction:** the `ROLES` check of §2.
- **Choices:** engine choices, `fallback_engine` candidates and pack
  capabilities come from the adapter through `crew-harness.py`, with no core
  edit that names the harness.

ACs: (1) A role order `antigravity/gemini-4-neon` at each tier yields
`--model gemini-4-neon --effort <tier effort>`. (2) An unknown model and a
suffixed id are refused at validation, with the known models in the message.
(3) An `antigravity` entry in a tier order, `fallback_engine`,
`engines.coordinator` or the builder or synthesizer order is refused; in the
reviewer and researcher orders it is accepted. (4) Reviewer selection treats
`antigravity` as distinct from `claude-code` and `codex`: a test with a
Claude Code builder and an order starting `antigravity/…` picks it, and with
an `antigravity` builder record it is skipped.

### G3: wake, idle and status (#2117)

- **Wake:** a typed `inbox: <msg-id>` line plus Enter starts a turn in an
  idle role session; the watcher's typed wake covers the rest. No turn-end
  guard and no `coordinator_setup`: no coordinator runs on `agy`.
- **Idle:** the tmux activity heuristic every adapter uses (`agy` in the
  foreground and no output for `--idle` seconds), plus `COMPOSER` (U1) and
  `BUSY` (U2) so `mdstack send` confirms a nudge and `mdstack upgrade` waits
  out a busy pane.
- **Status:** under bypass with `--add-dir` (U12) the run writes its status
  file and acks inbox ids as other roles do; no adapter field is needed.

ACs: (1) A recorded idle-pane fixture takes a typed wake and `mdstack send`
confirms it by the composer. (2) A busy fixture is read busy across
repeated captures, and `mdstack upgrade` waits it out. (3) A pane with
neither glyph keeps the activity heuristic (negative control). (4) A fake
run writes `ack`, heartbeat and `done:` lines that `mdstack status` reads.

### G4: usage and quota (#2118)

- **`QUOTA`:** `agy`'s own usage-limit line (U3), anchored at the line
  start as the Codex line is: under the Pro login, its 5-hour limit and
  weekly cap, shared across the family group; under the API key or Cloud
  mode, the daily quota or spend cap `agy` reports at once instead of
  retrying. The run probes `quota` and `mdstack restart` relaunches it once
  on the next eligible engine in its role's order (#631).
- **`TRANSIENT`:** the retried 429 or 5xx line and the retry countdown
  (U4), anchored so tool output, file names, diffs and quoted text never
  match. A provider `RESOURCE_EXHAUSTED` that `agy` retries is transient,
  not quota.
- **`usage(directory, start)`:** undeclared, so `run-usage.py` prints
  `tokens n/a`. On `agy` 1.5.19 (U5, read on mbp2018 for #2118) an
  interactive session writes no token log: its text log carries no counts,
  and its conversation store is SQLite with protobuf blobs that have no
  published schema. The interactive `/usage` command is not driven: typing
  into a role pane competes with its turn. A reader waits for a documented,
  machine-readable source.
- **`TRANSPORT`:** not declared in M66 (a gap, as for Claude Code).

ACs: (1) Recorded quota and transient pane fixtures match; tool output,
a diff and quoted text carrying the same words do not (negative controls).
(2) A quota fixture probes `quota` and a restart test moves the run once to
the next engine in its order. (3) A recorded log fixture yields the totals;
an empty or missing log yields `None` and `tokens n/a`.

**Build note (#2118):** the pane fixtures are composed from strings in the
`agy` 1.5.19 binary until S1 records them live. With no token log (U5),
`usage` is undeclared as above: every `antigravity` run prints
`tokens n/a`, AC (3)'s second half, and its log fixture half waits for a
readable source.

### G5: docs (#2119)

An Antigravity section in
[harness adapters](../runtimes/harness-adapters.md) with every field filled
or declared as a gap, (U*n*) values marked unverified as
[tmux.md](../runtimes/tmux.md) does; the engine in the
[support table](../runtimes/README.md#support), the tmux contract gaps, the
`[engines]` keys in [profile.md](../profile.md) (engine list, `[engines.env]`,
the role restriction) and the reviewer table in
[roles.md](../roles.md#reviewer-engine-selection), with a non-interactive
`agy -p` row naming the variable, never a value. Auth setup states the
consumer-terms risk plainly, the billing prerequisite, and shows no command
that prints a key. `mdstack doctor` rows and their fixes are listed.

ACs: (1) `check-repo.py` passes, docs index included. (2) Every adapter
field has a value or a gap line. (3) No doc example contains a key value or
a command that echoes one.

### G6: end-to-end (#2120)

A fake `agy` under `dev/tests` renders the composer, busy text, each dialog,
the quota and transient lines, reports API-key or consumer auth on request
and writes a session log. Tests drive `mdstack spawn`, `watch`, `send`,
`status`, `restart` (quota fallback) and `doctor` against it, plus render
parity fixtures for a reviewer brief on `antigravity`. An opt-in live smoke
script, skipped unless a named environment flag is set, runs one reviewer
turn on the real `agy`; it is never run in CI.

ACs: (1) The e2e tests pass under `scripts/run-tests.py` with no real `agy`
on `PATH`. (2) The live smoke is skipped by default and in CI. (3) A
consumer-auth fake makes `doctor` and `up` refuse (negative control).

### Order between members

- **G1 first.** It creates the adapter module, its test file and the
  `[engines.env]` key the others build on.
- **G2, G3 and G4 in parallel.** All three edit `adapter.py` and its test
  file, in disjoint fields; G2 also edits `crew-config.py` validation, which
  G1 touched first. The member landing second merges up and its builder
  resolves any conflict; a published branch is never rebased or
  force-pushed.
- **G5 and G6 after G2–G4.** They document and exercise the final field
  values; G6's fake renders exactly the fixtures G3 and G4 recorded.
- **S1 last.**

## 4. Open facts on the real CLI

Not verified: `agy` is not installed on the build hosts. The CLI surface is
from `agy --help` (1.5.19) as reported on #2112. G1–G4 ship the values
below marked unverified; the S1 live smoke confirms or corrects each, and a
value it cannot confirm becomes a declared gap.

| ID | Fact | Needed by |
|---|---|---|
| U1 | Idle composer glyph | G3 `COMPOSER` |
| U2 | Mid-turn busy text | G3 `BUSY` |
| U3 | Usage-limit line text under an API key and under Cloud billing | G4 `QUOTA` |
| U4 | Retried 429/5xx line and fatal API error line | G4 `TRANSIENT`, G1 `FATAL` |
| U5 | Session log location, format and token fields | G4 `usage` |
| U6 | Foreground process name (native binary or a Node launcher) | G1 `PROCESS` |
| U7 | Read-only auth status command and how it names the auth method | G1 login check |
| U8 | Whether a set API key or Cloud variable overrides a stored consumer login | G1 login check |
| U9 | First-run, workspace-trust and sign-in screen text | G1 `PROMPTS` |
| U10 | `agy models` ids for Gemini 4 Neon and whether `--effort` applies to them | G1, G2 |
| U11 | Whether `--dangerously-skip-permissions` also skips workspace trust | G1 `PERMISSION` |
| U12 | Whether `--add-dir` grants write access to the state directory | G1, G3 |
| U13 | Whether an interactive launch takes a positional prompt | G1 launch |
| U14 | The Cloud pay-as-you-go variables `agy` reads | G1 key source |

**Checked on `agy` 1.5.20 (#2150).** Read on mbp2018 on MD's Pro login,
after the G6 live smoke ([#2149](https://github.com/mw-ding/mdstack/pull/2149))
found the shipped launch line refused. The rest stay unverified.

| ID | Verified value |
|---|---|
| U1 | The idle composer row is `>` and a space, then its placeholder (`> Auto mode: …`), between two rules, above a `? for shortcuts` footer. `COMPOSER = ">"` |
| U2 | Mid-turn, the footer opens with `esc to cancel`, and the mode follows after a run of spaces. `BUSY` matches that footer only |
| U6 | `pane_current_command` is `agy` |
| U7 | No auth subcommand: `agy auth status` exits 2. `agy models` exits 0 signed in. Signed out, it prints `Please sign in to view available models` and exits 1. Under `--log-file <path>`, given before the subcommand, its log names the method: `authMethod=consumer` on the Pro login. The check reads only the method, never the e-mail on the same line |
| U8 | `GEMINI_API_KEY`, `GOOGLE_API_KEY` or `GOOGLE_CLOUD_PROJECT` set alone does not sign in a signed-out `agy`. With a stored Pro login, the login still wins (`authMethod=consumer`). So the API-key and Cloud method names in the log stay unverified (U14) |
| U9 | Trust screen: `Do you trust the contents of this project?`, then `> Yes, I trust this folder` / `No, exit`, `↑/↓ Navigate · enter Confirm`, and the bare mode footer last. A trusted folder is an exact path, not a parent's subtree |
| U10 | `--model gemini-4-neon --effort <effort>` is accepted (banner `Gemini 4 Neon (Low)`). `agy models` lists only suffixed ids (`gemini-4-neon-low` … `-xhigh`). G2's form stays |
| U11 | `--dangerously-skip-permissions` does not skip the trust screen. A session-only `--settings '{"trustedWorkspaces": ["<dir>"]}'` does, and is not written to `settings.json`. The footer still reads `auto` |
| U12 | Under `--dangerously-skip-permissions`, a run launched with `--add-dir <state>` appends to `$CREW_STATUS` there (live smoke on #2150: `heartbeat`, `ack` and `done:` lines) |
| U13 | A positional prompt exits 2 (`Prompts are read only from -p/--print, -i/--prompt-interactive, or stdin`). `-i '<prompt>'` starts an interactive turn and keeps the session |

**Settled at S1 (#2121).** The live smoke ran on mbp2018 on MD's Pro login,
on `agy` 1.5.20, through `mdstack spawn`, `send` and `status` on real tmux:
the launch line started a turn, the run wrote its heartbeat, one typed wake
was acked by the composer, the run wrote `ack` and `done:`, `mdstack status`
read `alive`, and the usage line printed `tokens n/a`. Each open fact closes
as below. A gap keeps the value the member shipped, marked unverified in the
adapter docstring and [harness adapters](../runtimes/harness-adapters.md#antigravity-antigravity).

| ID | Outcome | Basis |
|---|---|---|
| U1 | verified | #2150; S1 smoke: `mdstack send` confirmed the wake by the `>` composer |
| U2 | verified | #2150; S1 smoke pane shows the `esc to cancel` footer mid-turn |
| U3 | gap | No usage limit was hit; `QUOTA` keeps the 1.5.19 binary strings |
| U4 | gap | No retried or fatal API error was seen; `TRANSIENT` and `FATAL` keep the binary strings |
| U5 | gap | No token log on 1.5.19 or 1.5.20; `usage` stays undeclared and the S1 smoke printed `tokens n/a` |
| U6 | verified | #2150: `pane_current_command` is `agy` |
| U7 | corrected | #2150: no auth subcommand; `agy --log-file <temp> models` and its `authMethod` |
| U8 | verified | #2150: a set variable neither signs in nor overrides a stored Pro login |
| U9 | corrected, partly a gap | Trust screen text corrected (#2150); the welcome and sign-in screens were not seen and keep the binary strings |
| U10 | verified | #2150 and the S1 smoke banner `Gemini 4 Neon (Medium)` |
| U11 | corrected | #2150: the flag does not skip trust; the session-only `--settings` does |
| U12 | verified | #2150; S1 smoke: `heartbeat`, `ack` and `done:` written under `--add-dir` |
| U13 | corrected | #2150: `-i <pointer>`; S1 smoke started its turn from it |
| U14 | gap | Not run under an API key or Cloud project; the method names and variables stay unverified |

## 5. Closing slice

S1 records each member's PR and status in the portable-spec M66 table and
runs every member AC's named test at the final SHA, listing command, result
and SHA in an acceptance ledger on #2121. It runs the G6 live smoke as an
owner-shell proof and records U1–U14 as verified, corrected or a gap. A
member not landed is `dropped` with a recorded reason, never silently
deferred.

**Owner prerequisites (S1 only):** `agy` installed on the crew host
(mengwei-mac), and either a Gemini API key on a billed project or a Google
Cloud project with billing and local credentials, exported under the names
in `[engines.env]` in the environment the crew starts from. Under option 3
(§1) S1 met them with `agy` on mbp2018 on MD's Pro login; the API-key and
Cloud modes were not run (U14).

## 6. Not in M66

The `auto` and `safe` permission modes, `antigravity` builders, leads,
synthesizer or coordinator, the `xhigh` effort, a `TRANSPORT` line, a
code-review skill, `mdstack bootstrap --harness antigravity`, and any
default tier order change.
