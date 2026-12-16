"""`mdstack up` starts a repo's tmux crew, or a team's (one session for every repo in a team file), with the coordinator
in window 0, launched by its harness adapter (docs/runtimes/harness-adapters.md). When the profile can use an engine
whose adapter declares a host check, refuse before rendering on a failed one: for Codex, a host hooks.json or inline
config.toml hook that lacks stored trust. Never write Codex config. Also refuse when paths.checkout is a clone of another
repo, tmux briefs would cite docs under a missing paths.mdstack (#1323), or a launcher sandboxes sessions with no
writable root over the checkout's .git and neither runtime.options.sandbox_env nor CREW_SANDBOX_ENV is set (#1544).
Warn before launching when the stable builder-copy trust root is untrusted; only the owner accepts it (#1792).
Refuse while the crew still runs on a backend other than session_backend, and report "started" only once window 0's
coordinator is still live after launch (#1653). With runtime.options.wake_target = "dispatcher-lead" (the front desk /
dispatcher split, #2242) window 0 runs the rendered coordinator-front-desk.md with its own CREW_INBOX and CREW_STATUS,
and the lead step also ensures the dispatcher lead (window 4); a render missing either split brief is refused first.

`runtime.options.launch` picks the topology: coordinator tmux|none, roles tmux|hosted|none, resume fresh|ask|<id>;
`--resume` overrides launch.resume. A session profile (`runtime.name = "session"`, #1548) gets the coordinator only, in
its own tmux session from the rendered runtime/coordinator.md; its workers stay dispatched per pass.
`mdstack up ROLE` starts one instance of a running crew's role whose `lifecycle` has the `manual` wake, up to its `max`;
`mdstack up` starts each lifecycle role's `min`, and the watcher scales idle instances down to it (#1231,
docs/roles-registry.md#lifecycle). Each watcher scan also runs routine_tick: a due routine of a lifecycle role whose
`wake` has `routine` starts an instance when none runs and messages one instance the routine file (#1247,
docs/routines.md#terminal).

`mdstack up --team` also records each repo in `<team-root>/team.json` and ensures one `(team, pool)` lead per enabled
pool through the first repo whose render, pause and ownership allow it; a repeat run starts none (#1858). On a running
session it first reconciles team.json against the team file, adding and removing repos without a restart (#1964).

`mdstack up --attach` (also `mdstack start` and `<home>/start`, #1919) is the owner's start-or-reattach shortcut on a tmux
profile (#1845): it runs `mdstack up`, then attaches this terminal interactively to window 0 of the crew session on its configured
server. From a client of that server it switches the client there (`switch-client`) instead of nesting; a client of
another tmux server, or a crew pane (`CREW_ROLE` set), is refused before anything starts.

Usage: mdstack up [ROLE] (--project FILE[#REPO] | --team FILE) [--org-profile FILE] [--inputs DIR] [--coordinator-only]
                 [--resume ID] [--attach]
"""
import argparse
import contextlib
import io
import json
import os
import re
import shlex
import subprocess
import sys
import time
from crew_shared import (
    brief_src, commands, coordinator_dir, coordinator_env, coordinator_harness, coordinator_launch, coordinator_window, CREW_BIN, crew_render, crew_root, HERE, harnesses, kill_run,
    load, NAMES, paused, profile, ownership_module, proc, receipts, refuse_paused, repo_id, require_ownership,
    role_notes, ROLES, ROOT, runs, sandbox_env, show_icon, split, stop_pid, team_module, tmux, window0_brief, work_context)


TEMPLATES = os.path.join(os.path.dirname(HERE), "templates")
LAUNCH_DEFAULTS = {"coordinator": "tmux", "roles": "tmux", "resume": "fresh", "reconcile": "backend"}
crew_routines = load("crew_routines", "core/crew-routines.py")
ROUTINES = crew_routines.load(os.path.join(ROOT, "roles"))[0]  # (role, routine) -> table; check-repo rejects bad ones


def launch(values, key):
    return values.get("runtime.options.launch." + key, LAUNCH_DEFAULTS[key])


