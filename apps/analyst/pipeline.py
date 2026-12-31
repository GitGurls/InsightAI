import re

from django.db import transaction

from apps.analytics.metrics import local
from services.database.duckdb_engine import reader
from services.database.query import execute
from services.gemini.client import Analyst, Unavailable
from services.gemini.sql_generator import generate
from services.visualization.chart_builder import block

from .models import Evidence, Insight, Message, Visualization

CHARTS = "horizontal bar line area scatter histogram box heatmap pie donut waterfall treemap".split()


def context(ds, conversation, question, filters):
    prior = conversation.messages.filter(role="assistant").order_by("-id").first()
    last = prior.context if prior else {}
    q = question.lower()
    chart = next(
        (k for k in CHARTS if re.search(r"\b" + k + r"\b", q) and ("chart" in q or "plot" in q)), None
    )
    previous = last.get("question", "")
    if previous and not filters and re.search("that|last year|that down|turn|only the last", q):
        filters.update(last.get("filters", {}))
    if previous and chart and re.search("turn|that|this|make|switch", q):
        question = previous
    if previous and re.search("break (it|that|this) down|^by ", q):
        base = re.split(r" by | per ", previous, flags=re.I)[0]
        if any(x in base.lower() for x in ["revenue", "sales"]):
            base = "revenue"
        question = base + " by " + q.split("by ")[-1]
    if previous and re.search("only the last (six|6) months|last (six|6) months only", q):
        import pandas as pd

        d = ds.profile["roles"].get("date")
        if not d:
            raise ValueError("A date column is required.")
        end = pd.Timestamp(ds.profile["columns"][d]["max"])
        filters.update(
            start=str((end - pd.DateOffset(months=6) + pd.Timedelta(days=1)).date()), end=str(end.date())
        )
        question = previous
    if previous and "compare" in q and "last year" in q and "revenue" in previous.lower():
        question = "year over year revenue growth"
    return question, chart, last.get("sql", "")


def analyze(ds, conversation, question, filters, allow_ai=True):
    yield "Understanding your question"
    ai = Analyst(ds.workspace.owner_id)
    ai.enabled &= allow_ai
    question = question.strip()
    if not 1 <= len(question) <= 700:
        raise ValueError("Ask a question of up to 700 characters.")
    effective, chart, previous = context(ds, conversation, question, filters)
    if not isinstance(filters, dict) or not filters.keys() <= {"start", "end", "column", "value"}:
        raise ValueError("Invalid filters.")
    yield "Inspecting the dataset"
    with reader(ds) as db:
        yield "Generating SQL"
        comparison = bool(
            re.search("why|growth|declin|investigate|compare|decreas|increas|change", effective.lower())
            and re.search("revenue|sales|quarter|products", effective.lower())
        )
        plan = None if comparison else local(ds, effective, filters)
        blocks = None
        human = Message.objects.create(conversation=conversation, role="user", text=question)
        yield "Validating query"
        if re.search("anomal|unusual|outlier|spike|abnormal", effective.lower()):
            from services.analysis.anomaly_detection import scan

            mode = next(
                (
                    m
                    for word, m in [
                        ("quant", "quantity"),
                        ("return", "returns"),
                        ("region", "regional"),
                        ("transaction", "transactions"),
                    ]
                    if word in effective.lower()
                ),
                "daily",
            )
            blocks = [scan(ds, db, filters, mode, human)]
        elif comparison:
            from services.analysis.root_cause import investigate

            blocks = investigate(ds, db, effective.lower(), filters, human)
        elif plan is None and not ai.enabled:
            raise ValueError(
                "Gemini is unavailable. Use a suggested question or ask for a supported metric. Check the column list for missing fields."
            )
        elif plan is None:
            for attempt in range(2):
                try:
                    plan = generate(ai, ds, effective, previous, attempt > 0)
                    df, query = execute(ds, db, plan, filters, human)
                    break
                except Unavailable as exc:
                    raise ValueError("Gemini is unavailable. Try a suggested local analysis.") from exc
                except ValueError:
                    if attempt:
                        raise
        else:
            df, query = execute(ds, db, plan, filters, human)
        yield "Analyzing results"
        if not blocks and (df.empty or df.isna().all().all()):
            raise ValueError("No matching values. Check the selected dates and filters.")
        yield "Creating visualization"
        if not blocks:
            if chart:
                plan.chart = chart
            blocks = [block(plan, df, query, ai if plan.ai else None)]
        elif chart:
            blocks[-1]["chart"] = chart
        yield "Preparing insights"
        date = ds.profile["roles"].get("date")
        bounds = ds.profile["columns"].get(date, {})
        if "periods" in blocks[0]:
            bounds = {"min": blocks[0]["periods"][0], "max": blocks[0]["periods"][1]}
        result = dict(
            blocks=blocks,
            filters=filters,
            source=ds.name,
            range=[filters.get("start") or bounds.get("min"), filters.get("end") or bounds.get("max")],
            questions=[q for q in ds.profile["questions"] if q != question][:3],
            mode="Gemini" if plan and plan.ai else "Local analytics",
        )
    with transaction.atomic():
        reply = Message.objects.create(
            conversation=conversation,
            role="assistant",
            text=blocks[0]["summary"],
            context=dict(question=effective, sql=plan.sql if plan else "", filters=filters),
            tokens=ai.tokens,
        )
        insight = Insight.objects.create(message=reply, result=result)
        for b in blocks:
            Evidence.objects.create(insight=insight, query_id=b["query"]["id"], cells=b["claims"])
        Visualization.objects.create(insight=insight, kind=blocks[0]["chart"])
        conversation.save(update_fields=["updated_at"])
    yield dict(result=result, id=reply.pk, conversation=conversation.pk)
