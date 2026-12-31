from django.db import transaction
from django.shortcuts import get_object_or_404

from apps.analyst.models import Message
from apps.common import api, dataset, guest

from .models import DashboardWidget
from .service import available, create_board, render_board


@api("POST")
def boards(request, pk):
    ds = dataset(request, pk)
    p = request.payload
    action = p.get("action")
    board = (
        get_object_or_404(ds.dashboards, pk=p["board"])
        if p.get("board")
        else create_board(ds, "Overview")
    )
    if action == "create":
        board = create_board(ds, p["name"].strip()[:100] or "Untitled")
    if action == "list":
        return dict(boards=list(ds.dashboards.values("id", "name")))
    if action == "pin":
        msg = get_object_or_404(Message, conversation__dataset=ds, role="assistant", pk=p["message"])
        index = int(p.get("index", 0))
        if not 0 <= index < len(msg.insight.result["blocks"]):
            raise ValueError("Unknown chart.")
        DashboardWidget.objects.create(
            dashboard=board,
            kind="pin",
            position=board.widgets.count(),
            message=msg,
            block_index=index,
            chart=p["chart"][:20],
        )
        return {"ok": True}
    if action == "add" and p["kind"] in available(ds):
        board.widgets.create(kind=p["kind"], position=board.widgets.count())
    if action == "remove":
        get_object_or_404(board.widgets, pk=p["widget"]).delete()
    if action == "layout":
        with transaction.atomic():
            order = p["order"]
            if sorted(order) != sorted(board.widgets.values_list("pk", flat=True)):
                raise ValueError("Layout changed. Reload first.")
            for i, w in enumerate(order):
                board.widgets.filter(pk=w).update(position=i)
        return {"ok": True}
    filters = p.get("filters", board.filters)
    if action == "filter":
        board.filters = filters
        board.save(update_fields=["filters"])
    return render_board(ds, board, filters, not guest(request.user) and action == "summary")
