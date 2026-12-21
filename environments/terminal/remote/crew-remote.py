#!/usr/bin/env python3
"""Hardened remote call: host entrypoint, runner and primary-side client (docs/runtimes/multi-device.md#remote-call-and-runner).

Usage: crew-remote.py --root DIR                                  (forced command: JSON request on stdin, reply on stdout)
       crew-remote.py --root DIR runner [--once] [--interval SECS]  (the host's user-level runner service)

Install on a host: the crew key's authorized_keys line is
`command="python3 <bundle>/environments/terminal/remote/crew-remote.py --root <root>",restrict,pty <key>`. The client (`call`) runs
`ssh <host> crew-host` with batch mode, strict host keys, no forwarding and bounded dead-peer timeouts. It takes only
the host's auth and host-key settings from the SSH config (`ssh -G`) and then runs with `-F none`, so no SendEnv,
SetEnv, forwarding or proxy from any config reaches the call; the entrypoint reads no environment but SSH_ORIGINAL_COMMAND
(and, for the host-wide working-copy claims, HOME, which sshd sets, or MDSTACK_COPY_CLAIMS, which it never forwards).
A request is one JSON object {verb, version, request_id?, ...}, never a shell string, never evaluated. Every reply
is {"result": "ok", ...}, {"result": "refused", "reason"} or {"result": "failed", "error"}, exit 0; only the client
yields {"result": "unreachable"}, on a transport failure. Refused: a verb outside the closed set or not built yet, a
different mdstack version, an SSH command other than crew-host, a `root` or path outside root, and a mutating verb
without a request id. Built verbs: `version` (with the host's os from uname); `check` (host readiness rows tools,
project mirror, logins, runner and capacity, plus capabilities when the call declares an os, the ssh listener
with a host OS adapter and an ssh_port, and linger on a systemd linux host, with projects and load, the reply mdstack host check reads); `prepare` (create or fetch
mirrors/<owner>__<repo>.git with the host's gh login) and `seed` (a forge-less host: fetch the primary's base64
one-ref git bundle into the mirror as refs/crew/heads/<sha>, and refs/heads/<branch> when given); `prepare` with
checkout=command instead runs the argv the host declares in checkout/<owner>__<repo>.json ({argv, path}; no shell,
cwd root, checked exit; nothing of it crosses SSH), requires `path` to exist, and records state/<owner>__<repo>/
checkout.json, which `check` with checkout=command reads for its `project checkout` row (#1035); both fail step
`capabilities` before any change when a declared `os` is not this host's, then make wt/
and state/<owner>__<repo>/, and a failed reply names its `step`. With a `toolkit` pin (tag, bundle_sha256,
transport) both also install that release into toolkit/mdstack-<v>/ with the shared verifier (docs/bootstrap.md Host toolkit, #945): staged under
toolkit/.staging-*, its record toolkit/<name>.json (pin, bundle digest, SHA-256 of every file) written last,
then state/<owner>__<repo>/toolkit.json names the version; a verified existing version is reused, any other is
moved aside only after the replacement verifies, so a refused one leaves the previous install in place. The
entrypoint writes no bytecode, so running it from the toolkit keeps every file hash. `prune` (with prepare or seed) then removes the toolkit versions and staging
leftovers that no state/*/toolkit.json names and lists them. `version` with a `toolkit` pin and `project` also
reports whether that project's pinned toolkit, its record and every file hash match the pin (host check row 2); `job` (refused unless `head` is a commit in the project mirror: a detached worktree
jobs/<job_id>/wt/ at head runs the closed command set in the background with a scrubbed env and writes
jobs/<job_id>/result.json; a retried job_id returns the first job; jobs past JOB_RETENTION are removed) and `result`
(`running`, or the result with capped log tails); `spawn` (needs the runner: fetch the run's ref into the mirror
without moving its refs, refuse unless it is the given sha, claim wt/<name> host-wide (copy-claim.py, #391; another
crew's claim refuses), add the detached worktree wt/<name>, write the brief and
the PR's review files under state/<owner>__<repo>/, start the harness in the runner session's window <owner>__<repo>/<window> and keep
the run record with its pane identity and the primary that spawned it; `relaunch` restarts a kept run in its own
worktree), `probe` (C5 liveness on this host's clock) and `kill` (stop the window, then remove the worktree and run
files unless it holds unlanded work, which is kept and listed; `discard` removes it anyway, `keep` only stops),
`attach` (the caller's TTY on the run's pane, read-only unless `rw`; the only verb that takes a TTY, with its request
base64url-encoded in the SSH command `crew-host <payload>` since stdin is the TTY; the key line is `restrict,pty`),
`capture` (the pane's screen) and `logs` (the tail of the run's newest step summary, never raw logs), and
`pull` (read-only: each named run's complete status lines past the primary's offset, from 0 when the primary's
prefix digest does not match, with the run's probe) and `send` (append a refs-only message to the run's inbox and
type the nudge `inbox: <id>` once, Enter retried only, no key into a dialog), #346.
Run verbs on a run from another primary are refused. A retried request id returns its first reply. The runner keeps the host's crew tmux session
alive, so runs outlive the SSH session, and writes runner.json under root as its heartbeat.
Engine login checks use a per-check login-probes request/result exchange with that runner, which executes the
harness status commands in its account session (gui/<uid> on macOS). Only booleans return; unavailable, stale
or mismatched results report unverified, and a down runner never requests a human login on that evidence.
"""
import argparse
import base64
import glob
import hashlib
import importlib.util
import json
import os
import platform
import re
import shlex
import shutil
import signal
import subprocess
import sys
import tarfile
import time
import uuid

sys.dont_write_bytecode = True  # loading crew-install.py must not add a .pyc to the hash-verified toolkit it runs from
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(HERE)))
VERBS = {"version", "check", "prepare", "spawn", "probe", "pull", "send", "kill", "logs", "capture", "attach",
         "seed", "job", "result"}
MUTATING = {"prepare", "spawn", "send", "kill", "seed", "job"}
REQUEST_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,63}")
PROJECT = re.compile(r"[A-Za-z0-9-]+__[A-Za-z0-9._-]+")  # owner__repo; a GitHub owner has no underscore
SHA = re.compile(r"[0-9a-f]{40}|[0-9a-f]{64}")
TAG = re.compile(r"v\d+\.\d+\.\d+(-rc\.\d+)?")
TEST_NAME = re.compile(r"test-[A-Za-z0-9._-]+\.py")  # dev/tests/*/test-*.py, a basename only
COMMANDS = {"check-repo", "tests", "evidence"}
JOB_ENV = {"PATH", "HOME", "LANG", "LC_ALL", "LC_CTYPE", "TMPDIR", "USER", "LOGNAME"}  # no token, agent or profile
JOB_RETENTION, TAIL, LOG_LINES = 7 * 86400, 4000, 500
PREPARE_TIMEOUT = 600
DISK_FLOOR = 1 << 30  # free bytes under root below which the capacity row fails
LOGGED_IN = r"Logged in to \S+ (account|as) %s(\s|$)"  # a `gh auth status` line, as mdstack doctor reads it
SESSION, INTERVAL = "crew-host", 30
LOGIN_TIMEOUT = 40  # below the client's 45s call timeout; results belong to one check only
UNAMES = {"Darwin": "macos", "Linux": "linux"}
ADAPTERS = {"macos", "linux"}  # hostos/<os>.py
SSH = ["ssh", "-F", "none", "-T", "-a", "-x", "-o", "BatchMode=yes", "-o", "StrictHostKeyChecking=yes",
       "-o", "ClearAllForwardings=yes", "-o", "ConnectTimeout=10", "-o", "ServerAliveInterval=5",
       "-o", "ServerAliveCountMax=2"]
WORD = re.compile(r"[A-Za-z0-9][A-Za-z0-9._/:-]{0,63}")  # a role, model, effort, gh login or primary name
REF = re.compile(r"refs/(heads|pull)/[A-Za-z0-9._/-]+")
VERDICT = re.compile(r"pr\d+-[0-9a-f]{7}-r\d+-[a-z]+\.md")  # verdicts/pr<n>-<sha7>-r<k>-<pass>.md
POINTER = "Read your brief at $CREW_BRIEF and follow it."  # crew_shared.POINTER and LAUNCH, built here from checked fields
LAUNCH = 'export GH_TOKEN="$(gh auth token --user "$CREW_IDENTITY")"; exec %s "%s"'
PULL_MAX = 1 << 18  # bytes of status lines one pull returns per window; the next pull resumes from there
MSG_ID = re.compile(r"\d{8}T\d{6}Z-[0-9a-f]{6}")  # an `mdstack send` message id, as send.py makes it
KIND = re.compile(r"[a-z][a-z0-9-]{0,31}")  # send.py's KIND and REF: refs only, never a diff or a log
MSG_REF = re.compile(r"#\d+|[0-9a-f]{40}|https://[^\s]+|[\w.~/-]+")
MAX_REF, MAX_LINE, ENTERS = 200, 1024, 3
KEEP = {"hostname", "user", "port", "identityfile", "identitiesonly", "certificatefile", "identityagent",
        "userknownhostsfile", "globalknownhostsfile", "hostkeyalias"}  # auth and host keys; never env, forwards, proxies


