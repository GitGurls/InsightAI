import json
import math
import time

import numpy as np
from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from apps.analyst.pipeline import analyze
from apps.datasets.models import Dataset
from services.analysis.evidence_validator import verify
from services.database.duckdb_engine import reader, run
from services.database.query import execute
from services.gemini.client import Analyst
from services.gemini.sql_generator import generate
from services.visualization.chart_builder import block


def matches(actual, expected):
    if isinstance(expected, (int, float)):
        return isinstance(actual, (int, float)) and math.isclose(
            actual, expected, abs_tol=0.005, rel_tol=1e-9
        )
    return str(actual).removesuffix("T00:00:00.000") == str(expected).removesuffix("T00:00:00.000")


class Command(BaseCommand):
    help = "Evaluate on the imported demo using independent reference SQL."

    def add_arguments(self, parser):
        parser.add_argument(
            "--gemini", action="store_true", help="Run paid Gemini calls on demo schema only."
        )

    @transaction.atomic
    def handle(self, *args, **opts):
        live = opts["gemini"]
        if live and not settings.GEMINI_API_KEY:
            raise CommandError("Set GEMINI_API_KEY first.")
        ds = Dataset.objects.get(workspace__owner__username="__insight_demo_source__", source="demo")
        directory = settings.BASE_DIR / "evaluation"
        results = []
        cases = json.loads((directory / "questions.json").read_text())
        with reader(ds) as db:
            for case in cases:
                q = case["question"]
                ref = run(db, case["sql"])
                expected = json.loads(
                    ref.to_json(orient="values", date_format="iso", double_precision=10)
                )
                outcome = dict(question=q, executed=False, correct=False, chart=False, evidence=False)
                ai = Analyst(ds.workspace.owner_id)
                start = time.perf_counter()
                try:
                    if live:
                        plan = generate(ai, ds, q)
                        frame, query = execute(ds, db, plan, {})
                        b = block(plan, frame, query, ai)
                    else:
                        c = ds.conversations.create(title=q)
                        b = list(analyze(ds, c, q, {}, False))[-1]["result"]["blocks"][0]
                    rows = b["rows"]
                    outcome.update(
                        executed=True,
                        chart=b["chart"] == case["chart"],
                        evidence=bool(b["claims"]) and verify(rows, b["claims"]),
                    )
                    outcome["correct"] = len(rows) == len(expected) and all(
                        len(row) >= len(exp) and all(matches(a, e) for a, e in zip(row, exp))
                        for row, exp in zip(rows, expected)
                    )
                except Exception as exc:
                    outcome["error"] = type(exc).__name__
                outcome.update(ms=round(1000 * (time.perf_counter() - start), 2), tokens=ai.tokens)
                results.append(outcome)
                if not all(outcome[k] for k in ["executed", "correct", "chart", "evidence"]):
                    self.stdout.write(str(outcome))
                if live:
                    time.sleep(10)
        name = "gemini" if live else "local"
        summary = {
            k: sum(r[k] for r in results) for k in ("executed", "correct", "chart", "evidence", "tokens")
        }
        summary.update(
            mode=name,
            questions=len(results),
            median_ms=round(float(np.median([r["ms"] for r in results])), 2),
            p95_ms=round(float(np.percentile([r["ms"] for r in results], 95)), 2),
        )
        (directory / f"{name}-results.json").write_text(
            json.dumps(dict(summary=summary, cases=results), indent=2)
        )
        self.stdout.write(json.dumps(summary))
        transaction.set_rollback(True)
