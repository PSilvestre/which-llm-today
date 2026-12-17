"""Deterministic simulated measurements. No external data, network or user settings."""

import math
import random
from datetime import date

from .report import DEFAULT, calendar

TODAY = date(2026, 12, 14)


def sample(workload: str = "coding") -> dict:
    data = {
        key: {} for key in ("arena", "live", "tokrate", "tasks", "cost", "duration")
    }
    noise = random.Random(24)
    for i, name in enumerate(DEFAULT):
        for source in data.values():
            source[name] = {}
        for j, day in enumerate(calendar(TODAY, 46)):
            wave = math.sin(j / 3 + i * 2.4)
            wobble = math.cos(j * 1.46 + i * 4) + noise.uniform(-1.4, 1.4)
            q = (1400, 1370, 1395, 1330)[i] + 18 * wave + 3 * wobble
            data["arena"][name][day] = {
                "value": q,
                "low": q - 10,
                "high": q + 10,
                "sessions": 1500,
                "config": "Simulated · Max",
            }
            if name.startswith("Claude "):
                data["live"][name][day] = {
                    "value": 78 + 3 * wave + wobble,
                    "config": "Simulated run",
                }
            data["tokrate"][name][day] = {
                "value": (91, 101, 45, 76)[i] + 8 * wave + 2 * wobble,
                "config": "Simulated",
            }
            if j not in (25, 26, 37):
                data["tasks"][name][day] = {
                    "value": (24, 10, 6, 8)[i] * (1 + 0.12 * wave + 0.02 * wobble),
                    "minutes": (40, 23, 13, 16)[i] + 2 * wave + wobble,
                    "config": "Simulated · High",
                }
    data["radar"] = {
        "GPT-6.3 Astra": {
            day: {
                "value": 6 + i,
                "config": "Simulated · High",
                "efforts": {
                    "Medium": {"score": 120, "minutes": 3},
                    "High": {"score": 125 + i, "minutes": 6 + i},
                    "XHigh": {"score": 132, "minutes": 10},
                },
            }
            for i, day in enumerate(calendar(TODAY, 3))
        }
    }
    for name, history in data["tasks"].items():
        data["cost"][name] = {
            day: {"value": p["value"], "config": "Simulated · Max"}
            for day, p in history.items()
        }
        data["duration"][name] = {
            day: {"value": p["minutes"], "config": "Simulated · Max"}
            for day, p in history.items()
        }
    if workload in ("terminal", "web", "migration"):
        key = workload
        data[key] = {
            n: {
                TODAY.isoformat(): {
                    "value": h[TODAY.isoformat()]["minutes"],
                    "usd": h[TODAY.isoformat()]["value"],
                    "score": 80 - i,
                    "config": "Simulated",
                }
            }
            for i, (n, h) in enumerate(data["tasks"].items())
        }
    return {"data": data, "demo": True}