def version():
    path = os.path.join(ROOT, "VERSION")  # the release bundle's tag; a checkout is "dev"
    if not os.path.exists(path):
        return "dev"
    with open(path) as f:
        return f.read().strip()


def tmux():
    spec = importlib.util.spec_from_file_location("crew_tmux", os.path.join(os.path.dirname(HERE), "sessions", "tmux", "adapter.py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def load_harnesses():
    spec = importlib.util.spec_from_file_location("crew_harness", os.path.join(ROOT, "harnesses", "crew-harness.py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def host_os(declared):
    """(adapter or None, capabilities row or None) for the profile's declared os. The host's uname decides: a
    mismatch fails check 5; a match without an adapter yet still passes."""
    actual = UNAMES.get(platform.system(), platform.system().lower())
    if not isinstance(declared, str) or not declared:
        return None, None
    if declared != actual:
        return None, row("fail", "capabilities", "declared os %s, host is %s" % (declared, actual), "correct the profile")
    adapter = None
    if actual in ADAPTERS:
        spec = importlib.util.spec_from_file_location("crew_hostos_" + actual, os.path.join(HERE, "hostos", actual + ".py"))
        adapter = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(adapter)
    return adapter, row("ok", "capabilities", "os %s" % actual + ("" if adapter else " (no adapter yet)"))


def run_probe(argv):
    return probe(*argv)


def runner_state(root):
    try:
        with open(os.path.join(root, "runner.json")) as f:
            beat = json.load(f)
        fresh = time.time() - beat["beat"] <= 3 * beat["interval"]
    except (OSError, ValueError, KeyError, TypeError):
        return "down"
    return "up" if fresh and tmux().has_session(SESSION) else "down"


def sh(step, *argv):
    r = subprocess.run(argv, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=PREPARE_TIMEOUT)
    if r.returncode:
        raise Failed(step, r.stderr.strip()[-200:] or "exit %d" % r.returncode)
    return r.stdout


class Failed(Exception):
    def __init__(self, step, error):
        super().__init__(error)
        self.reply = dict(result="failed", step=step, error=error)


def project_step(handler):
    """Shared by prepare and seed: an owner__repo check, a failure that names its step, then the run directories."""
    def run(request, root):
        project = request.get("project")
        if not isinstance(project, str) or not PROJECT.fullmatch(project):
            return dict(result="refused", reason="project must be owner__repo")
        _, capabilities = host_os(request.get("os"))
        if capabilities and capabilities["status"] == "fail":
            return dict(result="failed", step="capabilities", error=capabilities["detail"])
        mirror = os.path.join(root, "mirrors", project + ".git")
        try:
            reply = handler(request, root, project, mirror)
        except Failed as e:
            return e.reply
        for path in ("wt", *(os.path.join("state", project, d) for d in ("status", "inbox", "verdicts"))):
            os.makedirs(os.path.join(root, path), exist_ok=True)
        if "toolkit" in request:
            try:
                reply["toolkit"] = install_toolkit(root, project, request["toolkit"], request["request_id"])
            except Failed as e:
                return e.reply
        if request.get("prune"):
            reply["pruned"] = prune_toolkit(root)
        return dict(reply, result="ok", mirror=os.path.relpath(mirror, root))
    return run


def copy_claim():
    """The host-wide working-copy claims (environments/terminal/copy-claim.py, #391)."""
    spec = importlib.util.spec_from_file_location("crew_copy_claim", os.path.join(ROOT, "environments", "terminal", "copy-claim.py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def crew_install():
    spec = importlib.util.spec_from_file_location("crew_install", os.path.join(ROOT, "scripts", "crew-install.py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def pin_install(pin):
    """The checked toolkit pin's [install] table: the primary's transport, with its SHA256SUMS digest or commit as
    the pin. Raises ValueError for a malformed pin."""
    transport = pin.get("transport") if isinstance(pin, dict) else None
    if not isinstance(pin, dict) or not isinstance(pin.get("tag"), str) or not TAG.fullmatch(pin["tag"]) or \
            not isinstance(pin.get("bundle_sha256"), str) or not re.fullmatch(r"[0-9a-f]{64}", pin["bundle_sha256"]):
        raise ValueError("toolkit pin needs a release tag and bundle_sha256")
    if transport is None:
        return {}
    kind = transport.get("kind") if isinstance(transport, dict) else None
    if kind not in ("url", "mirror", "git") or not isinstance(transport.get("location"), str):
        raise ValueError("toolkit pin transport needs kind url, mirror or git and a location")
    if kind == "git":
        if not isinstance(transport.get("commit"), str) or not SHA.fullmatch(transport["commit"]):
            raise ValueError("toolkit pin transport git needs a full commit")
        return {"source": kind, "location": transport["location"], "git_commit": transport["commit"]}
    if not isinstance(transport.get("sha256sums_sha256"), str) or \
            not re.fullmatch(r"[0-9a-f]{64}", transport["sha256sums_sha256"]):
        raise ValueError("toolkit pin transport needs sha256sums_sha256")
    return {"source": kind, "location": transport["location"], "sha256sums_digest": transport["sha256sums_sha256"]}


def file_hashes(bundle):
    """{relative path: sha256} for every entry under bundle; a symlink or special file hashes as its type."""
    hashes = {}
    for folder, dirs, files in os.walk(bundle):
        for name in files + [d for d in dirs if os.path.islink(os.path.join(folder, d))]:
            path = os.path.join(folder, name)
            rel = os.path.relpath(path, bundle)
            hashes[rel] = crew_install().digest(path) if os.path.isfile(path) and not os.path.islink(path) \
                else "not a regular file"
    return hashes


def toolkit_verified(root, pin):
    """None when toolkit/<bundle name> and its record match the pin and every file hash, else why not."""
    name = crew_install().bundle_name(pin["tag"])
    bundle, record_path = os.path.join(root, "toolkit", name), os.path.join(root, "toolkit", name + ".json")
    try:
        record = load(record_path)
    except (OSError, ValueError):
        return "%s has no record" % name
    want = dict(tag=pin["tag"], transport=pin.get("transport"))
    if (pin.get("transport") or {}).get("kind") != "git":
        want["bundle_sha256"] = pin["bundle_sha256"]
    if any(record.get(k) != v for k, v in want.items()):
        return "%s record differs from the primary's pin" % name
    if os.path.islink(bundle) or not os.path.isdir(bundle) or file_hashes(bundle) != record.get("files"):
        return "%s files differ from its record" % name
    return None


def toolkit_status(request, root):
    """Host check row 2: the project's toolkit.json names the pin's tag, and that version matches the pin."""
    pin, project = request["toolkit"], request.get("project")
    try:
        pin_install(pin)
    except ValueError as e:
        return dict(status="fail", detail=str(e))
    if not isinstance(project, str) or not PROJECT.fullmatch(project):
        return dict(status="fail", detail="project must be owner__repo")
    try:
        tag = load(os.path.join(root, "state", project, "toolkit.json"))["tag"]
    except (OSError, ValueError, KeyError, TypeError):
        return dict(status="fail", detail="%s pins no toolkit on this host; run mdstack host prepare" % project)
    if tag != pin["tag"]:
        return dict(status="fail", detail="%s pins %s on this host, the primary %s" % (project, tag, pin["tag"]))
    why = toolkit_verified(root, pin)
    return dict(status="fail", detail=why) if why else dict(status="ok", detail="mdstack %s verified" % tag)


def prune_toolkit(root):
    """Remove toolkit versions and staging leftovers that no project's toolkit.json names; return their names."""
    toolkit, state = os.path.join(root, "toolkit"), os.path.join(root, "state")
    pinned = set()
    for project in os.listdir(state) if os.path.isdir(state) else []:
        try:
            pinned.add(crew_install().bundle_name(load(os.path.join(state, project, "toolkit.json"))["tag"]))
        except (OSError, ValueError, KeyError, TypeError):
            pass
    removed = []
    for name in sorted(os.listdir(toolkit)) if os.path.isdir(toolkit) else []:
        if not name.startswith((".staging-", "mdstack-")) or name.removesuffix(".json") in pinned:
            continue
        path = os.path.join(toolkit, name)
        if os.path.isdir(path) and not os.path.islink(path):
            shutil.rmtree(path)
        else:
            os.remove(path)
        removed.append(name)
    return removed


def install_toolkit(root, project, pin, request_id):
    """Install the pinned release into toolkit/ (reuse a verified one), then point the project at it."""
    try:
        install = pin_install(pin)
    except ValueError as e:
        raise Failed("toolkit", str(e))
    toolkit, name = os.path.join(root, "toolkit"), crew_install().bundle_name(pin["tag"])
    bundle, record_path = os.path.join(toolkit, name), os.path.join(toolkit, name + ".json")
    state = "reused"
    if toolkit_verified(root, pin):
        state = "installed"
        staging = os.path.join(toolkit, ".staging-" + request_id)
        os.makedirs(staging, exist_ok=True)
        try:
            try:
                sha, _, _ = crew_install().fetch(install, pin["tag"], os.path.join(staging, name))
            except (OSError, ValueError, tarfile.TarError) as e:
                raise Failed("toolkit", str(e)[-200:])
            if install.get("source") != "git" and sha != pin["bundle_sha256"]:
                raise Failed("toolkit", "bundle sha256 %s differs from the primary's pin %s" % (sha, pin["bundle_sha256"]))
            record = dict(tag=pin["tag"], transport=pin.get("transport"), bundle_sha256=sha,
                          files=file_hashes(os.path.join(staging, name)))
            save(os.path.join(staging, name + ".json"), record)
            if os.path.lexists(record_path):
                os.replace(record_path, os.path.join(staging, "old.json"))
            if os.path.lexists(bundle):
                os.replace(bundle, os.path.join(staging, "old"))
            os.replace(os.path.join(staging, name), bundle)
            os.replace(os.path.join(staging, name + ".json"), record_path)
        finally:
            shutil.rmtree(staging, ignore_errors=True)
    os.makedirs(os.path.join(root, "state", project), exist_ok=True)
    save(os.path.join(root, "state", project, "toolkit.json"), dict(tag=pin["tag"]))
    return dict(tag=pin["tag"], state=state)


def declared_checkout(root, project):
    """(argv, path) from checkout/<owner>__<repo>.json under root, the host's own declaration (#1035)."""
    try:
        decl = load(os.path.join(root, "checkout", project + ".json"))
        argv, path = decl["argv"], decl["path"]
    except (OSError, ValueError, KeyError, TypeError):
        raise Failed("checkout", "no valid checkout/%s.json under root: needs argv and path" % project)
    if not (isinstance(argv, list) and argv and all(isinstance(a, str) and a for a in argv)
            and isinstance(path, str) and path):
        raise Failed("checkout", "checkout/%s.json: argv must be a non-empty list of strings, path a string" % project)
    return argv, os.path.join(root, os.path.expanduser(path))


def run_checkout(root, project):
    """Run the declared checkout command (argv, no shell, cwd root, checked exit), then record the checkout."""
    argv, path = declared_checkout(root, project)
    try:
        r = subprocess.run(argv, cwd=root, stdin=subprocess.DEVNULL, capture_output=True, text=True,
                           timeout=PREPARE_TIMEOUT)
    except (OSError, subprocess.TimeoutExpired) as e:
        raise Failed("checkout", str(e)[-200:])
    if r.returncode:
        raise Failed("checkout", r.stderr.strip()[-200:] or "exit %d" % r.returncode)
    if not os.path.isdir(path):
        raise Failed("checkout", "declared path %s missing after the command ran" % path)
    os.makedirs(os.path.join(root, "state", project), exist_ok=True)
    save(os.path.join(root, "state", project, "checkout.json"), dict(path=path, at=int(time.time())))
    return dict(step="checkout", path=path)


def checkout_row(root, project):
    """The `project checkout` row: the declaration is valid and its path is the one the last prepare recorded."""
    try:
        _, path = declared_checkout(root, project)
        ran = load(os.path.join(root, "state", project, "checkout.json")).get("path") == path
    except (Failed, OSError, ValueError, AttributeError):
        ran = False
    if not ran or not os.path.isdir(path):
        return row("fail", "project checkout", "%s checkout command has not run" % project, "run mdstack host prepare")
    return row("ok", "project checkout", "%s at %s" % (project, path))


@project_step
def prepare(request, root, project, mirror):
    """Create the project mirror with the host's own gh login, or fetch it; or run the declared checkout command."""
    if request.get("checkout") == "command":
        return run_checkout(root, project)
    if os.path.isdir(mirror):
        sh("fetch", "git", "-C", mirror, "fetch", "--quiet", "--prune", "origin")
        return dict(step="fetch")
    sh("clone", "gh", "repo", "clone", project.replace("__", "/", 1), mirror, "--", "--mirror", "--quiet")
    return dict(step="clone")


@project_step
def seed(request, root, project, mirror):
    """Forge-less host: fetch the primary's one-ref bundle into the mirror as refs/crew/heads/<sha> (and `branch`)."""
    data = base64.b64decode(request.get("bundle", ""), validate=True)
    bundle = os.path.join(root, "requests", request["request_id"] + ".bundle")
    os.makedirs(os.path.dirname(bundle), exist_ok=True)
    with open(bundle, "wb") as f:
        f.write(data)
    try:
        if not os.path.isdir(mirror):
            sh("init", "git", "init", "--quiet", "--bare", mirror)
        heads = sh("verify", "git", "-C", mirror, "bundle", "list-heads", bundle).split()
        if len(heads) != 2:
            raise Failed("verify", "bundle must carry exactly one ref")
        sh("fetch", "git", "-C", mirror, "fetch", "--quiet", bundle, heads[1])
        sh("fetch", "git", "-C", mirror, "update-ref", "refs/crew/heads/" + heads[0], heads[0])
        if request.get("branch"):
            sh("branch", "git", "-C", mirror, "update-ref", "refs/heads/" + str(request["branch"]), heads[0])
    finally:
        os.remove(bundle)
    return dict(step="seed", tip=heads[0])


def load(path):
    with open(path) as f:
        return json.load(f)


def save(path, data):
    with open(path + ".tmp", "w") as f:
        json.dump(data, f)
    os.replace(path + ".tmp", path)


def job_refusal(commands, tests):
    """Why the command list falls outside the closed set, or None; `tests` is the head's dev/tests/<module>/ file names."""
    if not isinstance(commands, list) or not commands:
        return "commands must be a non-empty list"
    for c in commands:
        kind = c.get("command") if isinstance(c, dict) else None
        if kind not in COMMANDS:
            return "command %r not in the closed set" % (kind,)
        files = c.get("files")
        if kind == "tests" and not (isinstance(files, list) and files and all(
                isinstance(f, str) and TEST_NAME.fullmatch(f) and f in tests for f in files)):
            return "tests must name dev/tests/*/test-*.py files at head"
        argv, extra = c.get("argv"), [c.get("setup"), c.get("label")]
        if kind == "evidence" and not (isinstance(argv, list) and argv and all(isinstance(a, str) for a in argv)
                                       and all(x is None or isinstance(x, str) for x in extra)):
            return "evidence needs an argv list and optional setup and label strings"
    if sum(c["command"] == "evidence" for c in commands) > 1:
        return "one evidence capture per job"
    return None


def job_argv(c, job_dir):
    if c["command"] == "check-repo":
        return [sys.executable, "scripts/check-repo.py"]
    if c["command"] == "tests":
        return [sys.executable, "scripts/run-tests.py", *c["files"]]  # run-tests finds each name under dev/tests/
    return [sys.executable, "scripts/evidence-cli.py", *(["--label", c["label"]] if c.get("label") else []),
            *(["--setup", os.path.join(job_dir, "setup.sh")] if c.get("setup") else []), "--", *c["argv"]]


def sweep(root):
    jobs = os.path.join(root, "jobs")
    for name in os.listdir(jobs) if os.path.isdir(jobs) else []:
        path = os.path.join(jobs, name)
        if time.time() - os.path.getmtime(path) > JOB_RETENTION:
            shutil.rmtree(path)
    for mirror in [os.path.join(root, "mirrors", m) for m in os.listdir(os.path.join(root, "mirrors"))] \
            if os.path.isdir(os.path.join(root, "mirrors")) else []:
        subprocess.run(["git", "-C", mirror, "worktree", "prune"], stdin=subprocess.DEVNULL, capture_output=True)


def job(request, root):
    """Start the closed command set at `head` in jobs/<job_id>/wt/, detached; a retried job_id returns the first."""
    job_id = request.get("job_id")
    if not isinstance(job_id, str) or not REQUEST_ID.fullmatch(job_id):
        return dict(result="refused", reason="job_id must match %s" % REQUEST_ID.pattern)
    sweep(root)
    job_dir = os.path.join(root, "jobs", job_id)
    if os.path.exists(os.path.join(job_dir, "job.json")):
        first = load(os.path.join(job_dir, "job.json"))
        done = os.path.exists(os.path.join(job_dir, "result.json"))
        return dict(result="ok", job_id=job_id, head=first["head"], status="done" if done else "running", retried=True)
    project, head = request.get("project"), request.get("head")
    mirror = os.path.join(root, "mirrors", "%s.git" % project)
    if not isinstance(project, str) or not PROJECT.fullmatch(project) or not os.path.isdir(mirror):
        return dict(result="refused", reason="project mirror not prepared")
    if not (isinstance(head, str) and SHA.fullmatch(head) and subprocess.run(
            ["git", "-C", mirror, "cat-file", "-e", head + "^{commit}"], capture_output=True).returncode == 0):
        return dict(result="refused", reason="head not in the host mirror")
    tests = sh("tree", "git", "-C", mirror, "ls-tree", "-r", "--name-only", head, "dev/tests/").split()
    reason = job_refusal(request.get("commands"), {os.path.basename(t) for t in tests if t.count("/") == 3})
    if reason:
        return dict(result="refused", reason=reason)
    os.makedirs(job_dir, exist_ok=True)
    try:
        sh("worktree", "git", "-C", mirror, "worktree", "add", "--quiet", "--detach", os.path.join(job_dir, "wt"), head)
    except Failed as e:
        return e.reply
    setup = next((c["setup"] for c in request["commands"] if c.get("setup")), None)
    if setup:
        with open(os.path.join(job_dir, "setup.sh"), "w") as f:
            f.write(setup)
    save(os.path.join(job_dir, "job.json"), dict(project=project, head=head, commands=request["commands"]))
    env = {k: v for k, v in os.environ.items() if k in JOB_ENV}
    subprocess.Popen([sys.executable, os.path.abspath(__file__), "--root", root, "job", job_id], env=env,
                     stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                     start_new_session=True)
    return dict(result="ok", job_id=job_id, head=head, status="running")


def run_job(root, job_id):
    """The detached job runner: each command in turn, its output in a log on the host, then result.json."""
    job_dir = os.path.join(root, "jobs", job_id)
    spec, results = load(os.path.join(job_dir, "job.json")), []
    for i, c in enumerate(spec["commands"]):
        log, start = os.path.join("jobs", job_id, "%d-%s.log" % (i, c["command"])), time.monotonic()
        with open(os.path.join(root, log), "w") as f:
            code = subprocess.run(job_argv(c, job_dir), cwd=os.path.join(job_dir, "wt"), stdin=subprocess.DEVNULL,
                                  stdout=f, stderr=subprocess.STDOUT).returncode
        results.append(dict(command=c["command"], exit=code, duration=round(time.monotonic() - start, 1), log=log))
    save(os.path.join(job_dir, "result.json"), dict(job_id=job_id, head=spec["head"], commands=results))
    return 0


def result(request, root):
    job_id = request.get("job_id")
    job_dir = os.path.join(root, "jobs", str(job_id))
    if not isinstance(job_id, str) or not REQUEST_ID.fullmatch(job_id) or not os.path.isdir(job_dir):
        return dict(result="refused", reason="unknown job")
    if not os.path.exists(os.path.join(job_dir, "result.json")):
        return dict(result="ok", job_id=job_id, status="running")
    done = load(os.path.join(job_dir, "result.json"))
    for c in done["commands"]:
        with open(os.path.join(root, c["log"]), errors="replace") as f:
            c["tail"] = f.read()[-TAIL:]
    return dict(done, result="ok", status="done")


def version_verb(request, root):
    reply = dict(result="ok", version=version(), runner=runner_state(root),
                 os=UNAMES.get(platform.system(), platform.system().lower()))
    if "toolkit" in request:
        reply["toolkit"] = toolkit_status(request, root)
    return reply


def probe(*argv):
    """(exit code, stdout and stderr) of a read-only command; 127 when it is missing or hangs."""
    try:
        r = subprocess.run(argv, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=30)
    except (OSError, subprocess.TimeoutExpired):
        return 127, ""
    return r.returncode, r.stdout + r.stderr


def row(status, check, detail, hint=None):
    return dict(status=status, check=check, detail=detail, **({"hint": hint} if hint else {}))


def runner_logins(root, engines):
    """Request engine status from the account session, never from the SSH process. None means unverified."""
    if not engines:
        return {}
    if runner_state(root) != "up":
        return None
    queue = os.path.join(root, "login-probes")
    ident = uuid.uuid4().hex
    directory = os.path.join(queue, ident)
    try:
        os.makedirs(queue, exist_ok=True)
        os.mkdir(directory)
    except OSError:
        return None
    started = time.time()
    try:
        with open(os.path.join(directory, "request.tmp"), "w") as f:
            json.dump(dict(id=ident, engines=engines, time=started), f)
        os.replace(os.path.join(directory, "request.tmp"), os.path.join(directory, "request.json"))
        deadline = time.monotonic() + LOGIN_TIMEOUT
        while time.monotonic() < deadline:
            try:
                with open(os.path.join(directory, "result.json")) as f:
                    result = json.load(f)
                statuses = result["statuses"]
                if result["id"] == ident and result["engines"] == engines and \
                        started <= result["time"] <= time.time() and \
                        time.time() - result["time"] <= LOGIN_TIMEOUT and \
                        isinstance(statuses, dict) and set(statuses) == set(engines) and \
                        all(type(value) is bool for value in statuses.values()):
                    return statuses
                return None
            except FileNotFoundError:
                time.sleep(0.1)
            except (OSError, ValueError, KeyError, TypeError):
                return None
        return None
    except OSError:
        return None
    finally:
        shutil.rmtree(directory, ignore_errors=True)


def login_probes(root):
    """Runner-only queue consumer: allow adapter engine ids, store booleans, discard command output."""
    paths = glob.glob(os.path.join(root, "login-probes", "*", "request.json"))
    if not paths:
        return
    harnesses = load_harnesses()
    for path in paths:
        directory = os.path.dirname(path)
        if os.path.exists(os.path.join(directory, "result.json")):
            continue
        try:
            with open(path) as f:
                request = json.load(f)
            engines = request["engines"]
            if request["id"] != os.path.basename(directory) or not isinstance(engines, list) or \
                    not all(isinstance(e, str) and e in harnesses.ENGINES for e in engines) or \
                    not 0 <= time.time() - request["time"] <= LOGIN_TIMEOUT:
                continue
            statuses = {e: probe(*harnesses.login_status(e))[0] == 0 for e in engines}
            with open(os.path.join(directory, "result.tmp"), "w") as f:
                json.dump(dict(id=request["id"], engines=engines, time=time.time(), statuses=statuses), f)
            os.replace(os.path.join(directory, "result.tmp"), os.path.join(directory, "result.json"))
        except (OSError, ValueError, KeyError, TypeError):
            continue  # the caller may have timed out and removed its request


def check_verb(request, root):
    """Host readiness for one project, read-only: rows tools, project mirror, logins, runner and capacity, the
    prepared projects (mirrors/) and the load (jobs still running). `fix` repairs nothing yet; hints name the step."""
    project, branch = request.get("project"), request.get("default_branch")
    if not isinstance(project, str) or not PROJECT.fullmatch(project) or not isinstance(branch, str):
        return dict(result="refused", reason="check needs project=owner__repo and default_branch")
    forge = request.get("forge", True) is not False
    engines = (request.get("capabilities") or {}).get("engines") or []
    adapter, capabilities = host_os((request.get("capabilities") or {}).get("os"))
    harnesses = load_harnesses()  # engine name -> CLI and login check, from the harness adapters
    tools = ["git", "tmux"] + (["gh"] if forge else []) + [harnesses.CLI.get(e, e) for e in engines] \
        + (adapter.TOOLS if adapter else [])
    missing = [t for t in tools if not shutil.which(t)]
    checks = [row("fail", "tools", "missing " + ", ".join(missing), "install them on the host") if missing
              else row("ok", "tools", ", ".join(tools))]
    mirror, bin_dir = os.path.join(root, "mirrors", project + ".git"), request.get("toolchain_bin")
    if request.get("checkout") == "command":
        checks.append(checkout_row(root, project))
        if bin_dir and not os.path.isdir(os.path.expanduser(str(bin_dir))):
            checks.append(row("fail", "project mirror", "toolchain_bin %s missing" % bin_dir, "fix toolchain_bin"))
    elif probe("git", "-C", mirror, "rev-parse", "--verify", "--quiet", "refs/heads/" + branch)[0]:
        checks.append(row("fail", "project mirror", "%s has no %s" % (project, branch), "run mdstack host prepare"))
    elif bin_dir and not os.path.isdir(os.path.expanduser(str(bin_dir))):
        checks.append(row("fail", "project mirror", "toolchain_bin %s missing" % bin_dir, "fix toolchain_bin"))
    else:
        checks.append(row("ok", "project mirror", "%s has %s" % (project, branch)))
    code, out = probe("gh", "auth", "status")
    if not forge:
        checks.append(row("fail", "logins", "gh logged in") if code == 0 else row("ok", "logins", "no forge login"))
    else:
        users = sorted(set((request.get("identities") or {}).values()))
        absent = [u for u in users if not re.search(LOGGED_IN % re.escape(str(u)), out)]
        statuses = runner_logins(root, engines)
        absent += [e for e in engines if statuses is not None and not statuses[e]]
        checks.append(row("unverified", "logins", "engine logins unverified: " + ", ".join(engines),
                          "start the runner in the account session and retry") if statuses is None else
                      row("human", "logins", "not logged in: " + ", ".join(absent), "log in on the host") if absent
                      else row("ok", "logins", "logged in: " + ", ".join(users + list(engines))))
    service = "; %s %s" % (adapter.NAME, adapter.status(run_probe, os.getuid())) if adapter else ""
    checks.append(row("ok", "runner", "up" + service) if runner_state(root) == "up" else
                  row("fail", "runner", "down" + service, "start crew-remote.py --root <root> runner as a user service"))
    checks += getattr(adapter, "service_rows", lambda *_: [])(run_probe, os.getuid())
    checks += [capabilities] if capabilities else []
    if adapter and isinstance(request.get("ssh_port"), int):
        checks.append(adapter.listener_row(run_probe, request["ssh_port"]))
    jobs = os.path.join(root, "jobs")
    load = sum(not os.path.exists(os.path.join(jobs, j, "result.json")) for j in
               (os.listdir(jobs) if os.path.isdir(jobs) else []))
    free = shutil.disk_usage(root).free
    checks.append(row("ok" if free >= DISK_FLOOR else "fail", "capacity", "%.1f GiB free, %d running" % (
        free / (1 << 30), load), None if free >= DISK_FLOOR else "free disk under root"))
    mirrors = os.path.join(root, "mirrors")
    projects = {m[:-4] for m in (os.listdir(mirrors) if os.path.isdir(mirrors) else []) if m.endswith(".git")}
    projects |= {os.path.basename(os.path.dirname(p)) for p in glob.glob(os.path.join(root, "state", "*", "checkout.json"))}
    return dict(result="ok", checks=checks, projects=sorted(projects), load=load)


def run_record(request, root):
    """(state dir, record path, record or None) of the request's run, or a refusal string."""
    project, window, primary = request.get("project"), request.get("window"), request.get("primary")
    if not (isinstance(project, str) and PROJECT.fullmatch(project)) or not (
            isinstance(window, str) and REQUEST_ID.fullmatch(window)) or not (isinstance(primary, str) and WORD.fullmatch(primary)):
        return "needs project=owner__repo, a window name and the primary"
    state = os.path.join(root, "state", project)
    path = os.path.join(state, "runs", window + ".json")
    rec = load(path) if os.path.exists(path) else None
    if rec and rec["primary"] != primary:
        return "run %s belongs to primary %s" % (window, rec["primary"])
    return state, path, rec


def window_name(request):
    """The run's window in the shared runner session, named <owner>__<repo>/<window> so projects never collide."""
    return "%s/%s" % (request["project"], request["window"])


def find_window(request):
    return next((i for i, n in tmux().list_windows(SESSION) if n == window_name(request)), None)


def start_time(pid):
    adapter, _ = host_os(UNAMES.get(platform.system()))
    return adapter.start_time(run_probe, pid) if adapter and pid else "missing"


def stop(pid, grace=2.0):
    """SIGTERM the pane's process group, SIGKILL it after grace seconds; the pgid if it survives."""
    try:
        pgid = os.getpgid(int(pid))
    except (ProcessLookupError, ValueError, TypeError):
        return None
    if pgid <= 1 or pgid == os.getpgrp():
        return None
    for sig in (signal.SIGTERM, signal.SIGKILL):
        try:
            os.killpg(pgid, sig)
        except (ProcessLookupError, PermissionError):  # macOS answers EPERM for a group of zombies only
            return None
        deadline = time.monotonic() + grace
        while time.monotonic() < deadline:
            try:
                os.killpg(pgid, 0)
            except (ProcessLookupError, PermissionError):
                return None
            time.sleep(0.05)
    return pgid


POLICY_SCHEMA = 1
POLICY_KEY = re.compile(r"engines(\.[a-z][a-z0-9_-]*){1,3}")
ENV_NAME = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")
POLICY_VALUE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._/:\[\]-]{0,127}")  # an engine, <engine>/<model> or effort


def policy_revision(keys):
    """The content revision of an engine-policy subset, the same on the primary (_remote.py) and here."""
    return hashlib.sha256(json.dumps(keys, sort_keys=True, separators=(",", ":")).encode()).hexdigest()[:16]


def engine_policy(request, rec, adapter):
    """(keys, None) or (None, refusal) for the primary's engine policy (docs/runtimes/multi-device.md). A request
    without one keeps host defaults. Refuse an unsupported schema, a revision that does not match its keys, a
    relaunch whose recorded revision differs from this host's, a tuple outside the role's (else the tier's) order
    and effort, a model or role the host's adapter does not declare, or an unset [engines.env] name. Diagnostics name
    keys, never values."""
    policy = request.get("engine_policy")
    if policy is None:
        return {}, None
    if not isinstance(policy, dict) or policy.get("schema") != POLICY_SCHEMA:
        return None, "unsupported engine policy schema %r" % (policy.get("schema") if isinstance(policy, dict) else None)
    keys, prov = policy.get("keys"), policy.get("provenance")
    if not isinstance(keys, dict) or not isinstance(prov, dict) or not all(
            POLICY_KEY.fullmatch(k) and (isinstance(v, str) and POLICY_VALUE.fullmatch(v) or isinstance(v, list) and all(
                isinstance(e, str) and (ENV_NAME if k.startswith("engines.env.") else POLICY_VALUE).fullmatch(e)
                for e in v))
            for k, v in keys.items()) or not all(isinstance(v, str) and WORD.fullmatch(v) for v in prov.values()) or \
            not (isinstance(request.get("tier"), str) and WORD.fullmatch(request["tier"])):
        return None, "invalid engine policy"
    role, tier = request["role"], request.get("tier")
    tuple_ = "%s/%s/%s" % (request["engine"], request["model"], request["effort"])
    diag = "role %s, tier %s, %s" % (role, tier, tuple_)
    observed = policy_revision(keys)
    if observed != policy.get("revision"):
        return None, "engine policy drift: expected revision %s, observed %s; %s" % (policy.get("revision"), observed, diag)
    held = (rec or {}).get("engine_policy") if request.get("relaunch") else None
    if held and held.get("revision") != request.get("policy_base"):
        differ = sorted(k for k in set(keys) | set(held.get("keys", {})) if keys.get(k) != held.get("keys", {}).get(k))
        return None, "stale engine policy: host revision %s, primary recorded %s; %s; differing keys: %s" % (
            held.get("revision"), request.get("policy_base"), diag, ", ".join(differ) or "none")
    key = "engines.roles.%s.order" % role if "engines.roles.%s.order" % role in keys else "engines.%s.order" % tier
    if request["engine"] + "/" + request["model"] not in keys.get(key, []) or \
            request["effort"] != keys.get("engines.%s.effort" % tier):
        return None, "engine policy mismatch: %s not in %s (from %s) at %s; %s" % (
            tuple_, key, prov.get(key, "unknown"), "engines.%s.effort" % tier, diag)
    models, roles = getattr(adapter, "MODELS", None), getattr(adapter, "ROLES", None)
    if models and request["model"] not in models or roles and role not in roles:
        return None, "capability mismatch: this host's %s adapter does not run %s; %s" % (
            request["engine"], "model " + request["model"] if models and request["model"] not in models
            else "role " + role, diag)
    unset = [n for n in keys.get("engines.env." + request["engine"], []) if not os.environ.get(n)]
    if unset:  # names travel; each host supplies its own values
        return None, "engine %s needs %s set on this host ([engines.env]), never copied from the primary; %s" % (
            request["engine"], unset[0], diag)
    return keys, None


def ownership_profile(request, root, state, policy=None):
    """Write a validated, host-local profile, never an ownership verdict. The CLI reads GitHub live. The engine
    policy's keys resolve here as on the primary."""
    inputs = request.get("ownership")
    required = {"repo.owner", "repo.name", "repo.default_branch", "runtime.name", "identities.owners"}
    allowed = required | {"repo.control_item", "runtime.instance"}
    if not isinstance(inputs, dict) or not required <= inputs.keys() or any(
            k not in allowed and not re.fullmatch(r"identities\.[a-z][a-z-]*\.gh_user", k) for k in inputs):
        return None, "spawn needs resolved ownership inputs"
    if not all(isinstance(inputs[k], str) for k in ("repo.owner", "repo.name")) or \
            inputs["repo.owner"] + "__" + inputs["repo.name"] != request["project"]:
        return None, "ownership project mismatch"
    tables = {}
    for key, value in {**inputs, **(policy or {})}.items():
        table, leaf = key.rsplit(".", 1)
        tables.setdefault(table, {})[leaf] = value
    tables["paths"] = dict(state_dir=os.path.join(root, "state"), worktree_root=os.path.join(root, "wt"),
                           mdstack=ROOT)
    path = os.path.join(state, "runs", request["window"] + ".project.toml")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    try:
        with open(path + ".tmp", "w", encoding="utf-8") as f:
            for table, fields in tables.items():
                f.write("[" + ".".join(json.dumps(part) for part in table.split(".")) + "]\n")
                for key, value in fields.items():
                    f.write(json.dumps(key) + " = " + json.dumps(value) + "\n")
        spec = importlib.util.spec_from_file_location("remote_profile", os.path.join(ROOT, "core", "crew-render.py"))
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        _, problems = module.resolve(path + ".tmp", None)
        if problems:
            return None, "invalid ownership profile: " + "; ".join(problems)
        os.replace(path + ".tmp", path)
    finally:
        if os.path.exists(path + ".tmp"):
            os.remove(path + ".tmp")
    return path, None


def spawn_verb(request, root):
    """Start a role run in the runner's tmux session, so it outlives this call: fetch `ref` into the mirror (it must
    be `sha`), add a detached worktree at wt/<name>, write the brief and the PR's review files, launch the engine's
    harness. Resolved `ownership` inputs become the host-local CREW_PROJECT profile, not a cached permission.
    `relaunch` restarts a kept run in its own worktree with a fresh brief/profile. Never a second window."""
    found = run_record(request, root)
    if isinstance(found, str):
        return dict(result="refused", reason="spawn " + found)
    state, path, rec = found
    if runner_state(root) != "up":
        return dict(result="refused", reason="runner down")
    adapter = load_harnesses().ADAPTERS.get(request.get("engine"))
    if not hasattr(adapter, "role_argv") or request.get("permission_mode") not in adapter.PERMISSION:
        return dict(result="refused", reason="engine or permission_mode not launchable on this host")
    refusal = getattr(adapter, "launch_refusal", lambda *_: None)(request["permission_mode"], os.geteuid())
    if refusal:  # this host's uid, never the primary's (#738)
        return dict(result="refused", reason=refusal)
    if not all(isinstance(request.get(k), str) and WORD.fullmatch(request[k]) for k in ("role", "model", "effort", "identity")) \
            or not isinstance(request.get("brief"), str):
        return dict(result="refused", reason="spawn needs role, model, effort, identity and brief")
    policy, refusal = engine_policy(request, rec, adapter)
    if refusal:  # before any window stops or worktree is added
        return dict(result="refused", reason=refusal)
    window, index = request["window"], find_window(request)
    if request.get("relaunch"):
        if rec is None:
            return dict(result="refused", reason="no run %s to relaunch" % window)
        if index is not None and stop((tmux().pane(SESSION, index) or {}).get("pid")):
            return dict(result="failed", error="process group of %s survived SIGKILL" % window)
        if index is not None:
            tmux().kill_window(SESSION, index)
        wt = rec["worktree"]
    else:
        wt_rel, sha, ref, verdicts = (request.get(k) for k in ("worktree_path", "sha", "ref", "verdicts"))
        if rec or index is not None:
            return dict(result="refused", reason="run %s exists" % window)
        if not isinstance(wt_rel, str) or os.path.dirname(os.path.normpath(wt_rel)) != "wt" or not (
                isinstance(sha, str) and SHA.fullmatch(sha)) or not (isinstance(ref, str) and REF.fullmatch(ref)) or \
                not isinstance(verdicts, dict) or not all(VERDICT.fullmatch(str(n)) and isinstance(t, str) for n, t in verdicts.items()):
            return dict(result="refused", reason="spawn needs worktree_path=wt/<name>, sha, ref and verdicts")
        wt, mirror = os.path.join(root, os.path.normpath(wt_rel)), os.path.join(root, "mirrors", request["project"] + ".git")
        try:  # host-wide, so another crew's run never shares the copy; released below on refusal, else by kill
            copy_claim().acquire(wt, state, window, "from primary " + request["primary"])
        except RuntimeError as e:
            return dict(result="refused", reason=str(e))
        reply = None
        if os.path.lexists(wt) or not os.path.isdir(mirror):
            reply = dict(result="refused", reason="%s exists" % wt_rel if os.path.lexists(wt) else "project mirror not prepared")
        else:
            try:  # --refmap= fetches without touching the mirror's refs, which run branches share
                sh("fetch", "git", "-C", mirror, "fetch", "--quiet", "--refmap=", "origin", ref)
                if sh("fetch", "git", "-C", mirror, "rev-parse", "FETCH_HEAD").strip() != sha:
                    reply = dict(result="refused", reason="stale spawn: %s is not %s" % (ref, sha))
                else:
                    sh("worktree", "git", "-C", mirror, "worktree", "add", "--quiet", "--detach", wt, sha)
                    sh("worktree", "git", "-C", mirror, "config", "remote.origin.mirror", "false")  # a run pushes refspecs
            except Failed as e:
                reply = e.reply
        if reply:
            copy_claim().release(wt, state, window)
            return reply
        for d in ("runs", "status", "inbox", "verdicts"):
            os.makedirs(os.path.join(state, d), exist_ok=True)
        rec = dict(window=window, primary=request["primary"], worktree=wt, copy_claim=wt)
        save(path, rec)  # before any further setup: a failure from here leaves a run kill removes and releases
        with open(os.path.join(wt, sh("worktree", "git", "-C", wt, "rev-parse", "--git-path", "info/exclude").strip()), "a") as f:
            f.write("\n.crew/\n")  # step summaries never count as unlanded
        for name, text in verdicts.items():
            with open(os.path.join(state, "verdicts", name), "w", encoding="utf-8") as f:
                f.write(text)
    project, refusal = ownership_profile(request, root, state, policy)
    if refusal:
        return dict(result="refused", reason=refusal)
    rec.update({k: request[k] for k in ("role", "engine", "model", "effort", "permission_mode", "identity")})
    if policy:
        rec["engine_policy"] = dict(revision=request["engine_policy"]["revision"], keys=policy)
    brief = os.path.join(state, "runs", window + ".brief.md")
    with open(brief, "w", encoding="utf-8") as f:
        f.write(request["brief"])
    env = {"CREW_ROLE": rec["role"], "CREW_ID": window, "CREW_STATE": state, "CREW_BRIEF": brief,
           "CREW_PROJECT": project,
           "CREW_BIN": os.path.join(ROOT, "cli", "mdstack"), "CREW_IDENTITY": rec["identity"],
           "CREW_STATUS": os.path.join(state, "status", window + ".status"),
           "CREW_INBOX": os.path.join(state, "inbox", window + ".jsonl")}
    save(path, rec)  # before the window, so a failed launch still leaves a run kill can remove
    argv = adapter.role_argv(rec["model"], rec["effort"], wt, state, adapter.PERMISSION[rec["permission_mode"]])
    index = max(i for i, _ in tmux().list_windows(SESSION)) + 1
    tmux().new_window(SESSION, index, window_name(request), wt, env, LAUNCH % (shlex.join(argv), POINTER))
    pane = tmux().pane(SESSION, index) or {}
    rec.update(pane_id=pane.get("id"), pane_pid=pane.get("pid"), pane_start=start_time(pane.get("pid")))
    save(path, rec)
    return dict(result="ok", worktree=wt, brief=brief, **{k: rec[k] for k in ("pane_id", "pane_pid", "pane_start")})


def probe_verb(request, root):
    """C5 liveness of a run on this host's own clock, read-only: alive, dead, missing or ambiguous."""
    found = run_record(request, root)
    if isinstance(found, str):
        return dict(result="refused", reason="probe " + found)
    rec, index = found[2], find_window(request)
    p = tmux().pane(SESSION, index) if rec and index is not None else None
    liveness = ("missing" if rec is None or index is None else "ambiguous" if p is None else "missing"
                if (p["id"], p["pid"]) != (rec.get("pane_id"), rec.get("pane_pid")) else "dead" if p["dead"] == "1" else
                "missing" if start_time(p["pid"]) != rec.get("pane_start") else "alive")  # spawn saves before the pane
    return dict(result="ok", liveness=liveness)


def unlanded(wt, refs):
    """Uncommitted or untracked paths, and commits on none of refs (the first, the default branch, must fetch) nor
    the worktree's own branch on origin."""
    items = ["uncommitted: " + line for line in sh("status", "git", "-C", wt, "status", "--porcelain",
                                                   "--untracked-files=all").splitlines() if line]
    branch = subprocess.run(["git", "-C", wt, "symbolic-ref", "-q", "HEAD"], capture_output=True, text=True).stdout.strip()
    landed = []
    for i, ref in enumerate(refs + ([branch] if branch else [])):
        if subprocess.run(["git", "-C", wt, "fetch", "--quiet", "--refmap=", "origin", ref], stdin=subprocess.DEVNULL,
                          capture_output=True, timeout=PREPARE_TIMEOUT).returncode == 0:
            landed.append(sh("fetch", "git", "-C", wt, "rev-parse", "FETCH_HEAD").strip())
        elif i == 0:
            return items + ["unchecked: cannot fetch " + ref]
    log = sh("log", "git", "-C", wt, "log", "--format=%H %s", "HEAD", "--not", *landed)
    return items + ["commit: " + line for line in log.splitlines() if line]


def kill_verb(request, root):
    """Stop a run's window, then remove its worktree and run files unless the worktree holds unlanded work (kept
    and listed); `discard` removes it anyway (the primary posted the owner's reason), `keep` only stops."""
    found = run_record(request, root)
    if isinstance(found, str):
        return dict(result="refused", reason="kill " + found)
    state, path, rec = found
    refs = request.get("refs")
    if not isinstance(refs, list) or not refs or not all(isinstance(r, str) and REF.fullmatch(r) for r in refs):
        return dict(result="refused", reason="kill needs refs, the default branch first")
    if rec is None:  # spawn keeps the record before the window, so no record means no run of this project here
        return dict(result="ok", unlanded=[], removed=False)
    index = find_window(request)
    if index is not None:
        pgid = stop((tmux().pane(SESSION, index) or {}).get("pid"))
        if pgid:
            return dict(result="failed", error="process group %d survived SIGKILL" % pgid)
        tmux().kill_window(SESSION, index)
    if request.get("keep"):
        return dict(result="ok", unlanded=[], removed=False)
    wt = rec["worktree"]
    try:
        items = [] if request.get("discard") or not os.path.isdir(wt) else unlanded(wt, refs)
    except Failed as e:
        items = ["unchecked: %s" % e]
    if items:
        return dict(result="ok", unlanded=items, removed=False)
    mirror = os.path.join(root, "mirrors", request["project"] + ".git")
    subprocess.run(["git", "-C", mirror, "worktree", "remove", "--force", wt], capture_output=True)
    shutil.rmtree(wt, ignore_errors=True)
    subprocess.run(["git", "-C", mirror, "worktree", "prune"], capture_output=True)
    window = request["window"]
    if rec.get("copy_claim"):  # the run is gone: its holder releases the working-copy claim (#391)
        copy_claim().release(rec["copy_claim"], state, window)
    for p in (path, os.path.join(state, "runs", window + ".brief.md"),
              os.path.join(state, "runs", window + ".project.toml"), os.path.join(state, "status", window + ".status"),
              os.path.join(state, "inbox", window + ".jsonl")):
        if os.path.exists(p):
            os.remove(p)
    return dict(result="ok", unlanded=[], removed=True)


def pull_verb(request, root):
    """New complete status lines of each named run since the primary's offset (multi-device C1, C4), read-only. The
    primary sends {window: {offset, digest}}, its mirror's size and SHA-256; a digest that is not this file's prefix
    (a rewritten or shorter file) answers from offset 0. Each reply carries offset, base64 data ending on a newline
    (at most PULL_MAX bytes), the file's size and the run's probe."""
    windows = request.get("windows")
    if not isinstance(windows, dict) or not windows:
        return dict(result="refused", reason="pull needs windows {name: {offset, digest}}")
    out = {}
    for window, at in windows.items():
        found = run_record(dict(request, window=window), root)
        if isinstance(found, str):
            return dict(result="refused", reason="pull " + found)
        if not isinstance(at, dict) or not isinstance(at.get("offset"), int) or at["offset"] < 0 or \
                not isinstance(at.get("digest"), str):
            return dict(result="refused", reason="pull needs an offset and digest for " + window)
        status = os.path.join(found[0], "status", window + ".status")
        data = b""
        if os.path.exists(status):
            with open(status, "rb") as f:
                data = f.read()
        offset = at["offset"]
        if offset > len(data) or hashlib.sha256(data[:offset]).hexdigest() != at["digest"]:
            offset = 0
        chunk = data[offset:offset + PULL_MAX]
        chunk = chunk[:chunk.rfind(b"\n") + 1]  # complete lines only; a line being written waits for the next pull
        out[window] = dict(offset=offset, data=base64.b64encode(chunk).decode(), size=len(data),
                           liveness=probe_verb(dict(request, window=window), root)["liveness"])
    return dict(result="ok", windows=out)


def composer_draft(screen, at):
    """The composer rows from the prompt-glyph row down to the cursor row at (column, row), glyph and indent stripped;
    None when the cursor is not in a composer (send.py's composer_draft, #308: later rows are indented two spaces, so
    an Enter swallowed as a newline still reads as the draft)."""
    rows = screen.split("\n")
    if not at or at[1] >= len(rows):
        return None
    glyphs = "".join(getattr(a, "COMPOSER", "") for a in load_harnesses().ADAPTERS.values())
    glyph = re.compile(r"[%s]\s?" % re.escape(glyphs)) if glyphs else None
    for top in range(at[1], -1, -1):
        if glyph and glyph.match(rows[top]):
            return [glyph.sub("", rows[top], 1).strip()] + [r.strip() for r in rows[top + 1:at[1] + 1]]
        if rows[top].strip() and not rows[top].startswith("  "):
            return None
    return None


def on_dialog(screen, engine):
    """A blocking prompt or fatal API error of the run's harness on screen, as crew_shared.dialog reads it (#315)."""
    a = load_harnesses().ADAPTERS.get(engine)
    lines = [line.strip().lstrip(getattr(a, "COMPOSER", "") + "> ") for line in screen.splitlines() if line.strip()]
    fatal = getattr(a, "FATAL", None)
    return bool(fatal) and any(re.match(fatal, line) for line in lines) or bool(lines) and any(
        re.match(foot, lines[-1]) and any(re.match(head, line) for line in lines) for head, foot in getattr(a, "PROMPTS", []))


def send_verb(request, root):
    """mdstack send on this host (multi-device C3): append the refs-only message to the run's inbox, then type the fixed
    nudge `inbox: <id>` into its window once, retrying Enter only while it stays in the composer. A dialog on screen
    gets no key. Reply `nudge`: None when submitted, else why not; the message stays in the inbox either way."""
    found = run_record(request, root)
    if isinstance(found, str):
        return dict(result="refused", reason="send " + found)
    state, _, rec = found
    msg = request.get("message")
    if not isinstance(msg, dict) or set(msg) != {"id", "kind", "refs", "from", "ts"} or not isinstance(msg["id"], str) \
            or not MSG_ID.fullmatch(msg["id"]) or not isinstance(msg["kind"], str) or not KIND.fullmatch(msg["kind"]) \
            or not isinstance(msg["refs"], list) or not msg["refs"] or not all(
                isinstance(r, str) and len(r) <= MAX_REF and MSG_REF.fullmatch(r) for r in msg["refs"]) or not all(
                isinstance(msg[k], str) and WORD.fullmatch(msg[k]) for k in ("from", "ts")):
        return dict(result="refused", reason="send needs a refs-only message {id, kind, refs, from, ts}")
    line = json.dumps(msg) + "\n"
    index = find_window(request)
    if rec is None or index is None:
        return dict(result="refused", reason="no window %s on this host" % request["window"])
    if len(line.encode()) > MAX_LINE:
        return dict(result="refused", reason="message over %d bytes" % MAX_LINE)
    os.makedirs(os.path.join(state, "inbox"), exist_ok=True)
    with open(os.path.join(state, "inbox", request["window"] + ".jsonl"), "a", encoding="utf-8") as f:
        f.write(line)
    text, t = "inbox: " + msg["id"], tmux()
    if on_dialog(t.capture(SESSION, index), rec["engine"]):
        return dict(result="ok", nudge="dialog: a prompt is on its screen; nothing typed")
    t.send_keys(SESSION, index, text)
    for retry in range(ENTERS + 1):
        time.sleep(0.5)
        if text not in (composer_draft(t.capture(SESSION, index), t.cursor(SESSION, index)) or []):
            return dict(result="ok", nudge=None)
        if retry < ENTERS:
            if on_dialog(t.capture(SESSION, index), rec["engine"]):
                return dict(result="ok", nudge="dialog: a prompt came up after the nudge was typed; Enter not retried")
            t.press(SESSION, index, "Enter")
    return dict(result="ok", nudge="`%s` is still in its composer after %d Enter retries" % (text, ENTERS))


def run_window(request, root, verb):
    """(run record, window index) of a live run of this project and primary, or a refusal reply."""
    found = run_record(request, root)
    if isinstance(found, str):
        return dict(result="refused", reason="%s %s" % (verb, found))
    index = find_window(request) if found[2] else None
    if index is None:
        return dict(result="refused", reason="no run %s on this host" % request["window"])
    return found[2], index


def attach_verb(request, root):
    """Attach the caller's TTY to the run's pane in the runner session, read-only unless `rw`; returns on detach."""
    found = run_window(request, root, "attach")
    if isinstance(found, dict):
        return found
    code = tmux().attach("=%s:%d" % (SESSION, found[1]), request.get("rw") is not True)
    return dict(result="ok", exit=code)


def capture_verb(request, root):
    """The run pane's visible screen, trailing blank lines dropped, for `mdstack attach builders`."""
    found = run_window(request, root, "capture")
    if isinstance(found, dict):
        return found
    return dict(result="ok", text=tmux().capture(SESSION, found[1]).rstrip("\n"))


def logs_verb(request, root):
    """The last `lines` lines of the newest step summary under the run's worktree; never raw logs."""
    found = run_record(request, root)
    if isinstance(found, str):
        return dict(result="refused", reason="logs " + found)
    rec, lines = found[2], request.get("lines", 20)
    if not isinstance(lines, int) or isinstance(lines, bool) or not 1 <= lines <= LOG_LINES:
        return dict(result="refused", reason="lines must be 1 to %d" % LOG_LINES)
    if rec is None:
        return dict(result="refused", reason="no run %s on this host" % request["window"])
    runs = os.path.join(rec["worktree"], ".crew", "runs")
    found = [p for p in glob.glob(os.path.join(runs, "**", "summary.md"), recursive=True) if confined(root, p)]
    if not found:
        return dict(result="ok", path=None, lines=[])
    summary = max(found, key=os.path.getmtime)
    with open(summary, encoding="utf-8", errors="replace") as f:
        return dict(result="ok", path=os.path.relpath(summary, root), lines=f.read().splitlines()[-lines:])


HANDLERS = {"version": version_verb, "check": check_verb, "prepare": prepare, "seed": seed, "job": job,
            "result": result, "spawn": spawn_verb, "probe": probe_verb, "kill": kill_verb, "attach": attach_verb,
            "capture": capture_verb, "logs": logs_verb, "pull": pull_verb, "send": send_verb}


def confined(root, path):
    real = os.path.realpath(os.path.join(root, path))
    return real == os.path.realpath(root) or real.startswith(os.path.realpath(root) + os.sep)


def handle(request, root, command=None, tty=False):
    if command not in (None, "", "crew-host"):
        return dict(result="refused", reason="SSH command must be crew-host")
    if not isinstance(request, dict) or request.get("verb") not in VERBS:
        return dict(result="refused", reason="unknown verb")
    verb = request["verb"]
    if (verb == "attach") != tty:  # the key line allows a pty for attach only; every other verb runs without one
        return dict(result="refused", reason="attach needs a TTY" if verb == "attach" else "only attach takes a TTY")
    if verb != "version" and request.get("version") != version():
        return dict(result="refused", reason="version skew: host %s, call %s" % (version(), request.get("version")))
    if "root" in request and os.path.realpath(os.path.expanduser(str(request["root"]))) != os.path.realpath(root):
        return dict(result="refused", reason="root differs from the host's root")
    paths = [v for k, v in request.items() if k == "path" or k.endswith("_path")]
    if any(not isinstance(p, str) or not confined(root, p) for p in paths):
        return dict(result="refused", reason="path outside root")
    rid = request.get("request_id")
    if verb in MUTATING and not (isinstance(rid, str) and REQUEST_ID.fullmatch(rid)):
        return dict(result="refused", reason="mutating verb needs a request id")
    if verb not in HANDLERS:
        return dict(result="refused", reason="verb %s not built on this host" % verb)
    done = os.path.join(root, "requests", "%s.json" % rid) if verb in MUTATING else None
    if done and os.path.exists(done):
        with open(done) as f:
            return json.load(f)
    try:
        reply = HANDLERS[verb](request, root)
    except Exception as e:  # noqa: BLE001 - the caller gets a structured failure, never a traceback
        reply = dict(result="failed", error="%s: %s" % (type(e).__name__, e))
    if done:
        os.makedirs(os.path.dirname(done), exist_ok=True)
        with open(done + ".tmp", "w") as f:
            json.dump(reply, f)
        os.replace(done + ".tmp", done)
    return reply


def runner(root, once=False, interval=INTERVAL):
    adapter = tmux()
    # The adapter names the default server by path (-S); tmux never makes that socket's directory and still exits 0,
    # so on a host where tmux never ran the runner's first server would fail silently.
    os.makedirs(os.path.dirname(adapter.default_socket()), mode=0o700, exist_ok=True)
    while True:
        if not adapter.has_session(SESSION):
            adapter.new_session(SESSION, "runner", root, {}, "tail -f /dev/null")
        with open(os.path.join(root, "runner.json.tmp"), "w") as f:
            json.dump(dict(pid=os.getpid(), beat=time.time(), interval=interval, session=SESSION), f)
        os.replace(os.path.join(root, "runner.json.tmp"), os.path.join(root, "runner.json"))
        login_probes(root)
        if once:
            return 0
        deadline = time.monotonic() + interval
        while time.monotonic() < deadline:
            time.sleep(0.1)
            login_probes(root)


def ssh_argv(host, config=None):
    """The hardened argv, or None if the SSH config does not resolve. The config only supplies KEEP settings."""
    r = subprocess.run(["ssh", "-G", *(["-F", config] if config else []), host], capture_output=True, text=True,
                       timeout=10)
    settings = [line.split(" ", 1) for line in r.stdout.splitlines() if line.split(" ", 1)[0] in KEEP]
    return None if r.returncode else [*SSH, *[x for k, v in settings for x in ("-o", k + "=" + v)], host, "crew-host"]


def attach(host, config=None, **fields):
    """`ssh -t` to the attach verb with this terminal: the request travels JSON in the SSH command, base64url-encoded,
    since stdin is the TTY. Returns the ssh exit code; 255 is a transport failure."""
    argv = ssh_argv(host, config)
    if argv is None:
        return 255
    payload = base64.urlsafe_b64encode(json.dumps(dict(fields, verb="attach", version=version())).encode()).decode()
    argv = ["-t" if a == "-T" else a for a in argv[:-1]] + ["crew-host " + payload]
    return subprocess.run(argv).returncode


def call(host, verb, request_id=None, timeout=45, config=None, **fields):
    """One hardened SSH call; a mutating verb gets a request id, reused on retry so the host acts once."""
    request = dict(fields, verb=verb, version=version())
    if verb in MUTATING:
        request["request_id"] = request_id or uuid.uuid4().hex
    try:
        argv = ssh_argv(host, config)
        if argv is None:
            return dict(result="failed", error="ssh -G: SSH config does not resolve " + host)
        r = subprocess.run(argv, input=json.dumps(request), capture_output=True, text=True, timeout=timeout)
    except (OSError, subprocess.TimeoutExpired) as e:
        return dict(result="unreachable", error="%s: %s" % (type(e).__name__, e), request_id=request.get("request_id"))
    if r.returncode == 255:
        return dict(result="unreachable", error=r.stderr.strip()[-200:], request_id=request.get("request_id"))
    try:
        reply = json.loads(r.stdout)
        if r.returncode == 0 and reply.get("result") in ("ok", "refused", "failed"):
            return reply
    except (ValueError, AttributeError):
        pass
    return dict(result="failed", error="entrypoint exit %d: no structured reply" % r.returncode)


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--root", required=True)
    p.add_argument("mode", nargs="?", choices=["runner", "job"])
    p.add_argument("job_id", nargs="?")
    p.add_argument("--once", action="store_true")
    p.add_argument("--interval", type=int, default=INTERVAL)
    args = p.parse_args()
    root = os.path.expanduser(args.root)
    os.makedirs(root, exist_ok=True)
    if args.mode == "runner":
        return runner(root, args.once, args.interval)
    if args.mode == "job":
        return run_job(root, args.job_id)
    command, _, payload = (os.environ.get("SSH_ORIGINAL_COMMAND") or "").partition(" ")
    try:
        request = json.loads(base64.urlsafe_b64decode(payload.encode())) if payload else json.load(sys.stdin)
    except ValueError:
        request = None
    reply = handle(request, root, command, os.isatty(0))
    if reply["result"] == "ok" and request.get("verb") == "attach":  # the tmux client already used the TTY
        return reply["exit"]
    print(json.dumps(reply))
    return 1 if payload and reply["result"] != "ok" else 0


if __name__ == "__main__":
    sys.exit(main())
