"""Terminal presentation and the versioned JSON interface used by both widgets."""

import argparse
import json
import os
import sys
from collections.abc import Sequence
from tempfile import TemporaryDirectory

from .app import execute
from .report import PENALTIES, VIEWS
from .sources import RADAR_EFFORTS

COMMANDS = {
    "sync": "Check due feeds and show the recommendation (default)",
    "show": "Read the cached comparison without network access",
    "refresh": "Request a refresh of all feeds",
    "sources": "List measurements, weights and refresh errors",
    "history": "Show daily results for the current view or a SOURCE key",
    "models": "List the watchlist and available model names",
    "add": "Track an exact MODEL name",
    "remove": "Stop tracking MODEL",
    "reset": "Restore the default models",
    "workload": "Select coding, terminal, web, migration, general or creative",
    "predictions": "List locally recorded picks for this workload and watchlist",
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


def _radar_table(source: dict, names: list[str], *, latest: bool) -> str:
    def cell(result: dict | None) -> str:
        if result is None:
            return "—"
        return number(result["score"]) + " / " + number(result["minutes"])

    rows = [["UTC date", "Model", *RADAR_EFFORTS.values()]]
    for day in sorted(set(source["dates"])) if latest else source["days"]:
        for name, date, history in zip(
            names, source["dates"], source["efforts"], strict=True
        ):
            if day in history and (not latest or day == date):
                rows.append(
                    [
                        day,
                        name,
                        *(cell(history[day].get(e)) for e in RADAR_EFFORTS.values()),
                    ]
                )
    caption = "Codex Radar · score out of 150 / min per task"
    return (
        caption
        + "\n"
        + (table(rows) if len(rows) > 1 else "No observations for these models.")
    )


def render(report: dict, command: str, value: str | None) -> str:
    models = report["models"]
    names = [m["name"] for m in models]
    view = report["view"]
    label = report["views"][view]
    if command == "models":
        return "\n".join(("* " if n in names else "  ") + n for n in report["catalog"])
    if command == "predictions":
        return (
            table(
                [["Captured", "As of", "View", "Penalty", "Pick", "Evidence"]]
                + [
                    [
                        r["recorded"],
                        r["asOf"],
                        r["view"],
                        str(r["penalty"]),
                        r["lead"] or "No pick",
                        r["evidence"],
                    ]
                    for r in report["predictions"]
                ]
            )
            if report["predictions"]
            else "No recorded predictions for this workload and watchlist."
        )
    if command == "backtest":
        b = report["backtest"]
        blocks = [
            report["qualityLabel"]
            + f" · next-release quality · live multiplier {b['activeWeight']:.2f}"
        ]
        for label, section in (
            ("Historical replay", b),
            ("Recorded before the next release", b["prospective"]),
        ):
            blocks.append(
                f"{label} · {section['comparisons']} comparisons · {section['changes']} changed picks"
            )
            if section["comparisons"]:
                blocks.append(
                    table(
                        [["Live multiplier", "Hits", "Gap MAE", "Mean regret"]]
                        + [
                            [
                                w,
                                str(v["hits"]),
                                f"{v['gapMAE']:.4f}",
                                f"{v['regret']:.4f}",
                            ]
                            for w, v in section["weights"].items()
                        ]
                    )
                )
        blocks.append(
            table(
                [["Pick date", "Test date", "Pick", "Next leader", "Gap MAE", "Regret"]]
                + [
                    [
                        t["day"],
                        t["target"],
                        t["pick"],
                        t["actual"],
                        number(t["gapMAE"]),
                        number(t["regret"]),
                    ]
                    for t in b["trials"]
                ]
            )
        )
        blocks.append(
            "Eligible comparisons · "
            + ", ".join(f"{n} {v}" for n, v in b["coverage"].items())
        )
        blocks.append(
            "0.00 is Arena alone. Errors use ranking points. Releases may share sessions."
        )
        return "\n".join(blocks)
    if command == "why":
        if report["fixedStudy"]:
            return render(report, "show", None)
        rows = [
            [
                "Model",
                "Arena interval ÷ 10",
                "Sessions",
                "LiveNerf Δ",
                "Task date",
                "Releases",
            ]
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
                    str(m["releases"]),
                ]
            )
        return (
            report["evidence"]
            + "\n"
            + report["why"]
            + "\n"
            + report["confidence"]
            + "\n"
            + table(rows)
            + "\n"
            + "\n".join(f"{k}  →  {v}" for k, v in report["sensitivity"].items())
        )
    if command == "sources":
        rows = [["Source", "Role", "Model", "Date", "Age", "Reading", "Setup"]]
        radar = ""
        for f in report["sources"]:
            if f["key"] == "radar" and f["enabled"]:
                radar = "\n\n" + _radar_table(f, names, latest=True)
            for name, d, age, v, config, minutes in zip(
                names, f["dates"], f["ages"], f["values"], f["configs"], f["minutes"]
            ):
                status = "disabled" if not f["enabled"] else f["error"] or ""
                rows.append(
                    [
                        f["key"],
                        f["role"] + (f" ×{f['weight']:g}" if f["weight"] else ""),
                        name,
                        d or "—",
                        str(age) + "d" if age is not None else "—",
                        number(v, " " + f["unit"])
                        + (
                            " · " + number(minutes, " min")
                            if minutes is not None
                            else ""
                        ),
                        status or config or "—",
                    ]
                )
        return table(rows) + radar
    if command == "history":
        days, lines = report["days"], [m["line"] for m in models]
        label += " · " + report["unit"]
        if value:
            source = next((s for s in report["sources"] if s["key"] == value), None)
            if not source:
                raise ValueError("unknown source, see 'which-llm-today sources'")
            if value == "radar":
                return _radar_table(source, names, latest=False)
            label = f"{source['label']} ({source['unit']})"
            days, lines = source["days"], source["lines"]
        rows = [["UTC date", *names]]
        for day, *points in zip(days, *lines, strict=True):
            rows.append([day, *map(number, points)])
        return label + "\n" + table(rows)
    pick = report["lead"] or "No current pick"
    title = (
        report["workloads"][report["workload"]]
        + f" · {label} · {pick}"
        + (" ≈ close call" if report["close"] else "")
    )
    columns = []
    if "q" in view:
        columns.append(("Score %" if report["fixedStudy"] else "Arena ÷ 10", "base"))
        if report["workload"] == "coding":
            columns.append(("LiveNerf Δ", "live"))
    if "c" in view:
        columns.append(("USD/task", "cost"))
    if "t" in view:
        columns.append(
            ("Time ×", "relativeTime")
            if report["relative"]
            else ("Min/task", "minutes")
        )
    rows = [["Model", *(title for title, _ in columns), "Result"]]
    unit = {"c": "$", "t": " min", "ct": " USD·min"}.get(view, "")
    if report["relative"]:
        unit = {"t": "×", "ct": " USD×"}.get(view, "")
    if report["fixedStudy"] and view == "q":
        unit = "%"
    for m in models:
        values = {**m, **m["parts"]}
        rows.append(
            [
                m["name"],
                *(number(values.get(k)) for _, k in columns),
                number(m["value"], unit),
            ]
        )
    failed = [s["label"] for s in report["sources"] if s["error"]]
    note = ""
    if (
        not report["fixedStudy"]
        and not report["demo"]
        and not report["checked"]
        and "q" in view
    ):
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
        + "\n"
        + report["evidence"]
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
                if command in ("history", "sources", "why", "predictions"):
                    for source in report["sources"]:
                        if source["enabled"] and (not value or source["key"] == value):
                            print(source["credit"], source["url"])
                else:
                    keys = report["contributors"]
                    if command == "backtest":
                        keys = ["arena", "live"]
                    credits = list(
                        dict.fromkeys(
                            s["credit"]
                            for s in report["sources"]
                            if s["enabled"] and s["key"] in keys
                        )
                    )
                    print(" · ".join(credits) + " · links in ‘which-llm-today sources’")
            for warning in report["warnings"]:
                print(warning, file=sys.stderr)
    except ValueError as exc:
        parser.error(str(exc))
    except OSError as exc:
        print(f"which-llm-today: {exc}", file=sys.stderr)
        return 1
    return 0
