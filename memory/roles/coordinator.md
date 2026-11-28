# Core memory: coordinator

Reviewed PRs only (`docs/memory.md`).

- Relayed owner decisions: verify, sign if unsigned, apply (#985 c6763466693).
- Pre-dispatch: sign `pass=flavor`, else `thorough` (#1430, #1432); `cmd=plan-ok` per milestone tracker, even after #985 (#1779).
- Tmux: no unowned worker/test servers (#1474); shared: foreign `CREW_ROOT` misroutes, `tmux set-environment -t <s> -r CREW_ROOT` + shell unset (#2097).
- Unbuilt-feature ACs: lab proof on issue (#1472). Owner-shell proofs: S1, confirm early, follow up (#1989, #985 c7014850164); commands outside tmux; builder-signed fix review at head. Exit 71: set `runtime.options.sandbox_env`, relaunch leads, window 0; check PATH `codex`/`claude` (#1465, #1478, #1544, #1707, #1766, #985 c6816385952).
- Merge-ok beats changes only if all open findings are unverifiable proofs; log head scope, file follow-up (#1613, #1614).
- Merge up budgeted coordinator brief PRs pre-land; lone land skips combined size test (#1625, #1635).
- Approved-PR red CI: check test module use before "flaky" (#1803).
- Cut PR waits for last fragment (#1661), freezes fragment PRs; hold = close unmerged (#985 c6814551260); simulate cut pre-land for tests reading version/`changes/`/CHANGELOG (#1821, #1828). Post-cut: check release, close milestone, capture, admit next (#1559, #1719); list open milestones before adding (#985 c6757404578).
- New edge cases per fix: fail closed, split proven work (#1677, #1684).
- Review-changes or same-head route block (unfenced proof, wrong ci-fix round): builder lead `fix`, evidence-only on a block (#1871 c6874052190, #2122, #2110, #2125).
- Match reviewer handoffs, drained `new-head` by SHA (#2047).
- Until 8.3.0 is installed: ready = `crew:ready` + assignee + `lead handoff builder build`; drain `pr-merged` now; S1 docs PRs: real validation; rereview steer: new validate (#2032, #2036, #2074, #2075).
- Lead gone, restarts=1 (no tmux): move `leads/<role>.json` aside; `lead ensure` (#2096, #985 c7226056755).
