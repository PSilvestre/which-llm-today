"""Publisher contracts. Only one series per model, source and publication day."""

import csv
import io
import json
import math
import re
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from tempfile import NamedTemporaryFile

Row = tuple[str, str, dict]
Series = dict[str, dict[str, dict]]
ARENA = "https://huggingface.co/datasets/lmarena-ai/leaderboard-dataset"
LIVE = "https://github.com/ninjahawk/livenerf"
RAW = "https://raw.githubusercontent.com/ninjahawk/livenerf/main/results/"
TASK = "https://huggingface.co/datasets/cfahlgren1/oneshot-3d-bench/tree/6ed20f3b4b569dfb4c8ff760eed72a8c8479c64c"
TERMINAL = "https://www.vals.ai/benchmarks/terminal-bench-4-1"
EDITION = "2026-12-11"


def valid_name(name: str) -> bool:
    return (
        isinstance(name, str)
        and name.isprintable()
        and 0 < len(name) <= 100
        and name.strip() == name
    )


@dataclass(frozen=True)
class Source:
    label: str
    url: str
    credit: str
    unit: str
    role: str
    note: str
    endpoints: tuple[str, ...]
    parse: Callable[[bytes], Iterable[Row]]
    hours: int = 6
    minimum: int = 60
    maximum: int = 100
    weight: float = 0
    default: bool = True
    rolling: bool = False

    def check(self, name: str, day: str, point: dict, today: str) -> None:
        if (
            not valid_name(name)
            or date.fromisoformat(day).isoformat() != day
            or day > today
        ):
            raise ValueError("Invalid model or date")

        def number(key: str) -> float:
            n = point[key]
            if type(n) not in (int, float) or not math.isfinite(n):
                raise ValueError("Invalid measurement")
            return n

        if self.role == "Quality" and "value" not in point:
            if not point or not point.keys() <= {"code", "overall"}:
                raise ValueError("Invalid Arena category")
            for measurement in point.values():
                if "value" not in measurement:
                    raise ValueError("Missing quality")
                self.check(name, day, measurement, today)
            return
        if self.role in ("Cost", "Duration") and number("value") <= 0:
            raise ValueError("Invalid task data")
        if not 0 <= number("value") <= self.maximum or not valid_name(point["config"]):
            raise ValueError("Invalid scale or configuration")
        if self.role == "Quality" and (
            not 0 < number("low") <= point["value"] <= number("high")
            or type(point["sessions"]) is not int
            or point["sessions"] < 1
        ):
            raise ValueError("Invalid Arena interval")
        if self.role == "Workload" and (number("minutes") <= 0 or point["value"] <= 0):
            raise ValueError("Invalid task data")

    def read(self, payload: bytes, today: str) -> Series:
        data: Series = {}
        for name, day, point in self.parse(payload):
            self.check(name, day, point, today)
            history = data.setdefault(name, {})
            if day in history:
                raise ValueError("Ambiguous duplicate model and date")
            history[day] = point
        if not data:
            raise ValueError("No usable observations")
        return data


def _parquet(payload: bytes, query: str) -> list[tuple]:
    import duckdb

    try:
        with (
            NamedTemporaryFile(suffix=".parquet") as f,
            duckdb.connect(config={"threads": 1}) as db,
        ):
            f.write(payload)
            f.flush()
            return db.execute(query, [f.name]).fetchall()
    except duckdb.Error as exc:
        raise ValueError("Unreadable Arena snapshot") from exc


def _arena_model(label: str) -> tuple[str, str] | None:
    model, _, suffix = label.rpartition(" (")
    effort = "xHigh" if model == "Gemini 4 Neon" else "Max"
    return (model, effort) if suffix == effort + ")" else None


def arena(payload: bytes) -> Iterable[Row]:
    rows = _parquet(
        payload,
        """
        SELECT model_name, leaderboard_publish_date, category, index_score,
               index_score_ci_lower, index_score_ci_upper, session_count
        FROM read_parquet(?)
        WHERE category IN ('overall','code')
        AND index_score IS NOT NULL
    """,
    )
    grouped: dict[tuple[str, str], dict] = {}
    for label, day, category, value, low, high, n in rows:
        if not (selected := _arena_model(label)):
            continue
        name, effort = selected
        entry = grouped.setdefault((name, str(day)), {})
        if category in entry:
            raise ValueError("Duplicate Arena category")
        entry[category] = {
            "value": float(value),
            "low": float(low),
            "high": float(high),
            "sessions": n,
            "config": f"Arena · {category} · {effort}",
        }
    for (name, day), categories in grouped.items():
        yield name, day, categories


