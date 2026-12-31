from django.db import models

from apps.accounts.models import Stamp
from apps.datasets.models import Dataset


class Report(Stamp):
    dataset = models.ForeignKey(Dataset, on_delete=models.CASCADE, related_name="reports")
    title = models.CharField(max_length=160)
    snapshot = models.JSONField()
    format = models.CharField(max_length=5)

    class Meta:
        ordering = ["-created_at"]
