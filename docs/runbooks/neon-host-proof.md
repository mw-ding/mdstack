# Neon-first host proof

Owner-run runbook for M72 slice 5 ([#2276](https://github.com/mw-ding/mdstack/issues/2276)):
the dated proof, on the primary (mini) and the role host (MBP), that every
configured role selects Neon (Antigravity) and then Codex, with no Claude,
that placement holds, and that a forced remote completion passes
independent review and lands on the primary. The prerequisites are the
owner's ([spec §5](../specs/antigravity.md#5-observed-environment-and-owner-prerequisites)):
the matching baseline upgrade ([#2201](https://github.com/mw-ding/mdstack/issues/2201)),
`agy` install and login, and the device runs. The crew cannot do them.

Use the copy of this runbook in the release both hosts run (v8.8.0 or
later). Run every step from a plain terminal, outside tmux. The helper
`harnesses/antigravity/host-proof.py` comes with the bundle: on the primary it is
`<state>/mdstack/harnesses/antigravity/host-proof.py`, and on the role host it is
`<root>/toolkit/mdstack-<version>/harnesses/antigravity/host-proof.py`. Below, it is
written as `proof`. The helper only reads. It runs no login, logout or
credential command, never prints command output that could carry an
account, and masks secrets, e-mail addresses and home user names in all it
prints.

## Steps

1. **Record the rollback point.** On the primary, copy the profile you will
   change (for example `cp config.toml config.toml.pre-neon`) and keep the
   output of `core/crew-config.py resolve --project <profile> | grep '^engines\.'`.
   This is the policy to restore. It is Codex-only today.
2. **Preflight the role host.** On the MBP:

   ```sh
   proof preflight --expect v8.8.0
   ```

   It refuses at the first problem and names the fix:
   a bundle version other than `--expect`, `agy` missing from `PATH`, or
   `agy` not signed in. Fix the named problem and rerun. On success it
   prints the dated facts table (`FACT | VALUE | COMMAND`): UTC date,
   model, OS, arch, mdstack, `agy` and `codex` versions, both login states
   and whether `claude` is on `PATH`, each with the command that showed it.
3. **Preflight the primary.** On the mini:

   ```sh
   proof preflight --expect v8.8.0 --role-host <mbp-alias> --project <profile>
   ```

   It runs the same local checks, then `mdstack host check <mbp-alias>`. It
   refuses if the host is unreachable, if its toolkit pin fails (a version
   mismatch: upgrade it per #2201, then `mdstack host prepare`), or if any
   other row leaves it not ready. Then it prints the mini's facts table.
4. **Apply the target policy.** In the primary profile set
   `engines.coordinator = "antigravity"`, `engines.fallback_engine = "codex"`
   and each tier order (`trivial`, `default`, `deep`) and each configured
   `engines.roles.<role>.order` to
   `["antigravity/gemini-4-neon", "codex/gpt-6.1-sol"]`
   ([spec §2](../specs/antigravity.md#2-selection-and-compatibility-contract)).
   Leads keep the default tier order. Take the `claude` directory off `PATH`
   in the shell that runs the crew. Then check the policy:

   ```sh
   proof selection --project <profile>
   ```

   It prints one `ok` row per order, or refuses and names every key that
   is not Neon then Codex, and refuses while a `claude` executable is on
   `PATH`.
5. **Run all roles.** Restart the crew (`mdstack down`, then `mdstack up`)
   in that shell. Check that the coordinator, the leads and a builder,
   reviewer, synthesizer and researcher run start on Antigravity, or on
   Codex after a Neon refusal or quota stop. Use `mdstack status` and each
   run record's `engine`, `host` and `placement` fields. Placement keeps
   its current rules: only builders and reviewers go to a role host.
6. **Force one remote completion.** Pick a small ready item and place its
   builder on the MBP:

   ```sh
   mdstack spawn builder --issue <n> --host <mbp-alias> --reason "M72 slice 5 forced remote proof (#2276)" --project <profile>
   ```

   Follow it until its PR opens and its status line and acks reach the
   primary. Its reviewer must run on an engine other than every engine the
   builder used. With Neon and Codex both used, it waits or uses the
   recorded diversity waiver, never Claude
   ([spec §2.6](../specs/antigravity.md#2-selection-and-compatibility-contract)).
   The synthesizer then lands the PR on the primary under the normal gates.
7. **Capture redacted evidence.** Pass every capture through the helper
   before posting it, for example
   `mdstack status | proof redact > status.txt`, or `proof redact raw.txt`.
   Post on #2276, dated: both facts tables, the selection output, the run
   records' engine and host fields, the remote PR, review and land links.
   Never post raw pane text, auth output or config files.
8. **Roll back.** Restore the profile from step 1, check it with
   `core/crew-config.py resolve --project <profile>`, and restart the crew
   so new launches use the restored policy. Let running Neon sessions
   finish, or restart them through the normal lifecycle. Keep worktrees,
   claims, inbox IDs and receipts. Never downgrade a host's forced command
   to roll back
   ([spec §7](../specs/antigravity.md#7-rollback-and-settled-decisions)).
   Put `claude` back on `PATH` if you use it elsewhere.

## Exit codes

`proof` exits 0 on a pass, 3 on a refusal (one `refuse:` line, then one
`fix:` line) and 2 on bad usage.