def record_binding(values, project, args):
    """Record a non-GitHub markers backend's `markers.read-item` and `markers.write-item` commands for the ownership
    guard and mdstack handoff, and a non-GitHub tracker or change backend's live reads (#606, docs/handoff.md Bindings).

    An unmapped or unsupported operation is not recorded, so its read fails closed (read-only) and its post refuses."""
    path = ownership_module.binding_path(values)
    with contextlib.suppress(FileNotFoundError):
        os.remove(path)
    ops = [] if values["backends.markers.name"] == "github" else [("markers", "read-item"), ("markers", "write-item")]
    ops += list(ownership_module.LIVE_OPS) if ownership_module.native(values) else []
    if not ops or not values.get("repo.control_item"):
        return
    overlay = crew_render.pack_overlay(project, args.org_profile, values)  # a pack's render/ map wins (#580)
    renderer = crew_render.Renderer(values, args.inputs, overlay=overlay)
    bindings = {}
    for concern, op in ops:
        try:
            bindings["%s.%s" % (concern, op)], _ = renderer.op(concern, op)
        except ValueError as e:
            print("crew: ownership %s unbound (%s); %s" % (
                "read" if op == "read-item" else "%s.%s" % (concern, op), e,
                "the control item reads as read-only" if op == "read-item" else "mdstack handoff refuses it"))
    with open(path, "w", encoding="utf-8") as f:
        json.dump(bindings, f)


def reap_orphans(state):
    """Before a new session: stop each recorded lead whose pane process outlived its tmux server (Codex ignores SIGHUP,
    #818). Only the recorded pid with its recorded start time, reparented to init, counts; any other process is
    left alone."""
    for name, rec in commands()["lead"].records(state):
        pid, start = rec.get("pane_pid"), rec.get("pane_start")
        if not pid or not start or proc.proc_start(pid) != start or proc.proc_parent(pid) != 1:
            continue
        survivor = stop_pid(int(pid))
        print("crew: %s orphaned lead %s (pid %s, started %s) from a lost tmux server" % (
            "could not stop" if survivor else "stopped", name, pid, start))


def reconcile(state):
    """After mdstack up rebuilt the session from disk: report recorded runs; never respawn them (tmux.md Q7)."""
    names = [n for n, _ in runs(state)]
    if names:
        print("crew: rebuilt from %s; recorded runs now probe missing: %s (mdstack status; mdstack restart <window>)" % (
            state, ", ".join(names)))


def lifecycles():
    return {r: v["lifecycle"] for r, v in ROLES.items() if "lifecycle" in v}


def instances(state, role):
    return sorted(n for n, rec in runs(state) if rec["role"] == role)


def start_instance(args, values, state, role):
    """Spawn one instance of a lifecycle role: its first pass, named by window_name, then with 2, 3 up to max appended
    (no separator: mdstack kill's scratch glob takes <name>-* as the run's own files)."""
    if not require_ownership(values):  # the spawn ownership gate, which the CLI applies only to a typed mdstack spawn
        return 1
    if refuse_paused(state, "up " + role):
        return 1
    data, taken = ROLES[role], set(instances(state, role))
    base = data["window_name"].format(name=values.get(data["identity_key"] + ".name", NAMES[role]).lower(),
                                      **{"pass": data["passes"][0]})
    name = next(n for n in [base] + ["%s%d" % (base, i) for i in range(2, data["lifecycle"]["max"] + 1)]
                if n not in taken)
    return commands()["spawn"].run(argparse.Namespace(
        role=role, instance=name, issue=None, pr=None, pass_=None, head=None, round=1, tier=None, timeout=15.0,
        project=args.project, org_profile=args.org_profile))


def up_role(args):
    """mdstack up ROLE: one more instance of a role whose lifecycle has the manual wake, refused at its max."""
    life = lifecycles().get(args.role)
    if args.team or not life or "manual" not in life["wake"]:
        print("crew: refusing up %s: %s" % (args.role, "a role takes --project, not --team" if args.team else
                                             "no lifecycle with the manual wake (docs/roles-registry.md#lifecycle)"))
        return 2
    values, _, state = profile(args)
    if not install_ok(values, args.project):
        return 1
    running = instances(state, args.role)
    if len(running) >= life["max"]:
        print("crew: refusing up %s: at its lifecycle max %d (%s)" % (args.role, life["max"], ", ".join(running)))
        return 1
    return start_instance(args, values, state, args.role)


