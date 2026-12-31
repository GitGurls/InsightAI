from typing import Literal

from pydantic import BaseModel

from .client import Unavailable
from .prompts import CHART


class Choice(BaseModel):
    kind: Literal[
        "line",
        "bar",
        "horizontal",
        "donut",
        "pie",
        "area",
        "scatter",
        "heatmap",
        "histogram",
        "box",
        "waterfall",
        "treemap",
        "kpi",
    ]


def recommend(ai, columns, rows, requested=""):
    if len(columns) == 1 and len(rows) == 1:
        return "kpi"
    if requested:
        return requested
    if ai and ai.enabled:
        try:
            return ai.ask(CHART, dict(columns=columns, groups=len(rows)), Choice).kind
        except Unavailable:
            pass
    return "line" if columns[0].lower() in ("month", "date", "period", "year", "day") else "horizontal"
