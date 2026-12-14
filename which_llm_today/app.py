"""Storage, feed scheduling, and the shared command transaction."""

import csv
import fcntl
import json
import os
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, date, datetime
from pathlib import Path
from tempfile import NamedTemporaryFile

from .report import (
    DEFAULT,
    MAX_AGE,
    PENALTIES,
    VIEWS,
    WORKLOADS,
    backtest,
    build,
    forecast,
)
from .sources import SOURCES, STUDIES, Source, studies, valid_name, workload

CACHE = Path(os.getenv("XDG_CACHE_HOME", Path.home() / ".cache")) / "model-pulse"
CONFIG = Path(os.getenv("XDG_CONFIG_HOME", Path.home() / ".config")) / "model-pulse"
STATE = CACHE / "public-v3.json"
PREFS = CONFIG / "public.json"
VERSION = 3
AGENT = "which-llm-today/1.0 (+https://github.com/PSilvestre/which-llm-today)"
LIMIT = 16 * 1024 * 1024


def _load(path: Path, warnings: list[str]) -> dict:
    try:
        value = json.loads(path.read_text())
        if not isinstance(value, dict):
            raise TypeError
        return value
    except FileNotFoundError:
        return {}
    except (TypeError, ValueError, RecursionError):
        warnings.append(f"Invalid {path.name}. Using defaults.")
        return {}


def _write(path: Path, value: dict) -> None:
    with NamedTemporaryFile(dir=path.parent, mode="w", delete=False) as stream:
        tmp = Path(stream.name)
        try:
            json.dump(
                value,
                stream,
                ensure_ascii=False,
                separators=(",", ":"),
                allow_nan=False,
            )
            stream.flush()
            tmp.replace(path)
        finally:
            tmp.unlink(missing_ok=True)


def _preferences(warnings: list[str]) -> dict:
    raw = _load(PREFS, warnings)
    if not PREFS.exists():
        # Import only preferences from an older client, never its measurements.
        old = _load(CONFIG / "view.json", warnings)
        raw.update({k: old[k] for k in ("view", "penalty") if k in old})
        try:
            raw["models"] = json.loads((CONFIG / "models.json").read_text())
        except FileNotFoundError:
            pass
        except (ValueError, RecursionError):
            warnings.append("Invalid legacy watchlist.")
    names = raw.get("models", DEFAULT)
    view = raw.get("view", "q")
    mode = raw.get("workload", "coding")
    if not isinstance(mode, str) or mode not in WORKLOADS:
        warnings.append("Invalid workload. Using Coding.")
        mode = "coding"
    penalty = raw.get("penalty", 2)
    disabled = raw.get("disabled", [k for k, s in SOURCES.items() if not s.default])
    if (
        not isinstance(names, list)
        or not names
        or not all(map(valid_name, names))
        or len({n.casefold() for n in names}) != len(names)
    ):
        warnings.append("Invalid watchlist. Restored defaults.")
        names = DEFAULT
    if not isinstance(view, str) or view not in VIEWS:
        warnings.append("Invalid view. Using Quality.")
        view = "q"
    if type(penalty) not in (float, int) or penalty not in PENALTIES:
        warnings.append("Invalid penalty. Using 2.")
        penalty = 2
    if not isinstance(disabled, list) or not all(
        isinstance(k, str) and k in SOURCES for k in disabled
    ):
        warnings.append("Invalid source settings. Using defaults.")
        disabled = [k for k, s in SOURCES.items() if not s.default]
    return {
        "models": names.copy(),
        "workload": mode,
        "view": view,
        "penalty": penalty,
        "disabled": disabled,
    }


