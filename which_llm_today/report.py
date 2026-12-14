"""Score dated observations. All diagnostics replay the same daily calculation."""

import itertools
from datetime import date, timedelta
from math import log2
from statistics import mean

from .sources import EDITION, SOURCES

DEFAULT = ["Claude Fable 5.2", "Claude Opus 5.5", "GPT-6.3 Astra"]
VIEWS = {
    "q": "Quality",
    "c": "Cost",
    "t": "Time",
    "qc": "Quality + cost",
    "qt": "Quality + time",
    "ct": "Cost + time",
    "qct": "All three",
}
PENALTIES = [0.125, 0.25, 0.5, 1, 2, 4, 8]
WINDOW = 30
MAX_AGE = 14
WEIGHT = SOURCES["live"].weight


def calendar(end: date, count: int) -> list[str]:
    return [(end - timedelta(days=n)).isoformat() for n in reversed(range(count))]


def change(history: dict, day: str) -> float | None:
    """Only use the continuous run under the most recent known configuration."""
    recent, earlier = [], []
    config = None
    for i, d in enumerate(reversed(calendar(date.fromisoformat(day), 17))):
        point = history.get(d)
        if not point:
            continue
        if config is None:
            if i > 1:
                return None
            config = point["config"]
        if config != point["config"]:
            break
        (recent if i < 3 else earlier).append(point["value"])
    if len(recent) < 2 or len(earlier) < 5:
        return None
    return max(-10, min(10, mean(recent) - mean(earlier)))


def evaluate(
    view: str, penalty: float, score: float | None, task: dict
) -> float | None:
    cost = task.get("value") if "c" in view else 1
    minutes = task.get("minutes") if "t" in view else 1
    if not cost or not minutes or min(cost, minutes) <= 0:
        return None
    if "q" not in view:
        return round(cost * minutes, 8)
    if score is None:
        return None
    if "c" in view:
        score -= penalty * log2(cost / 10)
    if "t" in view:
        score -= penalty * log2(minutes / 20)
    return round(score, 2)


def _latest(history: dict, end: str) -> str:
    return max((d for d in history if d <= end), default="")


def _sample(data: dict, name: str, day: str) -> dict:
    arena = data.get("arena", {}).get(name, {}).get(day, {})
    tasks = data.get("tasks", {}).get(name, {})
    # Only the fixed workload is a reference for subsequent quality releases.
    task_day = day if day in tasks else ""
    if tasks.keys() == {EDITION} and day >= EDITION:
        task_day = EDITION
    task = tasks.get(task_day, {})
    delta = change(data.get("live", {}).get(name, {}), day) if arena else None
    base = round(arena["value"] / 10, 3) if arena else None
    parts = {} if delta is None else {"live": round(delta * WEIGHT, 3)}
    return {
        "base": base,
        "delta": delta,
        "parts": parts,
        "score": round(base + sum(parts.values()), 2) if arena else None,
        "task": task,
        "taskDate": task_day,
        "interval": [round(arena[k] / 10, 3) for k in ("low", "high")]
        if arena
        else None,
        "sessions": arena.get("sessions"),
        "config": arena.get("config", ""),
    }


def _rank(
    rows: list[dict], view: str, penalty: float, weight: float = WEIGHT
) -> list[dict]:
    scores = []
    for row in rows:
        quality = row["base"]
        if quality is not None:
            quality = round(quality + round((row["delta"] or 0) * weight, 3), 2)
        value = evaluate(view, penalty, quality, row["task"])
        if value is not None:
            scores.append({"name": row["name"], "value": value})
    return sorted(scores, key=lambda item: item["value"], reverse="q" in view)


def _source(key: str, state: dict, names: list[str], today: date) -> dict:
    spec = SOURCES[key]
    data = state["data"].get(key, {})
    series = [data.get(n, {}) for n in names]
    dates = [_latest(h, today.isoformat()) for h in series]
    last = max(dates, default="")
    end = date.fromisoformat(last) if last else today
    axis = calendar(end, WINDOW)
    rows = [h.get(d, {}) for h, d in zip(series, dates)]
    return dict(
        key=key,
        label=spec.label,
        role=spec.role,
        credit=spec.credit,
        url=spec.url,
        unit=spec.unit,
        note=spec.note,
        weight=spec.weight,
        last=last,
        days=axis,
        dates=dates,
        lines=[[h.get(d, {}).get("value") for d in axis] for h in series],
        values=[p.get("value") for p in rows],
        configs=[p.get("config", "") for p in rows],
        ages=[(today - date.fromisoformat(d)).days if d else None for d in dates],
        **state.get("status", {}).get(
            key, {"enabled": True, "error": "", "checked": 0}
        ),
    )


