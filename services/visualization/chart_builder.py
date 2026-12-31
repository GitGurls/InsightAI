import json
from dataclasses import asdict

from services.analysis.evidence_validator import fmt, verify
from services.gemini.chart_recommender import recommend
from services.gemini.insight_generator import explain


def block(plan, frame, query, ai=None, **extra):
    cols = list(frame.columns)
    rows = json.loads(frame.to_json(orient="values", date_format="iso", double_precision=10))
    rows = [
        [x[:10] if isinstance(x, str) and x.endswith("T00:00:00.000") else x for x in r] for r in rows
    ]
    kind = recommend(ai, cols, rows, plan.chart)
    i, action = explain(ai, cols, rows)
    claims = []
    if rows:
        for j, x in enumerate(rows[i]):
            if isinstance(x, (int, float)) and (
                j or len(cols) == 1 or isinstance(rows[i][1], str) or kind == "kpi"
            ):
                claims.append(dict(row=i, col=j, value=x))
    label = str(rows[i][0]) if rows and len(cols) > 1 and isinstance(rows[i][0], str) else ""
    summary = ", ".join(f"{cols[c['col']].replace('_', ' ')} **{fmt(c['value'])}**" for c in claims[:5])
    if label and summary:
        summary = f"{label} · " + summary
    if cols[0] == "period" and len(cols) > 1 and len(rows) > 1:
        values = [(index, r[1]) for index, r in enumerate(rows) if isinstance(r[1], (int, float))]
        if values:
            top = max(values, key=lambda v: v[1])
            low = min(values, key=lambda v: v[1])
            claims = [dict(row=index, col=1, value=value) for index, value in [top, low]]
            metric = cols[1].replace("_", " ").capitalize()
            summary = f"{metric} peaked at **{fmt(top[1])}** in the period starting {rows[top[0]][0]}. The lowest was **{fmt(low[1])}** starting {rows[low[0]][0]}."
            action = (
                "Review seasonality and partial periods before interpreting the high and low points."
            )
    elif (
        len(rows) > 1
        and cols[0] in ["region", "customer", "product"]
        and not plan.ai
        and len(cols) == 2
        and cols[1] != "change"
        and claims
    ):
        summary = (
            f"{label} ranks first for {cols[1].replace('_', ' ')} at **{fmt(claims[0]['value'])}**."
        )
    if kind in ("donut", "pie", "treemap") and any(
        len(r) > 1 and isinstance(r[1], (int, float)) and r[1] < 0 for r in rows
    ):
        kind = "horizontal"
    verify(rows, claims)
    out = dict(
        plan=asdict(plan),
        title=plan.title,
        columns=cols,
        rows=rows,
        chart=kind,
        query=query,
        method=plan.method,
        claims=claims,
        summary=summary or ("See the supporting records." if rows else "No matching records."),
        action=action,
        limitation="Only the selected source and filters are represented. Associations do not establish causes.",
    )
    return {**out, **extra}
