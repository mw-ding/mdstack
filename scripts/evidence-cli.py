#!/usr/bin/env python3
"""Capture a CLI command/output pair for inline PR evidence (#652).

Usage:
  evidence-cli.py [--label R1] [--setup FILE] [--scrub-env VAR]...
      [--volatile NOTE]... [--runner-fallback LINE] [--sha SHA] [--root DIR]
      -- <argv...>
  evidence-cli.py [--label R1] --runner REF
  evidence-cli.py --replay [FILE] [--project FILE] [--org-profile FILE]

Runs <argv> in the current directory and prints the pair from
templates/evidence/cli-exit-stdout.md: a header line with the proof label,
capture SHA and working directory (relative to the repo root), a copyable `sh`
block, then a `text` block with `# scrubbed:` / `# volatile:` notes,
`exit: <code>`, `--- stdout` and `--- stderr`. Paste the output verbatim.

--setup FILE prepends the file's shell text to the `sh` block; the block then
runs as one `sh -c` script, so setup output lands in stdout (keep it quiet).
Scrubbing: each --scrub-env VAR value becomes `$VAR`, the absolute working
directory becomes `<cwd>`, $HOME becomes `~`, and obvious token shapes become
`<redacted>` (step-summary.py's token patterns, without its generic
`key=value` rule, which would rewrite ordinary output and the `sh` block). The helper exits 0 after a capture;
the command's own exit code is in the `exit:` line. Python 3 standard library
only.

--runner REF renders a stored `mdstack runner` result (REF: a job id under
$CREW_STATE/runner/, or a result.json path) as a capture whose header names
`runner:<host>/<job_id>` and the head sha, with each command's exit code and
log tail. It refuses (exit 2) a result whose head is not the checkout's HEAD.
--runner-fallback LINE adds the runner's `runner: ...; ran locally` line to a
local capture.

--sha SHA (the full 40-character head) and --root DIR (the repository root)
set the header's capture sha and the root the cwd is made relative to, for a
working copy git does not serve. When git does report a HEAD that differs
from --sha, the helper refuses (exit 2) rather than record the capture.

--replay [FILE] (#2136) reads a live change record (FILE or stdin: the
`gh pr view N --json body,reviews` envelope crew-precheck.py reads, or plain
markdown) and replays the posted captures in the body and in the reviews
signed by the --project profile's builder. For each label (the latest pair
wins) it checks the `sh` block with `sh -n`, re-runs it with `sh -c` in this
checkout at the header's cwd and prints one row: label, recorded exit,
replayed exit, match. Exit 0 when every exit matches; exit 1 naming each
label whose exit differs or whose pair does not parse as posted; exit 2,
before anything runs, when a capture sha is not the checkout HEAD. Stdout
and stderr are not compared.
"""
import argparse
import importlib.util
import json
import os
import re
import shlex
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location(
    "step_summary", os.path.join(HERE, "step-summary.py"))
step_summary = importlib.util.module_from_spec(spec)
spec.loader.exec_module(step_summary)


def git(*args):
    try:
        out = subprocess.run(["git", *args], capture_output=True, text=True)
    except FileNotFoundError:
        return None
    return out.stdout.strip() if out.returncode == 0 else None


def scrubbers(env_vars):
    pairs = []
    for var in env_vars:
        value = os.environ.get(var)
        if value:
            pairs.append((value, "$" + var, f"${var} (value of env var {var})"))
    cwd = os.getcwd()
    for path in sorted({cwd, os.path.realpath(cwd)}, key=len, reverse=True):
        pairs.append((path, "<cwd>", "<cwd> (capture working directory)"))
    home = os.path.expanduser("~")
    if home not in ("", "/", "~"):
        pairs.append((home, "~", "~ (home directory)"))
    return pairs


