from datetime import date, timedelta

from services.analysis.evidence_validator import fmt, verify
from services.analysis.statistical_analysis import comparison
from services.database.query import Plan, col, execute
from services.visualization.chart_builder import block


def comparison_plans(ds, filters, question):
    r = {k: col(v) for k, v in ds.profile["roles"].items()}
    if not {"date", "revenue"} <= r.keys():
        raise ValueError("Revenue and a transaction date are required.")
    ranges = comparison(
        ds,
        filters,
        "quarter" if "quarter" in question else "month",
        any(w in question for w in ["year over", "yoy", "last year", "year-over"]),
    )
    date, value = r["date"], r["revenue"]
    basis = f"""SELECT *, CASE WHEN {date} >= $3::DATE THEN 1 ELSE 0 END AS _current,
        CAST({value} AS DECIMAL(28,4)) AS _amount FROM data WHERE
        ({date}>=$1::DATE AND {date}<$2::DATE) OR ({date}>=$3::DATE AND {date}<$4::DATE)"""
    method = f"Complete periods [{ranges[0]}, {ranges[1]}) and [{ranges[2]}, {ranges[3]}). End dates excluded. Net change divided by absolute prior revenue. Coverage inferred from source bounds."

    def parts(expr):
        return [f"coalesce(sum({expr}) FILTER (WHERE _current={i}),0)" for i in [0, 1]]

    prev, now = parts("_amount")
    metrics = f"{prev} AS prior_net,{now} AS current_net,{now}-{prev} AS change,round(100*({now}-{prev})/nullif(abs({prev}),0),2) AS growth_pct"
    if "return" in r:
        for label, expr in [
            ("return_lines", r["return"]),
            ("return_value", f"if({r['return']}=1,_amount,0)"),
        ]:
            a, b = parts(expr)
            metrics += f",{a} AS prior_{label},{b} AS current_{label}"
    if "quantity" in r:
        a, b = parts(r["quantity"])
        metrics += f",{a} AS prior_units,{b} AS current_units"
        if "price" in r:
            q, p = r["quantity"], r["price"]
            units = parts(f"if({q}>0 AND {p}>=0,{q},0)")
            gross = parts(f"if({q}>0 AND {p}>=0,{q}*{p},0)")
            metrics += "".join(
                f",round({gross[i]}/nullif({units[i]},0),3) AS {label}_unit_price"
                for i, label in enumerate(["prior", "current"])
            )
    whole = Plan(
        "Revenue comparison",
        f"WITH periods AS ({basis}) SELECT {metrics},count(_amount) FILTER(WHERE _current=0) AS prior_lines,count(_amount) FILTER(WHERE _current=1) AS current_lines FROM periods",
        ranges,
        "kpi",
        method,
    )
    yield whole
    for key in ["product", "region"]:
        if key not in r:
            continue
        yield Plan(
            f"Change by {key}",
            f"""WITH periods AS ({basis}), groups AS
            (SELECT coalesce(cast({r[key]} AS VARCHAR),'(Unknown)') AS category,{now}-{prev} AS delta,
             {prev} AS prior_net,{now} AS current_net FROM periods GROUP BY 1),
            ranks AS (SELECT *,row_number() OVER(ORDER BY delta,category) AS lo,
             row_number() OVER(ORDER BY delta DESC,category DESC) AS hi FROM groups)
            SELECT if(lo<=6 OR hi<=6,category,'Other groups') AS {key},sum(delta) AS change,
            sum(prior_net) AS prior_net,sum(current_net) AS current_net FROM ranks GROUP BY 1 ORDER BY 2""",
            ranges,
            "waterfall",
            method
            + " Six lowest and highest contributors, remaining groups combined. Each dimension independently explains the full change.",
        )


def investigate(ds, db, question, filters, message):
    out = []
    for i, plan in enumerate(comparison_plans(ds, filters, question)):
        frame, query = execute(ds, db, plan, filters, message)
        if i == 0:
            row = frame.iloc[0]
            if not row.prior_lines or not row.current_lines:
                raise ValueError("Both comparison periods need recorded revenue.")
            delta = row.change
        elif abs(frame["change"].sum() - delta) > 0.0001:
            raise ValueError("Contribution reconciliation failed.")
        b = block(
            plan,
            frame,
            query,
            action="Inspect the largest negative contributions against stock availability, promotions and returns before attributing a cause.",
            limitation="Product and region are separate breakdowns of the same change. Do not add them together. Sales records alone cannot prove causality.",
        )
        if i == 0:
            prior, current, diff, pct = b["rows"][0][:4]
            movement = "fell" if diff < 0 else "rose" if diff > 0 else "was unchanged"
            rate = f" ({fmt(abs(pct))}%)" if pct is not None else ""
            change = f" by **{fmt(abs(diff))}**{rate}" if diff else ""
            a, stop, c, end = plan.params

            def last(value):
                return (date.fromisoformat(value) - timedelta(days=1)).isoformat()

            b["periods"] = [f"{a} to {last(stop)}", f"{c} to {last(end)}"]
            b["summary"] = (
                f"Net revenue {movement}{change}, from **{fmt(prior)}** to **{fmt(current)}**."
            )
            for key, name in [
                ("units", "Units"),
                ("unit_price", "Weighted selling price"),
                ("return_lines", "Return or cancellation lines"),
                ("return_value", "Return value"),
            ]:
                if "prior_" + key in frame:
                    first = b["columns"].index("prior_" + key)
                    x, y = b["rows"][0][first : first + 2]
                    if x is not None and y is not None:
                        b["summary"] += f" {name} went from {fmt(x)} to {fmt(y)}."
        else:
            changes = [(j, r) for j, r in enumerate(b["rows"]) if r[0] != "Other groups"]
            highlights = []
            b["claims"] = []
            for label, j, r in (
                [("Largest decline", *changes[0]), ("Largest increase", *changes[-1])] if changes else []
            ):
                if (label.endswith("decline") and r[1] < 0) or (label.endswith("increase") and r[1] > 0):
                    highlights.append(f"{label} · {r[0]} (**{fmt(r[1])}**)")
                    b["claims"].append(dict(row=j, col=1, value=r[1]))
            verify(b["rows"], b["claims"])
            b["summary"] = ". ".join(highlights) or "No individual change identified."
        out.append(b)
    return out
