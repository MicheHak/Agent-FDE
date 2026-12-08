#!/usr/bin/env python3
"""Test of report.py on an inline campaign: two sessions, a parallel worker's
rows appended (same session minute, turn numbers restarting), review rounds up
to the cap, an unavailable review, a flake, a quota wait, unpriced calls."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

SCRIPT = str(Path(__file__).with_name("report.py"))

RESULT = "subtype=success is_error=False num_turns=5 duration_ms=1000 cost_usd={} session=s provider={} total_tokens={}"
TURNS = "\n".join([
    # session A: a quota-failed attempt without result line, then the real one
    "2026-01-01 10:00:00\tT1\tessai1\t3s\trc=1\t— task=T1 campaign_session=0101-1000",
    "2026-01-01 10:00:01\tT1\tQUOTA\twaiting 60s (1/12)",
    "2026-01-01 10:01:00\tT1\tessai2\t9s\trc=0\t" + RESULT.format("1.00", "anthropic", 100) + " task=T1 campaign_session=0101-1000",
    "2026-01-01 10:01:10\tT1\tFLAKE\tred on run 1, green on run 2 (turn 1)",
    "2026-01-01 10:01:11\tT1\tVERIFY\tduree=10s verdict=flake runs=2 contexte=turn-1",
    "2026-01-01 10:01:12\tT1\tREVIEW\tmodel=opus " + RESULT.format("0.10", "anthropic", 10),
    "2026-01-01 10:01:13\tT1\tAUDIT\ttask=T1 examen=1/2 retouches=2 verdict=retouches reviewers=claude duree=4s",
    # the fix turn keeps the reviewed task
    "2026-01-01 10:02:00\tT2\tessai1\t9s\trc=0\t" + RESULT.format("2.00", "anthropic", 200) + " task=T1 campaign_session=0101-1000",
    "2026-01-01 10:02:10\tT2\tVERIFY\tduree=5s verdict=vert runs=1 contexte=turn-2",
    "2026-01-01 10:02:11\tT2\tREVIEW\tmodel=opus " + RESULT.format("0.10", "anthropic", 10),
    # session B: turn restarts at 1
    "2026-01-02 09:00:00\tT1\tessai1\t9s\trc=0\t" + RESULT.format("0.50", "anthropic", 50) + " task=T2 campaign_session=0102-0900",
    "2026-01-02 09:00:10\tT1\tTESTS-DROP\ttask=T2 5→3 declared",
    "2026-01-02 09:00:11\tT1\tSANS-TEST\tabc1234 harness: task T2",
    "2026-01-02 09:00:12\tT1\tREVIEW\tmodel=default " + RESULT.format("?", "openai", "?"),
    # a parallel worker's rows, appended: same session minute, same turn number
    "2026-01-02 09:00:00\tT1\tessai1\t9s\trc=0\t" + RESULT.format("0.25", "openai", 25) + " task=T3 campaign_session=0102-0900",
    "2026-01-02 09:00:20\tT1\tREVIEW\tmodel=opus " + RESULT.format("0.05", "anthropic", 5),
    "2026-01-02 09:00:30\tT1\tARRET\t—\trc=130\tstop=avant-verification task=T3 sha=— campaign_session=0102-0900",
]) + "\n"

AUDIT = "\n".join([
    "2026-01-01 10:01:13\tT1\tT1\texamen=1/2\tretouches=2\tverdict=retouches\treviewers=claude\tcost_usd=0.10",
    "2026-01-01 10:02:12\tT2\tT1\texamen=2/2\tretouches=1\tverdict=retouches\treviewers=claude\tcost_usd=0.10",
    "2026-01-02 09:00:13\tT1\tT2\texamen=—\tretouches=—\tverdict=indisponible\treviewers=codex\tcost_usd=?",
    "2026-01-02 09:00:21\tT1\tT3\texamen=1/2\tretouches=0\tverdict=clean\treviewers=claude\tcost_usd=0.05",
]) + "\n"


def run(*args):
    out = subprocess.run([sys.executable, SCRIPT] + list(args), capture_output=True, text=True, encoding="utf-8")
    return out.returncode, out.stdout, out.stderr


class ReportTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="harness-report-test-")
        root = Path(self.tmp.name)
        self.harness = root / "a" / "harness"
        (self.harness / "logs").mkdir(parents=True)
        (self.harness / "logs" / "turns.tsv").write_text(TURNS, encoding="utf-8")
        (self.harness / "logs" / "audit.tsv").write_text(AUDIT, encoding="utf-8")
        (self.harness / "TODO.md").write_text("- [x] **[T1]** one\n- [ ] **[T2]** two\n", encoding="utf-8")
        (self.harness / "TODO-archive.md").write_text("- [x] **[T0]** archived\n", encoding="utf-8")
        # a historical campaign: turns.tsv only, no notes, no audit.tsv
        self.old = root / "b" / "harness"
        (self.old / "logs").mkdir(parents=True)
        (self.old / "logs" / "turns.tsv").write_text(
            "2025-01-01 10:00:00\tT1\tessai1\t9s\trc=0\t" + RESULT.format("0.30", "openai", 30) + "\n", encoding="utf-8")

    def tearDown(self):
        self.tmp.cleanup()

    def test_metrics(self):
        code, out, err = run(str(self.harness), "--json")
        self.assertEqual(code, 0, err)
        m = json.loads(out)[0]
        expected = {
            "sessions": 2, "tasks_worked": 3, "tasks_ticked": 2,
            "attempts": 5, "turns": 4,           # the worker's T1 is not session B's T1
            "unpriced_calls": 2, "flakes": 1, "verify_s": 15, "verify_runs": 3,
            "quota_waits": 1, "quota_wait_s": 60, "declared_test_drops": 1,
            "commits_without_test": 1, "stops_on_request": 1,
            "reviews": 3, "tasks_reviewed": 2, "first_reviews": 2, "first_pass_clean": 1,
            "first_pass_clean_rate": 0.5, "review_rounds_per_task": 1.5, "fixes_per_task": 1.5,
            "unavailable_reviews": 1, "tasks_hit_max_rounds": 1,
        }
        for key, value in expected.items():
            self.assertEqual(m[key], value, key)
        self.assertAlmostEqual(m["attempts_per_task"], 5 / 3, places=3)
        self.assertAlmostEqual(m["turns_per_task"], 4 / 3, places=3)
        self.assertEqual(m["execution"], {"calls": 5, "cost_usd": 3.75, "unpriced": 1, "tokens": 375, "unmeasured": 1})
        self.assertEqual(m["review"], {"calls": 4, "cost_usd": 0.25, "unpriced": 1, "tokens": 25, "unmeasured": 1})
        self.assertAlmostEqual(m["execution_per_task"]["cost_usd"], 1.25, places=3)
        self.assertEqual(sorted(m["by_provider"]), ["?", "anthropic", "openai"])
        self.assertEqual(m["by_provider"]["anthropic"]["cost_usd"], 3.5)
        self.assertEqual(m["by_review_model"]["opus (anthropic)"]["calls"], 3)
        self.assertIsNone(m["by_review_model"]["default (openai)"]["cost_usd"])   # never a made-up 0
        # notes inherit the task of the nearest attempt row above them
        self.assertEqual(m["tasks"]["T1"]["turns"], 2)
        self.assertEqual(m["tasks"]["T1"]["review"]["calls"], 2)
        self.assertEqual(m["tasks"]["T3"]["review"]["cost_usd"], 0.05)
        self.assertIsNone(m["tasks"]["T2"]["review"]["cost_usd"])

    def test_logs_dir_and_history(self):
        _, by_harness, _ = run(str(self.harness), "--json")
        _, by_logs, _ = run(str(self.harness / "logs"), "--json")
        a, b = json.loads(by_harness)[0], json.loads(by_logs)[0]
        a.pop("campaign"), b.pop("campaign")
        self.assertEqual(a, b)
        old = json.loads(run(str(self.old), "--json")[1])[0]
        for key in ("verify_s", "reviews", "first_pass_clean_rate", "tasks_ticked"):
            self.assertIsNone(old[key], key)
        self.assertIsNone(old["review"]["cost_usd"])

    def test_side_by_side_text(self):
        code, out, err = run(str(self.harness), str(self.old))
        self.assertEqual(code, 0, err)
        row = next(line for line in out.splitlines() if line.startswith("first-pass CLEAN rate"))
        self.assertIn("50% (1/2)", row)
        self.assertTrue(row.rstrip().endswith("n/a"), row)
        self.assertIn(str(self.old), out)
        self.assertNotEqual(run(os.path.join(self.tmp.name, "missing"))[0], 0)


if __name__ == "__main__":
    unittest.main()