def redact_tokens(text):
    for rx in step_summary.REDACTIONS:
        text = rx.sub(step_summary.REDACTED, text)
    text = step_summary.BEARER.sub(r"\1" + step_summary.REDACTED, text)
    return step_summary.URL_CRED.sub(
        r"\1" + step_summary.REDACTED + r"\2", text)


def scrub(text, pairs, notes):
    for value, placeholder, note in pairs:
        if value in text:
            text = text.replace(value, placeholder)
            notes.setdefault(note, None)
    redacted = redact_tokens(text)
    if redacted != text:
        notes.setdefault("<redacted> (token-shaped value)", None)
    return redacted


def section(text):
    return text if not text or text.endswith("\n") else text + "\n"


def fence_for(*texts):
    longest = max([len(m) for t in texts for m in re.findall(r"`+", t)] or [0])
    return "`" * max(3, longest + 1)


def header(label, stated_sha=None, root=None):
    sha = stated_sha or git("rev-parse", "HEAD") or "unknown (not a git checkout)"
    if git("status", "--porcelain"):
        sha += " (dirty)"
    top = os.path.realpath(root) if root else git("rev-parse", "--show-toplevel")
    cwd = os.path.relpath(os.getcwd(), top) if top else "<cwd>"
    return f"Proof {label} · `scripts/evidence-cli.py` · sha `{sha}` · cwd `{cwd}`"


FALLBACK = re.compile(r"runner: \S.*; ran locally")


def runner_capture(label, ref):
    path = ref if ref.endswith(".json") else os.path.join(
        os.environ.get("CREW_STATE", ""), "runner", os.path.basename(ref), "result.json")
    try:
        with open(path) as fh:
            done = json.load(fh)
    except (OSError, ValueError) as exc:
        print(f"evidence-cli: cannot read runner result {ref}: {exc}", file=sys.stderr)
        return 2
    head = git("rev-parse", "HEAD")
    if done.get("head") != head:
        print(f"evidence-cli: runner result is at {done.get('head')}, not the "
              f"checkout head {head}; it does not count", file=sys.stderr)
        return 2
    pairs, notes = scrubbers([]), {}
    checks = [f for c in done.get("spec", []) for f in c.get("files", [c["command"]])]
    shown = shlex.join(["crew", "runner", "run", "--head", head, "--", *checks])
    red = any(c["exit"] for c in done["commands"])
    body = f"runner:{done['host']}/{done['job_id']} head={head}\n"
    body += f"result: {'red' if red else 'pass'}\n"
    for c in done["commands"]:
        body += f"--- {c['command']} exit {c['exit']}\n{section(scrub(c.get('tail', ''), pairs, notes))}"
    body = "".join(f"# scrubbed: {n}\n" for n in notes) + body
    sh_fence, text_fence = fence_for(shown), fence_for(body)
    print(f"Proof {label} · `runner:{done['host']}/{done['job_id']}` · head `{head}`"
          " · `scripts/evidence-cli.py --runner`\n")
    print(f"{sh_fence}sh\n{section(shown)}{sh_fence}\n")
    print(f"{text_fence}text\n{body}{text_fence}")
    return 0


PAIR_HEADER = re.compile(r"Proof (\S+) · .* · sha `([^`]*)` · cwd `([^`]*)`")
FENCE = re.compile(r"(`{3,})(\S*)\s*")


def record_texts(raw, project, org_profile):
    """The body and builder-signed review bodies, oldest first; plain markdown is one text."""
    try:
        record = json.loads(raw)
    except ValueError:
        return [raw]
    if not isinstance(record, dict):
        return [raw]
    if not project:
        raise ValueError("a JSON record needs --project to name the builder")
    spec = importlib.util.spec_from_file_location(
        "crew_config", os.path.join(os.path.dirname(HERE), "core", "crew-config.py"))
    config = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(config)
    profile, _, problems, _ = config.resolve_profile(project, org_profile)
    if problems:
        raise ValueError("; ".join(problems))
    builder = profile["identities"]["builder"]
    signed = re.compile(r"(?m)^— (?:.* )?" + re.escape(builder["name"]) + r" \(")
    reviews = sorted(record.get("reviews") or [], key=lambda r: r.get("submittedAt", ""))
    return [record.get("body") or ""] + [
        r.get("body") or "" for r in reviews
        if (r.get("author") or {}).get("login") == builder["gh_user"]
        and signed.search(r.get("body") or "")]