def scale_down(values, session, state, now):
    """Kill lifecycle instances idle for idle_ttl seconds, longest idle first, down to the role's min. Idle means no
    pane output and no inbox message since then, and none unacknowledged; a backend that reports no pane activity
    never scales. Returns the killed names."""
    killed = []
    for role, life in lifecycles().items():
        recs = [(n, rec) for n, rec in runs(state) if rec["role"] == role]
        idle = []
        for name, rec in recs if life["idle_ttl"] else []:
            p = tmux.pane(session, rec["index"])
            if not p or p["id"] != rec.get("pane_id") or not p["activity"].isdigit() or not int(p["activity"]):
                continue
            since, inbox = int(p["activity"]), os.path.join(state, "inbox", name + ".jsonl")
            if os.path.exists(inbox):
                acks = receipts(state, name)
                with open(inbox) as f:
                    if any(json.loads(line)["id"] not in acks for line in f if line.strip()):
                        continue
                since = max(since, os.path.getmtime(inbox))
            if now - since >= life["idle_ttl"]:
                idle.append((since, name))
        for _, name in sorted(idle)[:max(0, len(recs) - life["min"])]:
            if not kill_run(values, session, state, name):
                killed.append(name)
    return killed


def routine_tick(args, values, state, now):
    """Due routines of lifecycle roles whose wake has `routine` (docs/routines.md#terminal). For each due one, start an
    instance when none runs (refused at max like mdstack up ROLE), then `mdstack send` the first instance a `routine` message
    naming the routine file. The slot record is routines/<role>.<routine>.json {"at", "outcome"}; a skipped miss
    records its slot unrun. A role with no due routine starts nothing, so an ephemeral role stays at zero. Returns the
    watcher wakes: one `routine-missed` per escalated miss."""
    wakes = []
    for (role, name), routine in sorted(ROUTINES.items()):
        life = lifecycles().get(role)
        if not life or "routine" not in life["wake"]:
            continue
        path = os.path.join(state, "routines", "%s.%s.json" % (role, name))
        try:
            with open(path) as f:
                last = json.load(f)
        except (OSError, ValueError):
            last = None
        action, slot = crew_routines.due(routine, values, last, now)
        if action is None:
            continue
        at, outcome = now, "skipped: missed"
        if action == "skip":
            at = slot
        else:
            if action == "escalate":
                wakes.append({"reason": "routine-missed", "event": "%s/%s missed its %s deadline" % (
                    role, name, routine["deadline"])})
            code = 0 if instances(state, role) else start_instance(args, values, state, role)
            running = instances(state, role)
            if code or not running:
                outcome = "failed: no %s instance started" % role
            else:
                r = subprocess.run([sys.executable, CREW_BIN, "send", running[0], "routine", routine["path"],
                                    "--project", args.project], capture_output=True, text=True, timeout=120)
                out = (r.stdout.strip().splitlines() or ["exit %d" % r.returncode])[-1]
                outcome = "sent: " + running[0] if r.returncode == 0 else "failed: " + out
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path + ".tmp", "w") as f:
            json.dump({"at": at, "outcome": outcome}, f)
        os.replace(path + ".tmp", path)
    return wakes


def register(sub):
    p = sub.add_parser("up")
    p.add_argument("role", nargs="?", help="start one instance of this lifecycle role (docs/roles-registry.md)")
    which = p.add_mutually_exclusive_group()
    which.add_argument("--project")
    which.add_argument("--team", help="team file: one instance for every [repos.<name>] (docs/profile.md)")
    p.add_argument("--org-profile")
    p.add_argument("--inputs", default=TEMPLATES, help="render inputs dir (default: templates/)")
    p.add_argument("--coordinator-only", action="store_true", help="start no role windows (as launch.roles = none)")
    p.add_argument("--resume", metavar="ID", help="resume this coordinator conversation, or ask (as launch.resume)")
    p.add_argument("--attach", action="store_true",
                   help="then attach this terminal to window 0 (switch-client inside tmux); the owner's shortcut")


def slack_ok(values):
    if values["backends.owner-channel.name"] == "slack" and not os.environ.get(values["runtime.options.slack_webhook_env"]):
        print("crew: refusing to start: missing Slack webhook environment variable %s" % values["runtime.options.slack_webhook_env"])
        return False
    return True


