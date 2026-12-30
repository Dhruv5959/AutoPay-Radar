"""Merchant-entered percentages. Retain exact fractions until display."""
from fractions import Fraction as F
from math import ceil
import pandas as pd


def number(value, limit=10**10):
    try:
        result = F(str(value))
    except (ValueError, ZeroDivisionError):
        raise ValueError("Complete the numeric fields.") from None
    if not 0 <= result <= limit:
        raise ValueError(f"Use a value between 0 and {limit:,}.")
    return result


def count(value):
    n = number(value)
    if n.denominator != 1:
        raise ValueError("Enter a whole number of attempts.")
    return int(n)


def rate(value):
    return number(value, 100) / 100


def allocate(n, weights):
    """Hamilton allocation, ties resolved in input order."""
    if sum(weights) != 1 or min(weights) < 0:
        raise ValueError("Shares must total exactly 100%.")
    values = [n * w for w in weights]
    seats = [int(v) for v in values]
    order = sorted(range(len(values)), key=lambda i: seats[i] - values[i])
    for i in order[:n-sum(seats)]:
        seats[i] += 1
    return seats


def distribution(rows, n, exact=False):
    n = count(n)
    names, weights = [], []
    for row in rows:
        name = str(row.get("Bank") or "").strip()
        if not name or name.lower() in ("nan","none") or name.casefold() in names:
            raise ValueError("Give each bank a distinct name.")
        names.append(name.casefold())
        if exact and not n:
            raise ValueError("Count-based mixes require positive total attempts.")
        weights.append(F(count(row["Attempts"]),n) if exact else rate(row["Share %"]))
    if not weights or sum(weights) != 1:
        raise ValueError("Allocate exactly the total attempts or 100% of shares.")
    return weights


def plan(n, rows, exact=False):
    n = count(n)
    weights = distribution(rows,n,exact)
    seats = allocate(n,weights)
    approved, bd, td = F(), F(), F()
    has_bd = has_td = True
    details = []
    for row,w,seat in zip(rows,weights,seats):
        a = rate(row["Approval %"])
        b,t = [None if pd.isna(row.get(k)) else rate(row[k]) for k in ("Business %","Technical %")]
        if b is not None and t is not None and abs(a+b+t-1)>F(2,10000):
            raise ValueError("Approval and both declines must total 100% within 0.02 percentage points.")
        if max(b or 0,t or 0)+a>1+F(2,10000):
            raise ValueError("A decline exceeds the total decline rate.")
        approved += w*a
        if w:
            has_bd &= b is not None
            has_td &= t is not None
        bd += w*(b or 0)
        td += w*(t or 0)
        details.append({"Bank":row["Bank"],"Share %":float(100*w),"Allocated":seat,
                        "Approval %":float(a*100),"Expected attempts":float(n*w),
                        "Approved":float(n*w*a),"Declined":float(n*w*(1-a)),
                        "Business %":row.get("Business %"),"Technical %":row.get("Technical %")})
    yes,no = allocate(n,[approved,1-approved])
    result = {"Attempts":n,"Approval %":float(approved*100),"Approved":yes,"Declined":no,
              "Expected approvals":float(n*approved),"Expected declines":float(n*(1-approved)),
              "Business declines":float(n*bd) if has_bd else None,
              "Technical declines":float(n*td) if has_td else None}
    return result,pd.DataFrame(details)


def quick(n,a,b=None,t=None):
    return plan(n,[{"Bank":"All attempts","Share %":100,"Approval %":a,
                    "Business %":b,"Technical %":t}])[0]


def goals(n,current,target):
    a,z = rate(current),rate(target)
    n = count(n)
    return {"Current":float(n*a),"Target":float(n*z),"Additional":float(n*(z-a)),
            "Change pp":float(100*(z-a)),"Relative %":float(100*(z-a)/a) if a else None}


def required(desired,approval):
    desired = count(desired)
    a = rate(approval)
    if not desired:
        return 0
    if not a:
        raise ValueError("A positive target is unreachable at zero approval.")
    return ceil(desired/a)


def cases(n,low,base,high):
    if not rate(low)<=rate(base)<=rate(high):
        raise ValueError("Use low ≤ base ≤ high, between 0% and 100%.")
    records = []
    for name,value in zip(["Low","Base","High"],[low,base,high]):
        r = quick(n,value)
        records.append({"Case":name,"Approval %":value,"Approved":r["Approved"],
                        "Declined":r["Declined"],"Change from base":float(n*(rate(value)-rate(base)))})
    return pd.DataFrame(records)


def compare(plans):
    frame = pd.DataFrame(plans)
    frame["Approval count change"] = frame["Expected approvals"]-frame["Expected approvals"].iloc[0]
    frame["Decline change pp"] = frame["Approval %"].iloc[0]-frame["Approval %"]
    return frame
