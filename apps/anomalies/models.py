from django.db import models

from apps.accounts.models import Stamp
from apps.datasets.models import Dataset


class Anomaly(Stamp):
    dataset = models.ForeignKey(Dataset, on_delete=models.CASCADE, related_name="anomalies")
    series = models.CharField(max_length=30)
    detected = models.CharField(max_length=100)
    severity = models.CharField(max_length=10)
    details = models.JSONField()