def _edit(prefs: dict, action: str, value: str | None) -> None:
    names = prefs["models"]
    if action == "reset":
        if value is not None:
            raise ValueError("reset takes no value")
        prefs["models"] = DEFAULT.copy()
        return
    if not value or not valid_name(value):
        raise ValueError(f"{action} needs a printable value of 1–100 characters")
    if action == "view":
        if value not in VIEWS:
            raise ValueError("choose a view from " + ", ".join(VIEWS))
        prefs["view"] = value
    elif action == "workload":
        if value not in WORKLOADS:
            raise ValueError("choose a workload from " + ", ".join(WORKLOADS))
        prefs["workload"] = value
    elif action == "penalty":
        if float(value) not in PENALTIES:
            raise ValueError("invalid penalty")
        prefs["penalty"] = float(value)
    elif action in ("enable", "disable"):
        if value not in SOURCES:
            raise ValueError("unknown source")
        disabled = set(prefs["disabled"])
        if action == "disable":
            disabled.add(value)
        else:
            disabled.discard(value)
        prefs["disabled"] = sorted(disabled)
    else:
        match = next((n for n in names if n.casefold() == value.casefold()), None)
        if action == "add":
            if not match:
                names.append(value)
        elif action == "remove":
            if not match or len(names) == 1:
                raise ValueError("choose a tracked model and keep at least one")
            names.remove(match)


def _entries(today: str, warnings: list[str]) -> dict:
    raw = _load(STATE, warnings)
    if raw.get("version") != VERSION or not isinstance(raw.get("entries"), dict):
        if raw:
            warnings.append("Ignoring incompatible cache.")
        return {}
    entries = {}
    for spec in SOURCES.values():
        for url in spec.endpoints:
            if url not in raw["entries"]:
                continue
            item = raw["entries"][url]
            try:
                if any(
                    type(item[k]) is not int or item[k] < 0
                    for k in ("checked", "failures", "retry")
                ):
                    raise ValueError
                if any(
                    not isinstance(item[k], str)
                    or not item[k].isascii()
                    or "\n" in item[k]
                    or "\r" in item[k]
                    for k in ("error", "etag", "modified")
                ):
                    raise ValueError
                for name, history in item["data"].items():
                    for day, point in history.items():
                        spec.check(name, day, point, today)
                entries[url] = item
            except (KeyError, TypeError, AttributeError, ValueError, OverflowError):
                warnings.append(f"Ignoring invalid {spec.label} cache.")
    return entries


def _fetch(spec: Source, url: str, previous: dict, today: str, now: int) -> dict:
    import requests

    headers = {"User-Agent": AGENT}
    if previous.get("etag"):
        headers["If-None-Match"] = previous["etag"]
    if previous.get("modified"):
        headers["If-Modified-Since"] = previous["modified"]
    entry = {"data": {}, "etag": "", "modified": ""}
    entry.update(previous)
    entry.update(checked=now, failures=0, error="", retry=0)
    retry = 0
    try:
        with requests.Session() as session:
            session.trust_env = False
            with session.get(
                url, headers=headers, stream=True, timeout=(5, 14)
            ) as response:
                if response.status_code == 304 and entry["data"]:
                    return entry
                wait = response.headers.get("Retry-After", "")
                if wait.isdigit() and len(wait) <= 8:
                    retry = int(wait)
                response.raise_for_status()
                body = bytearray()
                for part in response.iter_content(65536):
                    body.extend(part)
                    if len(body) > LIMIT:
                        raise ValueError("Feed too large")
                data = spec.read(bytes(body), today)
                if spec.rolling:
                    for name, history in entry["data"].items():
                        combined = history | data.get(name, {})
                        data[name] = {d: combined[d] for d in sorted(combined)[-120:]}
                entry.update(
                    data=data,
                    etag=response.headers.get("ETag", ""),
                    modified=response.headers.get("Last-Modified", ""),
                )
                return entry
    except requests.HTTPError as exc:
        error = f"HTTP {exc.response.status_code}"
    except requests.RequestException:
        error = "Network error"
    except (
        ValueError,
        TypeError,
        KeyError,
        AttributeError,
        IndexError,
        OverflowError,
        RuntimeError,
        ImportError,
        csv.Error,
    ):
        error = "Unexpected feed format"
    failures = min(previous.get("failures", 0) + 1, 8)
    entry.update(
        failures=failures,
        error=error,
        retry=now + max(retry, spec.minimum, min(21600, 300 * 2 ** (failures - 1))),
    )
    return entry


