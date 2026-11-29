"""Antigravity adapter tests (docs/specs/agy-runtime.md G1 #2115, G2 #2116, G4 #2118) using a fake `agy` and the tmux
fixtures."""
import importlib.util
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile
import unittest
from unittest import mock
import sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))  # dev/tests/: crew_testlib
from crew_testlib import LivenessBase, ROOT_DIR, screen, SECRET, SpawnBase

ADAPTER = os.path.join(ROOT_DIR, "harnesses", "antigravity", "adapter.py")
POINTER = '"Read your brief at $CREW_BRIEF and follow it."'
SENTINEL = "AIza" + "SentinelKeyValue000000000000000000000"  # built at run time; never in a file
# auth status as the fake prints it per $FAKE_AGY_AUTH (U7 wording, unverified).
AUTH = {"pro": "Signed in with Google as md@example.com (Google AI Pro)",
        "api-key": "Authenticated with a Gemini API key",
        "cloud": "Authenticated with Vertex AI (Google Cloud)",
        "signed-out": "Not signed in. Run agy to sign in.",
        "garbage": "\x1b[2Kunexpected"}


def module(path=ADAPTER, name="antigravity_adapter"):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def fake_agy(bindir):
    """agy: `auth status` prints $FAKE_AGY_AUTH's line and exits $FAKE_AGY_EXIT; anything else exits 0."""
    path = Path(bindir, "agy")
    path.write_text("#!%s\nimport os, sys\nauth = %r\n"
                    "if sys.argv[1:] == ['auth', 'status']:\n"
                    " print(auth.get(os.environ.get('FAKE_AGY_AUTH', ''), ''))\n"
                    " sys.exit(int(os.environ.get('FAKE_AGY_EXIT', '0')))\n" % (sys.executable, AUTH))
    path.chmod(0o755)


class Fields(unittest.TestCase):
    def test_role_argv_is_exact_with_no_secret_looking_argument(self):  # AC1
        argv = module().role_argv("gemini-4-neon", "medium", "/w", "/s", ["--dangerously-skip-permissions"])
        self.assertEqual(argv, ["agy", "--model", "gemini-4-neon", "--effort", "medium", "--add-dir", "/s",
                                "--dangerously-skip-permissions"])
        self.assertFalse([a for a in argv if "key" in a.lower() or "=" in a])

    def test_discovered_and_no_core_module_names_it(self):  # AC6
        h = module(os.path.join(ROOT_DIR, "harnesses", "crew-harness.py"), "crew_harness_t")
        self.assertIn("antigravity", h.ENGINES)
        self.assertEqual(h.ENGINE_CMD["antigravity"], "agy")
        self.assertEqual(h.login_status("antigravity"), ["agy", "auth", "status"])
        hits = subprocess.run(["git", "grep", "-l", "-i", "-w", "-e", "antigravity", "-e", "agy", "--", "cli",
                               "core", "environments", "actions", "scripts", "harnesses/crew-harness.py"],
                              cwd=ROOT_DIR, capture_output=True, text=True).stdout
        self.assertEqual(hits, "")

    def test_quota_and_transient_lines(self):  # G4 AC1: its own lines only (U3, U4 unverified)
        mod = module()
        quota = [line for line in screen("agy-quota").splitlines() if line.startswith("✕")] + [
            "✕ [API Error: 429 individual quota reached for gemini-4-neon. Try again later.]"]
        transient = [line for line in screen("agy-transient").splitlines() if "retrying" in line] + [
            "Model unavailable (attempt 10/10), retrying in 60s", "✕ [API Error: 503 Service Unavailable]",
            "✕ [API Error: 429 RESOURCE_EXHAUSTED: Resource has been exhausted (e.g. check quota).]"]
        for line in quota:
            self.assertRegex(line, mod.QUOTA)
            self.assertNotRegex(line, mod.TRANSIENT)  # a quota is never retried
            self.assertIsNone(re.match(mod.FATAL, line))
        for line in transient:
            self.assertRegex(line, mod.TRANSIENT)
            self.assertNotRegex(line, mod.QUOTA)
        for line in ["  ✕ Usage limit reached. Your quota resets in 4h 12m.",  # tool output, indented
                     "+✕ Usage limit reached", "-✕ [API Error: 503 Service Unavailable]",  # a diff
                     "> ✕ Usage limit reached", '"✕ [API Error: 429 individual quota reached"',  # quoted text
                     "grep: Model unavailable (attempt 2/10), retrying in 12s", "Usage limit reached",
                     "  ⠋ Model unavailable (attempt 2/10), retrying in 12s"]:
            self.assertNotRegex(line, mod.QUOTA)
            self.assertNotRegex(line, mod.TRANSIENT)

    def test_no_usage_reader(self):  # G4 AC3: no token log (U5), so run-usage.py prints tokens n/a
        self.assertFalse(hasattr(module(), "usage"))


