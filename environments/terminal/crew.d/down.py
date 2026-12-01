"""`mdstack down` stops a repo's tmux crew (SIGTERM then SIGKILL each pane process group first).

Usage: mdstack down --project FILE [--org-profile FILE] [--preserve] [--keep-grant]

Runs on a role host (#345) stop through the host's kill, which keeps unlanded work there; one the host cannot stop
(unlanded work, or the host unreachable) keeps its record, and down exits 1 naming it. Remote runs are stopped even
when the primary's session is gone.

Both modes first stop the armed watcher (SIGTERM; refuses if it outlives the grace), also with no session left (#1346).
--preserve is the maintenance stop before a migration (#1178): it stops the watcher and every pane's processes, but keeps each run's worktree, record, claim, inbox and status file.
An attended owner terminal previews finished grants before shutdown and offers `prune` confirmation. Authority is
edited only after successful teardown. --keep-grant, --preserve and noninteractive/role down skip pruning.
Plain down also removes regular runs/coordinator.* scratch files after a successful stop, or when nothing is running; symlinks stay.
After a session_backend switch, a crew the profile's backend cannot see is found and stopped on the backend that still
runs it (#1653).
"""
import contextlib
import fcntl
import glob
import os
import shutil
import signal
import time
from crew_shared import commands, kill_run, profile, remote_run, runs, stop_pane, tmux

WATCHER_GRACE = 5.0


def register(sub):
    p = sub.add_parser("down")
    p.add_argument("--project")
    p.add_argument("--org-profile")
    p.add_argument("--preserve", action="store_true", help="stop the watcher and panes; keep every run's work")
    p.add_argument("--keep-grant", action="store_true", help="skip the finished-grant preview and prune")


def watcher(state):
    """The armed watcher: the live PID in wake/watcher.pid, else wake/watcher.lock's holder (-1: unidentified), else
    None; a lost PID file never hides a live watcher (#1346)."""
    watch, wake = commands()["watch"], os.path.join(state, "wake")
    return watch.armed(os.path.join(wake, "watcher.pid")) or watch.holder(wake)


def stop_watcher(state):
    """SIGTERM the armed watcher and wait for it to exit and release its lock; what watcher() still finds after the
    grace (-1 when the lock holder cannot be identified, which is never signalled). A watcher that exits between
    the PID read and the signal counts as stopped (#1757); any other signal error still raises."""
    pid = watcher(state)
    if pid and pid > 0:
        with contextlib.suppress(ProcessLookupError):
            os.kill(pid, signal.SIGTERM)
        deadline = time.monotonic() + WATCHER_GRACE
        while watcher(state) and time.monotonic() < deadline:
            time.sleep(0.1)
    return watcher(state)


def prior_backend(values, session):
    """The installed backend other than the profile's on which session still runs, else None (#1653): a crew started
    before a session_backend switch. A backend that cannot answer is skipped; the profile's own is never probed here."""
    for name, adapter in tmux.backends.items():
        if name == tmux.name or not shutil.which(adapter.EXECUTABLE):
            continue
        adapter.bind(session, values.get("runtime.options.tmux_server") or "default")
        try:
            if adapter.has_session(session):
                return name
        except (RuntimeError, OSError, ValueError, KeyError):
            continue
    return None


def land_locked(state):
    """The land lock's path while another process holds it, else None."""
    lock = os.path.join(state, "locks", "merge.lock")
    if os.path.exists(lock):
        with open(lock) as f:
            try:
                fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                return lock
    return None


def clean_coordinator(state, keep_work):
    if not keep_work:
        for path in glob.glob(os.path.join(state, "runs", "coordinator.*")):
            if os.path.isfile(path) and not os.path.islink(path):
                os.remove(path)


def run(args):
    grant = commands()["grant"]
    _, _, state = profile(args, "worktree_root")
    plan = None
    if not getattr(args, "preserve", False) and not getattr(args, "keep_grant", False) and grant.attended(state):
        plan = grant.preview(args)
        if plan and not grant.confirm(plan):
            print("crew: grant kept; continuing shutdown")
            plan = None
    result = teardown(args)
    if result or plan is None:
        return result
    try:
        return grant.apply(args, plan)
    except (OSError, ValueError, KeyError, TypeError) as e:
        print("crew: grant refused after shutdown: " + str(e))
        return 1


def teardown(args):
    values, session, state = profile(args, "worktree_root")
    preserve = getattr(args, "preserve", False)
    keep_work = preserve or getattr(args, "keep_work", False)
    live = tmux.has_session(session)
    prior = None if live else prior_backend(values, session)
    if prior:
        print("crew: %s runs on %s, not session_backend %s; stopping it there" % (session, prior, tmux.name))
        tmux.name, live = prior, True
    remote = any(remote_run.host_of(rec) for _, rec in runs(state))  # they outlive the primary's session
    watching = watcher(state)
    if not live and not preserve and not remote and not watching:
        clean_coordinator(state, keep_work)
        print("crew: %s not running" % session)
        return 0
    lock = land_locked(state)
    if lock:
        print("crew: refusing down: the land lock %s is held" % lock)
        return 1
    pid = stop_watcher(state)  # first: a persistent watcher would restart what down stops (#1346)
    if pid:
        print("crew: refusing down: the watcher (pid %s) is still armed" % (pid if pid > 0 else "unknown"))
        return 1
    if preserve:
        args.keep_work = True
    if not live and not remote:
        clean_coordinator(state, keep_work)
        print("crew: %s not running; watcher stopped" % session)
        return 0
    windows = tmux.list_windows(session) if live else []
    if getattr(args, "keep_work", False):  # Offboarding stops writers before checking and archiving their work.
        held = [name for index, name in sorted(windows, reverse=True)
                if index != 0 and stop_pane(session, index)]
        held += [name for name, rec in runs(state) if remote_run.host_of(rec) and
                 remote_run.kill(values, name, rec, keep=True)["result"] != "ok"]
        if held:
            print("crew: refusing down: pane processes survived, or their host did not answer, in %s" % ", ".join(held))
            return 1
    else:
        held = [name for index, name in sorted(windows, reverse=True)  # coordinator last
                if index != 0 and kill_run(values, session, state, name)]
        held += [name for name, rec in list(runs(state)) if remote_run.host_of(rec) and kill_run(values, session, state, name)]
    if held:
        print("crew: refusing down: unlanded work or an unreachable host in %s; land it or mdstack kill --discard "
              "--reason" % ", ".join(held))
        return 1
    pgid = stop_pane(session, 0) if live else None
    if pgid:
        print("crew: refusing down: process group %d in window 0 survived SIGKILL" % pgid)
        return 1
    if live:
        tmux.kill_session(session)
    for _, rec in commands()["lead"].records(state):
        os.remove(commands()["lead"].record_path(state, rec["role"].removesuffix("-lead")))
    clean_coordinator(state, keep_work)
    print("crew: stopped %s" % session if live else "crew: %s not running; its remote runs stopped" % session)
    return 0
