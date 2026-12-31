import json
import logging
import time

from django.conf import settings
from django.contrib.auth.decorators import login_required
from django.core.cache import cache
from django.http import StreamingHttpResponse
from django.shortcuts import get_object_or_404, render

from apps.common import api, dataset, guest, workspace

from .models import AnalysisFeedback
from .pipeline import analyze


@login_required
def home(request):
    ws = workspace(request)
    sources = ws.datasets.all()
    ds = (
        dataset(request, request.GET["data"])
        if request.GET.get("data")
        else sources.filter(state="ready").first()
    )
    guest_mode = guest(request.user)
    return render(
        request,
        "app.html",
        dict(
            ws=ws,
            sources=sources,
            ds=ds,
            guest=guest_mode,
            ai=bool(settings.GEMINI_API_KEY and not guest_mode),
            profile=ds.profile if ds and ds.state == "ready" else {},
            history=ds.conversations.order_by("-updated_at")[:80] if ds else [],
        ),
    )


@api("POST")
def ask(request, pk):
    ds = dataset(request, pk)
    key = f"chat:{request.user.pk}:{int(time.time() / 60)}"
    cache.add(key, 0, timeout=65)
    if cache.incr(key) > 24:
        raise ValueError("Please wait a minute before sending more questions.")
    p = request.payload
    q = p["question"].strip()
    if not q or len(q) > 700:
        raise ValueError("Enter a question of up to 700 characters.")
    conv = (
        get_object_or_404(ds.conversations, pk=p["conversation"])
        if p.get("conversation")
        else ds.conversations.create(title=q[:160])
    )
    allowed = not guest(request.user)

    def stream():
        try:
            for event in analyze(ds, conv, q, p.get("filters", {}), allowed):
                if isinstance(event, dict):
                    for part in event["result"]["blocks"]:
                        yield json.dumps({"finding": part["summary"]}) + "\n"
                yield json.dumps({"progress": event} if isinstance(event, str) else event) + "\n"
        except ValueError as exc:
            yield json.dumps({"error": str(exc)[:250], "conversation": conv.pk}) + "\n"
        except Exception as exc:
            logging.getLogger("insight").error(
                json.dumps({"analysis": conv.pk, "failure": type(exc).__name__})
            )
            yield json.dumps({"error": "Analysis failed. Check your data and try again."}) + "\n"

    return StreamingHttpResponse(
        stream(),
        content_type="application/x-ndjson",
        headers={"X-Accel-Buffering": "no", "Cache-Control": "no-store"},
    )


@api("GET", "POST")
def history(request, pk, cid):
    conv = get_object_or_404(dataset(request, pk).conversations, pk=cid)
    if request.method == "POST":
        if request.payload.get("delete"):
            conv.delete()
        else:
            msg = get_object_or_404(conv.messages, pk=request.payload["id"], role="assistant")
            AnalysisFeedback.objects.update_or_create(
                message=msg, defaults={"useful": request.payload["useful"]}
            )
        return {"ok": True}
    return {
        "messages": [
            dict(
                text=m.text,
                role=m.role,
                id=m.pk,
                result=m.insight.result if m.role == "assistant" else None,
            )
            for m in conv.messages.select_related("insight").order_by("id")
        ]
    }
