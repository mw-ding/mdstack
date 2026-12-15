"""Long-lived pool leads, durable reference handoffs and token-free supervision.
Solo-labelled items skip builder build/fix/CI/merge-up handoffs. The synthesizer lead (window 1, #1569) is the
long-lived lander itself: its durable inbox is the land queue, and route hands it approval, self-gate, green-CI and
approved merge-up events.
In a team (team.json at the team root, #1858) each pool has one `(team, pool)` lead: its record, inbox, status and brief
live at the team root, every repo's route hands it enveloped messages, and a repo sees only its own messages there
(pending, waits, retries). Its brief lists each repo's rendered lead brief and `$CREW_PROJECT` is the team file, so a
command without the message's `context.project` refuses for a multi-repo team.

The dispatcher lead (window 4, #2240) takes the coordinator's wake handling in the front desk / dispatcher split
(docs/specs/v8-front-desk-dispatcher.md): it reuses ensure, the durable inbox and `ack:`, identity probes, the one
restart and quota relaunch, but it is not a worker pool, so `mdstack up` never starts it by default (POOLS). It acts
under the coordinator's login. `lead reconcile dispatcher ID` reads a front-desk handoff's recorded decision and the
item's live state before any action; receipt alone never completes it.

A reviewer pool's relayed changes event never starts a fix: `lead relay builder ID` parks it as `waiting: #<n> fix
id=<id>` (awaiting coordinator fix) until the coordinator's explicit `fix` reaches a worker or the request goes stale
(#1871).

Usage: mdstack lead ensure|suites|handoff|report|relay|reconcile ROLE [KIND REF...|ID] [--id ID] --project FILE
"""
import argparse
import json
import hashlib
import os
import re
import shlex
import time
from crew_shared import (
    commands, coordinator_window, ENGINE_CMD, harness, identity, LAUNCH, lead_state, load, probe, proc, profile,
    queue_lock, receipts, remember_pr, refuse_paused, repo_id, require_ownership, runs, show_icon, stop_pane, team_module, tmux,
    wait_harness, window_env, work_context)

quota = load("crew_quota", "environments/terminal/crew.d/_quota.py")

POOLS = {"builder": 2, "reviewer": 3, "synthesizer": 1}  # the leads `mdstack up` starts when their brief renders
LEADS = dict(POOLS, dispatcher=4)  # every lead kind and its window; the dispatcher starts only on demand (#2240)
IDENTITY = {"dispatcher": "coordinator"}  # whose login, emoji and default name a non-pool lead uses
DECISION = re.compile(r"https://github\.com/([^/\s]+)/([^/\s]+)/issues/(\d+)#issuecomment-(\d+)")
DEFERRALS = {"capacity", "load", "suites", "probe-unavailable"}
BLOCKS = {"spawn-failure", "missing-dependency", "owner-decision", "lead-fault"}
WAITS = {"owner", "hold", "ci", "evidence", "fix"}  # typed waits: `waiting: #<n> KIND id=<id>` (#1715, #1878, #1871)
RELAY = re.compile(r"done: #(\d+) ([0-9a-f]{40}) (review|validate|recheck) changes(?:\s.*)?")


def solo(values, issue=None, pr=None):
    """Read the lane label live, including a PR's linked issues; read failures stop dispatch."""
    repo = "%s/%s" % (values["repo.owner"], values["repo.name"])
    read = commands()["route"].gh
    if pr:
        change = read("pr", "view", str(pr), "-R", repo, "--json", "labels,closingIssuesReferences")
        if any(label["name"] == "crew:solo" for label in change["labels"]):
            return True
        issues = {item["number"] for item in change["closingIssuesReferences"]}
    else:
        issues = set()
    if issue:
        issues.add(issue)
    return any(any(label["name"] == "crew:solo" for label in
                   read("issue", "view", str(n), "-R", repo, "--json", "labels")["labels"])
               for n in sorted(issues))


