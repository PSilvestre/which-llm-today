"""Run from a release checkout with uv run --locked python /path/to/site/build.py."""

import json
import os
import subprocess
import sys
from datetime import UTC, datetime
from pathlib import Path
from tempfile import TemporaryDirectory

SITE = Path(__file__).resolve().parent


def snapshot(home: str) -> dict:
    env = {**os.environ, "XDG_CONFIG_HOME": home, "XDG_CACHE_HOME": home}

    def cli(*args: str) -> dict:
        output = subprocess.check_output(
            [sys.executable, "-m", "which_llm_today", "--json", *args], env=env
        )
        report = json.loads(output)
        if report["demo"] or report["warnings"]:
            raise ValueError("Expected an unmodified public report")
        return report

    first = cli("sync")
    if first["version"] != 2:
        raise ValueError("Review source labels before publishing a new report format")
    feeds = {s["key"]: s for s in first["sources"]}
    studies = ("terminal", "web", "migration")
    required = ("arena", "live", "cost", *studies)
    for key in required:
        feed = feeds[key]
        if feed["error"] or not feed["last"] or not feed["enabled"]:
            raise ValueError(f"No usable {key} data. Keeping the previous publication.")

    def comparison(workload: str) -> dict:
        cli("workload", workload)
        views = {}
        inputs = {}
        for key in first["views"]:
            report = cli("view", key)
            expected = (
                workload
                if workload in studies
                else ("combined" if "t" in key else "cost")
            )
            if report["workload"] != workload or report["taskSource"] != expected:
                raise ValueError(f"Unexpected benchmark for {key}")
            if report["view"] != key or not report["asOf"]:
                raise ValueError(f"Invalid view {key}")
            if (
                workload == "coding"
                and "c" in key
                and "cost" not in report["contributors"]
            ):
                raise ValueError(f"Missing Arena cost in {key}")
            for row, baseline in zip(report["models"], first["models"], strict=True):
                if row["name"] != baseline["name"]:
                    raise ValueError("Model order changed")
                for metric, field in (
                    ("q", "score"),
                    ("c", "cost"),
                    ("t", "relativeTime" if report["relative"] else "minutes"),
                ):
                    if metric in key:
                        identity = (row["name"], report["asOf"], metric)
                        if inputs.setdefault(identity, row[field]) != row[field]:
                            raise ValueError(f"{metric} changed in {key}")
            views[key] = {
                field: report[field]
                for field in (
                    "days",
                    "asOf",
                    "confidence",
                    "lead",
                    "stale",
                    "workload",
                    "unit",
                    "relative",
                    "close",
                )
            }
            views[key]["models"] = [
                {field: model[field] for field in ("name", "line", "value")}
                for model in report["models"]
            ]
        return views

    radar = feeds["radar"]
    astra = [row["name"] for row in first["models"]].index("GPT-6.3 Astra")
    return {
        "checked": datetime.fromtimestamp(first["checked"], UTC).isoformat(),
        "dates": {k: feeds[k]["last"] for k in required},
        "views": comparison("coding"),
        "studies": {name: comparison(name) for name in studies},
        "radar": {"days": radar["days"], "minutes": radar["lines"][astra]}
        if not radar["error"]
        else None,
    }


if __name__ == "__main__":
    with TemporaryDirectory() as directory:
        data = snapshot(directory)
    payload = json.dumps(data, allow_nan=False, separators=(",", ":"))
    (SITE / "data.json").write_text(payload + "\n")
    print(data["checked"], data["dates"])
