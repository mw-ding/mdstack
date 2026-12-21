"""Usage-limit records for every team session (#2143): the reset time read from a harness's own quota line, one
record per session under <home>/quota/<window>.json, and the accounts out of quota. `home` is where the pool leads
live (the team root, else the repo state), so every repo of a team sees one account's limit.

An account is the engine: every session of one engine on this host runs under one login (every Codex role under one
ChatGPT login), so one detection marks each session on that engine. A record stays active until its reset time, or,
with none on screen, WINDOW seconds after detection.
"""
import datetime
import json
import os
import re
import zoneinfo

WINDOW = 5 * 3600  # seconds; the shortest harness window, the cap on an unknown reset
PROBE = 15 * 60  # seconds; the first retry of a session waiting on an unknown reset, doubling per retry

MONTHS = ("jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec")
# "try again at 3:45 AM", "resets 3pm", "will reset at 5pm", "resets Oct 7, 2pm", "resets Dec 2 at 9am", "at 15:45"
CLOCK = re.compile(r"\b(?:at|resets?)\s+(?:(%s)[a-z]*\.?\s+(\d{1,2}),?\s+(?:at\s+)?)?(\d{1,2})(?::(\d{2}))?\s*"
                   r"([ap])?\.?m?\b\.?" % "|".join(MONTHS), re.I)
# "try again in 2 days", "resets in 1 day", "resets in 4h 12m", "in 3 hours 20 minutes"
SPAN = re.compile(r"\bin\s+((?:\d+\s*(?:days?|d|hours?|hrs?|h|minutes?|mins?|m)\b[\s,]*(?:and\s+)?)+)", re.I)
PART = re.compile(r"(\d+)\s*(d|h|m)", re.I)
ZONE = re.compile(r"\(([A-Za-z_]+(?:/[A-Za-z_+-]+)+|UTC)\)")


def zone(name):
    try:
        return zoneinfo.ZoneInfo(name or "UTC")
    except (zoneinfo.ZoneInfoNotFoundError, ValueError):
        return datetime.timezone.utc


def resets_at(line, now, tz=None):
    """Epoch of the reset a quota line names, read in the zone it names, else tz (runtime.timezone), else UTC; None
    when it names none. A bare clock time is its next occurrence after now, so `at 3:45 AM` seen at 11 PM is
    tomorrow's."""
    if m := SPAN.search(line):
        seconds = {"d": 86400, "h": 3600, "m": 60}
        return now + sum(int(n) * seconds[unit.lower()] for n, unit in PART.findall(m[1]))
    m = CLOCK.search(line)
    if not m or not (m[5] or m[4]):  # "at 3" names no clock time
        return None
    named = ZONE.search(line)
    local = datetime.datetime.fromtimestamp(now, zone(named[1] if named else tz))
    hour = int(m[3]) % 12 + (12 if (m[5] or "").lower() == "p" else 0) if m[5] else int(m[3])
    if hour > 23 or int(m[4] or 0) > 59:
        return None
    when = local.replace(hour=hour, minute=int(m[4] or 0), second=0, microsecond=0)
    if m[1]:
        when = when.replace(month=MONTHS.index(m[1].lower()[:3]) + 1, day=int(m[2]))
        if when.timestamp() < now - 86400:  # "resets Jan 2" seen in late December
            when = when.replace(year=when.year + 1)
    elif when.timestamp() <= now:
        when += datetime.timedelta(days=1)
    return when.timestamp()


def iso(t):
    return None if t is None else datetime.datetime.fromtimestamp(t, datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def epoch(text):
    return None if text is None else datetime.datetime.fromisoformat(text.replace("Z", "+00:00")).timestamp()


def until(rec):
    """Epoch at which a record stops counting: its reset, else WINDOW after detection."""
    return epoch(rec["resets_at"]) if rec.get("resets_at") else epoch(rec["detected_at"]) + WINDOW


def records(home):
    """Every session's quota record, by window; an unreadable one is skipped."""
    d, found = os.path.join(home, "quota"), {}
    for name in sorted(os.listdir(d)) if os.path.isdir(d) else []:
        if name.endswith(".json"):
            try:
                with open(os.path.join(d, name)) as f:
                    found[name[:-5]] = json.load(f)
            except (OSError, ValueError):
                continue
    return found


def save(home, window, rec):
    os.makedirs(os.path.join(home, "quota"), exist_ok=True)
    path = os.path.join(home, "quota", window + ".json")
    with open(path + ".tmp", "w") as f:
        json.dump(rec, f, indent=2)
    os.replace(path + ".tmp", path)


def drop(home, window):
    try:
        os.remove(os.path.join(home, "quota", window + ".json"))
    except FileNotFoundError:
        pass


def exhausted(home, now):
    """Accounts (engines) with an active record: no launch picks them until their reset (roles.md Quota routing)."""
    return {r["account"] for r in records(home).values() if now < until(r)}


def waiting(home):
    """Sessions in quota-wait: {window: reset ISO time or None}; a lead relaunched at its reset is not."""
    return {w: r.get("resets_at") for w, r in records(home).items() if r.get("status") == "wait" and
            not r.get("resumed_at")}


def detect(home, window, role, engine, line, now, tz, sessions):
    """Record a quota stop of window on engine, and mark every other session in `sessions` ({window: (role, engine)})
    on the same account quota-wait with the same reset. A window hit again on another engine (a worker restarted on
    its fallback) keeps its earlier account's active record as <window>-<account> until that reset (#2274). Returns
    window's new record."""
    reset = resets_at(line, now, tz)
    base = dict(engine=engine, account=engine, detected_at=iso(now), resets_at=iso(reset), source_line=line)
    rec = dict(base, window=window, role=role, status="wait")
    if reset is None:
        rec.update(probe_at=iso(now + PROBE), probe_step=0)
    old = records(home).get(window)
    if old and old.get("account") != engine and now < until(old):
        save(home, "%s-%s" % (window, old["account"]), dict(old, status="fallback", fallback=engine))
    save(home, window, rec)
    for other, (other_role, other_engine) in sorted(sessions.items()):
        if other != window and other_engine == engine and other not in records(home):
            save(home, other, dict(base, window=other, role=other_role, status="wait", shared=window))
    return rec


def next_probe(rec, now):
    """The record after one unanswered retry of an unknown reset: the next retry doubles the wait, never past the
    record's WINDOW, at which point it counts as reset."""
    step = rec.get("probe_step", 0) + 1
    return dict(rec, probe_step=step, probe_at=iso(min(now + PROBE * 2 ** step, until(rec))))


def due(rec, now):
    """Whether a waiting session should resume now: its reset passed, or its unknown reset's retry is due."""
    return now >= until(rec) or bool(rec.get("probe_at")) and now >= epoch(rec["probe_at"])
