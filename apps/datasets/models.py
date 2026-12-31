import uuid

from django.conf import settings
from django.db import models

from apps.accounts.models import Stamp, Workspace


class Dataset(Stamp):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    workspace = models.ForeignKey(Workspace, on_delete=models.CASCADE, related_name="datasets")
    name = models.CharField(max_length=140)
    source = models.CharField(max_length=15)
    original = models.FileField(upload_to="originals/%Y/%m/", max_length=255, blank=True)
    sheet = models.CharField(max_length=128, blank=True)
    state = models.CharField(max_length=16, default="pending")
    error = models.TextField(blank=True)
    profile = models.JSONField(default=dict)
    options = models.JSONField(default=dict)

    @property
    def path(self):
        return (
            settings.MEDIA_ROOT
            / "warehouse"
            / ("retail.duckdb" if self.source == "demo" else f"{self.pk}.duckdb")
        )

    class Meta:
        ordering = ["-created_at"]


class DatasetColumn(Stamp):
    dataset = models.ForeignKey(Dataset, related_name="columns", on_delete=models.CASCADE)
    name = models.CharField(max_length=100)
    kind = models.CharField(max_length=20)
    stats = models.JSONField()

    class Meta:
        constraints = [models.UniqueConstraint(fields=["dataset", "name"], name="dataset_column")]


class DatabaseConnection(Stamp):
    dataset = models.OneToOneField(Dataset, on_delete=models.CASCADE)
    encrypted = models.BinaryField()