def closing(lines, i, ticks):
    """Index of the bare fence of at least `ticks` backticks closing the block opened at i, else None."""
    for end in range(i + 1, len(lines)):
        close = FENCE.fullmatch(lines[end])
        if close and not close.group(2) and len(close.group(1)) >= ticks:
            return end
    return None


def fenced(lines, i, info):
    """Return (content, next index) of the `info` block after blank lines at i, else (None, i)."""
    while i < len(lines) and not lines[i].strip():
        i += 1
    opened = FENCE.fullmatch(lines[i]) if i < len(lines) else None
    end = opened and opened.group(2) == info and closing(lines, i, len(opened.group(1)))
    if not end:
        return None, i
    return "".join(line + "\n" for line in lines[i + 1:end]), end + 1


def parse_pairs(texts):
    """{label: pair} for every header outside a fenced block; a later pair with the same label wins."""
    pairs = {}
    for text in texts:
        lines = text.replace("\r\n", "\n").split("\n")
        i = 0
        while i < len(lines):
            head = PAIR_HEADER.fullmatch(lines[i].strip())
            if not head:
                opened = FENCE.fullmatch(lines[i])
                end = opened and closing(lines, i, len(opened.group(1)))
                i = end + 1 if end else i + 1
                continue
            label, sha, cwd = head.groups()
            pair = {"sha": sha.removesuffix(" (dirty)"), "cwd": cwd}
            script, i = fenced(lines, i + 1, "sh")
            out, i = fenced(lines, i, "text") if script is not None else (None, i)
            code = re.search(r"(?m)^exit: (-?\d+)$", out or "")
            if script is None:
                pair["error"] = "no sh block after the header"
            elif code is None:
                pair["error"] = "no text block with an exit: line"
            else:
                pair.update(script=script, exit=int(code.group(1)))
            pairs.pop(label, None)
            pairs[label] = pair
    return pairs


