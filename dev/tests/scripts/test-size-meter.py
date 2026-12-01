#!/usr/bin/env python3
"""Fixture test for scripts/size-meter.py (offline, temp git repo only).

Runs the shipped entry point on a fixture repository with source, test, data,
renamed and binary changes; checks the counts, that no cap input exists and
that a bad base exits 2. Run in CI.
"""
import os
import subprocess
import sys
import tempfile
import unittest

TESTS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))  # dev/tests/
METER = os.path.join(os.path.dirname(os.path.dirname(TESTS)), "scripts", "size-meter.py")


def git(cwd, *args):
    subprocess.run(("git", "-c", "user.name=t", "-c", "user.email=t@t", "-c", "commit.gpgsign=false") + args,
                   cwd=cwd, check=True, capture_output=True)


def write(root, rel, text, mode="w"):
    path = os.path.join(root, rel)
    os.makedirs(os.path.dirname(path) or root, exist_ok=True)
    with open(path, mode) as f:
        f.write(text)


class SizeMeter(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.repo = self.tmp.name
        git(self.repo, "init", "-q", "-b", "main")
        write(self.repo, "src/app.py", "a\nb\nc\n")
        write(self.repo, "src/old_name.py", "".join("line %d\n" % i for i in range(20)))
        git(self.repo, "add", "-A")
        git(self.repo, "commit", "-q", "-m", "base")
        git(self.repo, "checkout", "-q", "-b", "feature")

    def tearDown(self):
        self.tmp.cleanup()

    def run_meter(self, *args):
        return subprocess.run((sys.executable, METER) + args, cwd=self.repo, capture_output=True, text=True)

    def commit(self):
        git(self.repo, "add", "-A")
        git(self.repo, "commit", "-q", "-m", "change")

    def base_sha7(self):
        return subprocess.run(("git", "rev-parse", "--short=7", "main"), cwd=self.repo,
                              capture_output=True, text=True, check=True).stdout.strip()

    def test_counts_source_and_data_excludes_tests(self):
        write(self.repo, "src/app.py", "a\nB\nc\nd\n")                    # 1 removed + 2 added = 3
        write(self.repo, "data/table.csv", "x,y\n1,2\n3,4\n")             # data counts: 3
        write(self.repo, "dev/tests/scripts/test-app.py", "t\n" * 5)     # test dir: 5
        write(self.repo, "tests/fixture.json", "{}\n")                   # test dir: 1
        write(self.repo, "pkg/test_util.py", "t\n")                      # test name: 1
        write(self.repo, "pkg/util_test.py", "t\n")                      # test name: 1
        self.commit()
        out = self.run_meter("--base", "main")
        self.assertEqual((out.returncode, out.stderr), (0, ""))
        self.assertEqual(out.stdout, "size: 6 changed non-test lines (8 test) vs %s\n" % self.base_sha7())

    def test_rename_counts_edit_only_and_binary_listed(self):
        git(self.repo, "mv", "src/old_name.py", "src/new_name.py")
        write(self.repo, "src/new_name.py", "extra\n", mode="a")         # rename + 1 added
        write(self.repo, "assets/logo.png", "\0\1\2binary\0", mode="w")
        self.commit()
        out = self.run_meter("--base", "main")
        self.assertEqual(out.returncode, 0)
        self.assertEqual(out.stdout, "size: 1 changed non-test lines (0 test) vs %s; binary: assets/logo.png\n"
                         % self.base_sha7())

    def test_any_size_exits_zero_and_no_cap_input(self):
        write(self.repo, "src/big.py", "x\n" * 5000)
        self.commit()
        out = self.run_meter("--base", "main")
        self.assertEqual(out.returncode, 0)
        self.assertTrue(out.stdout.startswith("size: 5000 changed non-test lines (0 test) vs "))
        for flag in ("--cap", "--threshold", "--stop"):
            self.assertEqual(self.run_meter("--base", "main", flag, "10").returncode, 2, flag)
        self.assertNotIn("cap", self.run_meter("--help").stdout.split("options:", 1)[-1])

    def test_empty_diff_reports_zero(self):
        out = self.run_meter("--base", "main")
        self.assertEqual(out.stdout, "size: 0 changed non-test lines (0 test) vs %s\n" % self.base_sha7())

    def test_bad_base_exits_two_with_message(self):
        out = self.run_meter("--base", "no-such-ref")
        self.assertEqual(out.returncode, 2)
        self.assertEqual(out.stdout, "")
        self.assertIn("size-meter: base 'no-such-ref' does not resolve", out.stderr)


if __name__ == "__main__":
    unittest.main()