def host_ok(values):
    """Refuse before any write when an engine the profile can use fails its adapter's host check (Codex: a host hook
    lacks stored trust)."""
    used = {values["engines.coordinator"], values.get("engines.fallback_engine")} | {
        e.split("/")[0] for k, order in values.items() if re.fullmatch(r"engines\.(roles\.)?\w+\.order", k) for e in order}
    for engine in harnesses.LAUNCHABLE:
        if engine in used and hasattr(harnesses.ADAPTERS[engine], "host_checks"):
            for status, check, detail, hint in harnesses.ADAPTERS[engine].host_checks():
                if status != "ok":
                    print("crew: refusing to start: %s: %s; %s" % (check, detail, hint))
                    return False
    return True


def builder_warnings(values):
    used = {e.split("/")[0] for k, order in values.items()
            if re.fullmatch(r"engines\.(roles\.)?\w+\.order", k) for e in order}
    for engine in used:
        adapter = harnesses.ADAPTERS.get(engine)
        if hasattr(adapter, "builder_checks"):
            for status, check, detail, hint in adapter.builder_checks(values):
                if status != "ok":
                    print("crew: warning before up: %s: %s; %s" % (check, detail, hint))


def install_ok(values, project):
    """Refuse before any write when paths.checkout is a clone of another repo (doctor's checkout row), tmux briefs
    would cite docs under a missing paths.mdstack (#1323), or a session sandbox leaves the checkout's .git unwritable
    with no sandbox_env (doctor's sandbox row, #1544)."""
    doctor = commands()["doctor"]
    for status, check, detail, hint in doctor.checkout_repo(values, project) + doctor.sandbox(values, project):
        if status == "fail":
            print("crew: refusing to start: %s: %s; %s" % (check, detail, hint))
            return False
    link = values.get("paths.mdstack", "<unset>")  # an unset or placeholder value names no link
    if values["runtime.name"] == "tmux" and not re.search(r"<[^<>]+>", link) and not os.path.isdir(
            os.path.abspath(os.path.expanduser(link))):
        print("crew: refusing to start: paths.mdstack %s is missing; run mdstack bootstrap" % link)
        return False
    return True


def render_briefs(args, project, state):
    """Render the role briefs into state/render; print the renderer's chatter only on failure."""
    with contextlib.redirect_stdout(io.StringIO()) as out, contextlib.redirect_stderr(out):
        code = crew_render.main(["--project", project, "--inputs", args.inputs, "--out", os.path.join(state, "render")] +
                                (["--org-profile", args.org_profile] if args.org_profile else []))
    if code:
        print(out.getvalue(), end="")
    return not code


def resume_ok(values):
    engine = values["engines.coordinator"]
    if launch(values, "resume") != "fresh" and engine not in harnesses.RESUMABLE:
        print("crew: refusing to start: launch.resume needs a %s coordinator, not %s" % (
            " or ".join(harnesses.RESUMABLE), engine))
        return False
    return True


def watcher(args, state, project=None):
    """Start the persistent watcher (`mdstack watch --persistent --detach`), which polls, routes and wakes the
    coordinator however its turns end (#1346); a no-op while one is armed. CREW_WATCHER=off leaves arming to the
    coordinator's one-shot watcher."""
    if os.environ.get("CREW_WATCHER") == "off":
        return
    project = os.path.abspath(project or args.project)
    org = ["--org-profile", os.path.abspath(args.org_profile)] if getattr(args, "org_profile", None) else []
    poll = shlex.join([CREW_BIN, "poll", "--once", "--project", project] + org)
    commands()["watch"].start_persistent(state, ["--source", poll, "--project", project] + org)


def coordinator_cmd(values, project_dir, state):
    """The coordinator's harness command; RuntimeError when the harness refuses the profile."""
    # ask opens the harness picker, which would take the pointer as a search term or id
    return shlex.join(coordinator_harness(values["engines.coordinator"], project_dir, state,
                                          values["runtime.options.permission_mode"], values, launch(values, "resume")))


def attach_hint(session):
    """The owner's attach line (on the crew's own tmux server, #818)."""
    return tmux.attach_hint(session)


def prior_crew(values, session):
    """The refusal line when session still runs on a backend other than the profile's, else None (#1653)."""
    prior = commands()["down"].prior_backend(values, session)
    return prior and "crew: refusing to start: %s still runs on %s, not session_backend %s; stop it with mdstack " \
        "down first" % (session, prior, tmux.name)


def launched(session):
    """Whether window 0 still holds a live coordinator after CREW_LAUNCH_SETTLE seconds (default 1): only a pane the
    backend reads as live counts, so a launch that exited, lost its session object or left no readable pane fails
    here, not after a "started" line (#1653)."""
    time.sleep(float(os.environ.get("CREW_LAUNCH_SETTLE", "1")))
    if not tmux.has_session(session):
        return False
    pane = tmux.pane(session, 0)
    return bool(pane) and pane["dead"] != "1"


