from typing import Literal

from pydantic import BaseModel

from .client import Unavailable
from .prompts import INSIGHT


class Guidance(BaseModel):
    focus: int
    investigation: Literal["mix", "seasonality", "quality", "margin", "concentration"]


ACTIONS = {
    "mix": "Compare product and regional mix before changing pricing.",
    "quality": "Review the source records for returns, duplicates and missing values.",
    "margin": "Compare sales with fulfillment costs before allocating more budget.",
    "seasonality": "Compare the same period a year earlier to check for seasonality.",
    "concentration": "Check dependence on the leading groups and review alternatives.",
}


def explain(ai, cols, rows):
    # Only numeric aggregates, no group keys, literal filters or raw transaction rows.
    sample = [
        {
            str(i): x
            for i, x in enumerate(row)
            if isinstance(x, (int, float))
            and (i or len(cols) == 1)
            and not any(
                word in cols[i].lower()
                for word in ("customer_id", "phone", "order_id", "invoice", "card", "name")
            )
        }
        for row in rows[:12]
    ]
    if ai and ai.enabled and any(sample):
        try:
            advice = ai.ask(INSIGHT, dict(measures=cols[1:] or cols, observations=sample), Guidance)
            return max(0, min(advice.focus, len(sample) - 1)), ACTIONS[advice.investigation]
        except Unavailable:
            pass
    return 0, ACTIONS["quality" if len(rows) < 2 else "concentration"]
