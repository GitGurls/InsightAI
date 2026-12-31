import numpy as np
import pandas as pd
from sklearn.ensemble import IsolationForest

from services.database.query import Plan, col, execute
from services.visualization.chart_builder import block


def detect(frame, temporal=True):
    alerts = []
    if len(frame) < 8:
        return alerts
    x = pd.to_numeric(frame.iloc[:, 1], errors="coerce").astype(float)
    if not x.std() or x.isna().any():
        return alerts
    q1, q3 = x.quantile([0.25, 0.75])
    low = q1 - 1.5 * (q3 - q1)
    high = q3 + 1.5 * (q3 - q1)
    z = (x - x.mean()) / x.std()
    base = x.shift().rolling(7, min_periods=7).mean()
    sigma = x.shift().rolling(7, min_periods=7).std()
    changes = x.diff().div(x.shift().abs().replace(0, np.nan))
    forest = np.ones(len(x))
    if len(x) >= 32:
        forest = IsolationForest(
            random_state=41, n_estimators=60, contamination="auto", n_jobs=1
        ).fit_predict(x.to_numpy()[:, None])
    for i, val in enumerate(x):
        expected = x.median()
        methods = []
        if abs(z.iloc[i]) >= 3:
            methods.append("Z-score")
        if val < low or val > high:
            methods.append("IQR")
        if forest[i] < 0 and abs(z.iloc[i]) > 1.75:
            methods.append("Isolation Forest")
        if temporal and i >= 7 and abs(val - base.iloc[i]) > 3 * sigma.iloc[i]:
            methods.append("Rolling mean")
            expected = base.iloc[i]
            if abs(changes.iloc[i]) > 0.3:
                methods.append("Percentage change")
        if not methods:
            continue
        diff = round(100 * (val - expected) / abs(expected), 2) if expected else None
        alerts.append(
            [
                str(frame.iloc[i, 0]),
                round(val, 3),
                round(float(expected), 3),
                diff,
                "High" if abs(z.iloc[i]) >= 3 or len(methods) > 2 else "Medium",
                ", ".join(methods),
                "Spike" if val > expected else "Drop",
            ]
        )
    return alerts


def scan(ds, db, filters, mode="daily", message=None):
    r = {k: col(v) for k, v in ds.profile["roles"].items()}
    d = r.get("date")
    v = r.get("revenue")
    if mode == "quantity":
        v = r.get("quantity")
    if mode == "returns":
        v = r.get("return")
    if not v:
        raise ValueError("The selected measure is unavailable.")
    line = mode in ("transactions", "quantity")
    if not d and not line:
        raise ValueError("Daily detection requires a date column.")
    if line:
        label = (
            (f"cast({d} AS VARCHAR)" if d else "'Row'")
            + " || ' · ' || "
            + (
                f"coalesce({r['order']}::VARCHAR,'?')"
                if "order" in r
                else "row_number() OVER()::VARCHAR"
            )
        )
        sql = (
            f"SELECT {label} AS event,{v} AS actual FROM data WHERE {v} IS NOT NULL "
            + (f"ORDER BY {d} DESC NULLS LAST,2 DESC " if d else "")
            + "LIMIT 10000"
        )
    else:
        metric = f"avg({v})*100" if mode == "returns" else f"sum({v})"
        region = "," + r["region"] + " AS territory" if mode == "regional" and "region" in r else ""
        if mode == "regional" and not region:
            raise ValueError("Region field missing.")
        sql = (
            f"SELECT cast({d} AS DATE) AS event,round({metric},3) AS actual{region} FROM data WHERE {d} IS NOT NULL AND {v} IS NOT NULL GROUP BY 1"
            + (",3" if region else "")
            + " ORDER BY 1"
        )
    method = (
        "Latest 10,000 recorded lines, compared to the sample median."
        if line
        else "Observed days, excluding gaps. Median baseline or preceding seven observations for rolling alerts."
    )
    method += " Z-score ≥ 3, 1.5 IQR fences, Isolation Forest for 32+ observations. Change over 30% flagged alongside rolling outliers. Up to 100 flags shown."
    plan = Plan(mode.title() + " anomalies", sql, chart="bar", method=method)
    frame, query = execute(ds, db, plan, filters, message, limit=50000)
    if len(frame) < 8:
        raise ValueError("At least eight observations are needed for anomaly detection.")
    if mode == "regional":
        alerts = []
        for region, part in frame.groupby("territory"):
            for a in detect(part):
                a[0] += " · " + str(region)
                alerts.append(a)
        alerts.sort(key=lambda x: x[0], reverse=True)
    else:
        alerts = detect(frame, not line)
        if not line:
            alerts.reverse()
    flagged = pd.DataFrame(
        alerts[:100],
        columns=["event", "actual", "expected", "deviation_pct", "severity", "methods", "pattern"],
    )
    result = block(
        plan,
        flagged,
        query,
        action="Check flagged records against invoices, promotions, return reasons and data quality.",
        limitation="Statistical flags are investigation leads. Small samples and seasonal patterns can distort the baseline.",
    )
    result["detector"] = mode
    result.pop("plan", None)
    if not alerts:
        result["summary"] = "No flags met the selected thresholds."
    return result
