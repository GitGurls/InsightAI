import re

from services.database.query import Plan, col


def basic(ds, question):
    q = question.lower().strip(" ?.!")
    if re.fullmatch(
        r"(how many (records|rows)( are there)?|count (rows|records)|row count|total records)", q
    ):
        return Plan("Record count", "SELECT count(*) AS records FROM data", chart="kpi")
    for name, meta in ds.profile["columns"].items():
        if meta["kind"] != "number":
            continue
        for op, func in [
            ("average", "avg"),
            ("sum", "sum"),
            ("maximum", "max"),
            ("minimum", "min"),
            ("median", "median"),
        ]:
            if q in {f"{op} {name}", f"what is the {op} {name}", f"{op} of {name}"}:
                return Plan(
                    f"{op.title()} {name}",
                    f'SELECT {func}({col(name)}) AS "{op}" FROM data',
                    chart="kpi",
                )
    return None


def local(ds, question, filters):
    result = basic(ds, question)
    if result:
        return result
    from services.analysis.statistical_analysis import retention_plan, segmentation

    q = question.lower().strip(" ?!.")
    r = {k: col(v) for k, v in ds.profile["roles"].items()}
    v = r.get("revenue")
    sale = f"{r['return']}=0" if "return" in r else "TRUE"
    o = r.get("order")
    c = r.get("customer")
    orders = f"count(DISTINCT {o}) FILTER(WHERE {sale})"
    if re.search(
        r"\b(in|for|from|during|where|excluding|between|since|except|greater|under|less|below|above|predict|forecast|profit|margin|costs?|discounts?|202?\d{1,2}|19\d\d)\b",
        q,
    ):
        return None
    if "rfm" in q or "segmentation" in q:
        return segmentation(r)
    if c and ("cohort" in q or "retention" in q):
        return retention_plan(r, "cohort" if "cohort" in q else "retention")
    if c and o and "repeat purchase" in q:
        return Plan(
            "Repeat purchase rate",
            f"""SELECT round(100*avg((n>1)::INT),2) AS repeat_pct
        FROM (SELECT {c},count(DISTINCT {o}) n FROM data WHERE {sale} AND {c} IS NOT NULL AND {o} IS NOT NULL GROUP BY 1)""",
            chart="kpi",
            method="Percentage of identified buyers with more than one distinct purchase order.",
        )
    if not re.search(
        r"\b(revenue|sales|orders|customers|aov|order value|pareto|investigate|returns|units|quantity|price|products)\b",
        q,
    ):
        return None
    dimension = None
    if re.search("countr|region|market|territor|city", q):
        dimension = "region"
    elif re.search(r"products?|items?|sku|pareto", q):
        dimension = "product"
    elif re.search(r"(top|best|by|per|rank|biggest).*customers?", q):
        dimension = "customer"
    metric = "net_revenue"
    expr = f"round(sum({v}),2)"
    method = "Signed revenue including returns. Empty amounts excluded."
    if "order value" in q or "aov" in q:
        if not o or not v:
            return None
        metric = "average_order_value"
        expr = f"round(sum({v})/nullif({orders},0),2)"
        method = "Net revenue divided by distinct non-return orders."
    elif "orders" in q and "revenue" not in q:
        if not o:
            return None
        metric = "orders"
        expr = orders
        method = "Distinct non-return order identifiers."
    elif "customers" in q and dimension != "customer" and not re.search("revenue|sales", q):
        if not c:
            return None
        metric = "customers"
        expr = f"count(DISTINCT {c}) FILTER(WHERE {sale})"
        method = "Distinct known purchasing customers, excluding returns."
    elif "returns" in q and "return" in r:
        metric = "return_lines"
        expr = f"sum({r['return']})"
        method = "Count of flagged return or cancellation lines."
    elif "quantity" in q or "units" in q:
        if "quantity" not in r:
            return None
        metric = "units"
        expr = f"sum({r['quantity']})"
        method = "Sum of recorded quantities."
    elif "price" in q:
        if "price" not in r:
            return None
        metric = "average_price"
        expr = f"round(avg({r['price']}),3)"
        method = "Mean listed unit price."
    elif not v:
        return None
    elif "gross" in q:
        metric = "gross_revenue"
        expr = f"round(sum(greatest({v},0)),2)"
        method = "Sum of positive sales before returns."
    if dimension:
        if dimension not in r:
            raise ValueError(f"No {dimension} column was identified.")
        key = r[dimension]
        n = re.search(r"top (\d+)", q)
        count = min(100, max(1, int(n[1]))) if n else 10
        if "pareto" in q:
            return Plan(
                "Pareto · gross sales",
                f"""WITH g AS (SELECT {key} AS product,sum(greatest({v},0)) AS gross FROM data GROUP BY 1)
              SELECT *, round(100*sum(gross) OVER(ORDER BY gross DESC,product)/nullif(sum(gross) OVER(),0),2) cumulative_pct
              FROM g ORDER BY gross DESC,product LIMIT 100""",
                chart="bar",
                method="Cumulative share of positive sales. Top 100 shown.",
            )
        condition = f"WHERE {key} IS NOT NULL" if dimension == "customer" else ""
        return Plan(
            f"{metric.replace('_', ' ').capitalize()} by {dimension}",
            f"""SELECT coalesce({key}::VARCHAR,'(Unknown)') AS {dimension},{expr} AS {metric}
              FROM data {condition} GROUP BY 1 ORDER BY 2 DESC NULLS LAST,1 LIMIT {count}""",
            chart="donut" if dimension == "region" else "horizontal",
            method=method + " Highest groups shown. Shares are within displayed groups.",
        )
    if re.search(
        "monthly|daily|weekly|yearly|annual|quarterly|trend|over time|by (month|date|year|week|quarter|day)",
        q,
    ):
        if "date" not in r:
            raise ValueError("This trend needs a date field.")
        d = r["date"]
        period = next(
            (
                p
                for word, p in [
                    ("daily", "day"),
                    ("day", "day"),
                    ("date", "day"),
                    ("week", "week"),
                    ("quarter", "quarter"),
                    ("year", "year"),
                    ("annual", "year"),
                ]
                if word in q
            ),
            "month",
        )
        return Plan(
            metric.replace("_", " ").capitalize() + " trend",
            f"""SELECT date_trunc('{period}',{d}) AS period,{expr} AS {metric}
           FROM data WHERE {d} IS NOT NULL GROUP BY 1 ORDER BY 1""",
            chart="area",
            method=method + " Grouped by " + period + ". Boundary periods may be partial.",
        )
    if re.search("last|previous|this |compare|change|why|declin|increase|decrease|growth| in ", q):
        return None
    if not re.fullmatch(
        r"(?:what (?:is|was|are|were) |show (?:me )?|how many )?(?:our |the )?(?:total |net |gross |unique |average |distinct )*(?:orders|order value|revenue|sales|customers|returns|quantity|units|price|aov)(?: do we have| are there)?",
        q,
    ):
        return None
    return Plan(
        metric.replace("_", " ").capitalize(),
        f"SELECT {expr} AS {metric} FROM data",
        chart="kpi",
        method=method,
    )
