"""Terminal presentation and the versioned JSON interface used by both widgets."""

import argparse
import json
import os
import sys
from collections.abc import Sequence
from tempfile import TemporaryDirectory

from .app import execute
from .report import PENALTIES, VIEWS

COMMANDS = {
    "sync": "Check due feeds and show the recommendation (default)",
    "show": "Read the cached comparison without network access",
    "refresh": "Request a refresh of all feeds",
    "sources": "List measurements, weights and refresh errors",
    "history": "Show daily results for the current view or a SOURCE key",
    "models": "List the watchlist and available model names",
    "add": "Track an exact MODEL name",
    "remove": "Stop tracking MODEL",
    "reset": "Restore the initial three models",
    "view": "Select a VIEW for the terminal and both widgets",
    "penalty": "Set POINTS deducted for each doubling of cost or time",
    "enable": "Enable SOURCE locally (MarginLab is for noncommercial use)",
    "disable": "Stop fetching SOURCE and exclude its observations",
    "why": "Inspect source intervals, coverage and sensitivity",
    "backtest": "Replay the quality pick against subsequent Arena releases",
    "export": "Save the cached graph as a new FILE.svg",
    "tray": "Start the optional Linux system tray widget",
}


def table(rows: list[list[str]]) -> str:
    widths = [max(map(len, column)) for column in zip(*rows, strict=True)]
    return "\n".join(
        "  ".join(
            [
                row[0].ljust(widths[0]),
                *(x.rjust(n) for x, n in zip(row[1:], widths[1:])),
            ]
        ).rstrip()
        for row in rows
    )


def number(value: float | None, unit: str = "") -> str:
    if value is None:
        return "—"
    text = f"{value:.4f}" if 0 < value < 0.1 else f"{value:.2f}"
    return "$" + text if unit == "$" else text + unit


def render(report: dict, command: str, value: str | None) -> str:
    models = report["models"]
    names = [m["name"] for m in models]
    view = report["view"]
    label = report["views"][view]
    if command == "models":
        return "\n".join(("* " if n in names else "  ") + n for n in report["catalog"])
    if command == "backtest":
        b = report["backtest"]
        return (
            f"Next Arena release · {b['comparisons']} comparisons · {b['hits']} correct · "
            f"baseline {b['baselineHits']} · {b['changes']} changed picks\n"
            + table(
                [["Pick date", "Test date", "Pick", "Next leader", "Models"]]
                + [
                    [
                        t["day"],
                        t["target"],
                        t["pick"],
                        t["actual"],
                        str(len(t["candidates"])),
                    ]
                    for t in b["trials"]
                ]
            )
            + "\nOnly models present on the pick date count. Releases may share sessions."
        )
    if command == "why":
        rows = [
            ["Model", "Arena interval ÷ 10", "Sessions", "LiveNerf Δ", "3D edition"]
        ]
        for m in models:
            interval = m["interval"]
            rows.append(
                [
                    m["name"],
                    "–".join(map(number, interval)) if interval else "—",
                    str(m["sessions"] or "—"),
                    number(m["parts"].get("live")),
                    m["taskDate"] or "—",
                ]
            )
        return (
            report["why"]
            + "\n"
            + report["confidence"]
            + "\n"
            + table(rows)
            + "\n"
            + "\n".join(f"{k}  →  {v}" for k, v in report["sensitivity"].items())
        )
    if command == "sources":
        rows = [["Source", "Role", "Model", "Date", "Age", "Reading", "Setup"]]
        for f in report["sources"]:
            for name, d, age, v, config in zip(
                names, f["dates"], f["ages"], f["values"], f["configs"]
            ):
                status = "disabled" if not f["enabled"] else f["error"] or ""
                rows.append(
                    [
                        f["key"],
                        f["role"] + (f" ×{f['weight']:g}" if f["weight"] else ""),
                        name,
                        d or "—",
                        str(age) + "d" if age is not None else "—",
                        number(v, " " + f["unit"]),
                        status or config[:32] or "—",
                    ]
                )
        return table(rows)
    if command == "history":
        days, lines = report["days"], [m["line"] for m in models]
        if view == "q":
            label = "Quality (points)"
        if value:
            source = next((s for s in report["sources"] if s["key"] == value), None)
            if not source:
                raise ValueError("unknown source, see 'which-llm-today sources'")
            label = f"{source['label']} ({source['unit']})"
            days, lines = source["days"], source["lines"]
        rows = [["UTC date", *names]]
        for day, *points in zip(days, *lines, strict=True):
            rows.append([day, *map(number, points)])
        return label + "\n" + table(rows)
    pick = report["lead"] or "No current pick"
    title = f"{label} · {pick}" + (" ≈ close call" if report["close"] else "")
    rows = [["Model", "Quality", "USD/3D", "Min/3D", "LiveNerf Δ", "Result"]]
    unit = {"c": "$", "t": " min", "ct": " USD·min"}.get(view, "")
    for m in models:
        rows.append(
            [
                m["name"],
                number(m["score"]),
                number(m["cost"]),
                number(m["minutes"]),
                number(m["parts"].get("live")),
                number(m["value"], unit),
            ]
        )
    failed = [s["label"] for s in report["sources"] if s["error"]]
    note = ""
    if not report["demo"] and not report["checked"] and "q" in view:
        note = "\nRun 'which-llm-today sync' to collect measurements."
    elif failed:
        note = "\nRefresh errors · " + ", ".join(failed)
    return (
        title
        + " · "
        + report["confidence"]
        + " · "
        + (report["asOf"] or "no date")
        + "\n"
        + table(rows)
        + "\n"
        + report["why"]
        + note
    )


