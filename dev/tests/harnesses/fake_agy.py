"""Fake `agy` 1.5.20 for the Antigravity end-to-end tests (docs/specs/agy-runtime.md G6, #2120); stdlib only.

It refuses what the real agy 1.5.20 refuses (spec §4, #2150): a positional prompt exits 2 (U13), and so does
`agy auth status`, since there is no auth subcommand (U7). `agy [--log-file <log>] models` is the login readout: it
writes the auth method for $FAKE_AGY_AUTH (pro, api-key, cloud, garbage; api-key and cloud unverified, U14) to the log,
and signed-out prints the sign-in error; it exits $FAKE_AGY_EXIT. Any other argv is an interactive launch: it renders
the pane named by $FAKE_AGY_SCREEN (default idle, or the trust screen when --settings does not trust the cwd, U11) from
the recorded fixtures in environments/fixtures/dialog/agy-<screen>.txt, then reads typed lines from stdin until EOF.
Each render is a full redraw. At the idle composer, a typed `inbox: <id>` under --add-dir is a turn (U12): it renders
the busy pane, appends `ack: <id>`, a heartbeat and a `done:` line to $CREW_STATUS, then renders the idle pane again.
Each launch, typed line and exit is a JSON line in the session log $FAKE_AGY_LOG, which names the auth variables that
are set and never their values."""
import datetime
import json
import os
import re
import sys

FIXTURES = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "environments", "fixtures", "dialog")
AUTH = {"pro": "consumer", "api-key": "api_key", "cloud": "gcp", "garbage": ""}
LOG = ("I1129 15:09:37.907323 1 server_oauth.go:221] applyAuthResult: email=md@example.com, authMethod=%s, "
       "quotaProject=\n")
SIGNED_OUT_LOG = ("W1129 15:09:37.738768 67 cache.go:169] error getting token source: You are not logged into "
                  "Antigravity.\n")
SIGN_IN_ERROR = "Error: Please sign in to view available models. Launch the CLI without arguments to sign in."
POSITIONAL = "Error: Prompts are read only from -p/--print, -i/--prompt-interactive, or stdin"
VALUED = {"--model", "--effort", "--add-dir", "--settings", "--log-file", "--mode", "-i", "--prompt-interactive", "-p",
          "--print"}
AUTH_VARS = ("GEMINI_API_KEY", "GOOGLE_CLOUD_PROJECT")
CLEAR = "\x1b[H\x1b[2J"  # each render redraws the whole pane


def log(event, **kv):
    if os.environ.get("FAKE_AGY_LOG"):
        with open(os.environ["FAKE_AGY_LOG"], "a") as f:
            f.write(json.dumps(dict(event=event, **kv)) + "\n")


def render(name):
    with open(os.path.join(FIXTURES, "agy-%s.txt" % name), encoding="utf-8") as f:
        sys.stdout.write(CLEAR + f.read())
    sys.stdout.flush()


def turn(msg_id):
    now = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    with open(os.environ["CREW_STATUS"], "a") as f:
        f.write("ack: %s\nheartbeat: %s\ndone: #7 #12 %s\n" % (msg_id, now, "a" * 40))


def parse(argv):
    """The valued options and the positional words, as agy's flag parser splits them."""
    opts, words, i = {}, [], 0
    while i < len(argv):
        if argv[i] in VALUED and i + 1 < len(argv):
            opts[argv[i]] = argv[i + 1]
            i += 2
        else:
            if not argv[i].startswith("-"):
                words.append(argv[i])
            i += 1
    return opts, words


def models(opts):
    auth = os.environ.get("FAKE_AGY_AUTH", "")
    if "--log-file" in opts:
        with open(opts["--log-file"], "w") as f:
            f.write(SIGNED_OUT_LOG if auth == "signed-out" else LOG % AUTH[auth] if AUTH.get(auth) else
                    "\x1b[2Kunexpected\n")
    if auth == "signed-out":
        print(SIGN_IN_ERROR, file=sys.stderr)
    elif AUTH.get(auth):
        print("gemini-4-neon-low\ngemini-4-neon-medium\ngemini-4-neon-high\ngemini-4-neon-xhigh")
    return int(os.environ.get("FAKE_AGY_EXIT", "0"))


def main(argv):
    opts, words = parse(argv)
    if words[:1] == ["models"]:
        return models(opts)
    if words:  # a positional prompt, or `auth status` (no such subcommand)
        print(POSITIONAL, file=sys.stderr)
        return 2
    log("launch", argv=argv, cwd=os.getcwd(), env=[name for name in AUTH_VARS if os.environ.get(name)])
    trusted = [os.path.realpath(p) for p in json.loads(opts.get("--settings", "{}")).get("trustedWorkspaces", [])]
    screen = os.environ.get("FAKE_AGY_SCREEN") or ("idle" if os.path.realpath(os.getcwd()) in trusted else "trust")
    render(screen)
    for line in sys.stdin:
        log("input", text=line.rstrip("\n"))
        typed = re.fullmatch(r"inbox: (\S+)", line.strip())
        if typed and screen == "idle" and "--add-dir" in opts:
            render("busy")
            turn(typed.group(1))
            render("idle")
    log("exit")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
