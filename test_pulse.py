"""Offline contract tests across feed ingestion, ranking, storage and the public CLI."""

import json
import subprocess
import sys
import unittest
from datetime import date, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from xml.etree import ElementTree

import duckdb
import requests

from which_llm_today import app
from which_llm_today.report import DEFAULT, VIEWS, backtest, build, calendar
from which_llm_today.sources import SOURCES, workload

END = date(2026, 12, 14)
DAYS = calendar(END, 30)
A, B, C = DEFAULT


def index(score: float) -> dict:
    return {
        "value": score,
        "low": score - 12,
        "high": score + 12,
        "sessions": 1500,
        "config": "Arena Max",
    }


def sample() -> dict:
    return {
        "data": {
            "arena": {
                n: {DAYS[-1]: index(v), DAYS[-2]: index(v)}
                for n, v in zip(DEFAULT, [1420, 1410, 1390])
            },
            "tasks": workload(),
        }
    }


def live(delta: float) -> dict:
    return {
        d: {"value": 50 if i < 27 else 50 + delta, "config": "CLI v1"}
        for i, d in enumerate(DAYS)
    }


class Ranking(unittest.TestCase):
    def test_seven_picks_match_plotted_values(self) -> None:
        state = sample()
        for view in VIEWS:
            r = build(state, DEFAULT, END, view)
            self.assertEqual(r["ranked"], 3)
            for m in r["models"]:
                self.assertEqual(m["value"], m["line"][r["days"].index(m["observed"])])
        self.assertEqual(build(state, DEFAULT, END, "c")["lead"], B)
        self.assertEqual(build(state, DEFAULT, END, "t")["lead"], A)
        self.assertEqual(build(state, DEFAULT, END, "ct")["lead"], B)
        self.assertEqual(build(state, DEFAULT, END, "qc")["lead"], B)
        self.assertEqual(build(state, DEFAULT, END, "qc", 0.125)["lead"], A)

    def test_never_mix_different_quality_releases(self) -> None:
        s = sample()
        del s["data"]["arena"][A][DAYS[-1]]
        r = build(s, DEFAULT, END)
        self.assertEqual(r["lead"], B)
        self.assertIsNone(r["models"][0]["value"])
        self.assertEqual(r["models"][0]["line"][-2], 142)

    def test_no_today_change_on_an_earlier_release(self) -> None:
        s = sample()
        for h in s["data"]["arena"].values():
            del h[DAYS[-1]]
        s["data"]["live"] = {A: live(10)}
        before = build(s, DEFAULT, END, "qc")
        s["data"]["live"][A][DAYS[-1]]["value"] = 0
        self.assertEqual(before["models"], build(s, DEFAULT, END, "qc")["models"])
        self.assertEqual(before["models"][0]["value"], before["models"][0]["line"][-2])
        self.assertIsNone(before["models"][0]["line"][-1])

    def test_no_quality_required_for_cost_or_time(self) -> None:
        s = {"data": {"tasks": workload()}}
        for view in VIEWS:
            self.assertEqual(
                build(s, DEFAULT, END, view)["ranked"], 0 if "q" in view else 3
            )
        self.assertEqual(build({"data": {}}, DEFAULT, END)["lead"], "")

    def test_no_task_backfill_or_silent_zero(self) -> None:
        s = sample()
        for h in s["data"]["arena"].values():
            h[DAYS[-7]] = index(1500)
        s["data"]["tasks"][A]["2026-12-11"]["value"] = 0
        r = build(s, DEFAULT, END, "qc")
        self.assertEqual(r["ranked"], 2)
        self.assertIsNone(r["models"][1]["line"][-7])

    def test_missing_daily_task_is_not_carried_forward(self) -> None:
        r = app.execute("view", "qct", demo=True)
        for model in r["models"]:
            self.assertEqual(model["line"].count(None), 3)

    def test_quality_expiry_and_intervals(self) -> None:
        r = build(sample(), DEFAULT, END)
        self.assertEqual(r["confidence"], "Intervals overlap")
        self.assertEqual(r["models"][0]["sessions"], 1500)
        r = build(sample(), DEFAULT, END + timedelta(days=15))
        self.assertTrue(r["stale"])
        self.assertFalse(r["lead"])

    def test_configuration_change_resets_drift(self) -> None:
        s = sample()
        s["data"]["live"] = {A: live(-20)}
        r = build(s, DEFAULT, END)
        self.assertEqual(r["models"][0]["parts"], {"live": -2.4})
        self.assertTrue(r["sensitive"])
        self.assertEqual(r["lead"], B)
        s["data"]["live"][A][DAYS[-1]]["config"] = "CLI v2"
        self.assertEqual(build(s, DEFAULT, END)["lead"], A)

    def test_context_has_no_vote(self) -> None:
        s = sample()
        before = build(s, DEFAULT, END)["models"]
        for key in ("tokrate", "margin"):
            s["data"][key] = {A: live(-45)}
        self.assertEqual(before, build(s, DEFAULT, END)["models"])

    def test_walk_forward_excludes_future_candidates(self) -> None:
        s = sample()
        del s["data"]["arena"][C][DAYS[-2]]
        s["data"]["arena"][C][DAYS[-1]] = index(2000)
        b = backtest(s["data"], DEFAULT, DAYS[-1])
        self.assertEqual(b["comparisons"], 1)
        self.assertEqual(b["trials"][0]["candidates"], [A, B])
        self.assertEqual(b["hits"], 1)
        self.assertEqual(backtest(s["data"], DEFAULT, DAYS[-2])["comparisons"], 0)


