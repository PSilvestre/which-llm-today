"""Score dated observations. All diagnostics replay the same daily calculation."""

import itertools
from datetime import date, timedelta
from math import log2
from statistics import mean

from .sources import SOURCES

DEFAULT = ["Claude Fable 5.2", "Claude Opus 5.5", "GPT-6.3 Astra", "Gemini 4 Neon"]
VIEWS = {
    "q": "Quality",
    "c": "Cost",
    "t": "Time",
    "qc": "Quality + cost",
    "qt": "Quality + time",
    "ct": "Cost + time",
    "qct": "All three",
}
WORKLOADS = {"coding": "Coding", "general": "General", "creative": "Creative"}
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


def _comparison(data: dict, workload: str, view: str) -> tuple[str, str]:
    if workload == "creative":
        return "tasks", "Blender · 2 tasks · High"
    if (
        workload == "coding"
        and data.get("terminal")
        and ("t" in view or ("c" in view and not data.get("cost")))
    ):
        return "terminal", "Terminal-Bench 4.1 · effort unverified"
    if "t" in view:
        return "duration", "Arena overall · Max · median"
    return "cost", "Arena overall · Max · median"


def _task(data: dict, source: str, name: str, day: str) -> tuple[str, dict]:
    history = data.get(source, {}).get(name, {})
    if source in ("tasks", "terminal"):
        # A dated study is a fixed reference from publication onwards. A new
        # edition replaces the whole cohort, even if it drops a model.
        d = max((_latest(h, day) for h in data.get(source, {}).values()), default="")
        return (d, history[d]) if d in history else ("", {})
    if source == "duration":
        point = history.get(day, {})
        cost = data.get("cost", {}).get(name, {}).get(day, {})
        return (
            day if point else "",
            {"minutes": point.get("value"), "value": cost.get("value")},
        )
    return (day, history[day]) if day in history else ("", {})


def _sample(data: dict, name: str, day: str, source: str = "cost") -> dict:
    arena = data.get("arena", {}).get(name, {}).get(day, {})
    task_day, task = _task(data, source, name, day)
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
        minutes=[p.get("minutes") for p in rows],
        configs=[p.get("config", "") for p in rows],
        ages=[(today - date.fromisoformat(d)).days if d else None for d in dates],
        **state.get("status", {}).get(
            key, {"enabled": True, "error": "", "checked": 0}
        ),
    )


WEIGHTS = (0.0, WEIGHT / 2, WEIGHT, WEIGHT * 1.5)


def forecast(data: dict, names: list[str], day: str) -> dict:
    """Freeze the quality inputs and all candidate predictions before scoring."""
    rows = [
        dict(name=n, **_sample(data, n, day))
        for n in names
        if day in data.get("arena", {}).get(n, {})
    ]
    return {
        "day": day,
        "actual": {
            r["name"]: data["arena"][r["name"]][day]["value"] / 10 for r in rows
        },
        "predicted": {
            f"{weight:.2f}": {
                r["name"]: r["value"] for r in _rank(rows, "q", 2, weight)
            }
            for weight in WEIGHTS
        },
    }


def _errors(scores: dict, actual: dict) -> dict:
    pick = max(scores, key=scores.get)
    gaps = [
        abs((scores[i] - scores[j]) - (actual[i] - actual[j]))
        for i, j in itertools.combinations(scores, 2)
    ]
    regret = max(actual[n] for n in scores) - actual[pick]
    return {"pick": pick, "hit": regret == 0, "regret": regret, "gapMAE": mean(gaps)}


def _evaluate_pairs(pairs: list[tuple[dict, dict]], weight: float) -> dict:
    trials = []
    for before, after in pairs:
        candidates = list(before["actual"])
        truth = after["actual"]
        if len(candidates) < 2 or not all(n in truth for n in candidates):
            continue
        results = {
            k: _errors(scores, truth) for k, scores in before["predicted"].items()
        }
        selected = results[f"{weight:.2f}"]
        trials.append(
            {
                "day": before["day"],
                "target": after["day"],
                "candidates": candidates,
                "actual": max(candidates, key=truth.get),
                "base": results["0.00"]["pick"],
                "weights": results,
                **selected,
            }
        )

    def summary(key: str) -> dict:
        values = [t["weights"][key] for t in trials]
        return {
            "hits": sum(v["hit"] for v in values),
            "gapMAE": round(mean(v["gapMAE"] for v in values), 4) if values else None,
            "regret": round(mean(v["regret"] for v in values), 4) if values else None,
        }

    weights = {f"{w:.2f}": summary(f"{w:.2f}") for w in WEIGHTS}
    return {
        "comparisons": len(trials),
        **weights[f"{weight:.2f}"],
        "baselineHits": weights["0.00"]["hits"],
        "weights": weights,
        "changes": sum(t["pick"] != t["base"] for t in trials),
        "trials": trials,
    }


def _dates(data: dict, end: str) -> list[str]:
    return sorted({d for h in data.get("arena", {}).values() for d in h if d <= end})


