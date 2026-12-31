from django.db import transaction

from apps.common import api, dataset
from services.analysis.anomaly_detection import scan
from services.database.duckdb_engine import reader

from .models import Anomaly


@api("POST")
def anomalies(request, pk):
    ds = dataset(request, pk)
    mode = request.payload.get("mode", "daily")
    if mode not in ["daily", "regional", "transactions", "quantity", "returns"]:
        raise ValueError("Unknown detector.")
    filters = request.payload.get("filters", {})
    with reader(ds) as db:
        b = scan(ds, db, filters, mode)
    if not filters:
        with transaction.atomic():
            ds.anomalies.filter(series=mode).delete()
            Anomaly.objects.bulk_create(
                [
                    Anomaly(dataset=ds, series=mode, detected=a[0][:100], severity=a[4], details=a)
                    for a in b["rows"]
                ]
            )
    return {"block": b}
