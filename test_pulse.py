"""Offline contract tests across feed ingestion, ranking, storage and the public CLI."""

import json
import subprocess
import sys
import unittest
from datetime import date, timedelta
from math import prod
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from xml.etree import ElementTree

import duckdb
import requests

from which_llm_today import app
from which_llm_today.report import DEFAULT, VIEWS, backtest, build, calendar
from which_llm_today.sources import SOURCES, studies, workload

END = date(2026, 12, 14)
DAYS = calendar(END, 30)
A, B, C, NEON = DEFAULT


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
            r = build(state, DEFAULT, END, view, workload="creative")
            self.assertEqual(r["ranked"], 3)
            for m in r["models"]:
                if m["name"] == NEON:
                    self.assertIsNone(m["value"])
                    self.assertEqual(m["line"], [None] * len(r["days"]))
                else:
                    self.assertEqual(
                        m["value"], m["line"][r["days"].index(m["observed"])]
                    )
        self.assertEqual(
            build(state, DEFAULT, END, "c", workload="creative")["lead"], B
        )
        self.assertEqual(
            build(state, DEFAULT, END, "t", workload="creative")["lead"], A
        )
        self.assertEqual(
            build(state, DEFAULT, END, "ct", workload="creative")["lead"], B
        )
        self.assertEqual(
            build(state, DEFAULT, END, "qc", workload="creative")["lead"], B
        )
        self.assertEqual(build(state, DEFAULT, END, "qc", 0.125, "creative")["lead"], A)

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
        s["data"]["cost"] = {A: {DAYS[-2]: {"value": 10}}}
        before = build(s, DEFAULT, END, "qc")
        s["data"]["live"][A][DAYS[-1]]["value"] = 0
        self.assertEqual(before["models"], build(s, DEFAULT, END, "qc")["models"])
        self.assertEqual(before["models"][0]["value"], before["models"][0]["line"][-2])
        self.assertIsNone(before["models"][0]["line"][-1])

    def test_no_quality_required_for_cost_or_time(self) -> None:
        s = {"data": {"tasks": workload()}}
        for view in VIEWS:
            self.assertEqual(
                build(s, DEFAULT, END, view, workload="creative")["ranked"],
                0 if "q" in view else 3,
            )
        self.assertEqual(build({"data": {}}, DEFAULT, END)["lead"], "")

    def test_no_task_backfill_or_silent_zero(self) -> None:
        s = sample()
        for h in s["data"]["arena"].values():
            h[DAYS[-7]] = index(1500)
        s["data"]["tasks"][A]["2026-12-11"]["value"] = 0
        r = build(s, DEFAULT, END, "qc", workload="creative")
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
        for key in ("tokrate", "margin", "radar"):
            s["data"][key] = {A: live(-45)}
        self.assertEqual(before, build(s, DEFAULT, END)["models"])

    def test_time_changes_neither_quality_nor_arena_cost(self) -> None:
        s = sample()
        s["data"]["cost"] = {
            n: {DAYS[-1]: {"value": c}} for n, c in zip(DEFAULT, [8, 5, 2])
        }
        s["data"]["local"] = {
            n: {DAYS[-1]: {"value": m}} for n, m in zip(DEFAULT, [2, 5, 7])
        }
        for view in ("c", "qc"):
            r = build(s, DEFAULT, END, view)
            self.assertEqual(r["taskSource"], "cost")
            self.assertEqual(r["models"][0]["cost"], 8)
            self.assertIsNone(r["models"][0]["line"][-2])
        for view in ("ct", "qct", "qt", "t"):
            r = build(s, DEFAULT, END, view)
            self.assertEqual(r["taskSource"], "local")
            self.assertEqual(r["models"][0]["cost"], 8)
            self.assertEqual(r["models"][0]["score"], 142)
            if "c" in view:
                self.assertIn("cost", r["contributors"])
            self.assertIn("local", r["contributors"])
            self.assertEqual(r["models"][0]["minutes"], 2)
            self.assertIsNone(r["models"][0]["line"][-2])
        s["data"]["duration"] = {A: {DAYS[-1]: {"value": 5}}}
        r = build(s, DEFAULT, END, "ct", workload="general")
        self.assertEqual(r["ranked"], 1)
        self.assertEqual(r["models"][0]["value"], 40)
        self.assertIsNone(r["models"][1]["minutes"])
        del s["data"]["cost"]
        for view in ("c", "ct", "qc", "qct"):
            self.assertEqual(build(s, DEFAULT, END, view)["ranked"], 0)
        self.assertEqual(build(s, DEFAULT, END, "qt")["ranked"], 3)

    def test_fixed_duration_joins_each_dated_cost_without_backfilling(self) -> None:
        s = sample()
        s["data"]["local"] = {
            A: {DAYS[-3]: {"value": 3}, DAYS[-1]: {"value": 2}},
            B: {DAYS[-3]: {"value": 4}},
        }
        s["data"]["cost"] = {
            name: {day: {"value": price} for day, price in zip(DAYS[-4:], (5, 7, 8, 9))}
            for name in (A, B)
        }
        r = build(s, DEFAULT, END, "ct")
        self.assertEqual(r["models"][0]["line"][-4:], [None, 21, 24, 18])
        self.assertEqual(r["models"][1]["line"][-4:], [None, 28, 32, None])
        self.assertEqual(r["models"][1]["cost"], 9)
        self.assertIsNone(r["models"][1]["minutes"])
        self.assertEqual(
            build(s, DEFAULT, END, "t")["models"][0]["line"][-4:], [None, 3, None, 2]
        )
        del s["data"]["local"][A][DAYS[-1]]
        r = build(s, DEFAULT, END, "ct")
        self.assertEqual(r["asOf"], DAYS[-1])
        self.assertEqual(r["taskDate"], DAYS[-3])
        self.assertEqual(r["models"][0]["value"], 27)
        self.assertEqual(build(s, DEFAULT, END + timedelta(days=15), "ct")["ranked"], 0)

    def test_workload_specific_adjustment_and_cold_start(self) -> None:
        s = sample()
        s["data"]["live"] = {A: live(-10)}
        del s["data"]["arena"][C][DAYS[-2]]
        s["data"]["arena"]["GPT-6.2 Astra"] = {DAYS[-2]: index(1500)}
        r = build(s, DEFAULT, END)
        self.assertEqual(r["coldStarts"], [C])
        self.assertEqual(r["lead"], B)
        self.assertIsNone(r["models"][2]["line"][-2])
        self.assertIn("No trend", r["why"])
        self.assertEqual(build(s, DEFAULT, END, workload="general")["lead"], A)
        self.assertEqual(build(s, DEFAULT, END, workload="creative")["lead"], A)

    def test_gap_error_regret_and_baseline(self) -> None:
        s = sample()
        s["data"]["arena"][A][DAYS[-1]] = index(1390)
        s["data"]["live"] = {A: live(-15)}
        b = backtest(s["data"], [A, B], DAYS[-1])
        self.assertEqual(b["comparisons"], 1)
        self.assertEqual(b["weights"]["0.00"], {"hits": 0, "gapMAE": 3, "regret": 2})
        self.assertEqual(b["hits"], 1)
        self.assertEqual(b["regret"], 0)
        self.assertAlmostEqual(b["gapMAE"], 0.6)
        self.assertEqual(b["changes"], 1)
        self.assertEqual(b["prospective"]["comparisons"], 0)
        self.assertIsNone(b["prospective"]["gapMAE"])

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
            ('M (Max)','2026-12-13',1340,1320,1380,240,'code'),
            ('Gemini 4 Neon (xHigh)','2026-12-13',1318,1290,1340,500,'code'),
            ('Gemini 4 Neon (High)','2026-12-13',1100,1000,1200,500,'code'),
            ('M (High)','2026-12-13',1234,1120,1510,200,'overall'),
            ('M (Max)','2026-12-13',1444,1120,1510,200,'work'))
            t(model_name,leaderboard_publish_date,index_score,index_score_ci_lower,index_score_ci_upper,session_count,category))
            to ? (format parquet)""",
                [str(path)],
            )
            rows = SOURCES["arena"].read(path.read_bytes(), DAYS[-1])
            self.assertEqual(set(rows), {"M", NEON})
            self.assertEqual(rows[NEON][DAYS[-2]]["code"]["value"], 1318)
            self.assertEqual(rows["M"][DAYS[-2]]["code"]["value"], 1340)
            self.assertEqual(rows["M"][DAYS[-2]]["overall"]["sessions"], 500)
            self.assertEqual(rows["M"][DAYS[-2]]["overall"]["low"], 1420)
        with self.assertRaises(ValueError):
            SOURCES["arena"].read(b"broken", DAYS[-1])

    def test_arena_cost_filters_missing_effort_and_other_categories(self) -> None:
        with TemporaryDirectory() as folder, duckdb.connect() as db:
            path = Path(folder) / "cost.parquet"
            db.execute(
                """copy (select * from (values
                ('Example (Max)','2026-12-12',3.6,'overall'),
                ('Example (Max)','2026-12-13',NULL,'overall'),
                ('Example (Max)','2026-12-12',1.1,'code'),
                ('Gemini 4 Neon (xHigh)','2026-12-12',2.56,'overall'),
                ('Gemini 4 Neon (High)','2026-12-12',1.23,'overall'),
                ('Example (High)','2026-12-12',0.4,'overall'))
                t(model_name,leaderboard_publish_date,cost_per_task_p50,category))
                to ? (format parquet)""",
                [str(path)],
            )
            rows = SOURCES["cost"].read(path.read_bytes(), DAYS[-1])
            self.assertEqual(set(rows), {"Example", NEON})
            self.assertEqual(rows[NEON]["2026-12-12"]["value"], 2.56)
            self.assertEqual(list(rows["Example"]), ["2026-12-12"])
            self.assertEqual(rows["Example"]["2026-12-12"]["value"], 3.6)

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
                STATE=root / "public-v3.json",
                PREFS=root / "public.json",
            )
        )

    def test_dated_coding_aggregate_and_fixed_studies(self) -> None:
        clock = self.enterContext(patch("which_llm_today.app.datetime"))
        clock.now.return_value.date.return_value = END
        report = app.execute("view", "t")
        self.assertEqual(report["taskDate"], "2026-12-12")
        self.assertEqual(report["lead"], C)
        self.assertEqual(report["ranked"], 3)
        self.assertEqual(report["contributors"], ["terminal", "web", "migration"])
        self.assertTrue(report["relative"])
        self.assertIsNone(report["models"][3]["value"])
        self.assertAlmostEqual(prod(m["relativeTime"] for m in report["models"][:3]), 1)
        self.assertEqual(app.execute("view", "ct")["ranked"], 0)
        for key, expected, coverage in [
            ("web", NEON, 4),
            ("migration", C, 3),
            ("terminal", C, 4),
        ]:
            app.execute("workload", key)
            base = app.execute("view", "q")
            for view in VIEWS:
                r = app.execute("view", view)
                self.assertEqual(r["contributors"], [key])
                self.assertFalse(r["relative"])
                self.assertEqual(r["ranked"], coverage)
                self.assertFalse(r["stale"])
                for row, ref in zip(r["models"], base["models"], strict=True):
                    self.assertEqual(row["value"], row["line"][-1])
                    for metric in ("cost", "score", "minutes"):
                        self.assertEqual(row[metric], ref[metric])
                    self.assertIsNone(row["interval"])
                if view in ("qct", "t"):
                    self.assertEqual(r["lead"], expected)
        for model, seconds in zip(
            base["models"], (3307, 3406, 1951, 2166), strict=True
        ):
            self.assertAlmostEqual(model["minutes"] * 60, seconds)
        clock.now.return_value.date.return_value = date(2026, 12, 11)
        app.execute("workload", "coding")
        self.assertEqual(app.execute("view", "t")["ranked"], 0)

    def test_relative_time_is_independent_of_watchlist_and_task_length(self) -> None:
        s = sample()
        s["data"].update(studies(DAYS[-1]))
        s["data"]["cost"] = {n: {DAYS[-1]: {"value": 5}} for n in DEFAULT}
        old = build(s, DEFAULT, END, "qct")
        self.assertEqual(old["models"][0]["score"], 142)
        self.assertEqual(old["models"][0]["cost"], 5)
        self.assertIsNone(old["models"][3]["relativeTime"])
        for rows in s["data"]["web"].values():
            for row in rows.values():
                row["value"] *= 100
        new = build(s, [C], END, "qct")
        self.assertEqual(new["models"][0]["value"], old["models"][2]["value"])
        self.assertAlmostEqual(
            new["models"][0]["relativeTime"], old["models"][2]["relativeTime"]
        )
        del s["data"]["migration"]
        self.assertEqual(build(s, DEFAULT, END, "qct")["ranked"], 0)
        self.assertEqual(build(s, DEFAULT, END, "qc")["ranked"], 3)

    def test_radar_measures_separate_intervals_and_resets_on_protocol_change(
        self,
    ) -> None:
        def batch(
            day: str,
            key: str,
            mins: int,
            effort: str = "high",
            score: float | None = 100,
        ) -> dict:
            intervals = {
                name: {
                    "started_at": f"{day}T0{i}:00:00Z",
                    "completed_at": f"{day}T0{i}:{mins:02}:00Z",
                }
                for i, name in enumerate(("combined", "candy", "pelican", "pompeii"))
            }
            return {
                "completed_at": day,
                "compatibility_key": key,
                "protocol": "codex-four-weighted-150-v2",
                "points": [
                    {
                        "model": "astra",
                        "effort": effort,
                        "score": score,
                        "task_intervals": intervals,
                    }
                ],
            }

        partial = batch(DAYS[-1], "new", 20)
        del partial["points"][0]["task_intervals"]["pelican"]
        feed = {
            "schema": "intelligence-trends/1",
            "models": {"astra": C},
            "batches": [
                batch(DAYS[-4], "old", 12),
                batch(DAYS[-3], "new", 7),
                batch(DAYS[-3], "new", 7),
                batch(DAYS[-3], "new", 9, "high", 120),
                batch(DAYS[-3], "new", 7, "medium", 0),
                batch(DAYS[-3], "new", 12, "xhigh", 135),
                batch(DAYS[-3], "new", 21, "max"),
                batch(DAYS[-1], "new", 3, "medium", 125),
                batch(DAYS[-1], "new", 9, "xhigh", None),
                partial,
            ],
        }
        result = SOURCES["radar"].read(json.dumps(feed).encode(), DAYS[-1])
        report = build({"data": {"radar": result}}, DEFAULT, END, "t")
        self.assertNotIn("radar", report["contributors"])
        radar = next(s for s in report["sources"] if s["key"] == "radar")
        self.assertEqual(radar["lines"][2][-4:], [None, 8, None, None])
        self.assertIsNone(radar["values"][2])
        self.assertEqual(
            radar["efforts"][2],
            {
                DAYS[-3]: {
                    "Medium": {"score": 0, "minutes": 7},
                    "High": {"score": 110, "minutes": 8},
                    "XHigh": {"score": 135, "minutes": 12},
                },
                DAYS[-1]: {"Medium": {"score": 125, "minutes": 3}},
            },
        )
        feed["batches"].append(batch(DAYS[-1], "new", 10, "high", 151))
        with self.assertRaises(ValueError):
            SOURCES["radar"].read(json.dumps(feed).encode(), DAYS[-1])

    def test_local_references_and_settings(self) -> None:
        (app.CONFIG / "public-terminal.csv").write_text(
            f"model,date,usd,seconds\n{A},2026-11-01,3,90\n"
        )
        (app.CONFIG / "public-duration.csv").write_text(
            f"model,date,minutes\n{B},2026-11-01,4\n"
        )
        self.enterContext(
            patch("which_llm_today.app.datetime")
        ).now.return_value.date.return_value = END
        self.assertTrue(app.execute("view", "t")["relative"])
        r = app.execute("enable", "local")
        self.assertEqual(r["workload"], "coding")
        self.assertEqual(r["models"][0]["minutes"], 1.5)
        self.assertTrue(app.execute("disable", "local")["relative"])
        self.assertEqual(app.execute("disable", "terminal")["lead"], B)
        app.execute("enable", "terminal")
        self.assertEqual(app.execute("workload", "general")["lead"], B)
        self.assertEqual(app.execute("show")["workload"], "general")
        self.assertEqual(app.execute("workload", "creative")["ranked"], 3)
        with self.assertRaises(ValueError):
            app.execute("workload", "unknown")

    def test_published_categories_and_frozen_forecasts(self) -> None:
        clock = self.enterContext(patch("which_llm_today.app.datetime"))
        clock.now.return_value.date.return_value = END - timedelta(days=1)
        for k in SOURCES:
            if k != "arena":
                app.execute("disable", k)
        data = {
            A: {DAYS[-2]: {"overall": index(1350), "code": index(1420)}},
            B: {DAYS[-2]: {"overall": index(1400), "code": index(1410)}},
        }

        def write() -> None:
            item = {
                "checked": 1,
                "failures": 0,
                "retry": 0,
                "error": "",
                "etag": "",
                "modified": "",
                "data": data,
            }
            app.STATE.write_text(
                json.dumps(
                    {
                        "version": app.VERSION,
                        "entries": {SOURCES["arena"].endpoints[0]: item},
                    }
                )
            )

        write()
        self.assertEqual(app.execute("workload", "general")["lead"], B)
        self.assertEqual(app.execute("workload", "coding")["lead"], A)
        app.execute("view", "q")
        self.assertEqual(len(app.execute("predictions")["predictions"]), 1)
        clock.now.return_value.date.return_value = END
        data[A][DAYS[-2]]["code"] = index(1300)
        data[A][DAYS[-1]] = {"code": index(1390)}
        data[B][DAYS[-1]] = {"code": index(1410)}
        write()
        app.execute("view", "q")
        b = app.execute("backtest")["backtest"]
        self.assertEqual(b["hits"], 1)
        self.assertEqual(b["prospective"]["hits"], 0)
        self.assertEqual(b["prospective"]["regret"], 2)
        self.assertEqual(b["prospective"]["gapMAE"], 3)
        self.assertEqual(app.execute("predictions")["predictions"][0]["lead"], A)
        self.assertFalse(
            app.execute("workload", "general")["models"][0]["config"].endswith(
                "code · Max"
            )
        )

    def test_invalid_prediction_log_is_preserved(self) -> None:
        path = app.CONFIG / "public-predictions.json"
        original = '{"entries":[{}]}'
        path.write_text(original)
        self.assertTrue(app.execute("view", "c")["warnings"])
        self.assertEqual(app.execute("predictions")["predictions"], [])
        self.assertEqual(path.read_text(), original)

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
