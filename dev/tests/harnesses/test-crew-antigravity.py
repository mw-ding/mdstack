"""Antigravity adapter tests (docs/specs/agy-runtime.md G1 #2115, G2 #2116, G4 #2118; docs/specs/antigravity.md §2 #2273:
every role, lead and the coordinator, Neon then Codex, with no Claude executable; §3 #2274: quota recovery) using a fake
`agy` and the tmux fixtures."""
import argparse
import importlib.util
import json
import os
from pathlib import Path
import re
import shlex
import shutil
import subprocess
import tempfile
import time
import unittest
from unittest import mock
import sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))  # dev/tests/: crew_testlib
from crew_testlib import DeliveryBase, FAKE_COMPOSER, INPUTS, LivenessBase, ROOT_DIR, screen, SECRET, SendBase, SpawnBase, \
    TESTS

ADAPTER = os.path.join(ROOT_DIR, "harnesses", "antigravity", "adapter.py")
POINTER = '"Read your brief at $CREW_BRIEF and follow it."'
NEON = '["antigravity/gemini-4-neon", "codex/gpt-6.1-sol"]'  # the M72 target order (antigravity.md §2.2)
WORKERS = ("builder", "reviewer", "synthesizer", "researcher")
SENTINEL = "AIza" + "SentinelKeyValue000000000000000000000"  # built at run time; never in a file
# The --log-file line `agy models` writes per $FAKE_AGY_AUTH, as agy 1.5.20 logs it signed in (U7); api_key and gcp are
# unverified (U14). Signed out it prints SIGN_IN_ERROR and exits 1, its log carrying no authMethod.
AUTH = {"pro": "consumer", "api-key": "api_key", "cloud": "gcp", "garbage": ""}
SIGN_IN_ERROR = "Error: Please sign in to view available models. Launch the CLI without arguments to sign in."
LOG = ("W1129 15:09:37.738768 67 cache.go:169] error getting token source: You are not logged into Antigravity.\n"
       "I1129 15:09:37.907323 1 server_oauth.go:221] applyAuthResult: email=md@example.com, authMethod=%s, "
       "quotaProject=\n")


def module(path=ADAPTER, name="antigravity_adapter"):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def fake_agy(bindir):
    """agy: `--log-file <log> models` logs $FAKE_AGY_AUTH's method and exits $FAKE_AGY_EXIT, or signed out prints
    agy's sign-in error and exits 1. A launch with --add-dir is a run's turn under bypass: it acks its newest inbox id
    and appends a heartbeat and done: to $CREW_STATUS (U12). Anything else exits 0."""
    path = Path(bindir, "agy")
    path.write_text("#!%s\nimport json, os, sys\nauth, log = %r, %r\n"
                    "if sys.argv[1] == '--log-file' and sys.argv[3:] == ['models']:\n"
                    " mode = os.environ.get('FAKE_AGY_AUTH', '')\n"
                    " open(sys.argv[2], 'w').write(log %% auth[mode] if auth.get(mode) else log.splitlines()[0])\n"
                    " if mode == 'signed-out':\n"
                    "  sys.exit(print(%r, file=sys.stderr) or 1)\n"
                    " print('gemini-4-neon-medium\\tGemini 4 Neon (Medium)')\n"
                    " sys.exit(int(os.environ.get('FAKE_AGY_EXIT', '0')))\n"
                    "if '--add-dir' in sys.argv:\n"
                    " msg = json.loads(open(os.environ['CREW_INBOX']).read().splitlines()[-1])['id']\n"
                    " with open(os.environ['CREW_STATUS'], 'a') as f:\n"
                    "  f.write('ack: %%s\\nheartbeat: 2026-11-29T08:00:00Z\\ndone: #7 #12 %%s\\n' %% (msg, 'a' * 40))\n"
                    % (sys.executable, AUTH, LOG, SIGN_IN_ERROR))
    path.chmod(0o755)


