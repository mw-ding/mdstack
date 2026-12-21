"""Usage limits on every team session (#2143): the reset time read from each adapter's own quota line (pane fixtures
with and without one, `at 3:45 AM` across midnight), the per-session records and account sharing, and the watcher's
lead quota tick end to end on fake tmux: a synthesizer lead out of quota with no fallback engine waits and its pending
land resumes by itself at the faked reset; with a fallback engine it relaunches on it at once. Spawn and the scheduler
skip an account out of quota; a second engine's stop keeps the first account's record (#2274). No model or network
calls. Run in CI.
"""
import argparse
import datetime
import json
import os
import sys
import unittest
from unittest import mock
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))  # dev/tests/: crew_testlib
from crew_testlib import LivenessBase, TESTS

PT = "America/Los_Angeles"
LAND = "20261129T081905Z-3b5d66"
IDLE = "• Done.\n\n› Ask Codex to do anything\n"


def pane(name):
    with open(os.path.join(TESTS, "environments", "fixtures", "quota", name + ".txt"), encoding="utf-8") as f:
        return f.read()


def utc(*a):
    return datetime.datetime(*a, tzinfo=datetime.timezone.utc).timestamp()


def pt(*a):
    import zoneinfo
    return datetime.datetime(*a, tzinfo=zoneinfo.ZoneInfo(PT)).timestamp()