class Login(unittest.TestCase):  # AC3: option 3, Pro login or API key or Cloud; fails closed with a named cause
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        fake_agy(self.tmp.name)
        self.mod = module()

    def tearDown(self):
        self.tmp.cleanup()

    def check(self, auth, path=None, code="0", **env):
        base = {k: v for k, v in os.environ.items() if k not in ("GEMINI_API_KEY", "GOOGLE_CLOUD_PROJECT")}
        with mock.patch.dict(os.environ, dict(base, PATH=path or self.tmp.name, FAKE_AGY_AUTH=auth,
                                              FAKE_AGY_EXIT=code, **env), clear=True):
            rows = self.mod.host_checks()
        self.assertEqual(len(rows), 1)
        self.assertNotIn(SENTINEL, repr(rows))
        self.assertNotIn("md@example.com", repr(rows))
        return rows[0][:3]

    def test_passes_naming_the_active_mode(self):
        self.assertEqual(self.check("pro"), ("ok", "agy login", "Google (Pro) login"))
        self.assertEqual(self.check("api-key", GEMINI_API_KEY=SENTINEL), ("ok", "agy login", "Gemini API key"))
        self.assertEqual(self.check("cloud", GOOGLE_CLOUD_PROJECT="p"), ("ok", "agy login", "Google Cloud"))

    def test_fails_closed_with_a_named_cause(self):  # negative controls
        self.assertEqual(self.check("signed-out", code="1"), ("fail", "agy login", "agy is not signed in"))
        self.assertEqual(self.check("signed-out"), ("fail", "agy login", "agy is not signed in"))
        unreadable = ("fail", "agy login", "auth state unreadable from agy auth status")
        self.assertEqual(self.check("garbage"), unreadable)
        self.assertEqual(self.check("pro", code="2"), unreadable)
        self.assertEqual(self.check("pro", path=os.path.join(self.tmp.name, "none")), unreadable)
        self.assertEqual(self.check("api-key"), ("fail", "agy login", "Gemini API key mode with GEMINI_API_KEY unset"))
        self.assertEqual(self.check("cloud", GOOGLE_CLOUD_PROJECT=""),
                         ("fail", "agy login", "Google Cloud mode with GOOGLE_CLOUD_PROJECT unset"))


class Spawn(SpawnBase):
    def setUp(self):
        super().setUp()
        fake_agy(os.path.join(self.tmp, "bin"))
        self.pr(9, "codex gpt-6.1-sol medium")

    def profile(self, extra=""):
        self.write_profile()
        with open(self.project, "a") as f:
            f.write('\n[engines.roles.reviewer]\norder = ["antigravity/gemini-4-neon"]\n' + extra)

    def test_reviewer_launch_line_has_the_pointer_last(self):  # AC1
        self.profile()
        result = self.spawn("reviewer", "--pr", "9")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        launch = self.windows()[-1][-1]
        self.assertTrue(launch.endswith("exec agy --model gemini-4-neon --effort medium --add-dir %s "
                                        "--dangerously-skip-permissions %s" % (self.state, POINTER)), launch)
        self.assertNotIn(SECRET, launch)
        self.assertEqual(self.record("vera-9-r1-review")["harness"], "agy")

    def test_auto_and_safe_refuse_before_a_window(self):  # AC2
        for mode in ("auto", "safe"):
            self.profile('\n[runtime.options]\npermission_mode = "%s"\n' % mode)
            result = self.spawn("reviewer", "--pr", "9")
            self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
            self.assertIn("Antigravity supports only permission_mode=bypass", result.stdout)
            self.assertEqual(self.windows(), [])
            self.assertFalse(Path(self.state, "runs", "vera-9-r1-review.json").exists())

    def test_named_variable_reaches_the_window_environment_only(self):  # AC4
        self.profile('\n[engines.env]\nantigravity = ["GEMINI_API_KEY"]\n')
        self.env["GEMINI_API_KEY"] = SENTINEL
        result = self.spawn("reviewer", "--pr", "9")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertNotIn(SENTINEL, Path(self.log).read_text())  # every argv the crew ran tmux with
        private = [json.loads(line) for line in Path(self.log + ".stdin").read_text().splitlines()]
        window = [c for c in private if c[0] == "new-window"]
        self.assertEqual(len(window), 1, private)
        self.assertIn("GEMINI_API_KEY=" + SENTINEL, window[0])
        self.assertTrue(window[0][-1].endswith(POINTER))
        self.assertNotIn(SENTINEL, result.stdout + result.stderr)
        for path in Path(self.state).rglob("*"):
            if path.is_file():
                self.assertNotIn(SENTINEL, path.read_text(errors="replace"), path)

    def test_unset_named_variable_refuses_before_a_window(self):  # AC4 negative control
        self.profile('\n[engines.env]\nantigravity = ["GEMINI_API_KEY"]\n')
        self.env.pop("GEMINI_API_KEY", None)
        result = self.spawn("reviewer", "--pr", "9")
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn("Antigravity needs GEMINI_API_KEY set", result.stdout)
        self.assertEqual(self.windows(), [])
        self.assertFalse(Path(self.log + ".stdin").exists())
        self.assertFalse(Path(self.state, "runs", "vera-9-r1-review.json").exists())

    def test_each_tier_maps_to_the_base_model_and_tier_effort(self):  # G2 AC1
        self.profile('\n[runtime.options]\nreviewers = 3\n')
        for n, (tier, effort) in enumerate((("trivial", "low"), ("default", "medium"), ("deep", "high")), 10):
            with self.subTest(tier=tier):
                self.pr(n, "codex gpt-6.1-sol medium")
                result = self.spawn("reviewer", "--pr", str(n), "--tier", tier)
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                self.assertIn("exec agy --model gemini-4-neon --effort %s --add-dir" % effort, self.windows()[-1][-1])

    def test_reviewer_engine_independence(self):  # G2 AC4
        self.write_profile()
        with open(self.project, "a") as f:
            f.write('\n[engines.roles.reviewer]\norder = ["antigravity/gemini-4-neon", "claude-code/sonnet"]\n')
        for n, builder, harness in ((10, "claude-code sonnet medium", "agy"),
                                    (11, "antigravity gemini-4-neon medium", "claude")):
            with self.subTest(builder=builder):
                self.pr(n, builder)
                result = self.spawn("reviewer", "--pr", str(n))
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                self.assertEqual(self.record("vera-%d-r1-review" % n)["harness"], harness)

    def test_engines_env_holds_names_of_known_engines_only(self):
        for table, problem in (('antigravity = ["%s"]' % SENTINEL.replace("A", "-"), "engines.env.antigravity[0]"),
                               ('nope = ["X"]', "engines.env.nope: unknown key")):
            self.profile("\n[engines.env]\n%s\n" % table)
            result = self.spawn("reviewer", "--pr", "9")
            self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
            self.assertIn(problem, result.stdout)
            self.assertNotIn(SENTINEL.replace("A", "-"), result.stdout)


