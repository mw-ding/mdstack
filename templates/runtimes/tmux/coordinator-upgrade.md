# Coordinator upgrade procedure: <owner>/<repo> (tmux)

Read on an `upgrade-available`, `upgrade-done` or `upgrade-failed` wake
record; each record's `read` names this file. The entry brief's ownership,
signing, body-file and report rules apply. Binding:
`<mdstack>/docs/runtimes/tmux.md`, Live upgrade at a quiet point.

- `upgrade-available` (`from`, `to`, `mode`, `breaking`): report once in owner
  chat and post once on the control item. Never apply a `breaking=yes`
  release under any mode; post an owner ask instead (owner profile: ask
  before Breaking). `mode=notify` never upgrades. With `mode=apply` and
  `breaking=no`, run
  `$CREW_BIN upgrade --version vX.Y.Z --yes --detach --project "$CREW_PROJECT"`
  (`vX.Y.Z` is the record's `to`) and come back on the new brief after the reload.
- `upgrade-done`: record `from` and `to` on the control item.
- `upgrade-failed`: escalate once to the owner with the record's `problem`,
  `install` and `log`.