class Fields(unittest.TestCase):
    def test_role_argv_is_exact_with_no_secret_looking_argument(self):  # AC1; -i takes the pointer (U13)
        argv = module().role_argv("gemini-4-neon", "medium", "/w", "/s", ["--dangerously-skip-permissions"])
        self.assertEqual(argv, ["agy", "--model", "gemini-4-neon", "--effort", "medium", "--add-dir", "/s",
                                "--settings", '{"trustedWorkspaces": ["/w"]}', "--dangerously-skip-permissions", "-i"])
        self.assertFalse([a for a in argv if "key" in a.lower() or "=" in a])

    def test_coordinator_argv_is_neon_at_the_given_effort_with_no_resume(self):  # #2273
        mod = module()
        argv = mod.coordinator_argv("/p", "/s", ["--dangerously-skip-permissions"], "high")
        self.assertEqual(argv, ["agy", "--model", "gemini-4-neon", "--effort", "high", "--add-dir", "/s",
                                "--settings", '{"trustedWorkspaces": ["/p"]}', "--dangerously-skip-permissions", "-i"])
        for absent in ("ROLES", "RESUME", "coordinator_setup"):  # every role; launch.resume refused; no turn-end guard
            self.assertFalse(hasattr(mod, absent), absent)

    def test_trust_screen_probe_pattern(self):  # U9: the 1.5.20 trust screen ends on the bare mode footer
        head, foot = [tuple(map(re.compile, p)) for p in module().PROMPTS if "trust" in p[0]][0]
        self.assertTrue(head.match("Do you trust the contents of this project?"))
        self.assertTrue(foot.match("auto · Gemini 4 Neon · low"))
        self.assertIsNone(foot.match("? for shortcuts                auto · Gemini 4 Neon · low".strip()))

    def test_discovered_and_no_core_module_names_it(self):  # AC6
        h = module(os.path.join(ROOT_DIR, "harnesses", "crew-harness.py"), "crew_harness_t")
        self.assertIn("antigravity", h.ENGINES)
        self.assertEqual(h.ENGINE_CMD["antigravity"], "agy")
        self.assertEqual(h.login_status("antigravity"), ["agy", "models"])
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
        self.assertEqual(self.check("signed-out"), ("fail", "agy login", "agy is not signed in"))
        unreadable = ("fail", "agy login", "auth state unreadable from agy models")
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
        trust = shlex.quote(json.dumps({"trustedWorkspaces": [self.record("vera-9-r1-review")["worktree"]]}))
        self.assertTrue(launch.endswith("exec agy --model gemini-4-neon --effort medium --add-dir %s --settings %s "
                                        "--dangerously-skip-permissions -i %s" % (self.state, trust, POINTER)), launch)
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


class NeonFirst:
    """The M72 target profile (antigravity.md §2.2): coordinator antigravity, Neon then Codex in every tier and worker
    role order, fallback_engine codex, and no `claude` executable on PATH (no stub, no installed CLI)."""

    def write_profile(self, runtime="tmux", engine="antigravity", extra=""):
        super().write_profile(runtime, engine)
        text = Path(self.project).read_text().replace('coordinator = "antigravity"\n', 'coordinator = "antigravity"\n'
                                                      'fallback_engine = "codex"\n' + "".join(
            "%s = { order = %s }\n" % (t, NEON) for t in ("trivial", "default", "deep")))
        Path(self.project).write_text(text + "".join("\n[engines.roles.%s]\norder = %s\n" % (r, NEON)
                                                     for r in WORKERS) + extra)
        if os.path.exists(os.path.join(self.engines, "claude")):
            os.remove(os.path.join(self.engines, "claude"))
        self.env["PATH"] = os.pathsep.join(d for d in self.env["PATH"].split(os.pathsep)
                                           if not os.path.exists(os.path.join(d, "claude")))
        self.assertIsNone(shutil.which("claude", path=self.env["PATH"]))
        fake_agy(os.path.join(self.tmp, "bin"))
        self.env.update(FAKE_AGY_AUTH="pro", CODEX_HOME=os.path.join(self.tmp, "codex-home"))

    def launches(self):
        return [c[-1] for c in self.calls() if c[0] in ("new-session", "new-window", "respawn-window")]