def replay(source, project, org_profile):
    try:
        with (sys.stdin if source == "-" else open(source)) as fh:
            texts = record_texts(fh.read(), project, org_profile)
    except (OSError, ValueError) as exc:
        print(f"evidence-cli: cannot read the change record: {exc}", file=sys.stderr)
        return 2
    pairs = parse_pairs(texts)
    if not pairs:
        print("evidence-cli: no capture pairs in the change record", file=sys.stderr)
        return 1
    head, top = git("rev-parse", "HEAD"), git("rev-parse", "--show-toplevel")
    stale = [label for label, pair in pairs.items() if pair["sha"] != head]
    if not head or stale:
        for label in stale:
            print(f"evidence-cli: {label} capture sha {pairs[label]['sha']} is not "
                  f"the checkout head {head}; refusing to replay", file=sys.stderr)
        return 2
    failed = []
    print("label\trecorded\treplayed\tmatch")
    for label, pair in pairs.items():
        cwd = os.path.normpath(os.path.join(top, pair["cwd"]))
        error = pair.get("error")
        if not error and not os.path.isdir(cwd):
            error = f"cwd {pair['cwd']} is not a directory at head"
        if not error:
            check = subprocess.run(["sh", "-n", "-c", pair["script"]], capture_output=True,
                                   text=True, stdin=subprocess.DEVNULL, errors="replace")
            if check.returncode:
                first = (check.stderr.strip().splitlines() or ["sh -n failed"])[0]
                error = f"sh block does not parse as posted: {first}"
        if error:
            failed.append(label)
            print(f"{label}\t{pair.get('exit', '-')}\t-\tno ({error})")
            continue
        result = subprocess.run(["sh", "-c", pair["script"]], cwd=cwd, capture_output=True,
                                text=True, stdin=subprocess.DEVNULL, errors="replace")
        match = result.returncode == pair["exit"]
        if not match:
            failed.append(label)
        print(f"{label}\t{pair['exit']}\t{result.returncode}\t{'yes' if match else 'no'}")
    if failed:
        print("evidence-cli: replay failed for " + ", ".join(failed), file=sys.stderr)
        return 1
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--label", default="R1", help="proof label, default R1")
    ap.add_argument("--setup", help="shell file prepended to the sh block")
    ap.add_argument("--scrub-env", action="append", default=[], metavar="VAR",
                    help="replace this env var's value with $VAR")
    ap.add_argument("--volatile", action="append", default=[], metavar="NOTE",
                    help="name a field the verifier may ignore")
    ap.add_argument("--runner", metavar="REF",
                    help="render a stored mdstack runner result instead of running")
    ap.add_argument("--runner-fallback", metavar="LINE",
                    help="the runner's `runner: ...; ran locally` line")
    ap.add_argument("--sha", help="full 40-character head for the header")
    ap.add_argument("--root", metavar="DIR",
                    help="repository root the header's cwd is relative to")
    ap.add_argument("--replay", nargs="?", const="-", metavar="FILE",
                    help="replay the captures posted in a change record (default stdin)")
    ap.add_argument("--project", help="crew profile naming the builder (with --replay)")
    ap.add_argument("--org-profile", help="org profile layer (with --replay)")
    ap.add_argument("command", nargs=argparse.REMAINDER)
    args = ap.parse_args(argv)
    if args.replay:
        if args.command:
            ap.error("--replay takes no command")
        return replay(args.replay, args.project, args.org_profile)
    if args.runner:
        return runner_capture(args.label, args.runner)
    if args.runner_fallback and not FALLBACK.fullmatch(args.runner_fallback):
        ap.error("--runner-fallback must be a `runner: ...; ran locally` line")
    if args.sha and not re.fullmatch(r"[0-9a-f]{40}", args.sha):
        ap.error("--sha must be a full 40-character hex sha")
    head = git("rev-parse", "HEAD")
    if args.sha and head and head != args.sha:
        print(f"evidence-cli: --sha {args.sha} is not the checkout head "
              f"{head}; refusing to record the capture", file=sys.stderr)
        return 2
    command = args.command[1:] if args.command[:1] == ["--"] else args.command
    if not command:
        ap.error("missing command after --")

    script = shlex.join(command)
    if args.setup:
        with open(args.setup) as fh:
            script = section(fh.read()) + script
        run_argv = ["sh", "-c", script]
    else:
        run_argv = command
    try:
        result = subprocess.run(run_argv, capture_output=True, text=True,
                                stdin=subprocess.DEVNULL, errors="replace")
    except OSError as exc:
        print(f"evidence-cli: cannot run {command[0]}: {exc}", file=sys.stderr)
        return 2

    pairs, notes = scrubbers(args.scrub_env), {}
    shown = scrub(script, pairs, notes)
    stdout = scrub(result.stdout, pairs, notes)
    stderr = scrub(result.stderr, pairs, notes)
    body = "".join(f"# scrubbed: {n}\n" for n in notes)
    body += f"# {args.runner_fallback}\n" if args.runner_fallback else ""
    body += "".join(f"# volatile: {v}\n" for v in args.volatile)
    body += (f"exit: {result.returncode}\n--- stdout\n{section(stdout)}"
             f"--- stderr\n{section(stderr)}")
    sh_fence, text_fence = fence_for(shown), fence_for(body)
    print(header(args.label, args.sha, args.root) + "\n")
    print(f"{sh_fence}sh\n{section(shown)}{sh_fence}\n")
    print(f"{text_fence}text\n{body}{text_fence}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
