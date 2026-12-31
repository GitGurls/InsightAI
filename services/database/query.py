import json
import logging
import time
from dataclasses import dataclass
from datetime import date

import duckdb

from apps.analyst.models import QueryExecution

from .duckdb_engine import run


@dataclass
class Plan:
    title: str
    sql: str
    params: tuple | list = ()
    chart: str = ""
    method: str = "Calculated from the selected rows."
    ai: bool = False


def col(name):
    return '"' + name.replace('"', '""') + '"'


def scope(ds, filters, offset):
    roles = ds.profile["roles"]
    where = []
    values = []
    for key, op in [("start", ">="), ("end", "<=")]:
        if filters.get(key):
            if "date" not in roles:
                raise ValueError("A date column is required.")
            values.append(date.fromisoformat(filters[key]).isoformat())
            where.append(f"CAST({col(roles['date'])} AS DATE) {op} ${offset + len(values)}")
    if filters.get("value"):
        c = filters.get("column")
        if c not in ds.profile["columns"]:
            raise ValueError("Choose a filter column.")
        values.append(str(filters["value"])[:200])
        where.append(f"CAST({col(c)} AS VARCHAR) = ${offset + len(values)}")
    if not where:
        return "", []
    return "WITH data AS (SELECT * FROM main.data WHERE " + " AND ".join(where) + ") ", values


def execute(ds, db, plan, filters, message=None, limit=500):
    prefix, values = scope(ds, filters, len(plan.params))
    sql = prefix + ("SELECT * FROM (" + plan.sql + ") AS answer" if prefix else plan.sql)
    params = list(plan.params) + values
    start = time.perf_counter()
    error = ""
    rows = 0
    try:
        frame = run(db, sql, params, limit)
        rows = len(frame)
    except (duckdb.Error, ValueError) as exc:
        error = type(exc).__name__
        raise ValueError(
            str(exc)
            if isinstance(exc, ValueError)
            else "Query could not run within the allowed schema and resources."
        ) from exc
    finally:
        duration = int((time.perf_counter() - start) * 1000)
        log = QueryExecution.objects.create(
            dataset=ds,
            message=message,
            sql=sql,
            params=params,
            duration_ms=duration,
            rows=rows,
            error=error,
        )
        logging.getLogger("insight").info(
            json.dumps(dict(query=log.pk, ms=duration, rows=rows, error=error))
        )
    return frame, dict(id=log.pk, sql=sql, params=params, ms=duration)