def lead_name(values, role):
    """The lead's window name: `<identity name>-lead` for a pool, `dispatcher-lead` for the dispatcher."""
    return (role if role in IDENTITY else values["identities.%s.name" % role].lower()) + "-lead"


def record_path(state, role):
    return os.path.join(lead_state(state), "leads", role + ".json")


def save_record(path, rec):
    with open(path + ".tmp", "w") as out:
        json.dump(rec, out)
    os.replace(path + ".tmp", path)


def records(state):
    for role in LEADS:
        path = record_path(state, role)
        if os.path.exists(path):
            with open(path) as f:
                rec = json.load(f)
            yield rec["name"], rec


def enabled(state, role):
    return role in LEADS and os.path.exists(os.path.join(state, "render", "runtime", role + "-lead.md"))


def busy(session, name, state):
    """Whether the lead's live, identity-matching harness is mid-turn on its adapter's screen (#1850)."""
    rec = dict(records(state)).get(name)
    windows = dict((n, i) for i, n in tmux.list_windows(session)) if tmux.has_session(session) else {}
    return commands()["send"].worker(session, name, rec, windows) == "busy"


def recovery(liveness, restarts):
    return "none" if liveness == "alive" else "restart" if liveness in ("dead", "missing") and not restarts else "blocked"


def team_brief(home, role):
    """A `(team, pool)` lead's brief: the message's repo decides the rendered brief, project and state (#1858)."""
    data = team_module.read(home)
    rows = "".join("| %s | `%s` | `%s` | `%s` |\n" % (r, v["project"], v["state"], os.path.join(
        v["state"], "render", "runtime", role + "-lead.md")) for r, v in sorted(data["repos"].items()))
    return ("# Team %s lead: %s\n\nYou lead the %s pool of every repo of team `%s` (team §9.4). Your inbox and status "
            "are at the team root `%s`. Each inbox message carries a `context` work envelope: refuse one without it "
            "(`blocked:` with its id). For each message, follow the rendered lead brief of `context.repo` below, pass "
            "`context.project` as `--project` to every crew command and use that repo's state where the brief says "
            "`$CREW_STATE`. `$CREW_PROJECT` is the team file, which refuses without a repo for a multi-repo team. "
            "One repo's ownership, pause or holds never decide another repo's work.\n\n"
            "| Repo | --project | State | Lead brief |\n|---|---|---|---|\n%s" % (
                role, data.get("team", ""), role, data.get("team", ""), home, rows))


def bind_team(values, state, project):
    """A team repo records itself in team.json before any lead read, so its leads resolve to the team root."""
    if values.get("team.name"):
        team_module.bind(state, values["team.name"], repo_id(values), work_context(project, values)["project"])


def ensure(args, role):
    values, session, state = profile(args)
    if not require_ownership(values) or not enabled(state, role) or refuse_paused(state, "lead " + role):
        return 1
    bind_team(values, state, args.project)
    with queue_lock(lead_state(state)):
        name = lead_name(values, role)
        rec = dict(records(state)).get(name)
        windows = dict((n, i) for i, n in tmux.list_windows(session))
        index = LEADS[role]
        if rec:
            liveness = probe(session, name, rec, windows)
            if liveness == "quota" and name in quota.waiting(lead_state(state)):  # the watcher resumes it (#2143)
                print("crew: lead %s in quota-wait until %s; its inbox is re-delivered on resume" % (
                    name, quota.waiting(lead_state(state))[name] or "its next retry"))
                return 0
            action = recovery(liveness, rec.get("restarts", 0))
            if action == "none":
                return 0
            if action == "blocked":
                print("crew: blocked lead %s; coordinator must arrange owner-directed repair" % name)
                return 1
        elif name in windows:
            print("crew: blocked lead %s; window has no recorded identity" % name)
            return 1
        if index in windows.values() and windows.get(name) != index:
            print("crew: lead window %d occupied" % index)
            return 1
        if name in windows:
            if stop_pane(session, windows[name]):
                return 1
            tmux.kill_window(session, windows[name])
        start(args, values, session, state, role, name, 1 if rec else 0)
    print("crew: started lead %s; worker pool and inbox preserved" % name)
    return 0


