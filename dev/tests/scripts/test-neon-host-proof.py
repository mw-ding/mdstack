#!/usr/bin/env python3
"""Fake-host tests for scripts/neon-host-proof.py (#2309): refusals, facts, selection and redaction.

Runs the shipped entry point from a temp bundle (the repo's tree linked in, plus a VERSION and a fake cli/mdstack)
with fake agy and codex on a bare PATH. No real host, login or device is touched. Run in CI.
"""
import os
import stat
import subprocess
import sys
import tempfile
import textwrap
import unittest

TESTS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))  # dev/tests/
REPO = os.path.dirname(os.path.dirname(TESTS))
SECRET = "ghp_" + "S3cr3tT0kenValue0000000000000000000000"  # built at run time; never in a file
EMAIL = "owner" + "@example.com"
NEON = '["antigravity/gemini-4-neon", "codex/gpt-6.1-sol"]'

FAKE_AGY = textwrap.dedent("""\
    #!%s
    import os, sys
    open(os.environ["CALLS"], "a").write("agy " + " ".join(sys.argv[1:]) + "\\n")
    args = sys.argv[1:]
    if args == ["--version"]:
        print("1.6.0 build for %s %s"); sys.exit(0)
    if os.environ.get("AGY_SIGNED_OUT"):
        print("Please sign in"); sys.exit(1)
    if args[0] == "--log-file":
        open(args[1], "w").write("applyAuthResult: user=%s authMethod=consumer\\n")
    sys.exit(0)
    """) % (sys.executable, EMAIL, SECRET, EMAIL)
FAKE_CODEX = textwrap.dedent("""\
    #!%s
    import os, sys
    open(os.environ["CALLS"], "a").write("codex " + " ".join(sys.argv[1:]) + "\\n")
    if sys.argv[1:] == ["--version"]:
        print("codex-cli 0.99.0")
    elif sys.argv[1:] == ["login", "status"]:
        print("Logged in as %s with %s")
    sys.exit(0)
    """) % (sys.executable, EMAIL, SECRET)
FAKE_MDSTACK = textwrap.dedent("""\
    #!/bin/sh
    echo "mdstack $*" >> "$CALLS"
    cat "$HOST_REPORT"
    exit "$HOST_CODE"
    """)
PROFILE = textwrap.dedent("""\
    [repo]
    owner = "acme"
    name = "widgets"
    [runtime]
    name = "tmux"
    [identities]
    owners = ["acme-owner"]
    coordinator = {{ gh_user = "acme-bot", name = "Ash" }}
    builder = {{ gh_user = "acme-bot", name = "Ben" }}
    reviewer = {{ gh_user = "acme-reviewer", name = "Vera" }}
    synthesizer = {{ gh_user = "acme-bot", name = "Sam" }}
    [engines]
    coordinator = "antigravity"
    fallback_engine = "codex"
    trivial = {{ order = {neon} }}
    default = {{ order = {neon} }}
    deep = {{ order = {deep} }}
    [engines.roles.reviewer]
    order = {neon}
    [paths]
    state_dir = "{state}"
    worktree_root = "{state}/wt"
    """)


