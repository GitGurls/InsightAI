import pandas as pd

from services.database.query import Plan


def comparison(ds, filters, interval="month", year_ago=False):
    meta = ds.profile
    field = meta["roles"].get("date")
    if not field or not meta["columns"][field].get("max"):
        raise ValueError("No usable dates were found.")
    bounds = meta["columns"][field]
    first = max(pd.Timestamp(bounds["min"]), pd.Timestamp(filters.get("start") or bounds["min"]))
    last = min(pd.Timestamp(bounds["max"]), pd.Timestamp(filters.get("end") or bounds["max"]))
    span = {"month": 1, "quarter": 3, "year": 12}[interval]
    end = (
        (last + pd.Timedelta(days=1))
        .to_period({"month": "M", "quarter": "Q", "year": "Y"}[interval])
        .start_time
    )
    start = end - pd.DateOffset(months=span)
    prev = start - pd.DateOffset(months=12 if year_ago else span)
    if prev < first:
        raise ValueError(
            "Insufficient coverage for two complete comparison periods. Widen the date range."
        )
    return [str(v.date()) for v in (prev, prev + pd.DateOffset(months=span), start, end)]


def retention_plan(r, mode):
    c = r["customer"]
    d = r.get("date")
    o = r.get("order")
    if not d or not o:
        raise ValueError("Customer, order and date fields are required.")
    condition = f"{c} IS NOT NULL AND {d} IS NOT NULL AND {o} IS NOT NULL"
    if "return" in r:
        condition += f" AND {r['return']}=0"
    month = f"date_trunc('month',{d})"
    if mode == "cohort":
        return Plan(
            "Customer cohorts",
            f"""WITH activity AS (SELECT DISTINCT {c} AS person,{month} AS period
             FROM data WHERE {condition}), firsts AS (SELECT person,min(period) AS cohort FROM activity GROUP BY person)
             SELECT cohort, count(DISTINCT person) AS acquired,
             {",".join(f"round(100.0*count(DISTINCT CASE WHEN date_diff('month',cohort,period)={i} THEN person END)/count(DISTINCT person),2) AS m{i}_pct" for i in [1, 2, 3, 6])}
             FROM activity JOIN firsts USING(person) GROUP BY 1 ORDER BY 1 LIMIT 240""",
            chart="heatmap",
            method="First observed purchase month within selection. Later columns show percent active at each offset. Recent cohorts have incomplete follow-up.",
        )
    return Plan(
        "Monthly customer retention",
        f"""WITH activity AS (SELECT DISTINCT {c} AS person,{month} AS period FROM data WHERE {condition})
             SELECT a.period,round(100.0*count(b.person)/count(*),2) AS retained_pct,count(*) AS customers,count(b.person) AS retained
             FROM activity a LEFT JOIN activity b ON a.person=b.person AND b.period=a.period+INTERVAL 1 MONTH
             WHERE a.period<(SELECT max(period) FROM activity) GROUP BY 1 ORDER BY 1 LIMIT 240""",
        chart="line",
        method="Share of purchasing customers who buy again the following calendar month. Last observed month excluded as a baseline.",
    )


def segmentation(r):
    if not {"customer", "date", "order", "revenue"} <= r.keys():
        raise ValueError("RFM needs customer, order, date and revenue fields.")
    c, d, o, v = [r[k] for k in ["customer", "date", "order", "revenue"]]
    sale = f"{r['return']}=0"
    return Plan(
        "RFM customer segments",
        f"""WITH totals AS (SELECT {c} AS person,max({d}) FILTER(WHERE {sale}) last_seen,
        count(DISTINCT {o}) FILTER(WHERE {sale}) frequency,sum({v}) monetary FROM data WHERE {c} IS NOT NULL
        GROUP BY 1 HAVING frequency>0), ranked AS (SELECT *,date_diff('day',last_seen,max(last_seen) OVER()) recency,
        ntile(4) OVER(ORDER BY monetary DESC,person) AS spend FROM totals)
        SELECT CASE WHEN recency>90 THEN 'Lapsed' WHEN frequency=1 THEN 'Single purchase'
          WHEN spend=1 THEN 'High value repeat' ELSE 'Regular' END AS segment,count(*) AS customers,
          round(avg(recency),1) AS days_since_purchase,round(avg(frequency),2) AS orders,round(sum(monetary),2) AS net_revenue
          FROM ranked GROUP BY 1 ORDER BY 2 DESC""",
        chart="donut",
        method="Recency from latest purchase, distinct non-return orders and net spend. Lapsed after 90 days, high value in the top spend quartile.",
    )
