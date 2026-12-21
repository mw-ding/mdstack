"""Antigravity harness adapter (docs/specs/agy-runtime.md G1, docs/specs/antigravity.md §2). Checked on the real agy
1.5.20 (#2150, spec §4): the launch line (U10, U13), --add-dir write access (U12), workspace trust (U9, U11), the auth
readout (U7, U8), the composer (U1), the busy footer (U2) and the foreground name `agy` (U6). Still unverified: the
API-key and Cloud auth methods (U14), the welcome and sign-in screens (U9), and the fatal, retried and usage-limit lines
(U3, U4). A Node launcher's `node` probes ambiguous. Every role, lead, tier order and fallback_engine may name it, and
coordinator_argv launches a coordinator on it (M72, #2273). No RESUME, so launch.resume other than fresh is refused and
a restarted coordinator rebuilds its work from its inbox and status; no coordinator_setup, so no turn-end guard: a typed
`inbox:` line wakes a session (G3). No usage reader (U5): agy 1.5.19 keeps no token log, only schema-less protobuf
blobs in its SQLite conversation store, so run-usage.py prints `tokens n/a`. No TRANSPORT line (spec §6).
MODELS (G2): an order names the base model and the tier's effort passes through as --effort (U10: agy 1.5.20 takes the
pair, banner `Gemini 4 Neon (Medium)`, though `agy models` lists only suffixed ids); config validation refuses another
model and an effort-suffixed id."""
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile

EXECUTABLE = "agy"
TITLE = "Antigravity"
ENGINE_RANK = 6
MODELS = ("gemini-4-neon",)  # (U10)
LOGIN_STATUS = ["models"]  # no auth subcommand (U7): exits 0 only when signed in, 1 with "Please sign in" when not
PERMISSION = {"bypass": ["--dangerously-skip-permissions"]}  # (U11)
PERMISSION_REFUSAL = ("crew: Antigravity supports only permission_mode=bypass; auto and safe wait for a live proof "
                      "that --mode accept-edits and --sandbox can write the run's status file")
# First-run, workspace-trust and sign-in screens (U9): a run waiting at one probes ambiguous; none is answered. The
# trust screen's last line is the bare mode footer; role_argv trusts the worktree for the session, so a run never meets
# it (U11: --dangerously-skip-permissions does not skip it).
PROMPTS = [(r"Welcome to Antigravity\b.*", r"Press Enter to continue$"),
           (r"Do you trust the contents of this project\?$", r"(?:auto|accept-edits|plan) · [^·]+ · \w+$"),
           (r"Sign in with Google\b.*", r"Esc to cancel$")]
FATAL = r"✕ \[API Error: 4(?!29)\d\d\b"  # its own non-retried API error line (U4)
# Its own stop line when a quota runs out, at the line start (U3, #631): the Pro login's 5-hour or weekly limit, shared
# across the family group, or an API-key or Cloud quota, which agy reports at once instead of retrying.
LIMIT = r"\b(?:Usage limit reached|individual quota reached)\b"
QUOTA = re.compile(r"^✕ (?:\[API Error: 429\b.*)?" + LIMIT)
# Its own retry countdown or retried 429/5xx error line, at the line start: never tool output or quoted text (U4). A
# RESOURCE_EXHAUSTED that agy retries is transient, not quota.
TRANSIENT = re.compile(r"^(?:[\u2800-\u28ff] )?Model unavailable \(attempt \d+/\d+\), retrying in \d+s\b|"
                       r"^✕ \[API Error: (?:429|5\d\d)\b(?!.*%s)" % LIMIT)
COMPOSER = ">"  # the idle composer row, `> ` and its placeholder (U1)
# A lowercased screen mid-turn: its footer opens with "esc to cancel", the mode right-aligned after a run of spaces;
# never a dialog's "Enter to confirm · Esc to cancel" (U2).
BUSY = re.compile(r"^esc to cancel {2,}\S", re.M)
# The login readout (U7): `agy models` prints "Please sign in" when signed out; signed in, the log it writes under
# --log-file names the auth method. Only the method is read, never the e-mail on the same line.
SIGNED_OUT = re.compile(r"\bPlease sign in\b")
AUTH_METHOD = re.compile(r"\bapplyAuthResult: .*\bauthMethod=(\w+)")
AUTH_MODES = [(re.compile(r"consumer"), "Google (Pro) login", ()),
              (re.compile(r"api_?key"), "Gemini API key", ("GEMINI_API_KEY",)),  # U14
              (re.compile(r"gcp|vertex\w*|cloud\w*"), "Google Cloud", ("GOOGLE_CLOUD_PROJECT",))]  # U14


def role_argv(model, effort, wt, state, flags):
    """--add-dir state: the run reads its brief and writes $CREW_STATUS there (U12). --settings trusts the worktree
    for this session only, never saved (U9, U11). agy takes an interactive prompt only as -i's value, so the argv ends
    with -i and the core's launch line appends the pointer last (U13)."""
    trust = json.dumps({"trustedWorkspaces": [wt]})
    return ["agy", "--model", model, "--effort", effort, "--add-dir", state, "--settings", trust, *flags, "-i"]


def coordinator_argv(project_dir, state, flags, effort):
    """The coordinator on the only declared model at the default tier's effort (antigravity.md §2.3), with the role
    launch's state-dir access and session-only trust, here of the project dir; the pointer follows -i (U13)."""
    return role_argv(MODELS[0], effort, project_dir, state, flags)


def host_checks():
    """The login check (spec §1, option 3): passes on a signed-in Google (Pro) login or on API-key or Cloud auth,
    naming the active mode. Fails closed, naming the cause, when agy is signed out, its auth state cannot be read, or
    the reported API-key or Cloud mode has a variable unset. Neither the output, the log nor a value is printed."""
    hint = "run agy once and sign in, or export the API-key or Cloud variables before mdstack up"
    with tempfile.TemporaryDirectory(prefix="crew-agy-") as tmp:
        log = os.path.join(tmp, "agy.log")
        try:
            r = subprocess.run([EXECUTABLE, "--log-file", log, *LOGIN_STATUS], capture_output=True, text=True,
                               timeout=60)
            out = r.stdout + r.stderr
        except (OSError, subprocess.TimeoutExpired):
            r, out = None, ""
        method = AUTH_METHOD.search(Path(log).read_text(errors="replace")) if os.path.exists(log) else None
    if r is not None and SIGNED_OUT.search(out):
        return [("fail", "agy login", "agy is not signed in", hint)]
    ok = method and r is not None and r.returncode == 0
    mode = next((m for m in AUTH_MODES if m[0].fullmatch(method[1])), None) if ok else None
    if mode is None:
        return [("fail", "agy login", "auth state unreadable from agy %s" % " ".join(LOGIN_STATUS), hint)]
    unset = [name for name in mode[2] if not os.environ.get(name)]
    if unset:
        return [("fail", "agy login", "%s mode with %s unset" % (mode[1], ", ".join(unset)), hint)]
    return [("ok", "agy login", mode[1], "")]