class Feeds(unittest.TestCase):
    def test_arena_effort_category_interval(self) -> None:
        with TemporaryDirectory() as folder, duckdb.connect() as db:
            path = Path(folder) / "input.parquet"
            db.execute(
                """copy (select * from (values
            ('M (Max)','2026-12-13',1450,1420,1480,500,'overall'),
            ('M (High)','2026-12-13',1234,1120,1510,200,'overall'),
            ('M (Max)','2026-12-13',1444,1120,1510,200,'work'))
            t(model_name,leaderboard_publish_date,index_score,index_score_ci_lower,index_score_ci_upper,session_count,category))
            to ? (format parquet)""",
                [str(path)],
            )
            rows = SOURCES["arena"].read(path.read_bytes(), DAYS[-1])
            self.assertEqual(list(rows), ["M"])
            self.assertEqual(rows["M"][DAYS[-2]]["sessions"], 500)
            self.assertEqual(rows["M"][DAYS[-2]]["low"], 1420)
        with self.assertRaises(ValueError):
            SOURCES["arena"].read(b"broken", DAYS[-1])

    def test_live_control_and_bad_harness_excluded(self) -> None:
        payload = b"""date_utc,model,arm,family,scored,score,cli_version,harness_sha
2026-12-14,claudecode/claude-opus-5-5,measured,all,78,0.72,1.2,123
2026-12-14,claudecode/claude-opus-5-5,control,all,78,0.99,1.2,123
2026-12-13,claudecode/claude-opus-5-5,measured,all,78,0.62,,
"""
        rows = SOURCES["live"].read(payload, DAYS[-1])
        self.assertEqual(rows[B][DAYS[-1]]["value"], 72)
        self.assertEqual(len(rows[B]), 1)
        with self.assertRaises(ValueError):
            SOURCES["live"].read(payload, DAYS[-2])

    def test_workload_two_tasks(self) -> None:
        item = workload()[A]["2026-12-11"]
        self.assertEqual(item["minutes"], 20.5)
        self.assertEqual(item["value"], 7.98)

    def test_tokrate_providers_missing_days_duplicates(self) -> None:
        row = {
            "model": "gpt-6.3-astra",
            "clients": ["codex"],
            "provider": "openai",
            "history": [
                {"at": "2026-12-12T23:55:00Z", "medianResponseSpeed": None},
                {"at": "2026-12-13T23:55:00Z", "medianResponseSpeed": 38},
            ],
        }
        body = {
            "schemaVersion": 1,
            "window": "30d",
            "models": [row, dict(row, provider="unknown")],
        }
        result = SOURCES["tokrate"].read(json.dumps(body).encode(), DAYS[-1])
        self.assertEqual(result[C][DAYS[-1]]["value"], 38)
        self.assertEqual(len(result[C]), 1)
        body["models"].append(row)
        with self.assertRaises(ValueError):
            SOURCES["tokrate"].read(json.dumps(body).encode(), DAYS[-1])

    def test_margin_opt_in(self) -> None:
        self.assertFalse(SOURCES["margin"].default)
        self.assertGreaterEqual(SOURCES["margin"].minimum, 3600)
        rows = SOURCES["margin"].read(MARGIN, DAYS[-1])
        self.assertEqual(rows[B][DAYS[-1]]["value"], 80)