def arena_cost(payload: bytes) -> Iterable[Row]:
    rows = _parquet(
        payload,
        """
        SELECT model_name, leaderboard_publish_date, cost_per_task_p50
        FROM read_parquet(?)
        WHERE category='overall'
        AND cost_per_task_p50 IS NOT NULL
    """,
    )
    for label, day, cost in rows:
        if not (selected := _arena_model(label)):
            continue
        name, effort = selected
        yield (
            name,
            str(day),
            {
                "value": float(cost),
                "config": f"Arena · overall · {effort} · P50",
            },
        )


def terminal(payload: bytes) -> Iterable[Row]:
    for row in csv.DictReader(io.StringIO(payload.decode("utf-8-sig"))):
        yield (
            row["model"],
            row["date"],
            {
                "value": float(row["usd"]),
                "minutes": float(row["seconds"]) / 60,
                "config": "Terminal-Bench 4.1 · Mini-SWE-agent · effort unverified",
            },
        )


def duration(payload: bytes) -> Iterable[Row]:
    for row in csv.DictReader(io.StringIO(payload.decode("utf-8-sig"))):
        yield (
            row["model"],
            row["date"],
            {
                "value": float(row["minutes"]),
                "config": "Arena · overall · Max · P50",
            },
        )


def live(payload: bytes) -> Iterable[Row]:
    for row in csv.DictReader(io.StringIO(payload.decode("utf-8-sig"))):
        if (
            row["arm"] not in ("bridge", "measured")
            or row["family"] != "all"
            or int(row["scored"]) < 70
        ):
            continue
        match = re.fullmatch(r"claudecode/claude-(\w+?)-(\d+)-(\d+)", row["model"])
        if not match or (
            row.get("served") and row["served"] != row["model"].split("/")[-1]
        ):
            continue
        version = row["cli_version"]
        harness = row.get("harness_hash") or row.get("harness_sha")
        if not version or not harness:
            continue
        name = f"Claude {match[1].title()} {match[2]}.{match[3]}"
        yield (
            name,
            row["date_utc"],
            {
                "value": round(100 * float(row["score"]), 4),
                "config": f"{version} · {row['arm']} · {harness}",
            },
        )


def tasks(payload: bytes) -> Iterable[Row]:
    for row in csv.DictReader(io.StringIO(payload.decode())):
        cost, minutes = [
            (float(row[f"aircraft_{key}"]) + float(row[f"train_{key}"])) / 2
            for key in ("usd", "min")
        ]
        yield (
            row["model"],
            EDITION,
            {
                "value": round(cost, 4),
                "minutes": minutes,
                "config": "One-Shot 3D · High",
            },
        )


def margin(payload: bytes) -> Iterable[Row]:
    feed = json.loads(payload)
    if feed["feed_version"] != 1 or feed["publisher"] != "MarginLab":
        raise ValueError("Unknown tracker")
    for row in feed["trackers"]:
        match = re.fullmatch(r"(.+?) \((high)\)", row["model"], re.IGNORECASE)
        if not match or not row["daily"]["graded"]:
            continue
        name = match[1]
        if row["id"] == "claude-code" and not name.startswith("Claude "):
            name = "Claude " + name
        yield (
            name,
            row["date"],
            {
                "value": 100 * row["daily"]["pass_rate"],
                "config": f"{row['name']} · High · {', '.join(row['cli_versions'])}",
            },
        )


