from django.db import models

from apps.accounts.models import Stamp
from apps.datasets.models import Dataset


class Conversation(Stamp):
    dataset = models.ForeignKey(Dataset, on_delete=models.CASCADE, related_name="conversations")
    title = models.CharField(max_length=160)


class Message(Stamp):
    conversation = models.ForeignKey(Conversation, on_delete=models.CASCADE, related_name="messages")
    role = models.CharField(max_length=10)
    text = models.TextField()
    context = models.JSONField(default=dict)
    tokens = models.PositiveIntegerField(default=0)


class QueryExecution(Stamp):
    dataset = models.ForeignKey(Dataset, on_delete=models.CASCADE, related_name="queries")
    message = models.ForeignKey(Message, null=True, on_delete=models.SET_NULL, related_name="queries")
    sql = models.TextField()
    params = models.JSONField(default=list)
    duration_ms = models.PositiveIntegerField()
    rows = models.IntegerField()
    error = models.CharField(max_length=100, blank=True)


class Insight(Stamp):
    message = models.OneToOneField(Message, on_delete=models.CASCADE)
    result = models.JSONField()


class Evidence(Stamp):
    insight = models.ForeignKey(Insight, on_delete=models.CASCADE)
    query = models.ForeignKey(QueryExecution, on_delete=models.CASCADE)
    cells = models.JSONField()


class Visualization(Stamp):
    insight = models.OneToOneField(Insight, on_delete=models.CASCADE)
    kind = models.CharField(max_length=16)


class AnalysisFeedback(Stamp):
    message = models.OneToOneField(Message, on_delete=models.CASCADE)
    useful = models.BooleanField()