class AllRoles(NeonFirst, LivenessBase):
    """Coordinator, leads and every worker role launch, wake and restart on Neon, fall back to Codex, and refuse what
    agy cannot do, all with Claude absent (antigravity.md §2, slice 2)."""

    def setUp(self):
        super().setUp()  # mdstack up, then spawn builder --issue 7, on this profile
        self.lead = self.mod.commands()["lead"]

    def agy(self, effort="medium"):
        return "exec agy --model gemini-4-neon --effort %s --add-dir %s --settings " % (effort, self.state)

    def name(self, call):
        return call[call.index("-n") + 1]

    def test_coordinator_launches_on_neon_at_the_default_tier_effort(self):
        launch = self.new_session()[-1]
        trust = shlex.quote(json.dumps({"trustedWorkspaces": [self.project_dir]}))
        self.assertTrue(launch.endswith("%s%s --dangerously-skip-permissions -i %s" % (self.agy(), trust, POINTER)), launch)
        self.assertFalse([c for c in self.launches() if "claude" in c])

    def test_every_lead_launches_on_neon_and_restarts_once(self):
        args = mock.Mock(project=self.project, org_profile=None, timeout=1)
        for role, window in (("builder", 2), ("reviewer", 3), ("synthesizer", 1), ("dispatcher", 4)):
            with self.subTest(lead=role):
                self.put("render/runtime/%s-lead.md" % role, "Lead the %s pool.\n" % role)
                with mock.patch.dict(os.environ, self.env):
                    self.assertEqual(self.lead.ensure(args, role), 0)
                    name, rec = [(n, r) for n, r in self.lead.records(self.state) if r["index"] == window][0]
                    self.assertEqual((rec["engine"], rec["harness"]), ("antigravity", "agy"))
                    self.assertIn(self.agy(), self.windows()[-1][-1])
                    self.mod.tmux.kill_window("crew-acme-widgets", window)
                    self.assertEqual(self.lead.ensure(args, role), 0)  # the one restart, on Neon again
                    self.assertEqual(dict(self.lead.records(self.state))[name]["restarts"], 1)
                    self.assertIn(self.agy(), self.windows()[-1][-1])
        self.assertFalse([c for c in self.launches() if "claude" in c])

    def test_every_worker_role_on_neon_with_its_tier_effort(self):
        self.assertEqual((self.record("ben-7")["harness"], self.record("ben-7")["effort"]), ("agy", "medium"))
        self.pr(9, "codex gpt-6.1-sol medium")
        for args, effort in ((("reviewer", "--pr", "9", "--tier", "trivial"), "low"),
                             (("researcher", "--issue", "8", "--tier", "deep"), "high"),
                             (("synthesizer", "--pr", "9"), "medium")):
            with self.subTest(role=args[0]):
                r = self.spawn(*args)
                self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
                self.assertIn(self.agy(effort), self.windows()[-1][-1])
                self.assertEqual(self.record(self.name(self.windows()[-1]))["engine"], "antigravity")
        self.assertFalse([c for c in self.launches() if "claude" in c])

    def test_role_order_replaces_the_tier_order_and_the_tier_keeps_effort(self):
        text = Path(self.project).read_text()
        Path(self.project).write_text(text.replace('[engines.roles.builder]\norder = %s' % NEON,
                                                   '[engines.roles.builder]\norder = ["codex/gpt-6.1-sol"]'))
        r = self.spawn("builder", "--issue", "8", "--tier", "deep")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("exec codex -m gpt-6.1-sol -c model_reasoning_effort=high ", self.windows()[-1][-1])

    def test_codex_takes_every_launch_when_agy_is_missing(self):
        os.remove(os.path.join(self.tmp, "bin", "agy"))
        r = self.spawn("builder", "--issue", "8")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("exec codex -m gpt-6.1-sol -c model_reasoning_effort=medium ", self.windows()[-1][-1])
        self.put("render/runtime/builder-lead.md", "Lead the builder pool.\n")
        with mock.patch.dict(os.environ, self.env):
            self.assertEqual(self.lead.ensure(mock.Mock(project=self.project, org_profile=None, timeout=1), "builder"), 0)
        self.assertEqual(dict(self.lead.records(self.state))["ben-lead"]["engine"], "codex")

    def test_reviewer_waits_when_the_builder_used_both_engines(self):  # §2.6: never a silent same-engine reviewer
        self.pr(9, "antigravity gemini-4-neon medium\nEngine: codex gpt-6.1-sol medium")
        r = self.spawn("reviewer", "--pr", "9")
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertIn("no eligible", r.stdout)
        self.assertIn("['antigravity', 'codex']", r.stdout)
        self.assertFalse(os.path.exists(os.path.join(self.state, "runs", "vera-9-r1-review.json")))

    def test_quota_restart_walks_the_order_to_codex(self):  # one restart on the next engine, work kept
        wt = self.record("ben-7")["worktree"]
        Path(wt, "draft.txt").write_text("dirty\n")
        self.set_pane(10, command="agy", screen=screen("agy-quota"))
        self.assertEqual(self.probe(), "quota")
        r = self.crew("restart", "ben-7", "--project", self.project, "--timeout", "1")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        rec = self.record("ben-7")
        self.assertEqual((rec["engine"], rec["exhausted"], rec["worktree"]), ("codex", ["antigravity"], wt))
        self.assertEqual(Path(wt, "draft.txt").read_text(), "dirty\n")

    def coordinator(self, *args):
        with open(self.state_file) as f:
            state = json.load(f)
        state.setdefault("_panes", {})["crew-acme-widgets:0"] = "agy"  # window 0's foreground after the respawn
        with open(self.state_file, "w") as f:
            json.dump(state, f)
        r = self.crew("restart", "ash", "--project", self.project, "--timeout", "1", *args)
        return r, [c for c in self.calls() if c[0] == "respawn-window"]

    def test_coordinator_restarts_fresh_and_refuses_resume(self):
        text = Path(self.project).read_text()
        Path(self.project).write_text(text.replace("default = { order = %s }" % NEON,
                                                   'default = { order = %s, effort = "low" }' % NEON))
        r, calls = self.coordinator()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("crew: relaunched ash in place (window 0, resume fresh)", r.stdout)
        self.assertTrue(calls[-1][-1].endswith("--dangerously-skip-permissions -i %s" % POINTER), calls[-1][-1])
        self.assertIn(self.agy("low"), calls[-1][-1])  # restart re-resolves the profile's default effort
        for resume in ("ask", "d3af8514-565a"):
            r, again = self.coordinator("--resume", resume)
            self.assertEqual((r.returncode, len(again)), (1, len(calls)), r.stdout)
            self.assertIn("refusing coordinator relaunch: antigravity cannot resume", r.stdout)

    def test_up_refuses_resume_and_non_bypass_modes_for_the_coordinator(self):
        self.crew("down", "--project", self.project)
        sessions = len([c for c in self.calls() if c[0] == "new-session"])
        r = self.crew("up", "--project", self.project, "--inputs", INPUTS, "--resume", "ask")
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertIn("launch.resume needs a claude-code or codex coordinator, not antigravity", r.stdout)
        for mode in ("auto", "safe"):
            Path(self.project).write_text(Path(self.project).read_text().replace(
                'name = "tmux"', 'name = "tmux"\noptions = { permission_mode = "%s" }' % mode, 1))
            r = self.up()
            self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
            self.assertIn("Antigravity supports only permission_mode=bypass", r.stdout)
            Path(self.project).write_text(Path(self.project).read_text().replace(
                '\noptions = { permission_mode = "%s" }' % mode, "", 1))
        self.assertEqual(len([c for c in self.calls() if c[0] == "new-session"]), sessions)

    def test_invalid_models_refuse_before_any_launch(self):
        before = self.launches()
        for old, new in (('coordinator = "antigravity"', 'coordinator = "agy"'),
                         ('[engines.roles.builder]\norder = ["antigravity/gemini-4-neon"',
                          '[engines.roles.builder]\norder = ["antigravity/gemini-4-neon-high"')):
            Path(self.project).write_text(Path(self.project).read_text().replace(old, new, 1))
            r = self.spawn("builder", "--issue", "8")
            self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
            self.assertTrue("unknown value 'agy'" in r.stdout or "unknown antigravity model" in r.stdout, r.stdout)
            Path(self.project).write_text(Path(self.project).read_text().replace(new, old, 1))
        self.assertEqual(self.launches(), before)