def backtest(data: dict, names: list[str], end: str) -> dict:
    """Walk forward one release at a time. Score only consecutive comparable cohorts."""
    arena = data.get("arena", {})
    days = sorted({d for history in arena.values() for d in history if d <= end})
    played = []
    for d, target in itertools.pairwise(days):
        entries = [
            dict(name=n, **_sample(data, n, d)) for n in names if d in arena.get(n, {})
        ]
        if len(entries) < 2 or any(target not in arena[e["name"]] for e in entries):
            continue
        actual = max(entries, key=lambda row: arena[row["name"]][target]["value"])[
            "name"
        ]
        played.append(
            {
                "day": d,
                "target": target,
                "actual": actual,
                "pick": _rank(entries, "q", 2)[0]["name"],
                "base": _rank(entries, "q", 2, 0)[0]["name"],
                "candidates": [e["name"] for e in entries],
            }
        )
    return {
        "comparisons": len(played),
        "hits": sum(r["actual"] == r["pick"] for r in played),
        "baselineHits": sum(r["actual"] == r["base"] for r in played),
        "changes": sum(r["pick"] != r["base"] for r in played),
        "trials": played,
    }


def build(
    state: dict, names: list[str], today: date, view: str = "q", penalty: float = 2
) -> dict:
    data = state["data"]
    higher = "q" in view
    day = today.isoformat()
    # Always compare one publisher edition. A missing model is unranked for this release.
    reference = "arena" if higher else "tasks"
    asof = max((_latest(h, day) for h in data.get(reference, {}).values()), default="")
    stale = bool(higher and asof and (today - date.fromisoformat(asof)).days > MAX_AGE)
    end = today if higher or not asof else date.fromisoformat(asof)
    days = calendar(end, WINDOW)
    models = []

    def point(name: str, d: str) -> float | None:
        if d not in data.get(reference, {}).get(name, {}):
            return None
        item = _sample(data, name, d)
        return evaluate(view, penalty, item["score"], item["task"])

    for name in names:
        line = [point(name, d) for d in days]
        current = _sample(data, name, asof or day)
        if stale:
            current.update(
                score=None,
                base=None,
                delta=None,
                parts={},
                interval=None,
                sessions=None,
            )
        value = evaluate(view, penalty, current["score"], current["task"])
        task = current["task"]
        models.append(
            dict(
                **current,
                name=name,
                line=line,
                value=value,
                observed=asof if value is not None else "",
                cost=task.get("value"),
                minutes=task.get("minutes"),
                corroborated=bool(current["parts"]),
            )
        )
    ranked = _rank(models, view, penalty)
    lead = ranked[0]["name"] if ranked else ""
    winner = next((m for m in models if m["name"] == lead), None)
    gap = None
    close = False
    overlap = False
    if len(ranked) > 1:
        best, second = [m["value"] for m in ranked[:2]]
        gap = round(best - second if higher else 100 * (1 - best / second), 2)
        close = gap <= (2 if higher else 5)
        if higher:
            floor = winner["interval"][0] + best - winner["base"]
            overlap = any(
                m["interval"][1] + m["value"] - m["base"] >= floor
                for m in models
                if m["value"] is not None and m is not winner
            )
    tests = {}
    if higher and ranked:
        for w in (0, WEIGHT / 2, WEIGHT, WEIGHT * 1.5):
            tests[f"drift {w:.0%}"] = _rank(models, view, penalty, w)[0]["name"]
        if view != "q":
            for p in (penalty / 2, penalty * 2):
                tests[f"penalty {p:g}"] = _rank(models, view, p)[0]["name"]
    sensitive = any(n != lead for n in tests.values())
    if not lead:
        confidence = "Unavailable"
        why = (
            "Latest Arena release is over 14 days old."
            if stale
            else "No eligible measurements. Check sources and dates."
        )
    else:
        if len(ranked) < 2:
            confidence = "One eligible model"
        elif not higher:
            confidence = "Two tasks only"
        elif overlap:
            confidence = "Intervals overlap"
        elif sensitive:
            confidence = "Weight sensitive"
        elif view != "q":
            confidence = "Two-task trade-off"
        else:
            confidence = "Separated intervals"
        if higher:
            delta = sum(winner["parts"].values())
            why = f"Arena {winner['base']:.2f} · " + (
                f"LiveNerf {delta:+.2f}" if winner["parts"] else "no drift adjustment"
            )
            if view != "q":
                why += f" · trade-off {winner['value'] - winner['score']:+.2f}"
        else:
            why = {
                "c": "Lowest API-equivalent cost",
                "t": "Shortest mean wall time",
                "ct": "Lowest cost × time",
            }[view] + " on two Blender tasks."
    sources = [_source(k, state, names, today) for k in SOURCES]
    catalog = sorted(
        set(names) | set(DEFAULT) | {n for src in data.values() for n in src}
    )
    return {
        "version": 2,
        "checked": state.get("checked", 0),
        "demo": state.get("demo", False),
        "warnings": state.get("warnings", []),
        "view": view,
        "views": VIEWS,
        "penalty": penalty,
        "penalties": PENALTIES,
        "close": close or overlap,
        "confidence": confidence,
        "why": why,
        "sensitivity": tests,
        "sensitive": sensitive,
        "days": days,
        "models": models,
        "lead": lead,
        "gap": gap,
        "ranked": len(ranked),
        "sources": sources,
        "catalog": catalog,
        "asOf": asof,
        "stale": stale,
        "taskDate": max((m["taskDate"] for m in models), default=""),
    }