def backtest(
    data: dict,
    names: list[str],
    end: str,
    *,
    saved: list[dict] | None = None,
    workload: str = "coding",
) -> dict:
    """Separate reconstruction from validation of previously logged forecasts."""
    weight = WEIGHT if workload == "coding" else 0
    days = _dates(data, end)
    predictions = [forecast(data, names, d) for d in days]
    result = _evaluate_pairs(list(itertools.pairwise(predictions)), weight)
    frozen = {}
    for entry in saved or []:
        f = entry["forecast"]
        if f and f["day"] <= entry["recorded"] <= end:
            frozen.setdefault(f["day"], (entry["recorded"], f))
    pairs = []
    for d, t in itertools.pairwise(sorted(set(days) | set(frozen))):
        if d in frozen and t in frozen and frozen[d][0] < t:
            pairs.append((frozen[d][1], frozen[t][1]))
    result["prospective"] = _evaluate_pairs(pairs, weight)
    result["activeWeight"] = weight
    result["coverage"] = {
        n: sum(n in t["candidates"] for t in result["trials"]) for n in names
    }
    return result


def build(
    state: dict,
    names: list[str],
    today: date,
    view: str = "q",
    penalty: float = 2,
    workload: str = "coding",
) -> dict:
    raw = state["data"]
    data = raw if workload == "coding" else {**raw, "live": {}}
    source, task_label = _comparison(data, workload, view)
    quality_label = (
        "Arena Coding · Max" if workload == "coding" else "Arena Overall · Max"
    )
    if "Gemini 4 Neon" in names:
        quality_label += " (Neon xHigh)"
        if source == "cost":
            task_label += " (Neon xHigh)"
    if workload == "creative":
        quality_label += " proxy"
    higher = "q" in view
    day = today.isoformat()
    # Always compare one publisher edition. A missing model is unranked for this release.
    reference = "arena" if higher else source
    quality_date = max(_dates(data, day), default="")
    asof = (
        quality_date
        if higher
        else max(
            (_latest(h, day) for h in data.get(reference, {}).values()), default=""
        )
    )
    stale = bool(
        reference in ("arena", "cost")
        and asof
        and (today - date.fromisoformat(asof)).days > MAX_AGE
    )
    end = today if higher or not asof else date.fromisoformat(asof)
    days = calendar(end, WINDOW)
    models = []

    def point(name: str, d: str) -> float | None:
        if d not in data.get(reference, {}).get(name, {}):
            return None
        item = _sample(data, name, d, source)
        return evaluate(view, penalty, item["score"], item["task"])

    for name in names:
        line = [point(name, d) for d in days]
        current = _sample(data, name, asof or day, source)
        count = sum(d <= day for d in data.get("arena", {}).get(name, {}))
        current.update(releases=count, coldStart=count == 1)
        if stale:
            current.update(
                task={} if not higher else current["task"],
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
        for w in WEIGHTS if workload == "coding" else ():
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
            confidence = {
                "tasks": "Two tasks only",
                "terminal": "66 tasks × 3",
                "cost": "Median cost",
                "duration": "Arena median",
            }[source]
        elif overlap:
            confidence = "Intervals overlap"
        elif sensitive:
            confidence = "Weight sensitive"
        elif view != "q":
            confidence = "Trade-off"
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
            why = (
                {
                    "c": "Lowest API-equivalent cost",
                    "t": "Shortest median wall time"
                    if source == "duration"
                    else "Shortest reported wall time",
                    "ct": "Lowest cost × time",
                }[view]
                + " · "
                + task_label
            )
    if (
        not lead
        and not stale
        and "t" in view
        and source != "tasks"
        and not data.get(source)
    ):
        why = "No local duration reference. Select Creative for Blender times or see Method."
    sources = [_source(k, state, names, today) for k in SOURCES]
    used = set()
    if higher:
        used.add("arena")
        if workload == "coding":
            used.add("live")
    if view != "q":
        used.add(source)
        if source == "duration" and "c" in view:
            used.add("cost")
    if workload != "coding":
        next(s for s in sources if s["key"] == "live")["weight"] = 0
    task_date = max((m["taskDate"] for m in models), default="")
    evidence = []
    if higher:
        evidence.append(quality_label)
    if view != "q":
        evidence.append(task_label + " · " + (task_date or "unavailable"))
    cold = [m["name"] for m in models if m["coldStart"]]
    if higher and cold:
        why += "\nOnly one quality release · " + ", ".join(cold) + ". No trend yet."
    if higher and view != "q" and source in ("terminal", "tasks"):
        why += "\nQuality and task measurements use different settings."
    if (
        higher
        and "c" in view
        and workload == "coding"
        and source in ("cost", "duration")
    ):
        why += "\nCost covers all Arena workloads."

    catalog = sorted(
        set(names) | set(DEFAULT) | {n for src in data.values() for n in src}
    )
    return {
        "version": 2,
        "workload": workload,
        "workloads": WORKLOADS,
        "qualityLabel": quality_label,
        "qualityDate": quality_date,
        "contributors": [
            s["key"] for s in sources if s["enabled"] and s["key"] in used
        ],
        "taskSource": source,
        "taskLabel": task_label,
        "evidence": " · ".join(evidence),
        "coldStarts": cold,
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
        "taskDate": task_date,
    }