def agy_record(test, name="ben-7"):
    rec = test.record(name)
    rec.update(engine="antigravity", harness="agy")
    test.put("runs/%s.json" % name, json.dumps(rec))


class WakeComposer(SendBase):  # G3 AC1: a typed wake into the idle composer, confirmed by the composer
    def setUp(self):
        super().setUp()
        bindir = os.path.join(self.tmp, "bin")
        os.rename(os.path.join(bindir, "tmux"), os.path.join(bindir, "tmux-base"))
        Path(bindir, "tmux").write_text(FAKE_COMPOSER)
        os.chmod(os.path.join(bindir, "tmux"), 0o755)
        self.composer = os.path.join(self.tmp, "composer.json")
        self.env["FAKE_COMPOSER"] = self.composer
        idle = screen("agy-idle").splitlines()
        self.placeholder = idle[-3].removeprefix("> ")
        Path(self.composer).write_text(json.dumps({"history": idle[:-3], "draft": [], "enters": ["submit"],
                                                   "glyph": ">", "placeholder": self.placeholder,
                                                   "below": idle[-2:]}))

    def test_idle_agy_composer_takes_the_wake_and_send_confirms_it(self):
        r = self.send("ben-7", "fix", "#12")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        nudge = "inbox: " + self.inbox()[0]["id"]
        self.assertEqual([c[3:] for c in self.calls() if c[0] == "send-keys"], [["-l", nudge], ["Enter"]])
        c = json.loads(Path(self.composer).read_text())
        self.assertEqual((c["draft"], c["history"][-1]), ([], "> " + nudge))  # left the composer, into the transcript
        self.assertIn("sent ", r.stdout)

    def test_idle_agy_coordinator_takes_a_typed_wake(self):  # #2273: window 0 on agy, the same composer check
        self.write_profile(engine="antigravity")
        self.env["CREW_ROLE"] = "builder"
        r = self.send("ash", "blocked", "#12")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        nudge = "inbox: " + self.inbox("ash")[0]["id"]
        self.assertEqual([c[1:] for c in self.calls() if c[0] == "send-keys"],
                         [["-t", "=crew-acme-widgets:0", "-l", nudge], ["-t", "=crew-acme-widgets:0", "Enter"]])
        c = json.loads(Path(self.composer).read_text())
        self.assertEqual((c["draft"], c["history"][-1]), ([], "> " + nudge))
        self.assertIn("sent ", r.stdout)

    def test_unsubmitted_wake_is_reported_not_retyped(self):  # negative control: the composer still holds it
        c = json.loads(Path(self.composer).read_text())
        Path(self.composer).write_text(json.dumps(dict(c, enters=["newline"])))
        r = self.send("ben-7", "fix", "#12", "--wait-ack", "1")
        self.assertEqual(r.returncode, 4, r.stdout + r.stderr)
        msg_id = self.inbox()[0]["id"]
        self.assertIn("nudge not submitted: %s to ben-7" % msg_id, r.stdout)
        self.assertEqual(sum(1 for c in self.calls() if c[0] == "send-keys" and c[-1] == "inbox: " + msg_id), 1)


