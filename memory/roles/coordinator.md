# Core memory: coordinator

- Relayed owner decisions: verify, sign if unsigned, apply (#985 c6763466693).
- Pre-dispatch: sign `pass=flavor`, else `thorough` (#1430, #1432); `cmd=plan-ok` per milestone despite #985 (#1779).
- Tmux: no unowned worker/test servers (#1474); foreign `CREW_ROOT`: `set-environment -t <s> -r CREW_ROOT` + unset (#2097).
- Unbuilt ACs: issue lab proof (#1472). Owner-shell proofs: S1, ask early (#1989, #985 c7014850164), outside tmux; builder-signed fix review at head. Exit 71: `runtime.options.sandbox_env`, relaunch leads, window 0, PATH `codex`/`claude` (#1465, #1478, #1544, #1707, #1766, #985 c6816385952).
- Merge-ok > changes iff all open findings are unverifiable proofs; log head scope, follow up (#1613, #1614).
- Budgeted brief PRs: merge up pre-land; lone land skips combined size test (#1625, #1635).
- Approved-PR red CI: check test module use before "flaky" (#1803).
- Cut waits for last fragment, freezes fragment PRs (#1661); hold = close unmerged (#985 c6814551260); simulate pre-land for version/`changes/` tests (#1821, #1828); then release, close milestone, capture, admit next (#1559, #1719); list open milestones first (#985 c6757404578).
- Non-`RELEASE_OWNER` cut merge: md-mt posts cut-head merge-ok, runs `release.yml` (version, `dry_run=false`) (#2153, #985 c7286966798).
- Fix's new edge cases: fail closed, split proven work (#1677, #1684).
- Same-head route block (unfenced proof, bad ci-fix round): evidence-only builder `fix` (#1871 c6874052190, #2122, #2110, #2125); match reviewer handoffs, drained `new-head` by SHA (#2047).
- Until 8.3.0 installed: ready = `crew:ready` + assignee + `lead handoff builder build`; drain `pr-merged`; S1 docs: real validation; rereview steer: new validate (#2032, #2036, #2074, #2075).
- Lead gone, restarts=1: move `leads/<role>.json` aside, `lead ensure` (#2096, #985 c7226056755).
- No `repo.control_item`: 2nd crew passes `ownership`; pause idle crew, log owner on #985 (c7252116398, c7290003593).
