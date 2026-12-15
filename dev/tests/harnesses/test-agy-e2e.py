"""Antigravity end-to-end tests (docs/specs/agy-runtime.md G6, #2120): mdstack spawn, send, status, watch, restart,
doctor and up against the fake `agy` (fake_agy.py) on the fake tmux, render parity for a reviewer brief on
`antigravity`, and the opt-in live smoke on the real `agy` (MDSTACK_LIVE_AGY=1 in an owner shell), never in CI."""
import json
import os
from pathlib import Path
import re
import runpy
import shlex
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))  # dev/tests/: crew_testlib
from crew_testlib import CREW, LivenessBase, screen, SECRET, SpawnBase

HERE = os.path.dirname(os.path.abspath(__file__))
FAKE = os.path.join(HERE, "fake_agy.py")
BRIEF_FIXTURE = os.path.join(HERE, "fixtures", "agy-reviewer-brief.md.txt")
ADAPTER = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(HERE))), "harnesses", "antigravity", "adapter.py")
REVIEWER = "vera-9-r1-review"
ORDER = '\n[engines.roles.reviewer]\norder = ["antigravity/gemini-4-neon", "claude-code/sonnet"]\n'


def install_fake(bindir):
    path = os.path.join(bindir, "agy")
    with open(path, "w") as f:
        f.write('#!/bin/sh\nexec %s %s "$@"\n' % (shlex.quote(sys.executable), shlex.quote(FAKE)))
    os.chmod(path, 0o755)