class WakeDelivery(DeliveryBase):  # G3 AC2-AC4 on recorded agy screens (U1, U2 unverified until S1)
    REFS = ("fix", "#12", "a" * 40)

    def setUp(self):
        super().setUp()
        agy_record(self)
        self.show(screen("agy-idle"))

    def upgrade_busy(self, text):
        upgrade = self.mod.commands()["upgrade"]
        with mock.patch.dict(os.environ, self.env), mock.patch.object(upgrade.tmux, "capture", return_value=text), \
                mock.patch.object(upgrade.tmux, "pane", return_value={"pid": "123", "command": "agy"}), \
                mock.patch.object(upgrade.proc, "live_child", return_value=True):
            return upgrade.busy({}, self.state, "crew-acme-widgets", [(10, "ben-7")])

    def test_idle_screen_reads_idle_and_takes_the_nudge(self):  # AC1 by the worker axis
        self.assertEqual(self.send(*self.REFS).returncode, 0)
        msg_id = self.inbox()[0]["id"]
        self.assertEqual(sum(1 for c in self.typed() if c[-1] == "inbox: " + msg_id), 1)
        d = self.delivery(msg_id)[1]
        self.assertEqual((d["worker"], d["action"]), ("idle", "nudge"))

    def test_busy_screen_reads_busy_across_captures_and_upgrade_waits_it_out(self):  # AC2
        self.show(screen("agy-busy"))
        self.assertEqual(self.send(*self.REFS).returncode, 0)
        msg_id = self.inbox()[0]["id"]
        typed = self.typed()
        for _ in range(3):  # each a fresh capture by a fresh process
            d = self.delivery(msg_id)[1]
            self.assertEqual((d["worker"], d["disposition"], d["action"]), ("busy", "pending", "wait"))
        self.assertEqual(self.typed(), typed)  # nothing more typed into a busy pane
        self.put("status/ben-7.status", "ack: %s\ndone: #7 #12 %s\n" % (msg_id, "a" * 40))
        for _ in range(3):  # mdstack upgrade's wait loop polls busy() until it clears
            self.assertEqual(self.upgrade_busy(screen("agy-busy")), "ben-7: harness mid-turn")
        self.assertIsNone(self.upgrade_busy(screen("agy-idle")))

    def test_screen_with_neither_glyph_keeps_the_activity_heuristic(self):  # AC3 negative control
        self.assertEqual(self.send(*self.REFS).returncode, 0)
        msg_id = self.inbox()[0]["id"]
        self.show(screen("agy-plain"))
        typed = self.typed()
        d = self.delivery(msg_id)[1]
        self.assertEqual((d["worker"], d["action"]), ("ambiguous", "escalate"))  # never idle without the composer
        self.assertEqual(self.send(*self.REFS).returncode, 4)
        self.assertEqual(self.typed(), typed)  # no re-nudge typed into an unknown screen
        self.put("status/ben-7.status", "ack: %s\ndone: #7 #12 %s\n" % (msg_id, "a" * 40))
        self.assertEqual(self.upgrade_busy(screen("agy-plain")), "ben-7: no idle prompt on screen")
        self.put("status/ben-7.status", "ack: %s\n" % msg_id)
        now = 2000000000
        for quiet, liveness in ((1799, "claim"), (1800, "idle")):  # pane quiet for idle_stall: the watcher's own rule
            self.show(screen("agy-plain"), activity=str(now - quiet))
            self.assertEqual([w["liveness"] for w in self.scan(now) if w["reason"] == "stale"], [liveness])

    def test_dialog_footer_is_not_busy_text(self):  # BUSY never matches a dialog's "Esc to cancel"
        adapter = module()
        for name in ("claude-trust", "claude-proceed", "agy-idle", "agy-plain"):
            self.assertIsNone(adapter.BUSY.search(screen(name).lower()), name)
        self.assertTrue(adapter.BUSY.search(screen("agy-busy").lower()))

    def test_fake_run_writes_ack_heartbeat_and_done_that_status_reads(self):  # AC4
        fake_agy(os.path.join(self.tmp, "bin"))
        self.assertEqual(self.send(*self.REFS).returncode, 0)
        msg_id = self.inbox()[0]["id"]
        argv = module().role_argv("gemini-4-neon", "medium", self.record("ben-7")["worktree"], self.state,
                                  ["--dangerously-skip-permissions"])
        env = dict(self.env, CREW_STATUS=os.path.join(self.state, "status", "ben-7.status"),
                   CREW_INBOX=os.path.join(self.state, "inbox", "ben-7.jsonl"))
        run = subprocess.run(argv + ["Read your brief and follow it."], env=env, capture_output=True, text=True)
        self.assertEqual(run.returncode, 0, run.stderr)
        r, d = self.delivery(msg_id)
        self.assertEqual((r.returncode, d["disposition"]), (0, "dispatched"))
        r = self.crew("status", "--project", self.project)
        self.assertEqual(r.returncode, 0, r.stderr)
        row = next(line for line in r.stdout.splitlines() if line.startswith("ben-7 "))
        self.assertEqual(row.split()[7:9], ["alive", "done:"])
        with mock.patch.dict(os.environ, self.env):
            self.assertEqual(self.mod.heartbeat(self.state, "ben-7")[0], "done: #7 #12 " + "a" * 40)


