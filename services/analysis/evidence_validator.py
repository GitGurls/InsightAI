import math
from numbers import Number


def verify(rows, claims):
    for item in claims:
        i, j = item["row"], item["col"]
        if not (0 <= i < len(rows) and 0 <= j < len(rows[i])):
            raise ValueError("Unresolved evidence cell.")
        actual = rows[i][j]
        if not isinstance(actual, Number) or not math.isfinite(actual) or actual != item["value"]:
            raise ValueError("Evidence mismatch.")
    return True


def fmt(number):
    return f"{number:,.2f}".rstrip("0").rstrip(".")