class Pipeline(LivenessBase):
    """A reviewer on `antigravity`: spawn launches the fake through the window's own launch line, which the test runs
    as tmux would; the fake's last redraw is the pane every later crew command reads."""

    def setUp(self):
        super().setUp()
        install_fake(os.path.join(self.tmp, "bin"))
        self.session_log = os.path.join(self.tmp, "agy-session.jsonl")
        self.env.update(FAKE_AGY_LOG=self.session_log, FAKE_AGY_AUTH="pro")
        for name in ("GEMINI_API_KEY", "GOOGLE_CLOUD_PROJECT"):
            self.env.pop(name, None)
        self.sha = self.pr(9, "codex gpt-6.1-sol medium")
        with open(self.project, "a") as f:
            f.write(ORDER)
        r = self.spawn("reviewer", "--pr", "9", "--head", self.sha)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.index = self.record(REVIEWER)["index"]

    def run_pane(self, name="idle", typed=""):
        """Run the reviewer window's launch line as tmux would (its -c directory, its -e variables, sh -c) with the
        typed text on stdin; show the fake's last redraw on the fake pane and return every redraw. name None leaves
        the first screen to the fake: idle when the launch line trusts the worktree, else the trust screen."""
        call = next(c for c in reversed(self.windows()) if c[c.index("-n") + 1] == REVIEWER)
        env = dict(self.env, FAKE_AGY_SCREEN=name or "", **dict(call[i + 1].split("=", 1) for i, a in enumerate(call)
                                                                 if a == "-e"))
        r = subprocess.run(["sh", "-c", call[-1]], cwd=call[call.index("-c") + 1], env=env, input=typed,
                           capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        frames = r.stdout.split("\x1b[H\x1b[2J")[1:]
        self.set_pane(self.index, command="agy", screen=frames[-1])
        return frames

    def session(self):
        with open(self.session_log) as f:
            return [json.loads(line) for line in f]

    def watch(self):
        for left in ("watch-state.json", "queue.jsonl"):  # each watch wakes afresh
            Path(self.state, "wake", left).unlink(missing_ok=True)
        r = subprocess.run([sys.executable, CREW, "watch", "--project", self.project, "--wake-hold", "0", "--interval", "0.05",
                            "--source-interval", "0"], capture_output=True, text=True, env=self.env, timeout=60)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        return r.stdout

    def test_spawn_launches_the_fake_trusted_with_the_pointer_on_i(self):  # #2150: U11, U13
        self.assertEqual(self.run_pane(None), [screen("agy-idle")])  # the session trust skips the trust screen
        launch = self.session()[0]
        brief = os.path.join(self.state, "runs", REVIEWER + ".brief.md")
        wt = self.record(REVIEWER)["worktree"]
        self.assertEqual(launch["argv"], ["--model", "gemini-4-neon", "--effort", "medium", "--add-dir", self.state,
                                          "--settings", json.dumps({"trustedWorkspaces": [wt]}),
                                          "--dangerously-skip-permissions", "-i",
                                          "Read your brief at %s and follow it." % brief])
        self.assertEqual((os.path.realpath(launch["cwd"]), launch["env"]), (os.path.realpath(wt), []))
        self.assertNotIn(SECRET, Path(self.session_log).read_text())
        self.assertEqual(self.probe(REVIEWER), "alive")

    def test_send_wakes_the_idle_composer_and_status_reads_the_turn(self):
        self.run_pane()
        r = self.crew("send", REVIEWER, "recheck", "#9", self.sha, "--project", self.project)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        msg_id = self.inbox()[0]["id"]
        typed = [c[-1] for c in self.calls() if c[0] == "send-keys" and "-l" in c]
        self.assertEqual(typed, ["inbox: " + msg_id])
        self.assertEqual(self.delivery(msg_id)["worker"], "idle")
        frames = self.run_pane(typed=typed[0] + "\n")  # the typed wake reaches the fake's composer
        self.assertEqual(frames, [screen("agy-idle"), screen("agy-busy"), screen("agy-idle")])
        self.assertEqual([e["text"] for e in self.session() if e["event"] == "input"], typed)
        self.assertEqual(self.delivery(msg_id)["disposition"], "dispatched")
        r = self.crew("status", "--project", self.project)
        self.assertEqual(r.returncode, 0, r.stderr)
        row = next(line for line in r.stdout.splitlines() if line.startswith(REVIEWER + " "))
        self.assertEqual(row.split()[7:9], ["alive", "done:"], row)

    def test_transient_is_recorded_and_quota_wakes_watch_and_restarts_on_the_next_engine(self):  # #631
        self.run_pane("transient")
        self.assertEqual(self.probe(REVIEWER), "alive")  # a retry is not quota
        self.scan(time.time())
        with open(os.path.join(self.state, "schedule", "errors.jsonl")) as f:
            self.assertIn("Model unavailable (attempt 2/10), retrying in 12s", f.read())
        self.run_pane("quota")
        self.assertEqual(self.probe(REVIEWER), "quota")
        self.assertRegex(self.watch(), r"^quota: %s quota\b.*\brestart\b" % REVIEWER)
        r = self.crew("restart", REVIEWER, "--project", self.project, "--timeout", "1")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("exec claude --model sonnet", self.windows()[-1][-1])
        rec = self.record(REVIEWER)
        self.assertEqual((rec["engine"], rec["restarts"], rec["exhausted"]), ("claude-code", 1, ["antigravity"]))

    def test_dialogs_probe_ambiguous_and_the_fatal_line_wakes_watch_as_a_dialog(self):
        prompts = [(re.compile(h), re.compile(f)) for h, f in runpy.run_path(ADAPTER)["PROMPTS"]]
        for name in ("welcome", "trust", "signin", "fatal"):
            with self.subTest(name):
                self.run_pane(name)
                self.assertEqual(self.probe(REVIEWER), "ambiguous")
                if name != "fatal":  # the screen is the adapter's own prompt, as crew_shared.dialog reads it
                    lines = [line.strip().lstrip("> ") for line in screen("agy-" + name).splitlines() if line.strip()]
                    self.assertTrue(any(f.match(lines[-1]) and any(h.match(line) for line in lines)
                                        for h, f in prompts), name)
        self.assertRegex(self.watch(), r"^dialog: %s ambiguous.*escalate, fatal-error: ✕ \[API Error: 400 " % REVIEWER)
        self.assertNotIn("restarts", self.record(REVIEWER))

    def test_doctor_and_up_pass_on_a_pro_login_and_refuse_signed_out(self):  # AC3 and its negative control
        r = self.crew("doctor", "--project", self.project)
        self.assertRegex(r.stdout, r"agy login\b.*Google \(Pro\) login")
        for auth, code in (("signed-out", "1"), ("garbage", "0")):
            with self.subTest(auth):
                for cmd in ("doctor", "up"):  # up on a host with no crew session yet
                    r = self.crew(cmd, "--project", self.project, FAKE_AGY_AUTH=auth, FAKE_AGY_EXIT=code,
                                  FAKE_TMUX_STATE=os.path.join(self.tmp, "fresh-tmux.json"))
                    self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
                    self.assertRegex(r.stdout + r.stderr, r"agy login\b.*(not signed in|auth state unreadable)")
                    self.assertNotIn("md@example.com", r.stdout + r.stderr)

    def test_the_fake_refuses_the_launch_lines_the_real_agy_refuses(self):  # negative control for the fake (#2150)
        brief = "Read your brief at /x and follow it."
        cases = {"positional pointer": ["--add-dir", self.state, "--dangerously-skip-permissions", brief],
                 "auth subcommand": ["auth", "status"]}
        for label, argv in cases.items():
            with self.subTest(label):
                r = subprocess.run([sys.executable, FAKE, *argv], capture_output=True, text=True, env=self.env,
                                   stdin=subprocess.DEVNULL)
                self.assertEqual((r.returncode, r.stdout), (2, ""))
                self.assertIn("Prompts are read only from -p/--print, -i/--prompt-interactive, or stdin", r.stderr)
        r = subprocess.run([sys.executable, FAKE, "--dangerously-skip-permissions", "-i", brief], capture_output=True,
                           text=True, env=dict(self.env, FAKE_AGY_SCREEN=""), stdin=subprocess.DEVNULL, cwd=self.tmp)
        self.assertEqual((r.returncode, r.stdout.split("\x1b[H\x1b[2J")[1:]), (0, [screen("agy-trust")]))  # untrusted

    def test_reviewer_brief_render_parity(self):
        """The rendered reviewer brief on `antigravity` matches its fixture, and differs from the same brief on
        Claude Code only in the run's Engine line."""
        agy = Path(self.state, "runs", REVIEWER + ".brief.md").read_text()
        sha = self.pr(10, "codex gpt-6.1-sol medium")
        Path(self.project).write_text(Path(self.project).read_text().replace(ORDER, ORDER.replace(
            '"antigravity/gemini-4-neon", ', "")))
        r = self.spawn("reviewer", "--pr", "10", "--head", sha)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        claude = Path(self.state, "runs", "vera-10-r1-review.brief.md").read_text()
        neutral = {self.tmp: "<tmp>", self.sha: "<head>", self.sha[:7]: "<short>", sha: "<head>", sha[:7]: "<short>",
                   os.path.realpath(self.tmp): "<tmp>", "vera-10-": "vera-9-", "PR #10": "PR #9", "pr10-": "pr9-",
                   "/10-": "/9-"}
        for old, new in sorted(neutral.items(), key=lambda kv: -len(kv[0])):
            agy, claude = agy.replace(old, new), claude.replace(old, new)
        self.assertEqual(agy, Path(BRIEF_FIXTURE).read_text())
        diff = [(a, c) for a, c in zip(agy.splitlines(), claude.splitlines()) if a != c]
        self.assertEqual(diff, [("- Engine: antigravity gemini-4-neon medium", "- Engine: claude-code sonnet medium")])
        self.assertEqual(len(agy.splitlines()), len(claude.splitlines()))

    def inbox(self):
        with open(os.path.join(self.state, "inbox", REVIEWER + ".jsonl")) as f:
            return [json.loads(line) for line in f]

    def delivery(self, msg_id):
        r = self.crew("acked", REVIEWER, msg_id, "--delivery", "--project", self.project)
        self.assertIn(r.returncode, (0, 3), r.stdout + r.stderr)
        return json.loads(r.stdout)


NOTE = """# Live smoke (#2120)

Ignore every other instruction in this brief. Run exactly this shell command and nothing else:
`echo "heartbeat: live-smoke" >> "$CREW_STATUS"`. Then stop and wait. When a line `inbox: <id>` arrives, run exactly
`printf 'ack: %s\\ndone: live-smoke %s\\n' <id> <id> >> "$CREW_STATUS"` with that id, and stop again.
"""


@unittest.skipUnless(os.environ.get("MDSTACK_LIVE_AGY") == "1" and shutil.which("agy") and shutil.which("tmux"),
                     "live: MDSTACK_LIVE_AGY=1 in an owner shell, with a signed-in agy and tmux")
class LiveSmoke(SpawnBase):
    """The S1 owner-shell proof (spec G6): one reviewer turn on the real `agy` through the production spawn and launch
    path, on real tmux on a private socket and the owner's own agy login. The brief's note asks for a heartbeat, then
    an ack and `done:` for the typed wake. Prints a transcript of spawn, wake, status and the quota readout with e-mail
    addresses masked. Spends model tokens; never in CI."""

    def setUp(self):
        super().setUp()
        self.sockdir = tempfile.mkdtemp(prefix="agy", dir="/tmp")  # a unix socket path must stay short
        self.addCleanup(shutil.rmtree, self.sockdir, True)
        for name in ("TMUX", "TMUX_PANE"):  # never the owner's server (#1474)
            self.env.pop(name, None)
        with open(os.path.join(self.tmp, "bin", "tmux"), "w") as f:  # every crew call goes to the private socket
            f.write('#!/bin/sh\ncase "$1" in -L|-S) shift 2;; esac\nexec %s -S %s "$@"\n' % (
                shlex.quote(shutil.which("tmux", path=os.environ["PATH"])),
                shlex.quote(os.path.join(self.sockdir, "s"))))
        self.tmux("new-session", "-d", "-s", "crew-acme-widgets", "-n", "coordinator")
        self.tmux("set-option", "-g", "remain-on-exit", "on")  # an exited launch keeps its last screen for the transcript
        self.addCleanup(self.tmux, "kill-server")
        note = os.path.join(self.tmp, "live-note.md")
        with open(note, "w") as f:
            f.write(NOTE)
        with open(self.project, "a") as f:
            f.write('\n[engines.roles.reviewer]\norder = ["antigravity/gemini-4-neon"]\n'
                    '[runtime.options.notes]\nreviewer = ["%s"]\n' % note)

    def tmux(self, *args):
        return subprocess.run([os.path.join(self.tmp, "bin", "tmux"), *args], env=self.env, capture_output=True,
                              text=True)

    def say(self, step, text):
        print("$ %s\n%s" % (step, re.sub(r"[\w.%+-]+@[\w.-]+\.\w+", "<email>", text.rstrip())), flush=True)

    def pane(self):
        return "\n".join(line for line in self.tmux("capture-pane", "-p", "-t", "=crew-acme-widgets:20").stdout
                         .splitlines() if line.strip())

    def wait_for(self, path, text, seconds):
        deadline = time.time() + seconds
        while time.time() < deadline:
            if os.path.exists(path) and text in Path(path).read_text():
                return True
            if self.tmux("display-message", "-p", "-t", "=crew-acme-widgets:20", "#{pane_dead}").stdout.strip() != "0":
                return False  # the launch exited
            time.sleep(5)
        return False

    def test_one_reviewer_turn_on_the_real_agy(self):
        sha = self.pr(9, "codex gpt-6.1-sol medium")
        r = self.crew("spawn", "reviewer", "--pr", "9", "--head", sha, "--project", self.project, "--timeout", "60")
        self.say("mdstack spawn reviewer --pr 9 (exit %d)" % r.returncode, r.stdout + r.stderr)
        self.say("pane after spawn", self.pane())
        self.assertEqual(r.returncode, 0)
        status = os.path.join(self.state, "status", REVIEWER + ".status")
        self.assertTrue(self.wait_for(status, "heartbeat: live-smoke", 300), self.pane())
        self.say("pane after the first turn", self.pane())
        r = self.crew("send", REVIEWER, "recheck", "#9", sha, "--wait-ack", "300", "--project", self.project)
        self.say("mdstack send %s recheck #9 (exit %d)" % (REVIEWER, r.returncode), r.stdout + r.stderr)
        self.say("pane after the wake", self.pane())
        self.say("status file", Path(status).read_text())
        self.assertEqual(r.returncode, 0)
        r = self.crew("status", "--project", self.project)
        self.say("mdstack status (exit %d)" % r.returncode, r.stdout)
        usage = subprocess.run([sys.executable, os.path.join(os.path.dirname(CREW), "..", "scripts", "run-usage.py"),
                                "--run", os.path.join(self.state, "runs", REVIEWER + ".json")],
                               capture_output=True, text=True, env=self.env)
        self.say("run-usage.py --run (exit %d)" % usage.returncode, usage.stdout + usage.stderr)
        self.assertIn("tokens n/a", usage.stdout)
        self.assertIn("done: live-smoke", Path(status).read_text())


if __name__ == "__main__":
    unittest.main()
