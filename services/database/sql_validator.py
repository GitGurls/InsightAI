"""Compile a deliberately small analytical dialect. Never execute model text."""

import re

from sqlglot import exp, parse
from sqlglot.optimizer.qualify import qualify

SAFE = set(
    """select from table tablealias identifier column star alias distinct
with cte where group having order ordered limit literal var null boolean paren
and or not is between in eq neq gt gte lt lte like ilike
add sub mul div mod neg case if coalesce nullif
count sum avg min max round abs median stddev stddevsamp variance
lower upper length timestamptrunc datetrunc extract""".split()
)


def validate(sql: str, columns: dict):
    try:
        return compile_select(sql, columns)
    except Exception as exc:
        raise ValueError("Only a single authorized aggregate SELECT over data is allowed.") from exc


def compile_select(sql, columns):
    if not sql or len(sql) > 4500 or re.search(r"(--|/\*|\\|\x00|\$)", sql):
        raise ValueError
    statements = parse(sql, read="duckdb")
    if len(statements) != 1 or not isinstance(statements[0], exp.Select):
        raise ValueError
    tree = statements[0]
    if len(list(tree.walk())) > 220 or len(tree.selects) > 15:
        raise ValueError
    ctes = {"data"}
    for cte in tree.find_all(exp.CTE):
        if cte.alias.lower() in ctes or not isinstance(cte.this, exp.Select):
            raise ValueError
        ctes.add(cte.alias.lower())
    if any(
        not isinstance(target, exp.Column) and not target.find(exp.Column, exp.Count)
        for target in tree.selects
    ):
        raise ValueError
    if len(ctes) > 5 or not any(isinstance(n, exp.AggFunc) for n in tree.walk()):
        raise ValueError
    for n in tree.walk():
        if n.key not in SAFE or n.comments:
            raise ValueError
        if isinstance(n, exp.Select) and len(n.selects) > 15:
            raise ValueError
        if isinstance(n, exp.Select) and (not n.args.get("from_") or n.args.get("joins")):
            raise ValueError
        if isinstance(n, exp.Table) and (
            n.db or n.catalog or not isinstance(n.this, exp.Identifier) or n.name.lower() not in ctes
        ):
            raise ValueError
        if isinstance(n, exp.With) and n.args.get("recursive"):
            raise ValueError
        if isinstance(n, exp.Identifier) and not re.fullmatch(r"[a-zA-Z_]\w{0,99}", n.name):
            raise ValueError
        if isinstance(n, exp.Var) and n.name.upper() not in (
            "DAY",
            "WEEK",
            "MONTH",
            "QUARTER",
            "YEAR",
            "HOUR",
            "DOW",
        ):
            raise ValueError
        if isinstance(n, exp.Star) and not isinstance(n.parent, exp.Count):
            raise ValueError
        if isinstance(n, exp.Limit) and (
            not n.expression.is_int or not 0 < int(n.expression.this) <= 500
        ):
            raise ValueError
    if not any(t.name.lower() == "data" for t in tree.find_all(exp.Table)):
        raise ValueError
    schema = {
        k: {"date": "TIMESTAMP", "number": "DOUBLE", "text": "VARCHAR"}[v["kind"]]
        for k, v in columns.items()
    }
    tree = qualify(tree, dialect="duckdb", schema={"data": schema}, validate_qualify_columns=True)
    if not tree.args.get("limit"):
        tree = tree.limit(500)
    params = []
    # Bound values use indexed arguments because traversal order differs from SQL order.
    for n in list(tree.find_all(exp.Literal)):
        if isinstance(n.parent, exp.Limit):
            continue
        if len(n.this) > 160:
            raise ValueError
        if not n.is_string and not re.fullmatch(r"\d{1,15}(\.\d{1,10})?", n.this):
            raise ValueError
        params.append(n.this if n.is_string else float(n.this) if "." in n.this else int(n.this))
        n.replace(exp.Placeholder(this=str(len(params))))
    return tree.sql(dialect="duckdb", comments=False), params
