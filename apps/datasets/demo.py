import json
from uuid import uuid4

from django.conf import settings
from django.contrib.auth import login
from django.contrib.auth.models import User
from django.db import transaction
from django.shortcuts import redirect, render
from django.views.decorators.http import require_POST

from apps.accounts.models import UserProfile
from apps.common import workspace

from .models import Dataset, DatasetColumn


def landing(request, unavailable=False):
    path = settings.MEDIA_ROOT / "demo" / "preview.json"
    public = json.loads(path.read_text(encoding="utf8")) if path.is_file() else {}
    return render(request, "landing.html", {"preview": public, "unavailable": unavailable})


@require_POST
@transaction.atomic
def demo(request):
    source = Dataset.objects.filter(
        source="demo", workspace__owner__username="__insight_demo_source__", state="ready"
    ).first()
    if not source or not source.path.exists():
        return landing(request, True)
    if not request.user.is_authenticated:
        user = User.objects.create_user("guest_" + uuid4().hex, first_name="Demo")
        UserProfile.objects.create(user=user, guest=True)
        login(request, user)
        request.session.set_expiry(86400)
        ws = workspace(request)
        ws.name = "Demo workspace"
        ws.save()
    ws = workspace(request)
    ds, created = ws.datasets.get_or_create(
        source="demo", defaults={"name": source.name, "profile": source.profile, "state": "ready"}
    )
    if created:
        DatasetColumn.objects.bulk_create(
            [
                DatasetColumn(dataset=ds, name=k, stats=v, kind=v["kind"])
                for k, v in source.profile["columns"].items()
            ]
        )
    target = "analyst" if request.POST.get("analyst") else "overview"
    if request.POST.get("view") in ["reports", "anomalies"]:
        target = request.POST["view"]
    return redirect(f"/app/?data={ds.pk}#{target}")