def start(values, session, state, project_dir, env):
    """Open window 0 with the coordinator and verify it launched; 1 on a harness refusal or a failed launch."""
    try:
        cmd = coordinator_cmd(values, project_dir, state)
    except RuntimeError as e:
        print(e)
        return 1
    env = {"CREW_ROLE": "coordinator", "CREW_STATE": state, "CREW_IDENTITY": values["identities.coordinator.gh_user"],
           "CREW_BIN": CREW_BIN, "CREW_ROOT": crew_root(values), **env, **sandbox_env(values)}
    window = coordinator_window(values)
    private = {values["runtime.options.slack_webhook_env"]: os.environ[values["runtime.options.slack_webhook_env"]]} \
        if values["backends.owner-channel.name"] == "slack" else None
    try:
        tmux.new_session(session, window, project_dir, env, coordinator_launch(values, cmd, launch(values, "resume")),
                         private_env=private)
    except RuntimeError as e:
        print("crew: coordinator launch failed: %s" % e)
        return 1
    if not launched(session):
        try:  # a dead window 0 left behind would read as a running crew
            tmux.kill_session(session)
            kept = ""
        except RuntimeError as e:  # the backend refuses to close what it cannot probe
            kept = " (%s)" % e
        print("crew: coordinator launch failed: window 0 of %s exited, is gone or has no live pane; nothing "
              "started%s" % (session, kept))
        return 1
    show_icon(values, session, 0, "coordinator")
    print("crew: started %s (window 0 %s, %s); attach with: %s" % (
        session, window, values["engines.coordinator"], attach_hint(session)))
    return 0


def up_attach(args, verb="up --attach", ref=None):
    """mdstack up --attach (#1845), also mdstack start (#1919, verb names it in a refusal): refuse a crew pane or a
    foreign tmux client before any start, run mdstack up, then attach or switch the owner's terminal to window 0. A
    crew already running is attached even when up's role pass fails; a crew up could not start is not. A bare
    mdstack attach (#1942) passes --team with ref, one of its repos, to find the team's session."""
    if os.environ.get("CREW_ROLE"):
        print("crew: refusing %s: run from a crew pane (CREW_ROLE=%s); it is the owner's terminal shortcut" % (
            verb, os.environ["CREW_ROLE"]))
        return 2
    if args.role or args.team and ref is None:
        print("crew: refusing %s: it takes --project, not %s" % (verb, "a ROLE" if args.role else "--team"))
        return 2
    values, session, _ = profile(argparse.Namespace(project=ref or args.project, org_profile=args.org_profile),
                                 runtimes=("tmux", "session"))
    if values["runtime.name"] == "session":
        session = session_name(values)
    client = tmux.client_socket()
    if client and os.path.realpath(client) != os.path.realpath(tmux.socket_path()):
        print("crew: refusing %s: this tmux client is on another server (%s), not the crew's (%s); detach and "
              "retry" % (verb, client, tmux.socket_path()))
        return 1
    running = tmux.has_session(session)
    code = up(args)
    if code and not running:
        return code
    if not tmux.has_session(session):
        print("crew: %s is not running; nothing to attach" % session)
        return code or 1
    target = "=%s:0" % session
    return tmux.switch(target) if client else tmux.attach(target, read_only=False)


def run(args):
    return up_attach(args, ref=getattr(args, "team_ref", None)) if args.attach else up(args)