class Probe(LivenessBase):  # AC5
    def test_dialogs_and_fatal_line_probe_ambiguous(self):
        rec = self.record("ben-7")
        rec.update(engine="antigravity", harness="agy")
        self.put("runs/ben-7.json", json.dumps(rec))
        self.set_pane(10, command="agy")
        self.assertEqual(self.probe(), "alive")
        for screen in ("Welcome to Antigravity\n> 1. Dark\n  2. Light\nPress Enter to continue",
                       "Do you trust the files in this folder?\n/Users/md/w\n> 1. Yes\n  2. No\n"
                       "Enter to confirm · Esc to cancel",
                       "Sign in with Google to use Antigravity\nOpening browser…\nEsc to cancel",
                       "✕ [API Error: 400 API key not valid. Please pass a valid API key.]\n> "):
            with self.subTest(screen=screen.splitlines()[0]):
                self.set_pane(10, command="agy", screen=screen)
                self.assertEqual(self.probe(), "ambiguous")
        self.set_pane(10, command="node")
        self.assertEqual(self.probe(), "ambiguous")

    def test_quota_probes_quota_and_restarts_once_on_the_next_engine(self):  # G4 AC2 (#631)
        fake_agy(os.path.join(self.tmp, "bin"))  # a host without agy would spawn the next engine instead
        sha = self.pr(9, "codex gpt-6.1-sol medium")
        with open(self.project, "a") as f:
            f.write('\n[engines.roles.reviewer]\norder = ["antigravity/gemini-4-neon", "claude-code/sonnet"]\n')
        name = "vera-9-r1-review"
        r = self.spawn("reviewer", "--pr", "9", "--head", sha)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        index = self.record(name)["index"]
        self.set_pane(index, command="agy", screen=screen("agy-transient"))
        self.assertEqual(self.probe(name), "alive")  # a retry is not quota
        self.set_pane(index, command="agy", screen=screen("agy-quota"))
        self.assertEqual(self.probe(name), "quota")
        r = self.crew("restart", name, "--project", self.project, "--timeout", "1")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("exec claude --model sonnet", self.windows()[-1][-1])
        rec = self.record(name)
        self.assertEqual((rec["engine"], rec["harness"], rec["restarts"], rec["exhausted"]),
                         ("claude-code", "claude", 1, ["antigravity"]))
        self.set_pane(rec["index"], command="claude", screen="  ⎿  You've hit your limit · resets 3pm")
        r = self.crew("restart", name, "--project", self.project, "--timeout", "1")
        self.assertEqual(r.returncode, 1)  # once: a second quota escalates
        self.assertIn("already restarted once; escalate", r.stdout)


if __name__ == "__main__":
    unittest.main()
