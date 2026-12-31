import json

from django import forms
from django.conf import settings
from django.db import transaction
from django.http import FileResponse

from apps.common import api, dataset, guest, workspace
from services.database.postgres_connector import encrypt

from .models import DatabaseConnection
from .tasks import inspect, prepare


class ConnectionForm(forms.Form):
    host = forms.CharField(max_length=160)
    port = forms.IntegerField(min_value=1, max_value=65535)
    dbname = forms.CharField(max_length=80)
    user = forms.CharField(max_length=80)
    password = forms.CharField(strip=False, max_length=500)
    schema = forms.CharField(max_length=80)
    table = forms.CharField(max_length=80)


@api("POST")
def upload(request):
    if guest(request.user):
        raise ValueError("Sign up to add your own business data.")
    p = request.payload
    ws = workspace(request)
    if "file" in request.FILES:
        file = request.FILES["file"]
        sheet = p.get("sheet", "")
        meta = inspect(file, sheet)
        if p.get("inspect"):
            return meta
        options = json.loads(p.get("options", "{}"))
        if any(
            k not in meta["columns"] or v not in ["date", "text", "number"] for k, v in options.items()
        ):
            raise ValueError("Invalid column settings.")
        ds = ws.datasets.create(
            original=file,
            source=file.name.split(".")[-1].lower(),
            sheet=sheet,
            options=options,
            name=(p.get("name") or file.name)[:140],
        )
    else:
        form = ConnectionForm(p)
        if not form.is_valid():
            raise ValueError("Complete the database fields.")
        with transaction.atomic():
            ds = ws.datasets.create(name=form.cleaned_data["table"], source="postgres")
            DatabaseConnection.objects.create(dataset=ds, encrypted=encrypt(form.cleaned_data))
    try:
        if settings.CELERY_TASK_ALWAYS_EAGER:
            prepare(str(ds.pk))
        else:
            prepare.delay(str(ds.pk))
    except Exception:
        ds.state = "failed"
        ds.error = "Processing unavailable. Check the worker."
        ds.save(update_fields=["state", "error"])
    return {"id": str(ds.pk)}


@api("GET", "POST")
def detail(request, pk):
    ds = dataset(request, pk, False)
    if request.method == "GET":
        if "download" in request.GET and ds.original:
            return FileResponse(ds.original.open("rb"), as_attachment=True)
        return dict(name=ds.name, state=ds.state, profile=ds.profile, error=ds.error)
    if request.payload.get("delete"):
        if ds.state in ["processing", "pending"]:
            raise ValueError("Wait for the import to finish.")
        path = ds.path
        ds.delete()
        if ds.source != "demo":
            path.unlink(missing_ok=True)
            ds.original.delete(save=False)
    else:
        ds.name = request.payload["name"].strip()[:140] or ds.name
        ds.save(update_fields=["name"])
    return {"ok": True}