def up(args):
    if args.role:
        return up_role(args)
    if args.team:
        return team(args)
    values, session, state = profile(args, runtimes=("tmux", "session"))
    if args.resume:
        if args.resume not in ("fresh", "ask") and not crew_render.crew_config.LAUNCH_SESSION_ID.fullmatch(args.resume):
            print("crew: refusing to start: --resume expects fresh, ask or a session id ([A-Za-z0-9._:-])")
            return 2
        values["runtime.options.launch.resume"] = args.resume
    if values["runtime.name"] == "session":
        return session_up(args, values, state)
    if not slack_ok(values):
        return 1
    builder_warnings(values)
    if tmux.has_session(session):
        print("crew: %s already running; attach with: %s" % (session, attach_hint(session)))
        return start_roles(args, values, state)
    refusal = prior_crew(values, session)
    if refusal:
        print(refusal)
        return 1
    try:
        notes = role_notes(values, state, "coordinator")
    except RuntimeError as e:
        print(e)
        return 1
    if not host_ok(values) or not resume_ok(values) or not install_ok(values, args.project):
        return 1
    if not render_briefs(args, args.project, state):
        return 1
    if split(values) and not all(os.path.isfile(brief_src(state, b)) for b in ("coordinator-front-desk", "dispatcher-lead")):
        print("crew: refusing to start: wake_target = dispatcher-lead needs the rendered coordinator-front-desk and "
              "dispatcher-lead briefs (%s)" % os.path.join(state, "render", "runtime"))
        return 1
    record_binding(values, args.project, args)
    if notes:
        with open(window0_brief(values, state), "a", encoding="utf-8") as f:
            f.write(notes)
    if launch(values, "coordinator") == "none":
        print("crew: preflight ok; launch.coordinator = none, so no session started (render: %s)" %
              os.path.join(state, "render"))
        return 0
    project_dir = coordinator_dir(values, args.project)
    if not os.path.isdir(project_dir):
        print("crew: refusing to start: runtime.options.launch.cwd %s is not a directory" % project_dir)
        return 1
    coordinator = harnesses.ADAPTERS[values["engines.coordinator"]]
    if hasattr(coordinator, "coordinator_setup"):  # Claude Code: the Stop-hook turn-end guard
        coordinator.coordinator_setup(project_dir, state)
    reap_orphans(state)
    if start(values, session, state, project_dir, {"CREW_BRIEF": window0_brief(values, state),
                                                   "CREW_PROJECT": os.path.abspath(args.project),
                                                   **coordinator_env(values, state)}):
        return 1
    reconcile(state)
    watcher(args, state)
    return start_roles(args, values, state)


def start_roles(args, values, state):
    """Ensure the enabled leads and each lifecycle role's min, also when the session already runs: the mdstack up an
    incoming tmux runtime runs after its handoff ack starts the leads that ownership refused before it (#1082).
    lead.ensure keeps its ownership gate and is a no-op for a live lead; the floors count running instances."""
    roles = "none" if args.coordinator_only else launch(values, "roles")
    if roles == "tmux" and paused(state) is not None:  # window 0 only: a pause is ended by mdstack resume (#1714)
        print("crew: project paused; started no role windows (mdstack resume)")
        return 0
    if roles != "tmux":
        print("crew: launch.roles = %s; started no role windows" % roles)
        return 0
    for role in commands()["lead"].POOLS:
        if commands()["lead"].enabled(state, role) and commands()["lead"].ensure(args, role):
            return 1
    if split(values) and commands()["lead"].ensure(args, "dispatcher"):  # the split's wake handler (#2242)
        return 1
    for role, life in lifecycles().items():  # always-on and elastic floors
        for _ in range(life["min"] - len(instances(state, role))):
            if start_instance(args, values, state, role):
                return 1
    return 0


def session_name(values):
    """A session profile's tmux session, bound on the owner's default server (#1548); profile() binds none."""
    session = values.get("runtime.options.session") or "crew-%s-%s" % (values["repo.owner"], values["repo.name"])
    tmux.bind(session, "default")
    return session


def session_up(args, values, state):
    """mdstack up on a session profile (#1548): start, or report the attach line of, the interactive coordinator in its
    own tmux session; no role windows, lead pools or lifecycle instances, and no tmux Stop-hook guard."""
    session = session_name(values)
    if tmux.has_session(session):
        print("crew: %s already running; attach with: %s" % (session, attach_hint(session)))
        return 0
    try:
        notes = role_notes(values, state, "coordinator")
    except RuntimeError as e:
        print(e)
        return 1
    if not host_ok(values) or not resume_ok(values) or not install_ok(values, args.project):
        return 1
    if not render_briefs(args, args.project, state):
        return 1
    record_binding(values, args.project, args)
    brief = brief_src(state, "coordinator")
    if notes:
        with open(brief, "a", encoding="utf-8") as f:
            f.write(notes)
    if launch(values, "coordinator") == "none":
        print("crew: preflight ok; launch.coordinator = none, so no session started (render: %s)" %
              os.path.join(state, "render"))
        return 0
    project_dir = coordinator_dir(values, args.project)
    if not os.path.isdir(project_dir):
        print("crew: refusing to start: runtime.options.launch.cwd %s is not a directory" % project_dir)
        return 1
    if start(values, session, state, project_dir, {"CREW_BRIEF": brief, "CREW_PROJECT": os.path.abspath(args.project)}):
        return 1
    print("crew: session runtime; workers are dispatched per pass (docs/runtimes/session.md)")
    return 0


