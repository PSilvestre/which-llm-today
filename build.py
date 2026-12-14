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
    for key in ("arena", "live", "cost", "tasks"):
        feed = feeds[key]
        if feed["error"] or not feed["last"] or not feed["enabled"]:
            raise ValueError(f"No usable {key} data. Keeping the previous publication.")
    views = {}
    for key in first["views"]:
        # Arena omits duration. Views requiring time use one complete Blender study.
        workload = "creative" if "t" in key else "coding"
        cli("workload", workload)
        report = cli("view", key)
        if report["workload"] != workload or report["taskSource"] != (
            "tasks" if "t" in key else "cost"
        ):
            raise ValueError(f"Unexpected benchmark for {key}")
        if report["view"] != key or not report["asOf"]:
            raise ValueError(f"Invalid view {key}")
        views[key] = {
            field: report[field]
            for field in ("days", "asOf", "confidence", "lead", "stale", "workload")
        }
        views[key]["models"] = [
            {field: model[field] for field in ("name", "line", "value")}
            for model in report["models"]
        ]
    return {
        "checked": datetime.fromtimestamp(first["checked"], UTC).isoformat(),
        "dates": {k: feeds[k]["last"] for k in ("arena", "live", "cost", "tasks")},
        "views": views,
    }


if __name__ == "__main__":
    with TemporaryDirectory() as directory:
        data = snapshot(directory)
    payload = json.dumps(data, allow_nan=False, separators=(",", ":"))
    (SITE / "data.json").write_text(payload + "\n")
    print(data["checked"], data["dates"])