def start(args, values, session, state, role, name, restarts, pick=None):
    """Launch the pool lead in its window on pick (engine, model, effort), else the first engine of the default
    order, and record it with its engine."""
    home, path, index = lead_state(state), record_path(state, role), LEADS[role]
    engine, model, effort = pick or commands()["spawn"].pick_engine(values, "default")
    cwd = os.path.dirname(os.path.abspath(args.project.partition("#")[0]))
    brief = os.path.join(home, "leads", role + ".brief.md")
    os.makedirs(os.path.dirname(brief), exist_ok=True)
    os.makedirs(os.path.join(home, "status"), exist_ok=True)  # a fresh lead appends its first ack here (#1176)
    with open(os.path.join(state, "render", "runtime", role + "-lead.md")) as f, open(brief, "w") as out:
        out.write(team_brief(home, role) if home != state else f.read())
    team_file = args.project.partition("#")[0] if home != state else None
    env = window_env(values, home, IDENTITY.get(role, role), name, brief, team_file or args.project)
    env.update(CREW_ROLE=role + "-lead", CREW_POOL=role, **{"CREW_TEAM": os.path.abspath(team_file)} if team_file else {})
    argv = harness(engine, model, effort, cwd, state, values["runtime.options.permission_mode"], values)
    new = dict(name=name, index=index, role=role + "-lead", harness=ENGINE_CMD[engine], engine=engine, model=model,
               restarts=restarts, start=time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()))
    try:
        tmux.new_window(session, index, name, cwd, env, LAUNCH % (shlex.join(argv), "Read your brief at $CREW_BRIEF and follow it."))
        save_record(path, new)  # only a created window spends the restart: a failed launch keeps the prior count (#2096)
        show_icon(values, session, index, IDENTITY.get(role, role))
        wait_harness(session, index, name, new["harness"], getattr(args, "timeout", 15))
    except RuntimeError:
        tmux.kill_window(session, index)
        raise
    new.update(identity(session, index))
    save_record(path, new)


def relaunch(args, role, avoid=()):
    """Relaunch the pool lead in place after a usage limit (#2143) on the first engine of the default order outside
    avoid, keeping its inbox, acks and status and spending no restart; returns that engine. RuntimeError, with the
    window untouched, when no engine is left."""
    values, session, state = profile(args)
    if not require_ownership(values, "write"):
        raise RuntimeError("crew: ownership refuses a lead relaunch")
    name = lead_name(values, role)
    with queue_lock(lead_state(state)):
        pick = commands()["spawn"].pick_engine(values, "default", set(avoid) or None)
        windows = dict((n, i) for i, n in tmux.list_windows(session))
        if name in windows:
            if stop_pane(session, windows[name]):
                raise RuntimeError("crew: %s's process group survived the stop" % name)
            tmux.kill_window(session, windows[name])
        start(args, values, session, state, role, name, dict(records(state)).get(name, {}).get("restarts", 0), pick)
    return pick[0]


def handoff(args, role, kind, refs):
    if role == "builder" and kind in ("build", "fix", "ci-red", "merge-up"):
        values, _, _ = profile(args)
        n = int(refs[0].lstrip("#"))
        if solo(values, **{"issue" if kind == "build" else "pr": n}):
            print("crew: solo item; skip builder handoff; post findings/CI on the PR for the owner's session")
            return 0
    if ensure(args, role):
        return 1
    values, session, state = profile(args)
    name = lead_name(values, role)
    prior = next((m for m in pending(state, name) if m["kind"] == kind and m["refs"] == refs), None)
    if prior:  # a done (completed or withdrawn) message is never reused: a re-send starts a new handoff
        if commands()["send"].wait_ack(lead_state(state), name, prior["id"], 0) == 0:
            return 0
        if busy(session, name, state):  # a mid-turn lead reads its whole inbox next turn: no Enter (#1850, D2.2)
            print("crew: pending %s to %s: lead busy; nothing typed" % (prior["id"], name))
        elif commands()["send"].nudge(session, LEADS[role], "inbox: " + prior["id"]):
            return 4
        return commands()["send"].wait_ack(lead_state(state), name, prior["id"], args.wait_ack) \
            if getattr(args, "wait_ack", None) is not None else 0
    if not require_ownership(values):
        return 1
    return commands()["send"].run(argparse.Namespace(project=args.project, org_profile=args.org_profile,
                                window=name, kind=kind, refs=refs, wait_ack=getattr(args, "wait_ack", None)))