def coordinator_brief(root, repos, notes):
    """Write <team-root>/coordinator.md, one row per repo (its --project reference, state and rendered brief), and
    return its path."""
    team_name = os.path.basename(root)
    rows = "".join("| %s/%s | `%s` | `%s` | `%s` |\n" % (v["repo.owner"], v["repo.name"], os.path.abspath(ref), state,
                                                     brief_src(state, "coordinator")) for ref, v, state in repos)
    brief = os.path.join(root, "coordinator.md")
    with open(brief, "w", encoding="utf-8") as f:
        f.write("# Team coordinator: %s\n\nYou coordinate every repo of team `%s` from this window: one session, one "
                "coordinator, one state root (`%s`) with a subfolder per repo. For each repo, follow its rendered "
                "coordinator brief, pass its reference as `--project` to every crew command, and use its state "
                "directory as `CREW_STATE`. `$CREW_PROJECT` names the first repo; `$CREW_TEAM` is the team file.\n\n"
                "| Repo | --project | State | Brief |\n|---|---|---|---|\n%s%s" % (team_name, team_name, root, rows, notes))
    return brief


def team(args):
    """One instance for a team file: one session and coordinator, state root <state_dir>/<team>/ with a subfolder
    and render per repo. The coordinator's brief lists each repo's --project reference, state and rendered brief."""
    try:
        names = crew_render.crew_config.team_repos(args.team)
    except (OSError, ValueError) as e:
        print("crew: cannot read team file %s: %s" % (args.team, e))
        return 1
    if not names:
        print("crew: %s is not a team file (needs [team] and [repos.<name>])" % args.team)
        return 1
    repos = []
    for name in names:
        ref = "%s#%s" % (args.team, name)
        values, session, state = profile(argparse.Namespace(project=ref, org_profile=args.org_profile))
        repos.append((ref, values, state))
    values, root = repos[0][1], os.path.dirname(repos[0][2])
    if not slack_ok(values):
        return 1
    for _, v, _ in repos:
        builder_warnings(v)
    split_refs = [ref for ref, v, _ in repos if split(v)]
    if split_refs:  # #2242: the front desk / dispatcher split is single-project only; never start it half-wired
        print("crew: refusing to start: wake_target = dispatcher-lead (the front desk / dispatcher split) is not "
              "supported with up --team (%s); unset it or run each project with mdstack up --project" % ", ".join(split_refs))
        return 1
    if tmux.has_session(session):
        print("crew: %s already running; attach with: %s" % (session, attach_hint(session)))
        return team_reconcile(args, repos, root, session) or team_roles(args, repos)
    refusal = prior_crew(values, session)
    if refusal:
        print(refusal)
        return 1
    try:
        notes = role_notes(values, root, "coordinator")
    except RuntimeError as e:
        print(e)
        return 1
    if not host_ok(values) or not resume_ok(values) or not all(install_ok(v, ref) for ref, v, _ in repos):
        return 1
    for ref, v, state in repos:
        if not render_briefs(args, ref, state):
            return 1
        record_binding(v, ref, args)
        team_module.bind(state, v["team.name"], repo_id(v), work_context(ref, v)["project"], coordinator=ref == repos[0][0])
    if launch(values, "coordinator") == "none":
        print("crew: preflight ok; launch.coordinator = none, so no session started (render: %s)" % root)
        return 0
    brief = coordinator_brief(root, repos, notes)
    project_dir = os.path.dirname(os.path.abspath(args.team))
    coordinator = harnesses.ADAPTERS[values["engines.coordinator"]]
    if hasattr(coordinator, "coordinator_setup"):
        for _, _, state in repos:
            coordinator.coordinator_setup(project_dir, state)
    if start(values, session, root, project_dir, {"CREW_BRIEF": brief, "CREW_PROJECT": os.path.abspath(repos[0][0]),
                                                  "CREW_TEAM": os.path.abspath(args.team)}):
        return 1
    for ref, _, state in repos:
        reconcile(state)
        watcher(args, state, ref)
    return team_roles(args, repos)