def executable(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as f:
        f.write(text)
    os.chmod(path, os.stat(path).st_mode | stat.S_IXUSR)


class NeonHostProof(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        t = self.tmp.name
        self.root, self.bin, self.calls = os.path.join(t, "bundle"), os.path.join(t, "bin"), os.path.join(t, "calls")
        os.makedirs(self.root)
        for name in os.listdir(REPO):
            if name not in ("cli", ".git"):
                os.symlink(os.path.join(REPO, name), os.path.join(self.root, name))
        self.version("v8.8.0")
        executable(os.path.join(self.root, "cli", "mdstack"), FAKE_MDSTACK)
        executable(os.path.join(self.bin, "agy"), FAKE_AGY)
        executable(os.path.join(self.bin, "codex"), FAKE_CODEX)
        self.report = os.path.join(t, "report")
        self.host_check("ok tools: present\nok toolkit: v8.8.0\nmbp: ready\n", 0)
        open(self.calls, "w").close()

    def tearDown(self):
        self.tmp.cleanup()

    def version(self, tag):
        with open(os.path.join(self.root, "VERSION"), "w") as f:
            f.write(tag + "\n")

    def host_check(self, report, code):
        with open(self.report, "w") as f:
            f.write(report)
        self.host_code = code

    def run_proof(self, *args, stdin="", **env):
        base = dict(PATH=self.bin + os.pathsep + "/usr/bin:/bin", HOME=self.tmp.name, CALLS=self.calls,
                    HOST_REPORT=self.report, HOST_CODE=str(self.host_code))
        script = os.path.join(self.root, "scripts", "neon-host-proof.py")
        r = subprocess.run([sys.executable, script, *args], input=stdin, capture_output=True, text=True,
                           env=dict(base, **env), cwd=self.tmp.name)
        return r.returncode, r.stdout, r.stderr

    def assert_refused(self, result, cause, fix):
        code, out, err = result
        self.assertEqual((code, err), (3, ""), out)
        lines = out.splitlines()
        self.assertEqual(len(lines), 2, out)
        self.assertTrue(lines[0].startswith("refuse: ") and cause in lines[0], out)
        self.assertTrue(lines[1].startswith("fix: ") and fix in lines[1], out)

    def assert_clean(self, out):
        self.assertNotIn(SECRET, out)
        self.assertNotIn(EMAIL, out)

    def test_refuses_version_mismatch(self):
        self.version("v8.7.0")
        self.assert_refused(self.run_proof("preflight", "--expect", "v8.8.0"),
                            "runs mdstack v8.7.0, not v8.8.0", "upgrade this host's bundle to v8.8.0")
        os.remove(os.path.join(self.root, "VERSION"))
        self.assert_refused(self.run_proof("preflight", "--expect", "v8.8.0"), "with no VERSION", "#2201")

    def test_refuses_missing_and_signed_out_agy(self):
        self.assert_refused(self.run_proof("preflight", "--expect", "v8.8.0", AGY_SIGNED_OUT="1"),
                            "agy is not signed in", "sign in")
        os.remove(os.path.join(self.bin, "agy"))
        self.assert_refused(self.run_proof("preflight", "--expect", "v8.8.0"),
                            "agy is not on PATH", "install the Antigravity CLI")

    def test_refuses_inside_tmux(self):
        self.assert_refused(self.run_proof("preflight", "--expect", "v8.8.0", TMUX="/tmp/tmux-1/default,1,0"),
                            "inside tmux", "outside tmux")

    def test_refuses_role_host_problems(self):
        self.host_check("fail reachable: SSH unavailable or timed out: timeout\nmbp: not ready\n", 1)
        self.assert_refused(self.run_proof("preflight", "--expect", "v8.8.0", "--role-host", "mbp"),
                            "role host mbp is unreachable", "SSH to mbp")
        self.host_check("ok tools: present\nfail toolkit: v8.6.0 pinned, v8.8.0 expected; run mdstack host prepare\n"
                        "mbp: not ready\n", 1)
        self.assert_refused(self.run_proof("preflight", "--expect", "v8.8.0", "--role-host", "mbp"),
                            "role host mbp version mismatch: fail toolkit: v8.6.0", "upgrade mbp to v8.8.0")
        self.host_check("human logins: log in as %s with %s\nmbp: not ready\n" % (EMAIL, SECRET), 1)
        result = self.run_proof("preflight", "--expect", "v8.8.0", "--role-host", "mbp")
        self.assert_refused(result, "role host mbp is not ready: human logins", "fix the named rows on mbp")
        self.assert_clean(result[1])

    def test_pass_prints_redacted_facts_and_changes_no_credential(self):
        code, out, err = self.run_proof("preflight", "--expect", "v8.8.0", "--role-host", "mbp", "--project", "p.toml")
        self.assertEqual((code, err), (0, ""), out)
        self.assertIn("ok role host mbp: reachable, ready, toolkit v8.8.0", out)
        rows = {line.split(" | ")[0]: line.split(" | ")[1:] for line in out.splitlines() if " | " in line}
        for fact in ("date (UTC)", "model", "os", "arch", "mdstack", "agy", "agy login", "codex", "codex login",
                     "claude"):
            self.assertIn(fact, rows, out)
        self.assertEqual(rows["mdstack"][0], "v8.8.0")
        self.assertEqual(rows["agy login"], ["ok: Google (Pro) login", "agy --log-file <tmp> models (auth mode only)"])
        self.assertEqual(rows["codex login"][0], "logged in")
        self.assertEqual(rows["claude"][0], "absent")
        self.assertIn("<email>", rows["agy"][0])
        self.assert_clean(out)
        with open(self.calls) as f:
            calls = f.read().splitlines()
        self.assertIn("mdstack host check mbp --project p.toml", calls)
        for call in calls:
            tool, _, rest = call.partition(" ")
            self.assertTrue(rest in ("--version", "login status") or tool == "mdstack"
                            or (tool == "agy" and rest.endswith(" models")), call)

    def selection(self, deep=NEON, **env):
        state = os.path.join(self.tmp.name, "state")
        project = os.path.join(self.tmp.name, "crew.toml")
        with open(project, "w") as f:
            f.write(PROFILE.format(neon=NEON, deep=deep, state=state))
        return self.run_proof("selection", "--project", project, **env)

    def test_selection(self):
        code, out, err = self.selection()
        self.assertEqual((code, err), (0, ""), out)
        for key in ("trivial", "default", "deep", "roles.reviewer"):
            self.assertIn("ok engines.%s.order = %s" % (key, NEON), out)
        self.assertIn('engines.coordinator = "antigravity"; engines.fallback_engine = "codex"; claude absent', out)
        self.assert_refused(self.selection(deep='["claude-code/opus", "codex/gpt-6.1-sol"]'),
                            'engines.deep.order = ["claude-code/opus", "codex/gpt-6.1-sol"]', "each order to")
        executable(os.path.join(self.bin, "claude"), "#!/bin/sh\nexit 0\n")
        self.assert_refused(self.selection(), "a claude executable is on PATH", "take the claude directory off PATH")

    def test_redact(self):
        bearer, url = "authorization: " + "Bearer %s\n", "https://" + "bot:%s@forge.example/x\n"  # split: repo guard
        raw = "token %s\n" % SECRET + bearer % "abc.def" + url % "pw123" + "%s at /Users/alice/w\n" % EMAIL
        code, out, err = self.run_proof("redact", stdin=raw)
        self.assertEqual((code, err), (0, ""))
        self.assertEqual(out, "token <redacted>\n" + bearer % "<redacted>" + url % "<redacted>"
                         + "<email> at /Users/<user>/w\n")

    def test_redact_masks_the_whole_private_key_block(self):  # review r1 (#2311)
        d = "-" * 5  # built at run time: the repo guard flags a literal PEM opener
        begin, end = d + "BEGIN RSA PRIVATE KEY" + d, d + "END RSA PRIVATE KEY" + d
        raw = "before\n%s\nSENTINEL_BODY_1\nSENTINEL_BODY_2\n%s\nafter\n%s\nSENTINEL_TAIL\n" % (begin, end, begin)
        code, out, err = self.run_proof("redact", stdin=raw)
        self.assertEqual((code, err), (0, ""))
        self.assertEqual(out, "before\n<redacted>\nafter\n<redacted>")
        self.assertNotIn("SENTINEL", out)


if __name__ == "__main__":
    unittest.main()
