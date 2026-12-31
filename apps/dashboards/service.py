from django.db import transaction

from apps.analytics.metrics import local
from services.analysis.root_cause import comparison_plans
from services.database.duckdb_engine import reader
from services.database.query import Plan, execute
from services.gemini.client import Analyst
from services.gemini.insight_generator import explain
from services.visualization.chart_builder import block

from .models import DashboardWidget

OPTIONS = {
    "revenue": "net revenue",
    "orders": "total orders",
    "customers": "unique customers",
    "aov": "average order value",
    "trend": "monthly revenue",
    "regions": "top 6 countries by revenue",
    "products": "top 8 products by revenue",
    "growth": "growth",
    "records": "count rows",
}


def available(ds):
    result = []
    for k, q in OPTIONS.items():
        if k == "growth":
            try:
                next(comparison_plans(ds, {}, "growth"))
            except ValueError:
                continue
        else:
            try:
                if not local(ds, q, {}):
                    continue
            except ValueError:
                continue
        result.append(k)
    if "revenue" in result:
        result.remove("records")
    return result


@transaction.atomic
def create_board(ds, name):
    board, created = ds.dashboards.get_or_create(name=name)
    if created:
        DashboardWidget.objects.bulk_create(
            [
                DashboardWidget(dashboard=board, kind=key, position=i)
                for i, key in enumerate(available(ds))
            ]
        )
    return board


def calculate(ds, db, key, filters, widget=None):
    if key == "pin":
        stored = widget.message.insight.result["blocks"][widget.block_index]
        if "plan" not in stored:
            from services.analysis.anomaly_detection import scan

            result = scan(ds, db, filters, stored.get("detector", "daily"))
            result["chart"] = widget.chart or result["chart"]
            return result
        if stored.get("periods") or stored["title"].startswith("Change by "):
            from services.analysis.root_cause import investigate

            blocks = investigate(ds, db, widget.message.context["question"].lower(), filters, None)
            result = blocks[widget.block_index]
            result["chart"] = widget.chart or result["chart"]
            return result
        plan = Plan(**stored["plan"])
    elif key == "growth":
        plan = next(comparison_plans(ds, filters, "growth"))
    else:
        plan = local(ds, OPTIONS[key], filters)
    df, query = execute(ds, db, plan, filters)
    if key == "growth":
        if not df.iloc[0].prior_lines or not df.iloc[0].current_lines:
            raise ValueError("Missing comparison period.")
        plan.title = "Revenue growth"
        df = df[["growth_pct", "prior_net", "current_net"]]
    b = block(plan, df, query)
    if widget and widget.chart:
        b["chart"] = widget.chart
    return b


def render_board(ds, board, filters, use_ai=False):
    blocks = []
    with reader(ds) as db:
        for w in board.widgets.select_related("message__insight"):
            try:
                b = calculate(ds, db, w.kind, filters, w)
                blocks.append(dict(b, widget=w.pk, key=w.kind))
            except ValueError as e:
                blocks.append(dict(widget=w.pk, key=w.kind, error=str(e)))
    ai = Analyst(ds.workspace.owner_id)
    cards = [b for b in blocks if b.get("chart") == "kpi" and b.get("claims")]
    summary = " · ".join(b["summary"] for b in cards[:4])
    if ai.enabled and use_ai and cards:
        _, action = explain(ai, [b["title"] for b in cards], [[b["rows"][0][0] for b in cards]])
        if ai.tokens:
            summary += ". " + action
    return dict(
        id=board.pk,
        name=board.name,
        source=ds.name,
        filters=filters,
        blocks=blocks,
        summary=summary,
        tokens=ai.tokens,
        choices=available(ds),
        boards=list(ds.dashboards.order_by("pk").values("id", "name")),
    )
