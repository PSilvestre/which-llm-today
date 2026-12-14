"""Portable, self-contained SVG chart. No web requests or Qt required."""

import itertools
from html import escape
from pathlib import Path

COLORS = ["#74e4cf", "#ffb879", "#c5a8ff", "#83c5ff", "#ff9fc7", "#d2dc84"]


def export(report: dict, filename: str) -> None:
    path = Path(filename)
    if path.suffix.lower() != ".svg":
        raise ValueError("choose a new .svg file")
    rows = report["models"]
    view = report["view"]
    days = report["days"]
    values = [v for m in rows for v in m["line"] if v is not None]
    if not values:
        raise ValueError("no chart measurements to export")
    low, high = min(values), max(values)
    margin = max((high - low) * 0.12, 0.1)
    low -= margin
    high += margin
    height = 530 + 32 * len(rows)
    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="1024" height="{height}" viewBox="0 0 1024 {height}">',
        '<rect width="100%" height="100%" rx="16" fill="#10191f"/>',
        '<g fill="#e7eef2" font-family="sans-serif">',
    ]

    def text(
        x: float, y: float, label: str, size: int = 15, color: str = "#becaca"
    ) -> None:
        parts.append(
            f'<text x="{x}" y="{y}" font-size="{size}" fill="{color}">{escape(label)}</text>'
        )

    def line(
        x: float, y: float, x2: float, y2: float, color: str, dashed: bool = False
    ) -> None:
        style = 'stroke-dasharray="5 6" opacity=".55"' if dashed else ""
        parts.append(
            f'<line x1="{x}" y1="{y}" x2="{x2}" y2="{y2}" stroke="{color}" stroke-width="2" {style}/>'
        )

    def at(i: int) -> float:
        return round(92 + 850 * i / (len(days) - 1), 2)

    def level(v: float) -> float:
        return round(344 - (v - low) * 238 / (high - low), 2)

    title = "Which LLM Today?   /   " + report["views"][view]
    if report["demo"]:
        title += "   ·   SIMULATED DATA"
    text(34, 44, title, 26, "#74e4cf")
    unit = {"c": "USD", "t": "minutes", "ct": "USD × minutes"}.get(view, "points")
    text(
        34,
        77,
        f"{days[0]} to {days[-1]} UTC    ·    {unit}    ·    {report['confidence']}    ·    dashed = missing data",
    )
    for i in range(5):
        v = low + (high - low) * i / 4
        y = level(v)
        text(24, y + 5, f"{v:.2f}", 13)
        line(92, y, 942, y, "#263338")
        j = round(i * (len(days) - 1) / 4)
        text(at(j) - 20, 376, days[j][5:], 14)
    for k, row in enumerate(rows):
        color = COLORS[k % len(COLORS)]
        points = [(i, v) for i, v in enumerate(row["line"]) if v is not None]
        if points:
            first, last = points[0], points[-1]
            line(at(0), level(first[1]), at(first[0]), level(first[1]), color, True)
            line(
                at(last[0]),
                level(last[1]),
                at(len(days) - 1),
                level(last[1]),
                color,
                True,
            )
            for (i, v), (j, w) in itertools.pairwise(points):
                line(at(i), level(v), at(j), level(w), color, j != i + 1)
            for i, v in points:
                parts.append(
                    f'<circle cx="{at(i)}" cy="{level(v)}" r="3" fill="{color}"/>'
                )
        value = row["value"]
        label = "—" if value is None else f"{value:.2f}"
        text(36, 412 + 32 * k, row["name"][:64] + "    " + label, 18, color)
    text(
        36,
        height - 84,
        "Which LLM Today?   ·   github.com/PSilvestre/which-llm-today-public",
    )
    if report["demo"]:
        text(36, height - 48, "Demonstration only. No published measurements.")
    else:
        credits = [
            s["url"]
            for s in report["sources"]
            if s["enabled"]
            and (
                (s["key"] in ("arena", "live") and "q" in view)
                or (s["key"] == "tasks" and view != "q")
            )
        ]
        parts.append("<metadata>" + escape(" ".join(credits)) + "</metadata>")
        if "q" in view:
            live = (
                " and ninjahawk/livenerf (MIT)"
                if any("livenerf" in url for url in credits)
                else ""
            )
            text(
                36,
                height - 59,
                f"Adapted from lmarena-ai/leaderboard-dataset (Arena, Max){live}.",
            )
        if view != "q":
            penalty = (
                f" · penalty {report['penalty']:g} pt/doubling" if "q" in view else ""
            )
            text(
                36,
                height - 37,
                f"cfahlgren1/oneshot-3d-bench · two Blender tasks, High · {report['taskDate']}{penalty}",
            )
        text(
            36,
            height - 15,
            "Hugging Face datasets · CC BY 4.0 · https://creativecommons.org/licenses/by/4.0/",
            13,
        )
    parts.append("</g></svg>")
    with path.open("x", encoding="utf-8") as out:
        out.write("\n".join(parts))