def pending(state, name):
    """The lead's undone inbox messages; from a team repo's state, only messages whose envelope names that repo."""
    home = lead_state(state)
    inbox = os.path.join(home, "inbox", name + ".jsonl")
    status = os.path.join(home, "status", name + ".status")
    if not os.path.exists(inbox):
        return []
    done = set()
    if os.path.exists(status):
        with open(status) as f:
            done = {line.split()[1] for line in f if line.startswith("done: ")}
    mine = team_module.repo_of(state) if home != state else None
    with open(inbox) as f:
        return [m for m in map(json.loads, f) if m["id"] not in done and
                (home == state or (m.get("context") or {}).get("repo") == mine)]


def deferred_ids(state, name):
    """Handoff ids the lead acknowledged and then reported as an admission deferral (`deferred: ... id=<id>`)."""
    status = os.path.join(lead_state(state), "status", name + ".status")
    acked, found = receipts(lead_state(state), name), set()  # the one receipt rule, with its line order
    if os.path.exists(status):
        with open(status, "rb") as f:
            for i, raw in enumerate(f):
                line, words = raw.decode("utf-8", "replace"), raw.decode("utf-8", "replace").split()
                if line.startswith("deferred: ") and words[-1].startswith("id=") and acked.get(words[-1][3:], i) < i:
                    found.add(words[-1][3:])
    return found


def fingerprint(state, ref, kind=None):
    """Token-free fresh state for a waited ref: mdstack poll's observed PR state, head and CI, its hold, its
    owner-answer count and an open owner ask; an `evidence` wait adds poll's builder records at head, so a published
    note wakes it even if no event or `done:` arrives (#1878). Mergeability and verdict churn are not wait state
    (#1836)."""
    n = ref.lstrip("#")
    try:
        with open(os.path.join(state, "poll-state.json")) as f:
            poll = json.load(f)
    except (OSError, ValueError):
        poll = {}
    pr = poll.get("observed", {}).get(n)
    return [None if pr is None else [pr.get(k) for k in ("state", "head", "ci")], "#" + n in poll.get("held", []),
            poll.get("answers", {}).get("#" + n), os.path.exists(os.path.join(state, "asks", n + ".json"))] + \
        ([(poll.get("prs", {}).get(n) or {}).get("notes")] if kind == "evidence" else []) + \
        ([fixes(state, n), [[w, r.get("head"), r.get("start")] for w, r in fix_runs(state, n)]] if kind == "fix" else [])


def fixes(state, n):
    """#n's explicit `fix` handoffs as [window, id, head, ts, received] rows, the lead's copy and each worker's, so a
    coordinator fix and its worker receipt wake a `fix` wait even at the same head (#1871)."""
    rows, mine = [], team_module.repo_of(state) if lead_state(state) != state else None
    for home in sorted({state, lead_state(state)}):
        folder = os.path.join(home, "inbox")
        for file in sorted(os.listdir(folder)) if os.path.isdir(folder) else []:
            if not file.endswith(".jsonl"):
                continue
            with open(os.path.join(folder, file)) as f:
                found = [m for m in map(json.loads, f) if m.get("kind") == "fix" and m["refs"][:1] == ["#" + n] and
                         (home == state or (m.get("context") or {}).get("repo") == mine)]  # a team root's: this repo's
            got = receipts(home, file[:-len(".jsonl")]) if found else {}
            rows += [[file[:-len(".jsonl")], m["id"], m["refs"][1:2], m.get("ts"), m["id"] in got] for m in found]
    return rows