def tokrate(text: bytes) -> Iterable[Row]:
    """Use the provider-specific model median once, without pooling client cohorts."""
    board = json.loads(text)
    if board["schemaVersion"] != 1 or board["window"] != "30d":
        raise ValueError("Unknown Tokrate board")
    for row in board["models"]:
        if row["provider"] == "openai" and row["clients"] == ["codex"]:
            match = re.fullmatch(r"gpt-(\d+(?:\.\d+)?)-([a-z]+)", row["model"])
            if not match:
                continue
            name = f"GPT-{match[1]} {match[2].title()}"
        elif row["provider"] == "anthropic" and row["clients"] == ["claude-code"]:
            match = re.fullmatch(r"claude-([a-z]+)-(\d+)-(\d+)", row["model"])
            if not match:
                continue
            name = f"Claude {match[1].title()} {match[2]}.{match[3]}"
        else:
            continue
        for bucket in row["history"]:
            speed = bucket["medianResponseSpeed"]
            if speed is not None:
                # The 30-day board uses rolling 24h buckets, labelled by start.
                start = datetime.fromisoformat(bucket["at"]).astimezone(UTC)
                day = (start + timedelta(hours=12)).date()
                yield (
                    name,
                    day.isoformat(),
                    {
                        "value": speed,
                        "config": f"{row['provider']} · {row['clients'][0]} · mixed effort",
                    },
                )


SOURCES = {
    "arena": Source(
        "Agent Arena",
        ARENA,
        "Arena · CC BY 4.0",
        "index",
        "Quality",
        "Max effort except Gemini 4 Neon at xHigh. Intervals and sessions come from Arena. Each release counts once.",
        (ARENA + "/resolve/main/agent_capability/full-00000-of-00001.parquet",),
        arena,
        maximum=5000,
    ),
    "live": Source(
        "LiveNerf",
        LIVE,
        "ninjahawk · LiveNerf",
        "%",
        "Change",
        "Claude Code · measured or bridge arm, ≥70 scored. A new CLI or harness resets the comparison.",
        (RAW + "daily.csv", RAW + "fable52_bridge.csv"),
        live,
        weight=0.24,
    ),
    "tasks": Source(
        "One-Shot 3D",
        TASK,
        "cfahlgren1 · CC BY 4.0",
        "USD",
        "Workload",
        "Fixed 11 Dec 2026 edition. Mean API cost and minutes over two Blender tasks at High effort. See Overview for minutes.",
        (),
        tasks,
        maximum=500,
    ),
    "tokrate": Source(
        "Tokrate",
        "https://tokrate.dev/codex?window=30d",
        "Tokrate",
        "tok/s",
        "Speed",
        "Contributor medians in Codex and Claude Code, mixed effort. Includes first-token wait, excludes tools. No ranking impact.",
        ("https://tokrate.dev/api/public/v1/board?window=30d",),
        tokrate,
        maximum=10000,
    ),
    "cost": Source(
        "Arena cost",
        ARENA,
        "Arena · CC BY 4.0",
        "USD",
        "Cost",
        "Median cost per task across all workloads. Neon uses xHigh, others Max. No quality vote.",
        (ARENA + "/resolve/main/agent/full-00000-of-00001.parquet",),
        arena_cost,
        maximum=10000,
    ),
    "terminal": Source(
        "Terminal-Bench",
        TERMINAL,
        "Vals AI · Terminal-Bench 4.1",
        "USD",
        "Workload",
        "Local reference · 66 tasks × 3 attempts. Mini-SWE-agent, effort unverified. Select Time in Coding for durations.",
        (),
        terminal,
        maximum=10000,
    ),
    "duration": Source(
        "Arena time",
        "https://arena.ai/leaderboard/agent",
        "Arena · Agent leaderboard",
        "min",
        "Duration",
        "Local reference · median minutes per task at Max. Missing duration stays unavailable.",
        (),
        duration,
        maximum=10000,
    ),
    "margin": Source(
        "MarginLab",
        "https://marginlab.ai/",
        "Source: MarginLab (marginlab.ai)",
        "%",
        "Context",
        "Optional noncommercial feed. High effort, SWE-Bench Pro. No ranking impact. See marginlab.ai/license/.",
        ("https://marginlab.ai/status.json",),
        margin,
        minimum=3600,
        default=False,
        rolling=True,
    ),
}


def workload() -> Series:
    return SOURCES["tasks"].read(
        Path(__file__).with_name("workload.csv").read_bytes(), EDITION
    )
