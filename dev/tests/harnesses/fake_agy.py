"""Fake `agy` 1.5.19 for the Antigravity end-to-end tests (docs/specs/agy-runtime.md G6, #2120); stdlib only.

`agy auth status` prints the line for $FAKE_AGY_AUTH (pro, api-key, cloud, signed-out, garbage; U7 wording, unverified)
and exits $FAKE_AGY_EXIT. Any other argv is an interactive launch: it renders the pane named by $FAKE_AGY_SCREEN
(default idle) from the recorded fixtures in environments/fixtures/dialog/agy-<screen>.txt, then reads typed lines
from stdin until EOF. Each render is a full redraw. At the idle composer, a typed `inbox: <id>` under --add-dir is a
turn (U12): it renders the busy pane, appends `ack: <id>`, a heartbeat and a `done:` line to $CREW_STATUS, then renders
the idle pane again. Each
launch, typed line and exit is a JSON line in the session log $FAKE_AGY_LOG, which names the auth variables that are
set and never their values."""
import datetime
import json
import os
import re
import sys

FIXTURES = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "environments", "fixtures", "dialog")
AUTH = {"pro": "Signed in with Google as md@example.com (Google AI Pro)",
        "api-key": "Authenticated with a Gemini API key",
        "cloud": "Authenticated with Vertex AI (Google Cloud)",
        "signed-out": "Not signed in. Run agy to sign in.",
        "garbage": "\x1b[2Kunexpected"}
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


def main(argv):
    if argv[:2] == ["auth", "status"]:
        print(AUTH.get(os.environ.get("FAKE_AGY_AUTH", ""), ""))
        return int(os.environ.get("FAKE_AGY_EXIT", "0"))
    log("launch", argv=argv, cwd=os.getcwd(), env=[name for name in AUTH_VARS if os.environ.get(name)])
    screen = os.environ.get("FAKE_AGY_SCREEN", "idle")
    render(screen)
    for line in sys.stdin:
        log("input", text=line.rstrip("\n"))
        typed = re.fullmatch(r"inbox: (\S+)", line.strip())
        if typed and screen == "idle" and "--add-dir" in argv:
            render("busy")
            turn(typed.group(1))
            render("idle")
    log("exit")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