MARGIN = json.dumps(
    {
        "publisher": "MarginLab",
        "feed_version": 1,
        "trackers": [
            {
                "id": "claude-code",
                "name": "Claude Code",
                "model": "Opus 5.5 (high)",
                "date": DAYS[-1],
                "daily": {"graded": 50, "pass_rate": 0.8},
                "cli_versions": ["1.0"],
            }
        ],
    }
).encode()


class Storage(unittest.TestCase):
    def setUp(self) -> None:
        root = Path(self.enterContext(TemporaryDirectory()))
        self.enterContext(
            patch.multiple(
                app,
                CACHE=root,
                CONFIG=root,
                STATE=root / "public-v2.json",
                PREFS=root / "public.json",
            )
        )

    def test_invalid_config_cache_and_recovery(self) -> None:
        for payload in (
            "null",
            "[]",
            '{"models":{},"view":[],"penalty":[]}',
            "malformed",
        ):
            app.PREFS.write_text(payload)
            app.STATE.write_text("[]")
            r = app.execute("show")
            self.assertTrue(r["warnings"])
            self.assertEqual(r["view"], "q")
            self.assertEqual([m["name"] for m in r["models"]], DEFAULT)
        app.execute("view", "ct")
        self.assertEqual(app.execute("show")["view"], "ct")
        self.assertTrue((app.CONFIG / "public.invalid.json").exists())

    def test_legacy_settings_and_cache_isolation(self) -> None:
        (app.CONFIG / "models.json").write_text(json.dumps([A, B]))
        (app.CONFIG / "view.json").write_text('{"view":"c","penalty":4}')
        old = app.CACHE / "history.json"
        old.write_text('{"data":{"private":{"Private Name":{}}}}')
        r = app.execute("remove", A.lower())
        self.assertEqual(r["view"], "c")
        self.assertEqual(r["models"][0]["name"], B)
        self.assertNotIn("Private Name", str(r))
        self.assertIn("Private Name", old.read_text())

    def test_conditional_refresh_backoff_disable_and_cache_preservation(self) -> None:
        for k in SOURCES:
            app.execute("disable", k)
        app.execute("enable", "margin")
        self.enterContext(
            patch("which_llm_today.app.datetime")
        ).now.return_value.date.return_value = END
        clock = self.enterContext(
            patch("which_llm_today.app.time.time", return_value=10000)
        )
        get = self.enterContext(patch("requests.Session.get"))
        response = get.return_value.__enter__.return_value
        response.status_code = 200
        response.headers = {"ETag": "v1", "Last-Modified": "yesterday"}
        response.iter_content.return_value = [MARGIN]
        row = app.execute("sync")["sources"][-1]
        self.assertEqual(row["values"][1], 80)
        self.assertIn("which-llm-today", get.call_args.kwargs["headers"]["User-Agent"])
        app.execute("refresh")
        self.assertEqual(get.call_count, 1)
        clock.return_value += 3601
        response.status_code = 304
        app.execute("refresh")
        self.assertEqual(get.call_args.kwargs["headers"]["If-None-Match"], "v1")
        clock.return_value += 3601
        get.side_effect = requests.Timeout()
        row = app.execute("refresh")["sources"][-1]
        self.assertEqual(row["values"][1], 80)
        self.assertEqual(row["error"], "Network error")
        clock.return_value += 300
        app.execute("refresh")
        self.assertEqual(get.call_count, 3)
        row = app.execute("disable", "margin")["sources"][-1]
        self.assertFalse(row["enabled"])
        self.assertIsNone(row["values"][1])

    def test_demo_source_toggles_are_temporary(self) -> None:
        result = app.execute("disable", "arena", demo=True)
        self.assertFalse(result["sources"][0]["enabled"])
        self.assertFalse(result["lead"])
        self.assertTrue(app.execute("show", demo=True)["lead"])
        self.assertFalse(app.PREFS.exists())

    def test_demo_no_network_or_writes(self) -> None:
        with patch("requests.Session.get", side_effect=AssertionError):
            self.assertTrue(app.execute("sync", demo=True)["demo"])
        self.assertEqual(list(app.CACHE.iterdir()), [])

    def test_export_and_json(self) -> None:
        target = app.CACHE / "demo.svg"
        cmd = [sys.executable, "-m", "which_llm_today", "--demo", "export", str(target)]
        subprocess.check_output(cmd)
        doc = ElementTree.parse(target)
        self.assertIn("SIMULATED", target.read_text())
        self.assertIn("stroke-dasharray", target.read_text())
        self.assertTrue(doc.getroot().tag.endswith("svg"))
        self.assertNotEqual(
            subprocess.run(cmd, check=False, capture_output=True).returncode, 0
        )
