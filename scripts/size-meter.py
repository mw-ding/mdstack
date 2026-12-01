#!/usr/bin/env python3
"""Print one informational size line for the committed change (#2137).

Usage:
  size-meter.py --base <ref>

Counts added plus removed physical lines from `git diff --numstat -M` between
the merge base of <ref> and HEAD, in the current repository, and prints:

  size: <n> changed non-test lines (<m> test) vs <merge-base-sha7>

Test paths are `dev/tests/**`, `tests/**`, `test/**`, `**/test_*.py`,
`**/*_test.py` and `**/test-*.py`; every other path counts, data files
included. A renamed file is classified by its new path. Binary files count 0
and are listed after the line as `; binary: <path>, ...`.

Informational only (#2133): no cap or threshold exists, and no reviewer,
validator or gate reads the line. Exit 0 on any countable diff; 2 with a
message on stderr when the base does not resolve or the directory is not a
git repository. Python 3 standard library only; not run by CI.
"""
import argparse
import fnmatch
import subprocess
import sys

TEST_DIRS = ("dev/tests/", "tests/", "test/")
TEST_NAMES = ("test_*.py", "*_test.py", "test-*.py")


def is_test(path):
    return path.startswith(TEST_DIRS) or any(fnmatch.fnmatchcase(path.rsplit("/", 1)[-1], p) for p in TEST_NAMES)


def git(*args):
    return subprocess.run(("git",) + args, capture_output=True, text=True)


def numstat(raw):
    """Yield (added, removed, path) from `git diff --numstat -z`; None counts mean binary."""
    fields = raw.split("\0")
    i = 0
    while i < len(fields) and fields[i]:
        added, removed, path = fields[i].split("\t", 2)
        if path:
            i += 1
        else:  # rename: empty path, then source and destination fields
            path, i = fields[i + 2], i + 3
        yield (None, None, path) if added == "-" else (int(added), int(removed), path)


def measure(base):
    mb = git("merge-base", base, "HEAD")
    if mb.returncode:
        return None, "size-meter: base %r does not resolve to a merge base with HEAD" % base
    sha = mb.stdout.strip()
    diff = git("diff", "--numstat", "-M", "-z", sha, "HEAD")
    if diff.returncode:
        return None, "size-meter: git diff failed: %s" % diff.stderr.strip()
    code = tests = 0
    binary = []
    for added, removed, path in numstat(diff.stdout):
        if added is None:
            binary.append(path)
        elif is_test(path):
            tests += added + removed
        else:
            code += added + removed
    line = "size: %d changed non-test lines (%d test) vs %s" % (code, tests, sha[:7])
    return line + ("; binary: " + ", ".join(binary) if binary else ""), None


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--base", required=True, help="ref whose merge base with HEAD is the baseline")
    args = ap.parse_args(argv)
    line, err = measure(args.base)
    if err:
        print(err, file=sys.stderr)
        return 2
    print(line)
    return 0


if __name__ == "__main__":
    sys.exit(main())
