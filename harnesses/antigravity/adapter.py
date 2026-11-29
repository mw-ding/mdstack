"""Antigravity harness adapter (docs/specs/agy-runtime.md G1). Values marked (Un) are unverified on the real CLI until
the S1 live smoke (spec §4): the launch flags (U10, U12, U13), bypass (U11), the auth status command and its wording
(U7, U8, U14), the dialog screens (U9), the fatal, retried and usage-limit lines (U3, U4), the composer glyph (U1) and
the busy text (U2). The foreground name is `agy` (U6); a Node launcher's `node` probes ambiguous. No coordinator_argv,
no RESUME and no coordinator_setup: no coordinator runs on agy (spec §2), so no turn-end guard; a typed `inbox:` line
wakes a run (G3). No usage reader (U5): agy 1.5.19 keeps no token log, only schema-less protobuf blobs in its SQLite
conversation store, so run-usage.py prints `tokens n/a`. No TRANSPORT line (spec §6).
MODELS and ROLES (G2): an order names the base model and the tier's effort passes through as --effort (U10); config
validation refuses another model, an effort-suffixed id, and any order but the reviewer's and researcher's."""
import os
import re
import subprocess

EXECUTABLE = "agy"
TITLE = "Antigravity"
ENGINE_RANK = 6
MODELS = ("gemini-4-neon",)  # (U10)
ROLES = ("reviewer", "researcher")
LOGIN_STATUS = ["auth", "status"]  # (U7)
PERMISSION = {"bypass": ["--dangerously-skip-permissions"]}  # (U11)
PERMISSION_REFUSAL = ("crew: Antigravity supports only permission_mode=bypass; auto and safe wait for a live proof "
                      "that --mode accept-edits and --sandbox can write the run's status file")
# First-run, workspace-trust and sign-in screens (U9): a run waiting at one probes ambiguous; none is answered.
PROMPTS = [(r"Welcome to Antigravity\b.*", r"Press Enter to continue$"),
           (r"Do you trust the files in this (?:folder|workspace)\?$", r"Enter to confirm · Esc to cancel$"),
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
# Distinct from every other adapter's glyph, so a wrong guess leaves an agy pane ambiguous, never another one idle (U1).
COMPOSER = "❱"
BUSY = re.compile(r"\(esc to cancel, \d+s\)")  # a lowercased screen mid-turn; never a dialog's "esc to cancel" (U2)
# auth status wording (U7): signed out first, so "not signed in with Google" never reads as a login.
SIGNED_OUT = re.compile(r"\bnot (?:signed|logged) in\b", re.I)
AUTH_MODES = [(re.compile(r"\b(?:signed|logged) in (?:as|with Google)\b", re.I), "Google (Pro) login", ()),
              (re.compile(r"\bGemini API key\b", re.I), "Gemini API key", ("GEMINI_API_KEY",)),
              (re.compile(r"\b(?:Vertex AI|Google Cloud)\b", re.I), "Google Cloud", ("GOOGLE_CLOUD_PROJECT",))]  # U14


def role_argv(model, effort, wt, state, flags):
    """--add-dir state: the run reads its brief and writes $CREW_STATUS there (U12). The core's launch line appends
    the pointer last (U13)."""
    return ["agy", "--model", model, "--effort", effort, "--add-dir", state, *flags]


def host_checks():
    """The login check (spec §1, option 3): passes on a signed-in Google (Pro) login or on API-key or Cloud auth,
    naming the active mode. Fails closed, naming the cause, when agy is signed out, its auth state cannot be read, or
    the reported API-key or Cloud mode has a variable unset. Neither the output nor a value is printed."""
    hint = "run agy once and sign in, or export the API-key or Cloud variables before mdstack up"
    try:
        r = subprocess.run([EXECUTABLE, *LOGIN_STATUS], capture_output=True, text=True, timeout=30)
        out = r.stdout + r.stderr
    except (OSError, subprocess.TimeoutExpired):
        r, out = None, ""
    if r is not None and SIGNED_OUT.search(out):
        return [("fail", "agy login", "agy is not signed in", hint)]
    mode = next((m for m in AUTH_MODES if m[0].search(out)), None) if r is not None and r.returncode == 0 else None
    if mode is None:
        return [("fail", "agy login", "auth state unreadable from agy %s" % " ".join(LOGIN_STATUS), hint)]
    unset = [name for name in mode[2] if not os.environ.get(name)]
    if unset:
        return [("fail", "agy login", "%s mode with %s unset" % (mode[1], ", ".join(unset)), hint)]
    return [("ok", "agy login", mode[1], "")]
