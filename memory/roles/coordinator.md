# Core memory: coordinator

- Relayed owner decisions: verify, sign, apply (#985 c6763466693).
- Pre-dispatch: sign `pass=flavor`, else `thorough` (#1430, #1432); `cmd=plan-ok` per milestone despite #985 (#1779).
- Tmux: no unowned servers (#1474); foreign `CREW_ROOT`: `set-environment -r` + unset (#2097).
- Unbuilt ACs: lab proof (#1472). Owner-shell proofs: S1, early, off tmux; builder fix review (#1989, #985 c7014850164). Exit 71: `runtime.options.sandbox_env`, relaunch leads, win 0, PATH codex/claude (#1465, #1478, #1544, #1707, #1766, #985 c6816385952).
- Merge-ok > changes iff only unverifiable proofs stay open; log scope, follow up (#1613, #1614).
- Brief-budget PRs: merge up pre-land; lone land skips combined size test (#1625, #1635). At size guard: first land a slice moving a block to an on-demand runtime file; never trim gates/loosen it (#2184, #2185 c7319113336).
- Approved-PR red CI: check test module use pre-flaky (#1803).
- Cut: await last fragment, freeze its PRs (#1661); hold = close unmerged (#985 c6814551260); pre-land sim version/changes tests (#1821, #1828); then release, close, capture, admit (#1559, #1719); list open milestones 1st (#985 c6757404578).
- Non-`RELEASE_OWNER` cut: md-mt merge-oks head, runs `release.yml` `dry_run=false` (#2153, #985 c7286966798).
- Fix's new edge cases: fail closed, split proven work (#1677, #1684).
- Same-head block: evidence-only `fix` (#1871 c6874052190, #2122, #2110, #2125); match handoffs, `new-head` by SHA (#2047).
- At cap, findings fixed: `/crew resume` (log #985, marker, drop `crew:escalated`, round-1 review) (#985 c7320343101).
- Until 8.3.0: ready = `crew:ready`+assignee+`lead handoff builder build`; drain `pr-merged`; S1 docs: real validation; rereview: new validate (#2032, #2036, #2074, #2075).
- Dead lead, restarts=1: move `leads/<role>.json` aside, `lead ensure` (#2096, #985 c7226056755).
- No `repo.control_item`: 2nd crew passes `ownership`; pause idle crew, log #985 (c7252116398, c7290003593).