def fix_runs(state, n):
    """Recorded builder fix passes for #n: a spawned one settles, and so wakes, a `fix` wait like a receipt (#1871)."""
    return [(w, r) for w, r in runs(state) if r["role"] == "builder" and r.get("args", {}).get("pass") == "fix" and
            r["args"].get("pr") == int(n)]


def delivered(state, n, head):
    """Whether a coordinator `fix` for #n at head reached a worker: a recorded builder's copy with its receipt, or a fix
    pass spawned at that head after the lead's copy (any other window's) arrived."""
    rows, builders = fixes(state, n), {w: rec for w, rec in runs(state) if rec["role"] == "builder"}
    sent = [r[3] for r in rows if r[0] not in builders and r[2] == [head]]
    return any(r[0] in builders and r[2] == [head] and r[4] for r in rows) or any(
        rec.get("head") == head and any(t and rec.get("start", "") >= t for t in sent) for _, rec in fix_runs(state, n))


def frees(seen, now):
    """Whether a waited ref's fresh state changed in a way that can free its id: any change except a hold appearing
    (with its first owner-answer count), which only confirms the hold the dispatcher parked on (#1836)."""
    return seen != now and not (now[1] and not seen[1] and [seen[0], seen[3:]] == [now[0], now[3:]] and
                                seen[2] in (None, now[2]))


def waits(state, name=None):
    """leads/waits.json: per lead, {id: {"line", "seen", "woke"}} for its acknowledged waits; one lead's with `name`."""
    try:
        with open(os.path.join(state, "leads", "waits.json")) as f:
            book = json.load(f)
    except (OSError, ValueError):
        book = {}
    return book if name is None else book.get(name, {})


def parked(state, name):
    """Ids of name's acknowledged waits the wait book holds unchanged (not woken), read without writing it: team
    admission leaves them out of demand, so one repo's parked waits never take another repo's budget (#1836)."""
    return {i for i, w in waits(state, name).items() if isinstance(w, dict) and not w.get("woke")}


def actionable(state, name):
    """Pending messages less acknowledged owner, hold, CI or evidence waits whose ref's fresh state is unchanged since
    their `waiting:` line. A changed state wakes the id until a later `waiting:` line; leads/waits.json keeps the record.
    For a team lead the messages, waits book and fingerprints are this repo state's own (#1858)."""
    messages = pending(state, name)
    status = os.path.join(lead_state(state), "status", name + ".status")
    acked, latest = receipts(lead_state(state), name), {}  # the one receipt rule, with its line order
    if os.path.exists(status):
        with open(status, "rb") as f:
            for i, raw in enumerate(f):
                words = raw.decode("utf-8", "replace").split()
                if len(words) == 4 and words[0] == "waiting:" and words[1].startswith("#") and \
                        words[2] in WAITS and words[3].startswith("id=") and acked.get(words[3][3:], i) < i:
                    latest[words[3][3:]] = [i, words[1], words[2]]
    book = waits(state)
    old, mine, waiting = book.get(name, {}), {}, set()
    for m in messages:
        if m["id"] not in latest:
            continue
        line, ref, kind = latest[m["id"]]
        now = fingerprint(state, ref, kind)
        rec = old.get(m["id"])
        rec = rec if rec and rec["line"] == line else {"line": line, "seen": now, "woke": False}
        rec = dict(rec, seen=now, woke=rec["woke"] or frees(rec["seen"], now))  # a copy; an absorbed hold's release wakes
        mine[m["id"]] = rec
        if not rec["woke"]:
            waiting.add(m["id"])
    if mine != old:
        book[name] = mine
        os.makedirs(os.path.join(state, "leads"), exist_ok=True)
        save_record(os.path.join(state, "leads", "waits.json"), book)
    return [m for m in messages if m["id"] not in waiting]


