import json
import re

import numpy as np
import pandas as pd

ALIASES = {
    "order": [
        "orderid",
        "orderno",
        "ordernumber",
        "invoice",
        "invoiceno",
        "invoiceid",
        "transactionid",
        "order",
    ],
    "customer": ["customerid", "clientid", "customer", "customername", "userid", "client"],
    "product": [
        "product",
        "productname",
        "description",
        "item",
        "itemname",
        "stockcode",
        "productid",
        "sku",
    ],
    "region": ["country", "region", "territory", "state", "market", "city"],
    "date": [
        "invoicedate",
        "orderdate",
        "date",
        "transactiondate",
        "saledate",
        "timestamp",
        "datetime",
        "createdat",
        "month",
    ],
    "quantity": ["quantity", "qty", "units", "unitssold", "orderquantity"],
    "price": ["price", "unitprice", "sellingprice", "priceperunit"],
    "revenue": [
        "netrevenue",
        "revenue",
        "sales",
        "amount",
        "totalprice",
        "salesamount",
        "totalsales",
        "totalamount",
        "lineamount",
        "total",
    ],
    "status": ["status", "orderstatus", "transactiontype", "returned", "cancelled"],
}


def names(headers):
    used = set()
    for i, header in enumerate(headers):
        simple = re.sub("[^a-z0-9]+", "_", str(header).lower()).strip("_")[:80] or f"field_{i}"
        if simple[0].isdigit():
            simple = "col_" + simple
        name = simple
        j = 2
        while name in used:
            name = f"{simple}_{j}"
            j += 1
        used.add(name)
        yield name


def roles_for(columns):
    lookup = {c.replace("_", ""): c for c in columns}
    return {
        k: next(lookup[a] for a in aliases if a in lookup)
        for k, aliases in ALIASES.items()
        if any(a in lookup for a in aliases)
    }


def dates(series):
    return pd.to_datetime(series, errors="coerce", format="mixed", utc=True).dt.tz_localize(None)


