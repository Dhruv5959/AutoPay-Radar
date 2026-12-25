"""Parse source magnitudes without inferring units or repairing totals."""
import math
import re

import numpy as np
import pandas as pd

from .config import RATES, RATE_TOLERANCE
from .extract import clean

NUMBER = re.compile(r"[+-]?(?:\d+|\d{1,3}(?:,\d{3})+|\d{1,2}(?:,\d{2})+,\d{3})(?:\.\d+)?")


def parse_number(value, kind):
    if pd.isna(value):
        return None, "MISSING"
    text = clean(value)
    if not text:
        return None, "MISSING"
    if kind in {"f", "b", "d", "e"}:
        return None, "INVALID"
    if kind == "n" and isinstance(value, (float, int)) and not isinstance(value, bool):
        number = float(value)
    elif NUMBER.fullmatch(text):
        number = float(text.replace(",", ""))
    else:
        return None, "INVALID"
    return (number, "") if math.isfinite(number) else (None, "INVALID")


def volume(value, kind):
    number, error = parse_number(value, kind)
    if error:
        return None, error + "_VOLUME"
    return (number, "") if number >= 0 else (None, "NEGATIVE_VOLUME")


def rate(value, kind, fmt, numeric_scale=None):
    """Only explicit percent text, an Excel percent format or a verified scale can set units."""
    text = clean(value)
    marked = kind in {"s", "inlineStr", "str"} and text.endswith("%")
    number, error = parse_number(text[:-1].strip() if marked else value, kind)
    if error:
        return None, error
    if marked:
        number /= 100
    elif kind == "n" and re.fullmatch(r"[#0,]+(?:\.[#0]+)?\s*%", clean(fmt)):
        pass
    elif kind == "n" and numeric_scale == "points":
        number /= 100
    elif kind != "n" or numeric_scale != "fraction":
        return None, "AMBIGUOUS"
    return (number, "") if 0 <= number <= 1 else (None, "OUT_OF_RANGE")


def numeric(raw):
    result = raw.copy()
    values = []
    for row in raw.to_dict("records"):
        v, problem = volume(row["total_volume_raw"], row["total_volume_type"])
        codes = [problem] if problem else []
        parsed = []
        for field in RATES:
            value, error = rate(*(row[field + suffix] for suffix in ("_raw", "_type", "_format")))
            if error:
                codes.append(error + "_" + field.upper())
            parsed.append(value)
        if None not in parsed and abs(math.fsum(parsed) - 1) > RATE_TOLERANCE + 1e-12:
            codes.append("INVALID_RATE_TOTAL")
        values.append([v, *parsed, "|".join(codes)])
    columns = ["total_volume", *RATES, "numeric_codes"]
    result[columns] = pd.DataFrame(values, columns=columns, index=raw.index)
    result["numeric_valid"] = result.numeric_codes.eq("")
    result["volume_unit"] = "unknown"
    result["total_attempts_est"] = np.nan
    return result
