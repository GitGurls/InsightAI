from django.http import HttpResponse
from django.shortcuts import get_object_or_404

from apps.analyst.models import Message
from apps.common import api, dataset
from apps.dashboards.service import render_board
from services.analysis.anomaly_detection import scan
from services.database.duckdb_engine import reader

from .export import FORMATS


def download(item):
    build, content_type = FORMATS[item.format]
    return HttpResponse(
        build(item),
        content_type=content_type,
        headers={
            "Content-Disposition": f'attachment; filename="InsightAI-{item.pk}.{item.format}"',
            "Cache-Control": "private, no-store",
        },
    )


@api("GET")
def export(request, pk, mid, fmt):
    ds = dataset(request, pk)
    if fmt not in FORMATS:
        raise ValueError("Unsupported file type.")
    if mid:
        msg = get_object_or_404(Message, conversation__dataset=ds, role="assistant", pk=mid)
        result = msg.insight.result
        title = msg.context["question"][:155]
    else:
        board = get_object_or_404(ds.dashboards, pk=request.GET.get("board"))
        result = render_board(ds, board, board.filters)
        result["blocks"] = [b for b in result["blocks"] if not b.get("error")]
        title = board.name
    if not result["blocks"]:
        raise ValueError("No results to export.")
    if (
        fmt != "csv"
        and "revenue" in ds.profile["roles"]
        and not any("anomalies" in b["title"] for b in result["blocks"])
    ):
        with reader(ds) as db:
            try:
                result["blocks"].append(
                    scan(
                        ds,
                        db,
                        result["filters"],
                        "daily" if "date" in ds.profile["roles"] else "transactions",
                    )
                )
            except ValueError:
                pass
    item = ds.reports.create(title=title, format=fmt, snapshot=result)
    try:
        return download(item)
    except Exception:
        item.delete()
        raise


@api("GET", "POST")
def reports(request, pk, rid=None):
    qs = dataset(request, pk).reports
    if rid:
        item = get_object_or_404(qs, pk=rid)
        if request.method == "POST":
            item.delete()
            return {"ok": True}
        return download(item)
    return {"reports": list(qs.values("title", "id", "format", "created_at")[:150])}