def retry_pending(args, name=None, recheck=False, admission=False):
    """Nudge each lead with its first actionable message (unchanged acknowledged waits are skipped on every path,
    #1715). On the lead backstop (`recheck`), acknowledged deferred
    handoffs are nudged only when a scheduler walk (writing only target progression) would admit their ref now (#1502); slot releases and
    other callers nudge them as before. `admission` (the watcher's 60 s admission recheck) checks only those deferred
    handoffs, so it never re-types other ids between their backed-off retries (#1715)."""
    _, session, state = profile(args)
    for worker, rec in records(state):
        if name is not None and worker != name:
            continue
        messages = [] if worker in quota.waiting(lead_state(state)) else actionable(state, worker)  # resumed (#2143)
        if messages and (recheck or admission):
            deferred = deferred_ids(state, worker)
            waiting = [m for m in messages if m["id"] in deferred]
            messages = [] if admission else [m for m in messages if m["id"] not in deferred]
            if not messages and waiting:
                admit = commands()["schedule"].admissible(args, rec["role"].removesuffix("-lead"))
                messages = [m for m in waiting if "#%s" % m["refs"][0].lstrip("#") in admit]
        if messages:
            if ensure(args, rec["role"].removesuffix("-lead")):
                raise RuntimeError("crew: cannot retry lead " + worker)
            if busy(session, worker, state):  # its next turn reads every pending id; the backstop retries later
                continue
            if commands()["send"].nudge(session, rec["index"], "inbox: " + messages[0]["id"]):
                raise RuntimeError("crew: cannot nudge lead " + worker)


def event(args, role, wake):
    _, _, state = profile(args)
    key = hashlib.sha256(json.dumps(wake, sort_keys=True).encode()).hexdigest()[:20]
    path = os.path.join(state, "leads", role + "-events", key + ".json")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as f:
        json.dump(wake, f)
    return handoff(args, role, "work", [path])


def report(args):
    if args.role != "builder" or len(args.refs) < 2 or args.refs[0] not in DEFERRALS | BLOCKS:
        print("crew: report builder requires a deferral/block reason and refs")
        return 2
    values, _, state = profile(args)
    if not require_ownership(values, "write"):
        return 1
    reason, refs = args.refs[0], args.refs[1:]
    deferred = reason in DEFERRALS
    key = hashlib.sha256(json.dumps([reason, refs, args.detail]).encode()).hexdigest()[:20]
    path = os.path.join(state, "leads", "builder-admission.md" if deferred else "builder-blocks/" + key + ".md")
    coordinator = coordinator_window(values)
    sent_refs = refs + [path]
    inbox = os.path.join(state, "inbox", coordinator + ".jsonl")
    if not deferred and os.path.exists(inbox):
        with open(inbox) as f:
            if any(m["kind"] == "blocked" and m["refs"] == sent_refs for m in map(json.loads, f)):
                print("crew: identical block already reported: %s %s" % (reason, " ".join(refs)))
                return 0
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as out:
        out.write("# Builder %s\n\nReason: %s\nRefs: %s\n%s\n" % (
            "admission deferred" if deferred else "blocked", reason, " ".join(refs), args.detail))
    name = values["identities.builder.name"].lower() + "-lead"
    os.makedirs(os.path.join(lead_state(state), "status"), exist_ok=True)
    with open(os.path.join(lead_state(state), "status", name + ".status"), "a") as out:
        out.write("%s: %s %s %s%s\n" % ("deferred" if deferred else "blocked", " ".join(refs), reason, path,
                                       " id=" + args.id if deferred and args.id else ""))
    if deferred:
        print("crew: admission deferred locally: %s %s" % (reason, " ".join(refs)))
        return 0
    return commands()["send"].run(argparse.Namespace(project=args.project, org_profile=args.org_profile,
                                window=coordinator, kind="blocked", refs=sent_refs, wait_ack=None))