def team_reconcile(args, repos, root, session):
    """A repeat up --team on a running session reconciles team.json against the team file (#1964, portable.md H1): a
    repo in the file and not bound gets the fresh start's steps; a bound repo no longer in it has its watcher stopped
    and its row dropped, its state kept. Every refusal comes before the first write. When the set changed, the
    coordinator and live lead briefs are regenerated and each window gets one inbox message naming its brief; no window
    restarts. No change writes nothing."""
    values, bound = repos[0][1], team_module.read(root)["repos"]
    added = [(ref, v, state) for ref, v, state in repos if repo_id(v) not in bound]
    removed = sorted(set(bound) - {repo_id(v) for _, v, _ in repos})
    if not added and not removed:
        return 0
    first = team_module.coordinator(root)
    for repo in removed:
        live = [n for n, _ in runs(bound[repo]["state"])]
        if repo == first or live:
            print("crew: refusing to remove %s: %s" % (repo, "the coordinator's $CREW_PROJECT names it; only a restart "
                                                       "changes that" if repo == first else
                                                       "live run(s) %s; stop or drain them first" % ", ".join(live)))
            return 1
    try:
        notes = role_notes(values, root, "coordinator")
    except RuntimeError as e:
        print(e)
        return 1
    if not all(install_ok(v, ref) for ref, v, _ in added):
        return 1
    coordinator = harnesses.ADAPTERS[values["engines.coordinator"]]
    for ref, v, state in added:
        if not render_briefs(args, ref, state):
            return 1
        record_binding(v, ref, args)
        team_module.bind(state, v["team.name"], repo_id(v), work_context(ref, v)["project"])
        if hasattr(coordinator, "coordinator_setup"):
            coordinator.coordinator_setup(os.path.dirname(os.path.abspath(args.team)), state)
        reconcile(state)
        watcher(args, state, ref)
        print("crew: added %s to the running team (state %s)" % (repo_id(v), state))
    for repo in removed:
        pid = commands()["down"].stop_watcher(bound[repo]["state"])
        if pid:
            print("crew: refusing to remove %s: its watcher (pid %s) is still armed" % (repo, pid if pid > 0 else "unknown"))
            return 1
        team_module.unbind(root, repo)
        print("crew: removed %s from the running team; its state %s is kept" % (repo, bound[repo]["state"]))
    project = team_module.read(root)["repos"][team_module.coordinator(root)]["project"]
    return team_notice(args, values, root, session, project, coordinator_brief(root, repos, notes))


def team_notice(args, values, root, session, project, brief):
    """Rewrite each live lead's brief from team.json, then send the coordinator and each live lead one refs-only
    `brief` message naming its brief (lead inboxes are at the team root); the nudge is the only typed text."""
    lead = commands()["lead"]
    windows = {n for _, n in tmux.list_windows(session)}
    targets = [(coordinator_window(values), brief)]
    for name, rec in lead.records(root):
        if name in windows:
            role = rec["role"].removesuffix("-lead")
            path = os.path.join(root, "leads", role + ".brief.md")
            with open(path, "w", encoding="utf-8") as f:
                f.write(lead.team_brief(root, role))
            targets.append((name, path))
    code = 0
    for window, path in targets:
        sent = commands()["send"].run(argparse.Namespace(project=project, org_profile=args.org_profile, window=window,
                                                         kind="brief", refs=[path], wait_ack=None))
        code = code or (sent not in (0, 4))  # 4: in the inbox, nudge unconfirmed
    return int(code)


def team_roles(args, repos):
    """One lead per enabled team pool, keyed (team, pool) at the team root (team §9.4, #1858); a repeat up finds it
    live and starts none. Each pool's lead is ensured through the first repo whose render, pause and ownership allow
    it: a repo refused there gets no work from this and does not stop the lead serving the others."""
    roles = "none" if args.coordinator_only else launch(repos[0][1], "roles")
    if roles != "tmux":
        print("crew: launch.roles = %s; started no role windows" % roles)
        return 0
    lead = commands()["lead"]
    for role in lead.POOLS:
        eligible = [(ref, v) for ref, v, state in repos if lead.enabled(state, role) and paused(state) is None]
        through = next((ref for ref, v in eligible if require_ownership(v)), None)
        if through and lead.ensure(argparse.Namespace(project=through, org_profile=args.org_profile, timeout=15), role):
            return 1
    return 0