class Quota(LivenessBase):
    def setUp(self):
        super().setUp()
        self.quota = self.mod.load("crew_quota", "environments/terminal/crew.d/_quota.py")
        self.watch, self.lead = self.mod.commands()["watch"], self.mod.commands()["lead"]
        self.args = argparse.Namespace(project=self.project, org_profile=None, timeout=1)
        self.put("render/runtime/synthesizer-lead.md", "Land the queue; never build.\n")

    def line(self, fixture, harness):
        return self.mod.quota_line(pane(fixture), harness)

    def test_each_adapters_quota_line_with_and_without_a_reset(self):
        seen = pt(2026, 11, 28, 23, 10)  # 11:10 PM PT
        rows = [("codex-at", "codex", pt(2026, 11, 29, 3, 45)),  # across midnight: tomorrow's 3:45 AM
                ("codex-in", "codex", seen + 2 * 86400),
                ("codex-none", "codex", None),
                ("claude-at", "claude", pt(2026, 11, 29, 15, 0)),  # its own zone, not the profile's
                ("claude-weekly", "claude", pt(2026, 12, 2, 14, 0)),
                ("claude-none", "claude", None),
                ("cursor-in", "cursor-agent", seen + 86400),
                ("cursor-none", "cursor-agent", None),
                ("agy-at", "agy", pt(2026, 11, 29, 12, 45)),  # 3:45 PM in the zone it names (#2274)
                ("agy-in", "agy", seen + 4 * 3600 + 12 * 60),
                ("agy-none", "agy", None)]
        for fixture, harness, want in rows:
            with self.subTest(fixture):
                line = self.line(fixture, harness)
                self.assertTrue(line, "no QUOTA line on " + fixture)
                self.assertEqual(self.quota.resets_at(line, seen, PT), want)
        line = self.line("codex-at", "codex")
        self.assertEqual(self.quota.resets_at(line, pt(2026, 11, 29, 0, 19), PT), pt(2026, 11, 29, 3, 45))  # same day
        self.assertEqual(self.quota.resets_at(line, utc(2026, 11, 29, 2, 0), "UTC"), utc(2026, 11, 29, 3, 45))
        self.assertEqual(self.quota.resets_at("■ You've hit your usage limit. Try again at 3.", seen, PT), None)

    def test_detection_marks_every_session_on_the_account_and_expires(self):
        home, now = self.state, utc(2026, 11, 29, 8, 19)
        line = self.line("codex-at", "codex")
        rec = self.quota.detect(home, "sam-lead", "synthesizer-lead", "codex", line, now, PT, {
            "sam-lead": ("synthesizer-lead", "codex"), "ben-7": ("builder", "codex"), "vera-lead": ("reviewer-lead", "claude-code")})
        self.assertEqual({k: rec[k] for k in ("engine", "account", "detected_at", "resets_at", "source_line", "status")},
                         dict(engine="codex", account="codex", detected_at="2026-11-29T08:19:00Z",
                              resets_at="2026-11-29T11:45:00Z", source_line=line, status="wait"))
        self.assertEqual(sorted(self.quota.waiting(home)), ["ben-7", "sam-lead"])  # one account, one limit
        self.assertEqual(self.quota.exhausted(home, now), {"codex"})
        self.assertEqual(self.quota.exhausted(home, utc(2026, 11, 29, 11, 45)), set())
        unknown = self.quota.detect(home, "ash", "coordinator", "claude-code", "⎿  Claude usage limit reached.", now, PT, {})
        self.assertEqual((unknown["resets_at"], unknown["probe_at"]), (None, "2026-11-29T08:34:00Z"))
        later = self.quota.next_probe(unknown, now + 900)
        self.assertEqual(later["probe_at"], "2026-11-29T09:04:00Z")  # 15 min, then 30
        capped = self.quota.next_probe(dict(unknown, probe_step=9), now + 900)
        self.assertEqual(capped["probe_at"], "2026-11-29T13:19:00Z")  # never past the 5-hour window

    def test_a_stop_on_a_second_engine_keeps_the_first_accounts_record(self):  # a worker on its fallback (#2274)
        home, now = self.state, utc(2026, 11, 29, 8, 19)
        self.quota.detect(home, "ben-7", "builder", "antigravity", self.line("agy-in", "agy"), now, PT, {})
        for later in (now + 60, now + 120):  # the same account again replaces its record, never adds one
            self.quota.detect(home, "ben-7", "builder", "codex", self.line("codex-in", "codex"), later, PT, {})
        self.assertEqual(sorted(self.quota.records(home)), ["ben-7", "ben-7-antigravity"])
        self.assertEqual(self.quota.records(home)["ben-7-antigravity"]["status"], "fallback")
        self.assertEqual(self.quota.waiting(home), {"ben-7": "2026-12-01T08:21:00Z"})
        self.assertEqual(self.quota.exhausted(home, now + 120), {"antigravity", "codex"})
        self.assertEqual(self.quota.exhausted(home, now + 4 * 3600 + 12 * 60), {"codex"})

    def test_detection_marks_same_account_sessions_in_every_team_repo(self):
        top, beta = os.path.dirname(self.state), os.path.join(os.path.dirname(self.state), "acme__gadgets")
        os.makedirs(os.path.join(beta, "runs"))
        with open(os.path.join(beta, "runs", "ben-9.json"), "w") as f:
            json.dump(dict(self.record("ben-7"), item="issue #9"), f)  # another repo's codex builder
        with open(os.path.join(top, "team.json"), "w") as f:
            json.dump({"team": "t", "repos": {"acme/widgets": {"project": self.project, "state": self.state},
                                              "acme/gadgets": {"project": self.project, "state": beta}}}, f)
        self.set_pane(10, screen=pane("codex-at"))
        with mock.patch.dict(os.environ, self.env):
            self.watch.record_quota(self.state, "crew-acme-widgets", "ben-7", self.record("ben-7"),
                                    utc(2026, 11, 29, 8, 19), PT)
        self.assertEqual(self.quota.waiting(top), {"ben-7": "2026-11-29T11:45:00Z", "ben-9": "2026-11-29T11:45:00Z"})

    def order(self, *engines):
        with open(self.project, "a") as f:
            f.write("\n[engines.default]\norder = [%s]\n" % ", ".join('"%s"' % e for e in engines))

    def start_lead(self, screen):
        with mock.patch.dict(os.environ, self.env):
            self.assertEqual(self.lead.ensure(self.args, "synthesizer"), 0)
        self.put("inbox/sam-lead.jsonl", json.dumps({"id": LAND, "kind": "land", "refs": ["#2140", "a" * 40]}) + "\n")
        self.put("status/sam-lead.status", "ack: %s\n" % LAND)  # acked, then stopped on the limit
        self.set_pane(1, screen=screen)

    def tick(self, now):
        with mock.patch.dict(os.environ, self.env):
            values, session, state = self.mod.profile(self.args)
            return self.watch.quota_tick(self.args, values, session, state, now)

    def lead_windows(self):
        return [c for c in self.calls() if c[0] == "new-window" and c[c.index("-n") + 1] == "sam-lead"]

    def nudged(self):
        return any(c[0] == "send-keys" and any("inbox: " + LAND in a for a in c) for c in self.calls())

    def test_lead_without_fallback_waits_and_its_land_resumes_at_the_reset(self):
        self.order("codex/gpt-6.1-sol")
        with open(self.project) as f:
            text = f.read()
        with open(self.project, "w") as f:
            f.write(text.replace('name = "tmux"\n', 'name = "tmux"\ntimezone = "%s"\n' % PT))
        self.start_lead(pane("codex-at"))
        now = utc(2026, 11, 29, 8, 19, 32)
        wakes = self.tick(now)
        self.assertEqual([(w["reason"], w["action"], w["engine"]) for w in wakes], [("quota", "quota-wait", "codex")])
        self.assertIn("waits until 2026-11-29T11:45:00Z", wakes[0]["event"])
        self.assertEqual(self.quota.waiting(self.state), {"sam-lead": "2026-11-29T11:45:00Z",  # and the codex builder
                                                          "ben-7": "2026-11-29T11:45:00Z"})  # on the same account
        self.assertEqual(len(self.lead_windows()), 1)  # no engine left: the window stays
        with mock.patch.dict(os.environ, self.env):  # a handoff meanwhile queues; ensure never refuses the waiting lead
            self.assertEqual(self.lead.ensure(self.args, "synthesizer"), 0)
            scanned = self.watch.scan(self.state, "crew-acme-widgets", now + 3600, 900, {"offsets": {}, "keys": {}})
        self.assertEqual([w["reason"] for w in scanned if w.get("window") == "sam-lead"], ["status"])  # its ack only:
        # never a quota or stale wake per scan for the waiting lead
        self.assertEqual(self.tick(now + 3600), [])  # one wake per stall
        self.assertFalse(self.nudged())
        reset = utc(2026, 11, 29, 11, 45)
        start = self.lead.start

        def fresh(*a, **kw):  # the relaunched harness's new pane, clear of the limit
            start(*a, **kw)
            self.set_pane(1, screen=IDLE)
        with mock.patch.object(self.lead, "start", fresh):
            self.assertEqual(self.tick(reset), [])
        self.assertEqual(len(self.lead_windows()), 2)  # relaunched on its first engine
        self.assertIn("exec codex ", self.lead_windows()[-1][-1])
        self.assertTrue(self.nudged())  # the pending land is re-delivered: no coordinator or owner action
        self.assertEqual(self.quota.waiting(self.state), {})
        self.assertEqual(self.tick(reset + 30), [])  # not yet clear for the grace period
        wakes = self.tick(reset + 60)
        self.assertEqual([w["reason"] for w in wakes], ["quota-resumed"])
        self.assertEqual(list(self.quota.records(self.state)), [])  # ben-7's mark expired at the reset too
        self.assertEqual(self.tick(reset + 120), [])

    def test_lead_with_fallback_relaunches_on_it_at_once(self):
        self.order("codex/gpt-6.1-sol", "claude-code/opus")
        self.start_lead(pane("codex-in"))
        now = utc(2026, 11, 29, 8, 19, 32)
        wakes = self.tick(now)
        self.assertEqual([(w["reason"], w["action"]) for w in wakes], [("quota", "fallback")])
        self.assertIn("relaunched on claude-code", wakes[0]["event"])
        self.assertEqual(len(self.lead_windows()), 2)
        self.assertIn("exec claude ", self.lead_windows()[-1][-1])
        rec = dict(self.lead.records(self.state))["sam-lead"]
        self.assertEqual((rec["engine"], rec["harness"], rec["restarts"]), ("claude-code", "claude", 0))
        self.assertTrue(self.nudged())
        self.assertEqual(list(self.quota.waiting(self.state)), ["ben-7"])  # it runs on; the codex builder waits
        self.assertEqual(self.quota.exhausted(self.state, now), {"codex"})  # codex stays out until its reset
        self.set_pane(1, screen="⏺ Landing #2140\n\n❯ \n")
        self.assertEqual(self.tick(now + 60), [])
        self.assertEqual(self.quota.exhausted(self.state, now + 2 * 86400), set())
        self.tick(now + 2 * 86400)
        self.assertEqual(self.quota.records(self.state), {})  # expired at its reset

    def test_unknown_reset_retries_on_a_backoff(self):
        self.order("codex/gpt-6.1-sol")
        self.start_lead(pane("codex-none"))
        now = utc(2026, 11, 29, 8, 19)
        self.assertEqual([w["action"] for w in self.tick(now)], ["quota-wait"])
        self.assertEqual(self.tick(now + 600), [])
        self.assertEqual(self.tick(now + 900), [])  # the first retry relaunches it
        self.assertEqual(len(self.lead_windows()), 2)
        self.assertEqual(self.tick(now + 905), [])  # hit again: waits on, no second wake
        rec = self.quota.records(self.state)["sam-lead"]
        self.assertEqual((rec["probe_step"], rec["probe_at"]), (1, "2026-11-29T09:04:05Z"))

    def exhaust_codex(self):
        self.quota.detect(self.state, "sam-lead", "synthesizer-lead", "codex", "■ You've hit your usage limit. "
                          "Upgrade to Pro or try again in 2 days.", self.mod.time.time(), None, {})

    def test_spawn_and_restart_skip_an_account_out_of_quota(self):
        self.assertEqual(self.record("ben-7")["engine"], "codex")  # the tier's first engine
        self.exhaust_codex()
        r = self.spawn("builder", "--issue", "8")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertNotEqual(self.record("ben-8")["engine"], "codex")  # spawn never re-hits the wall
        with mock.patch.dict(os.environ, self.env):
            values, _, state = self.mod.profile(self.args)
            engine, _ = self.mod.commands()["restart"].next_engine(values, state, self.record("ben-7"), [])
        self.assertNotEqual(engine, "codex")  # nor does a restart, with nothing exhausted by the run itself

    def test_scheduler_counts_a_lead_in_quota_wait_as_down(self):
        schedule = self.mod.commands()["schedule"]
        self.exhaust_codex()
        with mock.patch.dict(os.environ, self.env):
            self.assertEqual(schedule.lead_states("crew-acme-widgets", self.state, self.mod.profile(self.args)[0])[
                "builder"], "missing")
        self.quota.save(self.state, "ben-lead", dict(self.quota.records(self.state)["sam-lead"], window="ben-lead"))
        with mock.patch.dict(os.environ, self.env):
            self.assertEqual(schedule.lead_states("crew-acme-widgets", self.state, self.mod.profile(self.args)[0])[
                "builder"], "quota-wait")
        self.assertIn("quota-wait", schedule.LEAD_DOWN)


if __name__ == "__main__":
    unittest.main()