def profile_frame(frame: pd.DataFrame, options: dict, demo=False):
    if frame.empty or frame.shape[1] > 150 or len(frame) > 1200000 or frame.size > 15000000:
        raise ValueError(
            "Use a non-empty table with up to 150 columns, 1.2 million rows and 15 million cells."
        )
    frame = frame.copy()
    original = [str(c)[:150] for c in frame.columns]
    frame.columns = list(names(original))
    headers = dict(zip(frame.columns, original))
    duplicates = int(frame.duplicated().sum())
    roles = roles_for(frame.columns)
    notes = [
        "Headers normalized to SQL names. Potential duplicates retained unless specified. Blank cells treated as missing."
    ]
    if demo:
        # UCI sheets cover overlapping December dates. Match occurrence counts, preserving intra-sheet repeats.
        if "source_sheet" in frame:
            overlap = frame.drop(columns="source_sheet")
            keys = pd.util.hash_pandas_object(overlap, index=False)
            ordinal = keys.groupby([frame.source_sheet, keys]).cumcount()
            repeat = pd.DataFrame({"key": keys, "n": ordinal}).duplicated()
            frame = frame.loc[~repeat].copy()
            duplicates = int(frame.drop(columns="source_sheet").duplicated().sum())
            notes.append(
                f"Removed {int(repeat.sum())} matching occurrences across overlapping worksheets. Within-sheet repetitions retained."
            )
    for c in frame:
        s = frame[c]
        kind = options.get(c, "auto")
        sample = s.dropna().head(200)
        if kind == "auto":
            if c in [roles.get("order"), roles.get("customer")] or c.endswith(("_id", "code")):
                kind = "text"
            elif pd.api.types.is_datetime64_any_dtype(s) or c == roles.get("date"):
                kind = "date"
            elif pd.api.types.is_numeric_dtype(s) or (
                len(sample) and pd.to_numeric(sample, errors="coerce").notna().mean() > 0.96
            ):
                kind = "number"
            elif (
                len(sample)
                and sample.astype(str).str.contains(r"[-/:]").mean() > 0.8
                and dates(sample).notna().mean() > 0.9
            ):
                kind = "date"
            else:
                kind = "text"
        if kind == "date":
            frame[c] = dates(s)
        elif kind == "number":
            frame[c] = pd.to_numeric(s, errors="coerce").replace([np.inf, -np.inf], np.nan)
        else:
            frame[c] = s.astype("string").str.strip().replace("", pd.NA)
            if demo and c in ["customer_id", "invoice", "stockcode"]:
                frame[c] = frame[c].str.replace(r"\.0$", "", regex=True)
        lost = int(frame[c].isna().sum() - s.isna().sum())
        if lost or c in options:
            notes.append(f"{c} converted to {kind}. {lost} additional nulls.")
    for k in ["price", "quantity", "revenue"]:
        if k in roles and not pd.api.types.is_numeric_dtype(frame[roles[k]]):
            del roles[k]
    if "date" in roles and not pd.api.types.is_datetime64_any_dtype(frame[roles["date"]]):
        del roles["date"]
    if "date" not in roles:
        for c in frame:
            if pd.api.types.is_datetime64_any_dtype(frame[c]):
                roles["date"] = c
                break
    cancelled = pd.Series(False, index=frame.index)
    if "order" in roles and (demo or "invoice" in roles["order"]):
        cancelled = frame[roles["order"]].astype("string").str.match("^C", na=False)
        notes.append("Invoice numbers beginning with C treated as cancellations.")
    if "status" in roles:
        cancelled |= (
            frame[roles["status"]]
            .astype("string")
            .str.lower()
            .isin(["cancelled", "canceled", "returned", "refund", "refunded", "true", "yes"])
        )
    if "revenue" not in roles and {"price", "quantity"} <= roles.keys():
        price = frame[roles["price"]].astype(float)
        value = frame[roles["quantity"]].astype(float) * price.where(price >= 0)
        notes.append(
            f"Revenue = quantity × unit price. {int((price < 0).sum())} negative prices excluded from revenue. Zero prices retained."
        )
    elif "revenue" in roles:
        value = frame[roles["revenue"]].astype(float)
    else:
        value = None
    if value is not None:
        new = "line_net"
        while new in frame:
            new += "_"
        frame[new] = value.mask(cancelled, -value.abs()).round(4)
        roles["revenue"] = new
        cancelled |= value < 0
        notes.append(
            f"{new} includes negative sales and makes cancellation amounts negative once. Values rounded to four decimals."
        )
    if "quantity" in roles:
        cancelled |= frame[roles["quantity"]] < 0
    if any(k in roles for k in ["quantity", "status", "revenue", "order"]):
        new = "is_return"
        while new in frame:
            new += "_"
        frame[new] = cancelled.fillna(False).astype(int)
        roles["return"] = new
    if demo:
        notes.append(
            "Missing customers kept for totals and excluded from customer metrics. Missing descriptions grouped as unknown. Dates parsed in source time. GBP."
        )
    stats = {}
    for c, s in frame.items():
        kind = (
            "date"
            if pd.api.types.is_datetime64_any_dtype(s)
            else "number"
            if pd.api.types.is_numeric_dtype(s)
            else "text"
        )
        item = {
            "label": headers.get(c, c.replace("_", " ").title()),
            "kind": kind,
            "missing": int(s.isna().sum()),
            "unique": int(s.nunique()),
        }
        if item["unique"] and kind == "number":
            item.update({k: round(float(v), 4) for k, v in s.describe().items() if pd.notna(v)})
        if item["unique"] and kind == "date":
            item.update(min=str(s.min().date()), max=str(s.max().date()))
        stats[c] = item
    suggestions = ["How many records are there?"]
    if "revenue" in roles:
        suggestions.insert(0, "What is our net revenue?")
        for k, q in [
            ("region", "Break down revenue by country"),
            ("product", "Which products generate the most revenue?"),
            ("date", "Show monthly revenue trends"),
            ("date", "Why did revenue change last month?"),
        ]:
            if k in roles:
                suggestions.insert(0, q)
        suggestions.append("Are there any unusual transactions?")
    else:
        suggestions.extend(
            f"What is the average {c}?" for c, s in stats.items() if s["kind"] == "number"
        )
    links = []
    for c in headers:
        if c.endswith(("id", "code")) and 1 < stats[c]["unique"] < len(frame):
            for target in headers:
                if (
                    c != target
                    and stats[target]["kind"] == "text"
                    and stats[target]["unique"] > 1
                    and frame.groupby(c)[target].nunique().max() == 1
                ):
                    links.append(f"{c} → {target} (observed mapping)")
    return frame, dict(
        rows=len(frame),
        duplicates=duplicates,
        columns=stats,
        roles=roles,
        notes=notes,
        missing=sum(stats[c]["missing"] for c in headers),
        relationships=links,
        preview=json.loads(frame.head(10).to_json(orient="records", date_format="iso")),
        questions=suggestions[:8],
        currency="GBP" if demo else "",
    )