def quota_pane(name):
    return Path(TESTS, "environments", "fixtures", "quota", name + ".txt").read_text(encoding="utf-8")


AGY_IDLE = "✦ Done.\n\n> \n\n ? for shortcuts\n"
# Neon's stop text on screen without being its own stop line: tool output, a diff, a prompt echo and prose (§3).
INCIDENTAL = ("> Read your brief at $CREW_BRIEF and follow it.\n\n● Bash(grep -rn 'Usage limit reached' harnesses/)\n"
              "  ✕ Usage limit reached. Your quota resets in 4h 12m.\n+✕ Usage limit reached\n> ✕ Usage limit reached\n"
              "The adapter reads \"✕ Usage limit reached\" only at the line start.\n\n> \n")
CODEX_OUT = "■ You've hit your usage limit. Upgrade to Pro or try again in 2 days."


class QuotaRecovery(NeonFirst, LivenessBase):
    """Neon's usage limit recovered as Codex's is (antigravity.md §3, #2274): only agy's own stop line, its reset or the
    unknown-reset probe, Neon to Codex for a lead and a worker, both engines out, records and receipts kept across
    watcher and lead restarts, and each unfinished inbox id replayed once, never a completed one. ben-7 is a builder on
    Neon; sam-lead a synthesizer lead whose inbox holds a completed land and one delivered without a receipt."""
    LAND, DONE = "20261221T080000Z-a1b2c3", "20261221T070000Z-d4e5f6"

    def setUp(self):
        super().setUp()
        self.quota = self.mod.load("crew_quota", "environments/terminal/crew.d/_quota.py")
        self.watch, self.lead = self.mod.commands()["watch"], self.mod.commands()["lead"]
        self.args = argparse.Namespace(project=self.project, org_profile=None, timeout=1)
        self.now = float(int(time.time()))  # spawn and restart read the real clock for active records
        self.reset = self.now + 4 * 3600 + 12 * 60  # agy-in: "resets in 4h 12m"
        self.put("render/runtime/synthesizer-lead.md", "Land the queue; never build.\n")

    def set_panes(self, **by_index):
        with open(self.panes, "w") as f:
            json.dump({"crew-acme-widgets:%s" % i: kv for i, kv in by_index.items()}, f)

    def start_lead(self, lead_screen):
        with mock.patch.dict(os.environ, self.env):
            self.assertEqual(self.lead.ensure(self.args, "synthesizer"), 0)
        self.assertEqual(dict(self.lead.records(self.state))["sam-lead"]["engine"], "antigravity")
        self.put("inbox/sam-lead.jsonl", "".join(json.dumps({"id": i, "kind": "land", "refs": [ref, "a" * 40]}) + "\n"
                                                 for i, ref in ((self.DONE, "#2139"), (self.LAND, "#2140"))))
        self.put("status/sam-lead.status", "ack: %s\ndone: %s\n" % (self.DONE, self.DONE))  # LAND: no receipt yet
        self.set_pane(1, screen=lead_screen)

    def tick(self, now):
        with mock.patch.dict(os.environ, self.env):
            values, session, state = self.mod.profile(self.args)
            return self.watch.quota_tick(self.args, values, session, state, now)

    def lead_windows(self):
        return [c for c in self.calls() if c[0] == "new-window" and c[c.index("-n") + 1] == "sam-lead"]

    def nudges(self, msg_id):
        return len([c for c in self.calls() if c[0] == "send-keys" and any("inbox: " + msg_id in a for a in c)])

    def quota_wakes(self, now, seen=None):
        return [(w["window"], w["action"]) for w in self.scan(now, seen) if w["reason"] == "quota"]

    def relaunched_clear(self, command):
        """lead.start, its new pane clear of the limit."""
        start = self.lead.start

        def fresh(*a, **kw):
            start(*a, **kw)
            self.set_pane(1, command=command, screen=AGY_IDLE)
        return mock.patch.object(self.lead, "start", fresh)

    def test_only_agys_own_stop_line_is_a_quota_stop(self):
        for name, text, want in (("incidental", INCIDENTAL, "alive"), ("transient", screen("agy-transient"), "alive"),
                                 ("fatal", "✕ [API Error: 403 Permission denied on resource project.]\n> \n",
                                  "ambiguous")):
            with self.subTest(name):
                self.set_pane(10, command="agy", screen=text)
                self.assertEqual(self.probe(), want)
                self.assertEqual(self.quota_wakes(self.now), [])
                self.assertEqual(self.quota.records(self.state), {})  # a fatal stop never moves engines
        self.set_pane(10, command="agy", screen=quota_pane("agy-in"))
        self.assertEqual(self.probe(), "quota")
        self.assertEqual(self.quota_wakes(self.now), [("ben-7", "restart")])
        rec = self.quota.records(self.state)["ben-7"]
        self.assertEqual((rec["engine"], rec["account"], rec["resets_at"], rec["source_line"]),
                         ("antigravity", "antigravity", self.quota.iso(self.reset),
                          "✕ Usage limit reached. Your quota resets in 4h 12m."))

    def test_lead_falls_back_from_neon_to_codex_at_once(self):
        self.put("runs/ben-9.json", json.dumps(dict(self.record("ben-7"), engine="codex", harness="codex",
                                                    model="gpt-6.1-sol", item="issue #9")))  # on its own account
        self.start_lead(quota_pane("agy-in"))
        wakes = self.tick(self.now)
        self.assertEqual([(w["reason"], w["action"], w["engine"]) for w in wakes], [("quota", "fallback", "antigravity")])
        self.assertIn("relaunched on codex", wakes[0]["event"])
        self.assertIn("exec codex ", self.lead_windows()[-1][-1])
        rec = dict(self.lead.records(self.state))["sam-lead"]
        self.assertEqual((rec["engine"], rec["harness"], rec["restarts"]), ("codex", "codex", 0))
        self.assertEqual((self.nudges(self.LAND), self.nudges(self.DONE)), (1, 0))  # unfinished id only
        self.assertEqual(self.quota.waiting(self.state), {"ben-7": self.quota.iso(self.reset)})  # Neon's builder only
        self.assertEqual(self.quota.exhausted(self.state, self.now), {"antigravity"})
        r = self.spawn("builder", "--issue", "8")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(self.record("ben-8")["engine"], "codex")  # Neon stays out until its reset
        self.assertEqual(self.quota.exhausted(self.state, self.reset), set())

    def test_both_engines_out_waits_once_then_resumes_on_neon_at_its_reset(self):
        self.quota.detect(self.state, "ben-9", "builder", "codex", CODEX_OUT, self.now, None, {})
        self.start_lead(quota_pane("agy-in"))
        wakes = self.tick(self.now)
        self.assertEqual([(w["reason"], w["action"]) for w in wakes], [("quota", "quota-wait")])
        self.assertIn("waits until %s" % self.quota.iso(self.reset), wakes[0]["event"])
        self.assertEqual(len(self.lead_windows()), 1)  # no engine left: the window stays
        self.set_panes(**{"1": dict(screen=quota_pane("agy-in")), "10": dict(command="agy", screen=quota_pane("agy-in"))})
        windows = len(self.windows())
        r = self.crew("restart", "ben-7", "--project", self.project, "--timeout", "1")
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)  # the worker escalates: no loop, claim or new run
        self.assertIn("refusing restart: antigravity is out of quota", r.stdout)
        self.assertIn("resets %s; escalate" % self.quota.iso(self.reset), r.stdout)
        self.assertEqual((len(self.windows()), self.record("ben-7")["engine"]), (windows, "antigravity"))
        for later in (self.now + 60, self.now + 3600):  # each tick reads the records afresh, as a restarted watcher
            self.assertEqual(self.tick(later), [])
        self.assertEqual((len(self.lead_windows()), self.nudges(self.LAND)), (1, 0))
        with self.relaunched_clear("agy"):
            self.assertEqual(self.tick(self.reset), [])
        self.assertIn("exec agy ", self.lead_windows()[-1][-1])  # Neon's reset passed; Codex's has not
        self.assertEqual(self.nudges(self.LAND), 1)
        self.assertEqual([w["reason"] for w in self.tick(self.reset + 60)], ["quota-resumed"])
        self.assertEqual(self.tick(self.reset + 120), [])
        self.assertEqual((len(self.lead_windows()), self.nudges(self.LAND), self.nudges(self.DONE)), (2, 1, 0))

    def test_unknown_reset_probes_on_the_backoff_with_both_engines_out(self):
        self.quota.detect(self.state, "ben-9", "builder", "codex", CODEX_OUT, self.now, None, {})
        self.start_lead(quota_pane("agy-none"))
        wakes = self.tick(self.now)
        self.assertEqual([w["action"] for w in wakes], ["quota-wait"])
        self.assertIn("a retry every 15 min", wakes[0]["event"])
        self.assertEqual(self.tick(self.now + 600), [])
        self.assertEqual(self.tick(self.now + 900), [])  # the first probe relaunches it on Neon
        self.assertIn("exec agy ", self.lead_windows()[-1][-1])
        self.assertEqual(self.tick(self.now + 905), [])  # hit again: waits on, no second wake
        rec = self.quota.records(self.state)["sam-lead"]
        self.assertEqual((rec["probe_step"], rec["probe_at"]), (1, self.quota.iso(self.now + 905 + 1800)))

    def test_worker_falls_back_to_codex_and_a_second_limit_keeps_neon_out(self):
        self.set_pane(10, command="agy", screen=quota_pane("agy-in"))
        self.assertEqual(self.quota_wakes(self.now), [("ben-7", "restart")])
        seen = json.loads(json.dumps(self.seen))  # watch-state.json across a watcher restart
        self.assertEqual(self.quota_wakes(self.now + 60, seen), [])
        r = self.crew("restart", "ben-7", "--project", self.project, "--timeout", "1")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        rec = self.record("ben-7")
        self.assertEqual((rec["engine"], rec["exhausted"]), ("codex", ["antigravity"]))
        self.set_pane(rec["index"], command="codex", screen=quota_pane("codex-in"))
        self.assertEqual(self.quota_wakes(self.now + 120, self.seen), [("ben-7", "escalate")])
        self.assertEqual(self.quota.exhausted(self.state, self.now + 120), {"antigravity", "codex"})
        self.assertEqual(self.quota.exhausted(self.state, self.reset), {"codex"})  # each account to its own reset

    def test_worker_restart_replays_only_the_unreceipted_inbox_id(self):
        self.put("inbox/ben-7.jsonl", "".join(json.dumps({"id": i, "kind": "fix", "refs": ["#12", "b" * 40]}) + "\n"
                                              for i in (self.DONE, self.LAND)))
        self.put("status/ben-7.status", "ack: %s\ndone: #7 #12 %s\n" % (self.DONE, "b" * 40))  # LAND: delivered,
        self.set_pane(10, command="agy", screen=quota_pane("agy-in"))  # then the limit before its receipt
        r = self.crew("restart", "ben-7", "--project", self.project, "--timeout", "1")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        brief = Path(self.state, "runs", "ben-7.brief.md").read_text()
        self.assertIn("- Pending: inbox: %s\n" % self.LAND, brief)
        self.assertNotIn(self.DONE, brief)
        self.assertEqual(len(Path(self.state, "inbox", "ben-7.jsonl").read_text().splitlines()), 2)  # no new message

    def test_lead_replays_an_unreceipted_id_until_done_and_never_a_completed_one(self):
        self.start_lead(quota_pane("agy-in"))
        self.tick(self.now)  # on Codex, LAND re-delivered
        self.assertEqual((self.nudges(self.LAND), self.nudges(self.DONE)), (1, 0))
        self.set_pane(1, command="codex", screen="• Done.\n\n› Ask Codex to do anything\n")
        with mock.patch.dict(os.environ, self.env):  # receipt lost again: the backstop re-types the same id
            self.lead.retry_pending(self.args, "sam-lead")
        self.assertEqual((self.nudges(self.LAND), self.nudges(self.DONE)), (2, 0))
        with open(os.path.join(self.state, "status", "sam-lead.status"), "a") as f:
            f.write("ack: %s\ndone: %s\n" % (self.LAND, self.LAND))
        with mock.patch.dict(os.environ, self.env):
            self.lead.retry_pending(self.args, "sam-lead")
            self.watch.redeliver(self.args, "sam-lead")
        self.assertEqual((self.nudges(self.LAND), self.nudges(self.DONE)), (2, 0))  # completed: never again


if __name__ == "__main__":
    unittest.main()
