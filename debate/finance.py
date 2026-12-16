"""Select comparable consolidated facts from a single filing accession."""
from datetime import date
from math import isfinite

# Most specific sales tag first. No summing components or guessing custom tags.
TAGS = {
    "Revenue": ("RevenueFromContractWithCustomerExcludingAssessedTax", "Revenues",
                "SalesRevenueNet", "RevenueFromContractWithCustomerIncludingAssessedTax"),
    "Gross profit": ("GrossProfit",),
    "Operating income": ("OperatingIncomeLoss",),
    "Net income": ("NetIncomeLoss", "ProfitLoss"),
    "Diluted EPS": ("EarningsPerShareDiluted",),
    "R&D expense": ("ResearchAndDevelopmentExpense",),
    "Operating cash flow": ("NetCashProvidedByUsedInOperatingActivities",),
    "Capital spending": ("PaymentsToAcquirePropertyPlantAndEquipment",),
    "Cash and equivalents": ("CashAndCashEquivalentsAtCarryingValue",),
    "Current assets": ("AssetsCurrent",),
    "Current liabilities": ("LiabilitiesCurrent",),
    "Total assets": ("Assets",),
    "Total liabilities": ("Liabilities",),
}
INSTANT = {"Cash and equivalents", "Current assets", "Current liabilities",
           "Total assets", "Total liabilities"}
CASH = {"Operating cash flow", "Capital spending"}


def number(x, unit):
    if unit == "USD":
        for scale, suffix in [(1e12, "T"), (1e9, "B"), (1e6, "M"), (1e3, "K"), (1, "")]:
            if abs(x) >= scale or scale == 1:
                return f"{'-' if x < 0 else ''}" + "$" + f"{abs(x)/scale:,.3f}".rstrip("0").rstrip(".") + suffix
    if unit == "USD/shares":
        return f"$" + format(x, ",.2f")
    return f"{x:.2f}" + ("%" if unit == "%" else "×")


def metric(title, value, prior, period, unit, detail, start="", end="", before="", before_start=""):
    delta = None
    if prior is not None:
        if unit == "%":
            delta = f"{value-prior:+.2f} pp"
        elif prior > 0:
            delta = f"{100*(value/prior-1):+.2f}%"
    display = number(value, unit)
    sentence = f"{period} · {title} {display}"
    if prior is not None:
        sentence += f" vs {number(prior,unit)} a year earlier"
        if delta:
            sentence += f" ({delta})"
    return dict(title=title, value=value, prior=prior, display=display, unit=unit,
                period=period, change=delta, detail=detail, text=sentence,
                start=start, end=end, before=before, before_start=before_start)


def _pair(rows, doc, name):
    target = date.fromisoformat(doc["end"])
    year = doc["form"] == "10-K"
    points = {}
    for row in rows:
        if row.get("accn") != doc["accession"] or row.get("form") != doc["form"]:
            continue
        try:
            end = date.fromisoformat(row["end"])
            offset = (target - end).days
            if offset != 0 and not 350 <= offset <= 380:
                continue
            value = float(row["val"])
            if not isfinite(value):
                continue
            if name in INSTANT:
                if row.get("start"):
                    continue
                days = 0
            else:
                days = (end - date.fromisoformat(row["start"])).days + 1
                if year:
                    if not 350 <= days <= 380:
                        continue
                elif name in CASH:
                    if not any(lo <= days <= hi for lo, hi in [(76,105),(165,200),(255,295)]):
                        continue
                elif not 76 <= days <= 105:
                    continue
            key = (offset, days, row.get("start", ""), row["end"])
            points.setdefault(key, set()).add(value)
        except (KeyError, TypeError, ValueError):
            continue
    # Choose the longest year-to-date cash flow when both Q and YTD are present.
    current = [k for k in points if k[0] == 0]
    if not current:
        return
    now = max(current, key=lambda k:k[1])
    if len(points[now]) != 1:
        return
    candidates = [k for k in points if k[0] > 0 and abs(k[1]-now[1]) <= 10]
    prev = min(candidates, key=lambda k: (abs(k[0]-365), abs(k[1]-now[1]))) if candidates else None
    if prev and len(points[prev]) != 1:
        prev = None
    scope = ("As of" if not now[1] else "FY" if year else "Quarter" if now[1] <= 105
             else "6M YTD" if now[1] <= 200 else "9M YTD")
    return (next(iter(points[now])), next(iter(points[prev])) if prev else None,
            scope + " " + now[3], now[2], now[3], prev[3] if prev else "", prev[2] if prev else "")


def derived(rows):
    out = []
    lookup = {r["title"]: r for r in rows}
    for title, lhs, rhs, unit, fn in [
        ("Gross margin", "Gross profit", "Revenue", "%", lambda a,b: 100*a/b),
        ("Operating margin", "Operating income", "Revenue", "%", lambda a,b: 100*a/b),
        ("Net margin", "Net income", "Revenue", "%", lambda a,b: 100*a/b),
        ("Free cash flow", "Operating cash flow", "Capital spending", "USD", lambda a,b: a-b),
        ("Current ratio", "Current assets", "Current liabilities", "ratio", lambda a,b: a/b),
    ]:
        a, b = lookup.get(lhs), lookup.get(rhs)
        if not a or not b or a["period"] != b["period"] or a["start"] != b["start"]:
            continue
        def valid(x):
            return x is not None and (x >= 0 if unit == "USD" else x > 0)
        if not valid(b["value"]):
            continue
        prior = None
        if (a["prior"] is not None and valid(b["prior"]) and a["before"] == b["before"]
                and a["before_start"] == b["before_start"]):
            prior = fn(a["prior"], b["prior"])
        formula = lhs + (" − " if unit == "USD" else " ÷ ") + rhs
        out.append(metric(title, fn(a["value"],b["value"]), prior, a["period"], unit,
                          "Calculated · " + formula + (" × 100" if unit=="%" else ""),
                          a["start"], a["end"], a["before"] if prior is not None else "",
                          a["before_start"] if prior is not None else ""))
    return out


def facts_for(facts, doc):
    rows = []
    for name, tags in TAGS.items():
        unit = "USD/shares" if name == "Diluted EPS" else "USD"
        for tag in tags:
            pair = _pair(facts.get(tag, {}).get("units", {}).get(unit, []), doc, name)
            if pair:
                cur, prev, period, start, end, before, before_start = pair
                rows.append(metric(name, cur, prev, period, unit, "us-gaap:" + tag,
                                   start, end, before, before_start))
                break
    return rows + derived(rows)