def main(argv: Sequence[str] | None = None) -> int:
    help_text = "\n".join(f"  {k:10} {v}" for k, v in COMMANDS.items())
    parser = argparse.ArgumentParser(
        prog="which-llm-today",
        description="Compare LLM quality, cost and estimated time per task.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=f"Commands\n{help_text}\n\nViews\n  "
        + ", ".join(f"{k} = {v}" for k, v in VIEWS.items())
        + "\nPoints\n  "
        + ", ".join(map(str, PENALTIES)),
    )
    parser.add_argument(
        "command", choices=COMMANDS, default="sync", nargs="?", metavar="COMMAND"
    )
    parser.add_argument("value", nargs="?", metavar="VALUE")
    parser.add_argument(
        "--json", action="store_true", help="print the complete versioned report"
    )
    parser.add_argument(
        "--demo", action="store_true", help="use simulated measurements offline"
    )
    args = parser.parse_args(argv)
    command, value = args.command, args.value
    if command == "tray":
        if value or args.json:
            parser.error("tray takes no arguments")
        try:
            from .tray import run
        except ImportError as error:
            print(
                f"Cannot load the tray ({error}). Install 'which-llm-today[tray]'.",
                file=sys.stderr,
            )
            return 1
        if args.demo:
            with TemporaryDirectory() as tmp:
                os.environ.update(
                    XDG_CONFIG_HOME=tmp, XDG_CACHE_HOME=tmp, WLT_DEMO_TRAY="1"
                )
                return run()
        return run()
    try:
        if command == "export" and (not value or args.json):
            parser.error("export needs a FILE.svg and produces no JSON")
        read_only = command in {"sources", "history", "models", "why", "export"}
        report = execute(
            "show" if read_only else command,
            None if command in {"history", "export"} else value,
            demo=args.demo,
        )
        if (
            command == "history"
            and value
            and value not in {s["key"] for s in report["sources"]}
        ):
            parser.error("unknown source")
        if command == "export":
            from .export import export

            export(report, value)
            print(value)
        elif args.json:
            print(json.dumps(report, separators=(",", ":"), allow_nan=False))
        else:
            if report["demo"]:
                print("SIMULATED DATA")
            print(render(report, command, value))
            if not report["demo"] and command != "models":
                if command in ("history", "sources", "why"):
                    for source in report["sources"]:
                        if source["enabled"] and (not value or source["key"] == value):
                            print(source["credit"], source["url"])
                else:
                    print(
                        "Arena Max ÷ 10 · ninjahawk/LiveNerf · cfahlgren1/One-Shot 3D High "
                        f"({report['taskDate'] or 'unavailable'})"
                    )
                    print(
                        "Arena & One-Shot 3D · CC BY 4.0 · links in ‘which-llm-today sources’"
                    )
            for warning in report["warnings"]:
                print(warning, file=sys.stderr)
    except ValueError as exc:
        parser.error(str(exc))
    except OSError as exc:
        print(f"which-llm-today: {exc}", file=sys.stderr)
        return 1
    return 0
