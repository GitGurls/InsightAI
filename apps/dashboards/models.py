from django.db import models

from apps.accounts.models import Stamp
from apps.analyst.models import Message
from apps.datasets.models import Dataset


class Dashboard(Stamp):
    dataset = models.ForeignKey(Dataset, on_delete=models.CASCADE, related_name="dashboards")
    name = models.CharField(max_length=100)
    filters = models.JSONField(default=dict)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["dataset", "name"], name="board_name")]


class DashboardWidget(Stamp):
    dashboard = models.ForeignKey(Dashboard, on_delete=models.CASCADE, related_name="widgets")
    position = models.PositiveIntegerField(default=0)
    kind = models.CharField(max_length=30)
    message = models.ForeignKey(Message, null=True, on_delete=models.CASCADE)
    block_index = models.PositiveSmallIntegerField(default=0)
    chart = models.CharField(max_length=20, blank=True)

    class Meta:
        ordering = ["position", "id"]