def relay(args):
    """The builder lead's disposition of a reviewer pool's relayed changes event (#1871). It never starts a fix or
    sends a handoff. `done: <id>` once a matching coordinator fix reached a worker or the PR closed or left that head;
    else `waiting: #<n> fix id=<id>`, awaiting coordinator fix. Refuses, writing nothing, an id that is not this repo's
    acknowledged pending relay or whose event is missing."""
    values, _, state = profile(args)
    if not require_ownership(values, "write"):
        return 1
    name, msg_id = values["identities.builder.name"].lower() + "-lead", args.refs[0]
    message = next((m for m in pending(state, name) if m["id"] == msg_id), None)
    problem = "not a pending message of this repo" if message is None else "not acknowledged" if msg_id not in \
        receipts(lead_state(state), name) else "not a work event" if message["kind"] != "work" else None
    wake = {}
    try:
        if not problem:
            with open(message["refs"][0]) as f:
                wake = json.load(f)
    except (OSError, ValueError) as e:
        problem = "event unreadable: %s" % e
    match = RELAY.fullmatch(wake.get("line", "")) if not problem else None
    if problem or not match:
        print("crew: refusing relay %s: %s; nothing written" % (msg_id, problem or "not a relayed changes event"))
        return 2
    n, head, kind = match[1], match[2], match[3]
    pr = commands()["route"].gh("pr", "view", n, "-R", "%s/%s" % (values["repo.owner"], values["repo.name"]),
                                "--json", "state,headRefOid")
    settled = "superseded" if pr["state"] != "OPEN" or pr["headRefOid"] != head else \
        "fix delivered" if delivered(state, n, head) else None
    with open(os.path.join(lead_state(state), "status", name + ".status"), "a") as out:
        out.write("done: %s\n" % msg_id if settled else "waiting: #%s fix id=%s\n" % (n, msg_id))
    print("crew: relay %s #%s %s r%s %s changes: %s" % (msg_id, n, head, wake.get("round", "?"), kind,
                                                        settled or "awaiting coordinator fix"))
    return 0


def reconcile(args):
    """The dispatcher's pre-action check of an acknowledged front-desk handoff (#2240, spec §3): it reads the cited
    owner-decision record and the item's live state before anything acts on it. Prints `act` and writes nothing when
    the decision is readable and the item open, unheld and at the handed-off head: the dispatcher then acts and appends
    `done:` only once matching GitHub output exists. A closed item or moved head writes `done: <id>` (obsolete); a
    `crew:hold` writes `waiting: #<n> hold id=<id>`. Refuses, writing nothing and keeping the id pending, without
    write ownership, an unacknowledged or unknown id, a missing, unreadable, other-repo or off-control-item decision,
    or an unreadable item."""
    values, _, state = profile(args)
    if not require_ownership(values, "write"):
        return 1
    name, msg_id = lead_name(values, "dispatcher"), args.refs[0]
    repo = "%s/%s" % (values["repo.owner"], values["repo.name"])
    message = next((m for m in pending(state, name) if m["id"] == msg_id), None)
    problem = "not a pending message of this repo" if message is None else "not acknowledged" if msg_id not in \
        receipts(lead_state(state), name) else None
    refs = message["refs"] if message else []
    found = [DECISION.fullmatch(r) for r in refs if DECISION.fullmatch(r)]
    items = [r for r in refs if re.fullmatch(r"#\d+", r)]
    heads = [r for r in refs if re.fullmatch(r"[0-9a-f]{40}", r)]
    control = values.get("repo.control_item")
    if not problem and (len(found) != 1 or len(items) != 1 or len(heads) > 1):
        problem = "needs one decision comment URL, one #<n> item and at most one full head SHA"
    elif not problem and ("%s/%s" % found[0].group(1, 2)).lower() != repo.lower():
        problem = "wrong-project decision %s/%s" % found[0].group(1, 2)
    elif not problem and control is not None and found[0][3] != str(control):
        problem = "decision is not on control item #%s" % control
    live = None
    if not problem:
        try:
            comment = commands()["poll"].gh_json("api", "repos/%s/issues/comments/%s" % (repo, found[0][4]))
            if not (comment.get("issue_url") or "").endswith("/issues/" + found[0][3]) or not comment.get("body"):
                raise RuntimeError("comment %s is not a body on #%s" % (found[0][4], found[0][3]))
            n = items[0].lstrip("#")
            live = commands()["route"].gh("pr" if heads else "issue", "view", n, "-R", repo, "--json",
                                          "state,labels" + (",headRefOid" if heads else ""))
        except (RuntimeError, ValueError, OSError) as e:
            problem = "unreadable: %s" % e
    if problem:
        print("crew: refusing reconcile %s: %s; nothing written" % (msg_id, problem))
        return 2
    held = any(label["name"] == "crew:hold" for label in live.get("labels", []))
    stale = "closed" if live["state"] != "OPEN" else "head moved to %s" % live["headRefOid"] \
        if heads and live.get("headRefOid") != heads[0] else None
    line = "done: %s\n" % msg_id if stale else "waiting: %s hold id=%s\n" % (items[0], msg_id) if held else None
    if line:
        with open(os.path.join(lead_state(state), "status", name + ".status"), "a") as out:
            out.write(line)
    print("crew: reconcile %s %s: %s" % (msg_id, items[0], "obsolete (%s)" % stale if stale else "held" if held else
                                         "act: decision %s read; output still pending" % found[0][0]))
    return 0


