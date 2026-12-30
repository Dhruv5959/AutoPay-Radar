"""A calendar-month simulation with integer paise and explicit event ordering."""
import calendar
from datetime import date
from decimal import Decimal, InvalidOperation
import pandas as pd
from .business import count

TYPES=["AUTOPAY","PLANNED_EXPENSE","INCOME"]
CATEGORIES=["EMI","Insurance","Subscription","Rent","Electricity","Mobile bill","Internet","SIP","Credit card payment","Other"]


def paise(value):
    try:
        amount=Decimal(str(value))
        if not amount.is_finite() or not 0<=amount<=10**12 or amount.as_tuple().exponent < -2:
            raise ValueError
        return int(amount*100)
    except (ValueError,InvalidOperation):
        raise ValueError("Use a non-negative rupee amount with at most two decimals.") from None


def money(p):
    whole,fraction=divmod(abs(int(p)),100)
    digits=str(whole)
    groups=[digits[-3:]]
    digits=digits[:-3]
    while digits:
        groups.insert(0,digits[-2:])
        digits=digits[:-2]
    return ("−" if p<0 else "")+"₹"+",".join(groups)+(f".{fraction:02}" if fraction else "")


def prepare(rows,year,month):
    last=calendar.monthrange(year,month)[1]
    events=[]
    for i,row in enumerate(rows):
        name=row.get("Name")
        if not isinstance(name,str) or not name.strip() or row.get("Type") not in TYPES:
            raise ValueError(f"Row {i+1} needs a name and event type.")
        day=count(row.get("Day"))
        amount=paise(row.get("Amount"))
        if not 1<=day<=31 or not amount:
            raise ValueError(f"Row {i+1} needs a day from 1 to 31 and a positive amount.")
        events.append(dict(id=i,day=min(day,last),original=day,name=name.strip(),amount=amount,
                           kind=row["Type"],category=row.get("Category") or "Other"))
    return events


def simulate(opening,events,credits_first=False):
    """Track the spendable balance and two independent fully paid paths."""
    if not isinstance(opening,int) or opening<0:
        raise ValueError("Invalid opening balance.")
    order=["INCOME",*TYPES[:2]] if credits_first else TYPES
    balance=full=auto=minimum=opening
    buffer=auto_buffer=outstanding=unfunded=paid=income=scheduled=expenses=0
    ledger=[]
    difficulties={}
    payments=0
    for event in sorted(events,key=lambda e:(e["day"],order.index(e["kind"]))):
        kind,amount=event["kind"],event["amount"]
        before=balance
        delta=amount if kind=="INCOME" else -amount
        full+=delta
        if kind!="PLANNED_EXPENSE":
            auto+=delta
        buffer=max(buffer,-full)
        auto_buffer=max(auto_buffer,-auto)
        shortage=max(0,-(balance+delta))
        if not shortage:
            balance+=delta
        else:
            difficulties[event["id"]]=event["name"]
        if kind=="INCOME":
            income+=amount
            status="Income"
        elif kind=="AUTOPAY":
            payments+=1
            scheduled+=amount
            paid+=int(not shortage)
            outstanding+=amount if shortage else 0
            status="Simulated bounce" if shortage else "Paid"
        else:
            expenses+=amount
            unfunded+=amount if shortage else 0
            status="Planned expense shortfall" if shortage else "Expense paid"
        minimum=min(minimum,balance)
        ledger.append({"Day":event["day"],"Event":event["name"],"Category":event["category"],
            "Type":kind,"Amount":amount,"Before":before,"After":balance,"Status":status,
            "Shortfall":shortage,"Outstanding":outstanding,"Fully funded path":full,
            "AutoPay path":auto,"Explanation":f"Short by {money(shortage)} · left unpaid" if shortage else
                ("Credit received" if kind=="INCOME" else "Covered at due time")})
    return dict(opening=opening,closing=balance,scheduled=scheduled,expenses=expenses,income=income,
                bounces=payments-paid,outstanding=outstanding,unfunded=unfunded,minimum=minimum,
                buffer=buffer,auto_buffer=auto_buffer,paid=paid,payments=payments,
                readiness=100*paid/payments if payments else None,difficulties=difficulties,ledger=ledger)


def sweep(opening,events,credits_first,selected):
    if not any(e["id"]==selected and e["kind"]=="AUTOPAY" for e in events):
        raise ValueError("Choose a scheduled payment.")
    baseline=simulate(opening,events,credits_first)
    results=[]
    for day in range(1,29):
        trial=[dict(e,day=day) if e["id"]==selected else e for e in events]
        run=simulate(opening,trial,credits_first)
        new=[f"{name} (row {i+1})" for i,name in run["difficulties"].items() if i not in baseline["difficulties"]]
        results.append(dict(Day=day,Buffer=run["buffer"],Bounces=run["bounces"],Closing=run["closing"],
            Outstanding=run["outstanding"],Unfunded=run["unfunded"],New=", ".join(new) or "—"))
    return pd.DataFrame(results)


def fees(bounces,bank,lender,other,override=None):
    n=count(bounces if override is None else override)
    costs=[n*paise(v) for v in (bank,lender,other)]
    return {"Count":n,"Bank":costs[0],"Lender":costs[1],"Other":costs[2],"Total":sum(costs)}
