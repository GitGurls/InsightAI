import json
import logging
import zipfile
from pathlib import Path

import pandas as pd
from django.core.files.base import ContentFile
from django.db import transaction

from config.celery import app
from services.analysis.data_profiler import names, profile_frame
from services.database.duckdb_engine import build_database
from services.database.postgres_connector import snapshot

from .models import Dataset, DatasetColumn


def read_file(file, sheet="", preview=False):
    ext = Path(file.name).suffix.lower()
    n = 5 if preview else 1200001
    file.seek(0)
    if ext == ".csv":
        data = pd.read_csv(
            file, nrows=n, dtype=str, encoding="utf-8-sig", keep_default_na=False, na_values=[""]
        )
        return data, []
    if ext not in [".xlsx", ".xls"]:
        raise ValueError("Choose CSV, XLSX or XLS.")
    if ext == ".xlsx":
        with zipfile.ZipFile(file) as z:
            if sum(f.file_size for f in z.infolist()) > 300 * 1024**2:
                raise ValueError("Workbook expands beyond 300 MB.")
    file.seek(0)
    with pd.ExcelFile(file, engine="openpyxl" if ext == ".xlsx" else "xlrd") as book:
        sheets = book.sheet_names
        return book.parse(sheet or sheets[0], nrows=n), sheets


def inspect(file, sheet):
    if file.size > 50 * 1024**2:
        raise ValueError("Maximum file size is 50 MB.")
    try:
        frame, sheets = read_file(file, sheet, True)
    except Exception as exc:
        raise ValueError(
            "Unable to read file. Check worksheet, headers and CSV encoding (UTF-8)."
        ) from exc
    if len(frame.columns) > 150:
        raise ValueError("Maximum of 150 columns.")
    return dict(sheets=sheets, columns=dict(zip(names(frame.columns), map(str, frame.columns))))


def persist(ds, frame, demo=False):
    frame, profile = profile_frame(frame, ds.options, demo)
    build_database(ds.path, frame)
    with transaction.atomic():
        ds.profile = profile
        ds.state = "ready"
        ds.save(update_fields=["state", "profile", "updated_at"])
        ds.columns.all().delete()
        DatasetColumn.objects.bulk_create(
            [
                DatasetColumn(dataset=ds, name=k, kind=v["kind"], stats=v)
                for k, v in profile["columns"].items()
            ]
        )


@app.task
def prepare(pk):
    if not Dataset.objects.filter(pk=pk, state="pending").update(state="processing"):
        return
    ds = Dataset.objects.get(pk=pk)
    try:
        if ds.source == "postgres":
            frame = snapshot(ds.databaseconnection.encrypted)
            ds.original.save(f"{ds.pk}.csv", ContentFile(frame.to_csv(index=False).encode()))
        else:
            with ds.original.open("rb") as f:
                frame, _ = read_file(f, ds.sheet)
        persist(ds, frame)
    except Exception as e:
        logging.getLogger("insight").error(json.dumps({"dataset": pk, "failure": type(e).__name__}))
        ds.error = (
            str(e)[:180]
            if isinstance(e, ValueError)
            else "Import failed. Check the file or read-only connection settings."
        )
        ds.state = "failed"
        ds.save(update_fields=["state", "error"])
