"""Publisher contracts. Only one series per model, source and publication day."""

import csv
import io
import json
import math
import re
from collections import defaultdict
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from statistics import mean
from tempfile import NamedTemporaryFile

Row = tuple[str, str, dict]
Series = dict[str, dict[str, dict]]
ARENA = "https://huggingface.co/datasets/lmarena-ai/leaderboard-dataset"
LIVE = "https://github.com/ninjahawk/livenerf"
RAW = "https://raw.githubusercontent.com/ninjahawk/livenerf/main/results/"
TASK = "https://huggingface.co/datasets/cfahlgren1/oneshot-3d-bench/tree/6ed20f3b4b569dfb4c8ff760eed72a8c8479c64c"
TERMINAL = "https://www.vals.ai/benchmarks/terminal-bench-4-1"
EDITION = "2026-12-11"
RADAR_EFFORTS = {"medium": "Medium", "high": "High", "xhigh": "XHigh"}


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
        if self.parse is radar:
            efforts = point["efforts"]
            if not efforts or not efforts.keys() <= set(RADAR_EFFORTS.values()):
                raise ValueError("Invalid Radar efforts")
            for result in efforts.values():
                _radar_score(result["score"])
                minutes = result["minutes"]
                if type(minutes) not in (int, float) or not 0 < minutes <= self.maximum:
                    raise ValueError("Invalid Radar duration")
            high = efforts.get("High", {}).get("minutes")
            if point["value"] != high or not valid_name(point["config"]):
                raise ValueError("Invalid Radar reading")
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


STUDIES = {
    "terminal": ("Terminal-Bench 4.1", TERMINAL, "Mini-SWE-agent"),
    "web": (
        "Vibe Code 1.1.1",
        "https://www.vals.ai/benchmarks/vibe-code-v1-1-1",
        "OpenHands",
    ),
    "migration": (
        "Code Migration 1.1",
        "https://www.vals.ai/benchmarks/code-migration-v1-1",
        "Pi",
    ),
}


def studies(today: str) -> dict[str, Series]:
    data: dict[str, Series] = {k: {} for k in STUDIES}
    with Path(__file__).with_name("studies.csv").open() as stream:
        for row in csv.DictReader(stream):
            key, name, day = row["study"], row["model"], row["date"]
            if day > today:
                continue
            point = {
                "value": float(row["seconds"]) / 60,
                "usd": float(row["usd"]),
                "score": float(row["score"]),
                "config": STUDIES[key][2],
            }
            SOURCES[key].check(name, day, point, today)
            history = data[key].setdefault(name, {})
            if (
                day in history
                or not 0 < point["usd"] < 10000
                or not 0 <= point["score"] <= 100
            ):
                raise ValueError("Invalid benchmark edition")
            history[day] = point
    return data


def _radar_score(score: float) -> float:
    if type(score) not in (int, float) or not 0 <= score <= 150:
        raise ValueError("Invalid Radar score")
    return score


def radar(payload: bytes) -> Iterable[Row]:
    """Keep only complete four-task runs from the latest compatible protocol."""
    feed = json.loads(payload)
    if feed["schema"] != "intelligence-trends/1":
        raise ValueError("Unknown Codex Radar schema")
    batches = sorted(feed["batches"], key=lambda b: b["completed_at"], reverse=True)
    key = batches[0]["compatibility_key"]
    if not key:
        raise ValueError("Missing protocol identity")
    samples = defaultdict(lambda: defaultdict(list))
    seen = set()
    for batch in batches:
        if batch["compatibility_key"] != key:
            break
        if (
            batch["protocol"] != "codex-four-weighted-150-v2"
            or batch.get("score_max", 150) != 150
        ):
            raise ValueError("Unrecognized four-task protocol")
        for run in batch["points"]:
            effort = RADAR_EFFORTS.get(run["effort"])
            if not effort or run["score"] is None:
                continue
            intervals = run.get("task_intervals") or {}
            if set(intervals) != {"combined", "pelican", "pompeii", "candy"}:
                continue
            times = []
            for task in intervals.values():
                start, end = (
                    datetime.fromisoformat(task[k])
                    for k in ("started_at", "completed_at")
                )
                if start.tzinfo is None or end.tzinfo is None or end <= start:
                    raise ValueError("Invalid task interval")
                times.append((end.astimezone(UTC), (end - start).total_seconds() / 60))
            name = feed["models"][run["model"]]
            identity = (name, effort, tuple(sorted(times)))
            if identity in seen:
                continue
            seen.add(identity)
            day = max(times)[0].date().isoformat()
            samples[name, day][effort].append(
                (_radar_score(run["score"]), mean(minutes for _, minutes in times))
            )
    for (name, day), groups in samples.items():
        efforts = {
            effort: {
                "score": round(mean(score for score, _ in runs), 4),
                "minutes": round(mean(minutes for _, minutes in runs), 4),
            }
            for effort, runs in groups.items()
        }
        yield (
            name,
            day,
            {
                "value": efforts.get("High", {}).get("minutes"),
                "efforts": efforts,
                "config": f"High · 4 tasks/run · {key[:10]}",
            },
        )


def terminal(payload: bytes) -> Iterable[Row]:
    for row in csv.DictReader(io.StringIO(payload.decode("utf-8-sig"))):
        yield (
            row["model"],
            row["date"],
            {
                "value": float(row["seconds"]) / 60,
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
    **{
        key: Source(
            label,
            url,
            "Vals AI · " + label,
            "min",
            "Duration",
            f"Mean time per test · {harness}. Select this workload for its score and cost.",
            (),
            terminal,
            maximum=10000,
        )
        for key, (label, url, harness) in STUDIES.items()
    },
    "radar": Source(
        "Codex Radar",
        "https://codexradar.com/#intelligence-trends",
        "Codex Radar",
        "min",
        "Context",
        "Daily means · score out of 150 and minutes per task. Four tasks per run. No ranking impact.",
        ("https://codexradar.com/data/intelligence-trends.json",),
        radar,
        maximum=10000,
    ),
    "local": Source(
        "Local times",
        TERMINAL,
        "Local Terminal-Bench",
        "min",
        "Duration",
        "Override the Coding duration with public-terminal.csv. This leaves named studies unchanged.",
        (),
        terminal,
        maximum=10000,
        default=False,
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