WAIT_LINE = re.compile(r"waiting: (#\d+) \S+ id=\S+")


def suites(values, state, closed=None, waits=None):
    """Live tool sessions of runs whose item is open; runs with a live session on a closed item go to `closed`. A
    counted builder whose newest status line is a typed `waiting: #<m> KIND id=<id>` (un-woken: nothing after it)
    goes to `waits` as {window, ref, line}: suite admission may start #<m> past `max_suites` (#1950)."""
    count = 0
    repo = "%s/%s" % (values["repo.owner"], values["repo.name"])
    for name, rec in runs(state):
        if not rec.get("pane_pid") or not proc.live_child(rec["pane_pid"], rec["harness"]):
            continue
        last, lines = os.path.join(state, "status", name + ".status"), []
        if os.path.exists(last):
            with open(last) as f:
                lines = [line.strip() for line in f.read().splitlines() if line.strip()]
                for line in lines:
                    remember_pr(rec, line)
        item = rec.get("pr") or rec.get("args", {}).get("pr")
        kind = "pr" if item else "issue"
        item = item or rec.get("args", {}).get("issue")
        if item and commands()["route"].gh(kind, "view", str(item), "-R", repo, "--json", "state")["state"] != "OPEN":
            if closed is not None:
                closed.append(dict(window=name, pid=rec["pane_pid"]))
            continue
        count += 1
        wait = WAIT_LINE.fullmatch(lines[-1]) if lines and rec.get("role") == "builder" else None
        if wait and waits is not None:
            waits.append(dict(window=name, ref=wait[1], line=lines[-1]))
    return count


def register(sub):
    p = sub.add_parser("lead")
    p.add_argument("action", choices=["ensure", "handoff", "suites", "report", "relay", "reconcile"])
    p.add_argument("role", choices=sorted(LEADS))
    p.add_argument("refs", nargs="*")
    p.add_argument("--timeout", type=float, default=15)
    p.add_argument("--wait-ack", type=float)
    p.add_argument("--detail", default="", help="report: observed admission inputs or actionable block details")
    p.add_argument("--id", help="report: the deferred handoff's inbox id; its backstop nudge then waits for admission")
    p.add_argument("--project")
    p.add_argument("--org-profile")


def run(args):
    if args.action == "report":
        return report(args)
    if args.action == "relay":
        if args.role != "builder" or len(args.refs) != 1:
            print("crew: relay requires builder and one inbox id")
            return 2
        return relay(args)
    if args.action == "reconcile":
        if args.role != "dispatcher" or len(args.refs) != 1:
            print("crew: reconcile requires dispatcher and one inbox id")
            return 2
        return reconcile(args)
    if args.action == "ensure":
        return ensure(args, args.role)
    if args.action == "handoff":
        if not args.refs:
            return 2
        return handoff(args, args.role, args.refs[0], args.refs[1:])
    values, _, state = profile(args)
    print(suites(values, state))
    return 0
