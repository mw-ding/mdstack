#!/usr/bin/env python3
"""Owner helper for the Neon-first host proof (#2276, docs/runbooks/neon-host-proof.md).

Usage: neon-host-proof.py preflight --expect VERSION [--role-host HOST] [--project FILE]
       neon-host-proof.py selection [--project FILE]
       neon-host-proof.py redact [FILE]

Run from the installed bundle (`<state>/mdstack/scripts/` on the primary, the host toolkit on a role host), outside
tmux, on each host.
preflight refuses at the first failed check, naming the fix: tmux, a bundle VERSION other than --expect, agy missing
from PATH, agy not signed in (the Antigravity adapter's own login check), and with --role-host, a host that
`mdstack host check` reports unreachable, with a failing toolkit pin (version mismatch) or otherwise not ready.
It then prints the dated host facts (model, OS, arch, mdstack, agy and codex versions, login states, claude
presence), each with the command that showed it.
selection reads `core/crew-config.py resolve` and refuses unless the coordinator is antigravity, fallback_engine is
codex, every tier and configured role order starts antigravity/gemini-4-neon then codex/gpt-6.1-sol and names no
claude-code model, and no claude executable is on PATH. redact copies FILE (default stdin) to stdout with secrets
(a whole private-key block; an unfinished one to the end of input), e-mail addresses and home-directory user names
masked.
Every line printed passes through redact. Login states come from exit codes and the adapter's auth mode only; no
command output that may carry an account is shown. The helper runs no login, logout or credential command and
writes nothing. Exit 0 on pass, 3 on a refusal, 2 on bad usage. Python 3 standard library only.
"""
import argparse
import datetime
import importlib.util
import json
import os
import platform
import re
import shutil
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
NEON, CODEX = "antigravity/gemini-4-neon", "codex/gpt-6.1-sol"


def module(name, rel):
    spec = importlib.util.spec_from_file_location(name, os.path.join(ROOT, rel))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


SECRETS = module("secret_patterns", "core/secret-patterns.py")
EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
HOME = re.compile(r"(/Users/|/home/)[^/\s:]+")
# The shared private-key pattern matches only the opener; mask the whole block, an unfinished one to the end of input.
KEY_BLOCK = re.compile(r"-----BEGIN (?:[A-Z0-9]+ )*PRIVATE KEY(?: BLOCK)?-----.*?(?:-----END [A-Z0-9 ]*-----|\Z)",
                       re.S)


def redact(text):
    text = KEY_BLOCK.sub("<redacted>", text)
    for _, pattern, _ in SECRETS.PATTERNS:
        text = pattern.sub("<redacted>", text)
    text = SECRETS.BEARER.sub(lambda m: m.group(0).replace(m.group(1), "<redacted>"), text)
    text = SECRETS.URL_CRED.sub(lambda m: m.group(0).replace(":" + m.group(2) + "@", ":<redacted>@"), text)
    return HOME.sub(r"\1<user>", EMAIL.sub("<email>", text))


def say(line=""):
    print(redact(line))


def refuse(cause, fix):
    say("refuse: %s" % cause)
    say("fix: %s" % fix)
    return 3


def run(argv, timeout=60):
    """(exit code, first stdout line) of argv; 127 when it cannot start."""
    try:
        r = subprocess.run(argv, capture_output=True, text=True, timeout=timeout)
    except (OSError, subprocess.TimeoutExpired):
        return 127, ""
    return r.returncode, (r.stdout.strip().splitlines() or [""])[0]


def version():
    path = os.path.join(ROOT, "VERSION")
    return open(path).read().strip() if os.path.exists(path) else None


def first(argv):
    code, out = run(argv) if shutil.which(argv[0]) else (127, "")
    return out if code == 0 and out else "unavailable (exit %d)" % code


def facts():
    """(fact, value, command) rows for this host; values are read, never changed."""
    mac = platform.system() == "Darwin"
    agy_login = module("agy_adapter", "harnesses/antigravity/adapter.py").host_checks()[0]
    codex = shutil.which("codex") and run(["codex", "login", "status"])[0] == 0
    return [
        ("date (UTC)", datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), "date -u"),
        ("model", first(["sysctl", "-n", "hw.model"]) if mac else "n/a (not macOS)", "sysctl -n hw.model"),
        ("os", first(["sw_vers", "-productVersion"]) if mac else first(["uname", "-sr"]),
         "sw_vers -productVersion" if mac else "uname -sr"),
        ("arch", first(["uname", "-m"]), "uname -m"),
        ("mdstack", version() or "no VERSION", os.path.join("<bundle>", "VERSION")),
        ("agy", first(["agy", "--version"]), "agy --version"),
        ("agy login", ("%s: %s" % (agy_login[0], agy_login[2])), "agy --log-file <tmp> models (auth mode only)"),
        ("codex", first(["codex", "--version"]), "codex --version"),
        ("codex login", "logged in" if codex else "not logged in", "codex login status (exit code only)"),
        ("claude", "present" if shutil.which("claude") else "absent", "command -v claude"),
    ]