def _refresh(today: str, force: bool, disabled: list[str], warnings: list[str]) -> None:
    with (CACHE / "sync.lock").open("a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return
        entries = _entries(today, warnings)
        due = []
        now = int(time.time())
        for key, spec in SOURCES.items():
            if key in disabled:
                continue
            for url in spec.endpoints:
                item = entries.get(url, {})
                interval = (
                    spec.minimum if force or item.get("error") else spec.hours * 3600
                )
                if not item or now >= max(
                    item.get("retry", 0), item.get("checked", 0) + interval
                ):
                    due.append((spec, url, item))
        if not due:
            return
        with ThreadPoolExecutor(max_workers=4) as pool:
            jobs = {
                url: pool.submit(_fetch, spec, url, item, today, now)
                for spec, url, item in due
            }
            for url, job in jobs.items():
                entries[url] = job.result()
        _write(STATE, {"version": VERSION, "entries": entries})


def _snapshot(today: str, prefs: dict, warnings: list[str]) -> dict:
    entries = _entries(today, warnings)
    data = {}
    status = {}
    benchmarks = studies(today)
    for key, spec in SOURCES.items():
        active = key not in prefs["disabled"]
        items = [entries.get(url, {}) for url in spec.endpoints] if active else []
        errors = {i["error"] for i in items if i.get("error")}
        points = {}
        for item in items:
            for name, history in item.get("data", {}).items():
                if name in points:
                    errors.add("Duplicate model across feeds")
                    points[name] = {}
                else:
                    points[name] = history
        if active:
            if key == "arena":
                category = "code" if prefs["workload"] == "coding" else "overall"
                points = {
                    n: {d: item[category] for d, item in h.items() if category in item}
                    for n, h in points.items()
                }
            elif key in benchmarks:
                points = benchmarks[key]
            elif key in ("duration", "local"):
                filename = (
                    "public-terminal.csv" if key == "local" else "public-duration.csv"
                )
                try:
                    points = spec.read((CONFIG / filename).read_bytes(), today)
                except FileNotFoundError:
                    pass
                except (ValueError, KeyError, TypeError, OSError, csv.Error):
                    errors.add("Invalid local reference")
            data[key] = workload() if key == "tasks" else points
        status[key] = {
            "enabled": active,
            "error": ", ".join(sorted(errors)),
            "checked": max((i.get("checked", 0) for i in items), default=0),
        }
    return {
        "data": data,
        "status": status,
        "warnings": list(dict.fromkeys(warnings)),
        "checked": max(i["checked"] for i in status.values()),
    }


def execute(action: str, value: str | None = None, *, demo: bool = False) -> dict:
    """Return a consistent snapshot. Only sync and refresh may contact publishers."""
    edits = {
        "workload",
        "add",
        "remove",
        "view",
        "penalty",
        "enable",
        "disable",
        "reset",
    }
    if action not in edits and (
        action not in {"show", "sync", "refresh", "backtest", "predictions"}
        or value is not None
    ):
        raise ValueError("invalid command or unexpected value")
    if demo:
        prefs = {
            "view": "q",
            "models": DEFAULT.copy(),
            "workload": "coding",
            "penalty": 2,
            "disabled": ["margin"],
        }
        if action in edits:
            _edit(prefs, action, value)
        return _demo_report(action, prefs)
    CACHE.mkdir(parents=True, exist_ok=True)
    CONFIG.mkdir(parents=True, exist_ok=True)
    today = datetime.now(UTC).date()
    warnings = []
    if action in ("sync", "refresh") and not os.environ.get("WLT_DEMO_TRAY"):
        _refresh(
            today.isoformat(),
            action == "refresh",
            _preferences(warnings)["disabled"],
            warnings,
        )
    with (CONFIG / "public.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        prefs = _preferences(warnings)
        if action in edits:
            _edit(prefs, action, value)
            if warnings and PREFS.exists():
                PREFS.replace(CONFIG / "public.invalid.json")
            _write(PREFS, prefs)
        if os.environ.get("WLT_DEMO_TRAY"):
            return _demo_report(action, prefs)
        state = _snapshot(today.isoformat(), prefs, warnings)
        return _report(action, prefs, state, today)


def _demo_report(action: str, prefs: dict) -> dict:
    from .demo import TODAY, sample

    state = sample(prefs["workload"])
    state["status"] = {}
    for key in prefs["disabled"]:
        state["data"].pop(key, None)
        state["status"][key] = {"enabled": False, "error": "", "checked": 0}
    return _report(action, prefs, state, TODAY)


def _journal(
    prefs: dict, report: dict, state: dict, today: date, save: bool
) -> list[dict]:
    """Append observations under the preferences lock. Never rewrite a recorded pick."""
    path = CONFIG / "public-predictions.json"
    warnings: list[str] = []
    log = _load(path, warnings)
    entries = log.get("entries", [])
    fields = {
        "cohort",
        "forecast",
        "recorded",
        "asOf",
        "view",
        "penalty",
        "lead",
        "evidence",
    }
    if (
        warnings
        or not isinstance(entries, list)
        or any(
            not isinstance(e, dict)
            or not fields <= e.keys()
            or not all(
                isinstance(e[k], str)
                for k in ("recorded", "asOf", "view", "lead", "evidence")
            )
            for e in entries
        )
    ):
        report["warnings"].append("Invalid prediction log. Recording paused.")
        return []
    mode = prefs["workload"]
    cohort = {
        "models": prefs["models"],
        "workload": mode,
        "live": "live" not in prefs["disabled"],
    }
    matching = [r for r in entries if r.get("cohort") == cohort]
    if save and (report["lead"] or report["qualityDate"]):
        day = report["qualityDate"]
        f = None
        if (
            mode not in STUDIES
            and day
            and (today - date.fromisoformat(day)).days <= MAX_AGE
        ):
            f = forecast(state["data"], prefs["models"], day)
        row = {
            "recorded": today.isoformat(),
            "cohort": cohort,
            "forecast": f,
            **{
                k: report[k]
                for k in (
                    "view",
                    "penalty",
                    "asOf",
                    "lead",
                    "gap",
                    "confidence",
                    "why",
                    "evidence",
                    "taskSource",
                    "taskDate",
                )
            },
            "values": {m["name"]: m["value"] for m in report["models"]},
        }
        if not matching or matching[-1] != row:
            entries.append(row)
            matching.append(row)
            _write(path, {"entries": entries})
    return matching


def _report(action: str, prefs: dict, state: dict, today: date) -> dict:
    mode = prefs["workload"]
    report = build(state, prefs["models"], today, prefs["view"], prefs["penalty"], mode)
    saved = []
    if not report["demo"] and action != "show":
        saved = _journal(
            prefs, report, state, today, action not in ("predictions", "backtest")
        )
    if action == "predictions":
        report["predictions"] = saved
    if action == "backtest":
        if mode in STUDIES:
            raise ValueError("Fixed studies have no next-release backtest")
        try:
            report["backtest"] = backtest(
                state["data"],
                prefs["models"],
                today.isoformat(),
                saved=saved,
                workload=mode,
            )
        except (KeyError, TypeError, ValueError, AttributeError, IndexError):
            if not saved:
                raise
            report["warnings"].append(
                "Invalid prediction log. Showing reconstructed results only."
            )
            report["backtest"] = backtest(
                state["data"], prefs["models"], today.isoformat(), workload=mode
            )
    return report