def preflight(args):
    if os.environ.get("TMUX"):
        return refuse("running inside tmux", "run it from a plain terminal, outside tmux")
    have = version()
    if have != args.expect:
        return refuse("this host runs mdstack %s, not %s" % (have or "with no VERSION", args.expect),
                      "upgrade this host's bundle to %s (owner-local, #2201), then rerun" % args.expect)
    if not shutil.which("agy"):
        return refuse("agy is not on PATH", "install the Antigravity CLI (agy) on this host and put it on PATH")
    status, _, detail, hint = module("agy_adapter", "harnesses/antigravity/adapter.py").host_checks()[0]
    if status != "ok":
        return refuse(detail, hint)
    if args.role_host:
        cmd = [os.path.join(ROOT, "cli", "mdstack"), "host", "check", args.role_host] + (
            ["--project", args.project] if args.project else [])
        try:
            r = subprocess.run(cmd, capture_output=True, text=True, timeout=300)
            report, code = r.stdout + r.stderr, r.returncode
        except (OSError, subprocess.TimeoutExpired) as e:
            report, code = "fail reachable: %s\n" % e.__class__.__name__, 1
        rows = report.splitlines()
        if any(row.startswith("fail reachable") for row in rows):
            return refuse("role host %s is unreachable" % args.role_host,
                          "check the overlay network and SSH to %s, then mdstack host check %s"
                          % (args.role_host, args.role_host))
        toolkit = [row for row in rows if re.match(r"(fail|human|unverified) toolkit:", row)]
        if toolkit:
            return refuse("role host %s version mismatch: %s" % (args.role_host, toolkit[0]),
                          "upgrade %s to %s (owner-local, #2201), then mdstack host prepare %s"
                          % (args.role_host, args.expect, args.role_host))
        if code:
            bad = [row for row in rows if re.match(r"(fail|human|unverified) ", row)] or rows[-1:]
            return refuse("role host %s is not ready: %s" % (args.role_host, "; ".join(bad)),
                          "fix the named rows on %s, then mdstack host check %s" % (args.role_host, args.role_host))
        say("ok role host %s: reachable, ready, toolkit %s" % (args.role_host, args.expect))
    say("FACT | VALUE | COMMAND")
    for row in facts():
        say(" | ".join(row))
    return 0


def resolved(project):
    cmd = [sys.executable, os.path.join(ROOT, "core", "crew-config.py"), "resolve"] + (
        ["--project", project] if project else [])
    r = subprocess.run(cmd, capture_output=True, text=True)
    values = {}
    for line in r.stdout.splitlines():
        key, sep, rest = line.partition(" = ")
        if sep and key.startswith("engines."):
            try:
                values[key] = json.loads(rest.rsplit("  # ", 1)[0])
            except ValueError:
                pass
    return r.returncode, values, r.stdout + r.stderr


def selection(args):
    code, values, text = resolved(args.project)
    if code:
        return refuse("config does not resolve: %s" % (text.strip().splitlines() or ["no output"])[-1],
                      "fix the profile until core/crew-config.py resolve exits 0")
    wrong = []
    if values.get("engines.coordinator") != "antigravity":
        wrong.append("engines.coordinator = %s" % json.dumps(values.get("engines.coordinator")))
    if values.get("engines.fallback_engine") != "codex":
        wrong.append("engines.fallback_engine = %s" % json.dumps(values.get("engines.fallback_engine")))
    orders = sorted(k for k in values if k.endswith(".order"))
    for key in orders:
        order = values[key]
        if order[:2] != [NEON, CODEX] or any(e.startswith("claude-code/") for e in order):
            wrong.append("%s = %s" % (key, json.dumps(order)))
    if wrong:
        return refuse("not Neon then Codex: " + "; ".join(wrong),
                      "set coordinator = \"antigravity\", fallback_engine = \"codex\" and each order to "
                      "[\"%s\", \"%s\"] (docs/specs/antigravity.md §2), then rerun" % (NEON, CODEX))
    if shutil.which("claude"):
        return refuse("a claude executable is on PATH", "take the claude directory off PATH for the proof run")
    for key in orders:
        say("ok %s = %s" % (key, json.dumps(values[key])))
    say("ok engines.coordinator = \"antigravity\"; engines.fallback_engine = \"codex\"; claude absent")
    return 0


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    pf = sub.add_parser("preflight", help="refuse on a version, agy or role-host problem; else print host facts")
    pf.add_argument("--expect", required=True, help="the release both hosts must run, e.g. v8.8.0")
    pf.add_argument("--role-host", help="inventory host to check from the primary")
    pf.add_argument("--project", default=os.environ.get("CREW_PROJECT"))
    sp = sub.add_parser("selection", help="refuse unless every order is Neon then Codex and claude is absent")
    sp.add_argument("--project", default=os.environ.get("CREW_PROJECT"))
    rp = sub.add_parser("redact", help="mask secrets, e-mail addresses and home user names")
    rp.add_argument("file", nargs="?")
    args = p.parse_args(argv)
    if args.cmd == "redact":
        sys.stdout.write(redact(open(args.file).read() if args.file else sys.stdin.read()))
        return 0
    return preflight(args) if args.cmd == "preflight" else selection(args)


if __name__ == "__main__":
    sys.exit(main())
