"""Public SEC and market data. No model access or credentials needed to review evidence."""
import gzip
import json
import math
import re
import threading
import time
from datetime import date, datetime, timezone
from io import BytesIO
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from lxml import etree, html

from .finance import facts_for


class ResearchError(Exception):
    pass


def ticker(raw):
    name = raw.strip().upper().replace(".", "-")
    if not re.fullmatch(r"[A-Z][A-Z0-9]{0,8}(?:-[A-Z0-9]{1,4})?", name):
        raise ResearchError("Enter a US exchange ticker such as MSFT or BRK.B.")
    return name


def identity(value):
    value = value.strip()
    if (not re.fullmatch(r"[ -~]{5,150}", value)
            or not re.search(r"\S+[ ]+[^ @]+@[^ @]+\.[A-Za-z]{2,}$", value)
            or re.search(r"@example\.(org|com|net)$", value, re.I)):
        raise ResearchError("Enter your real name or organisation followed by a contact email for SEC requests.")
    return "BullBear/1.0 " + value


_gate = threading.Lock()
_next = 0.0


def pace():
    global _next
    with _gate:
        time.sleep(max(0, _next - time.monotonic()))
        _next = time.monotonic() + 0.25


def read_sec(url, agent):
    cap = 64 * 1024 * 1024
    for attempt in range(3):
        pace()
        try:
            req = Request(url, headers={"User-Agent": agent, "Accept-Encoding": "gzip"})
            with urlopen(req, timeout=25) as response:
                blob = response.read(cap+1)
                if response.headers.get("Content-Encoding") == "gzip":
                    with gzip.GzipFile(fileobj=BytesIO(blob)) as stream:
                        blob = stream.read(cap+1)
                if len(blob) > cap:
                    raise ResearchError("This SEC response exceeds the 64 MiB limit.")
                return blob
        except HTTPError as err:
            if err.code in (403, 429):
                raise ResearchError(f"SEC returned {err.code}. Check your SEC identity and wait before retrying.") from None
            if err.code not in (500, 502, 503, 504) or attempt == 2:
                raise ResearchError(f"SEC returned HTTP {err.code}.") from None
        except (OSError, URLError, EOFError):
            if attempt == 2:
                raise ResearchError("Could not reach SEC EDGAR. Check your connection and retry.") from None
        time.sleep(2 ** attempt)


def filing_list(recent, cik):
    docs = []
    for i, form in enumerate(recent.get("form", [])):
        if form not in ("10-K", "10-Q", "10-K/A", "10-Q/A"):
            continue
        try:
            end, filed, acc, fn = (recent[key][i] for key in
                                    ("reportDate", "filingDate", "accessionNumber", "primaryDocument"))
            date.fromisoformat(end)
            date.fromisoformat(filed)
            if not re.fullmatch(r"\d{10}-\d{2}-\d{6}", acc) or not re.fullmatch(r"[\w.-]+\.html?", fn, re.I):
                continue
            url = f"https://www.sec.gov/Archives/edgar/data/{int(cik)}/{acc.replace('-','')}/{fn}"
            docs.append(dict(form=form, accession=acc, end=end, filed=filed, url=url))
        except (ValueError, KeyError, IndexError, TypeError):
            continue
    docs.sort(key=lambda x:(x["end"], x["filed"]), reverse=True)
    selected = []
    for form in ("10-Q", "10-K"):
        row = next((x for x in docs if x["form"] == form), None)
        if row:
            selected.append(row)
    selected.sort(key=lambda x:x["end"], reverse=True)
    if len(selected) == 2 and selected[0]["form"] == "10-K":
        selected.pop()
    if not selected:
        raise ResearchError("No recent US 10-K or 10-Q found. Foreign filers and funds may use other forms.")
    amended = [x for x in docs if any(x["form"] == d["form"] + "/A" and
                                       x["end"] == d["end"] for d in selected)]
    return selected, amended


# Segment the rendered narrative, excluding tables, XBRL header data and invisible tags.
def passages(blob, form):
    root = html.fromstring(blob, parser=html.HTMLParser(encoding="utf-8", no_network=True))
    for node in list(root.iter()):
        if not isinstance(node.tag, str):
            continue
        tag = node.tag.lower()
        style = re.sub(r"\s+", "", node.get("style", "").lower())
        if (tag in {"script","style","ix:header","ix:hidden","head","table","noscript","svg","template"}
                or tag.startswith("xbrli:") or "display:none" in style or "visibility:hidden" in style
                or "hidden" in node.attrib):
            if node.getparent() is not None:
                node.drop_tree()
        elif tag in {"div","p","li","br","h1","h2","h3","h4","section","article","hr"}:
            node.tail = "\n" + (node.tail or "")
            if tag != "br":
                node.text = "\n" + (node.text or "")
    lines = [" ".join(t.split()) for t in root.text_content().splitlines() if t.strip()]
    modes = {"Risk factors": [], "Management discussion": [], "Business": [], "Other narrative": []}
    active = "Other narrative"
    item = "7" if form == "10-K" else "2"
    for idx, line in enumerate(lines):
        if len(line) <= 220:
            head = line.lower().replace("’","'").strip(" .:–-")
            if re.fullmatch(r"item\s+\d+[a-z]?", head) and idx+1 < len(lines):
                head += " " + lines[idx+1].lower()[:100]
            if re.match(r"^(?:item\s*1a[\s.:\-–]*)?risk factors\b", head):
                active = "Risk factors"
            elif re.match(r"^(?:item\s*"+item+r"[\s.:\-–]*)?management.{0,4}\s+discussion", head):
                active = "Management discussion"
            elif form == "10-K" and re.match(r"^item\s*1[\s.:\-–]+business\b", head):
                active = "Business"
            elif re.match(r"^item\s+\d+[a-z]?\b", head):
                active = "Other narrative"
        if len(line) < 105 or not re.search(r"[a-z]{4}",line) or re.search(
                r"forward.looking statements|table of contents|incorporated by reference|^pursuant to", line, re.I):
            continue
        if len(line) > 720:
            stop = line.rfind(". ", 240, 710)
            line = line[:stop+1] if stop > 0 else line[:710].rsplit(" ",1)[0] + "…"
        if line not in modes[active]:
            modes[active].append(line)
    chosen = []
    for block, n in [("Management discussion",5),("Risk factors",4),("Business",2),("Other narrative",3)]:
        if block == "Other narrative" and len(chosen) >= 4:
            continue
        pool = modes[block]
        # A range of topics, rather than just the boilerplate at the start of a section.
        if block == "Management discussion":
            pool.sort(key=lambda s: -sum(bool(re.search(term,s,re.I)) for term in
                       [r"\d", r"increas|decreas|grew|declin", r"driv|due to|primarily",
                        r"revenue|sales|margin|operating|cash flow", r"segment|demand|price|volume"]))
        elif len(pool) > n:
            pool = [pool[i*len(pool)//n] for i in range(n)]
        for line in pool[:n]:
            chosen.append({"title":block, "text":line, "detail":"Extract from filing HTML · inferred section"})
    return chosen


def market_summary(symbol):
    import yfinance as yf
    asset = yf.Ticker(symbol)
    frame = asset.history(period="1y", interval="1d", auto_adjust=False, actions=False, timeout=12)
    rows = []
    for day, row in frame.iterrows():
        close, adj = float(row["Close"]), float(row["Adj Close"])
        if all(math.isfinite(v) and v > 0 for v in (close,adj)):
            rows.append([day.date().isoformat(), close, adj])
    if len(rows) < 2:
        raise ValueError("No history")
    start, end = rows[0][0], rows[-1][0]
    peak, draw = 0, 0
    for _, _, adj in rows:
        peak = max(peak,adj)
        draw = min(draw, adj/peak - 1)
    ret = rows[-1][2] / rows[0][2] - 1
    items = [("Last close", f"{rows[-1][1]:,.2f} on {end} (listing currency, unadjusted for dividends)"),
             ("Adjusted return", f"{ret:+.2%} from {start} to {end}"),
             ("Max drawdown", f"{draw:.2%} on adjusted closes from {start} to {end}")]
    try:
        pe = float(asset.get_info().get("trailingPE"))
        if math.isfinite(pe) and pe > 0:
            items.append(("Trailing P/E", f"{pe:.2f}× as retrieved from Yahoo Finance"))
    except Exception:
        pass
    return rows, [{"title":k,"text": k+" · "+v, "detail":"Yahoo Finance via yfinance · may be delayed",
                   "url":f"https://finance.yahoo.com/quote/{symbol}/history/"} for k,v in items]


def assemble(symbol, company, cik, docs, blocks, notes, market=None, demo=False):
    evidence = {}
    for d, group in zip(docs, blocks, strict=True):
        for r in group:
            label = "F" if "value" in r else "T"
            ident = label + str(1 + sum(i.startswith(label) for i in evidence))
            evidence[ident] = dict(r, form=d["form"], filed=d["filed"], report=d["end"], url=d["url"])
    if len(evidence) < 3:
        raise ResearchError("Too little SEC evidence to support opposing arguments. No debate was run.")
    rows = []
    if market:
        rows, items = market
        for i, item in enumerate(items, 1):
            evidence[f"M{i}"] = item
    return dict(symbol=symbol, company=company, cik=cik, filings=docs, evidence=evidence, prices=rows,
                notes=notes, demo=demo, captured=docs[0]["filed"] if demo else
                datetime.now(timezone.utc).isoformat(timespec="seconds"))


def research(symbol, contact, include_market=True, fetch=read_sec, quote=market_summary):
    symbol, agent = ticker(symbol), identity(contact)
    def get(path):
        try:
            obj = json.loads(fetch(path, agent))
            if isinstance(obj, dict):
                return obj
        except (ValueError, TypeError):
            pass
        raise ResearchError("EDGAR did not return the expected JSON. Try again later.")
    index = get("https://www.sec.gov/files/company_tickers.json")
    listing = next((x for x in index.values() if x["ticker"].upper() == symbol), None)
    if listing is None:
        raise ResearchError(f"{symbol} was not found in the SEC ticker directory.")
    cik = f"{int(listing['cik_str']):010d}"
    subs = get(f"https://data.sec.gov/submissions/CIK{cik}.json")
    docs, amended = filing_list(subs.get("filings",{}).get("recent",{}), cik)
    notes, blocks = [], []
    if amended:
        notes.append("Amendment exists. Review it before relying on the original filing. " +
                     " / ".join(d["url"] for d in amended))
    if (datetime.now(timezone.utc).date()-date.fromisoformat(docs[0]["filed"])).days > 180:
        notes.append("Most recent supported filing is more than 180 days old.")
    try:
        facts = get(f"https://data.sec.gov/api/xbrl/companyfacts/CIK{cik}.json").get("facts",{}).get("us-gaap",{})
    except ResearchError as e:
        if "403" in str(e) or "429" in str(e):
            raise
        facts = {}
        notes.append(str(e))
    for doc in docs:
        data = facts_for(facts, doc)
        if not data:
            notes.append(f"No matching standard US GAAP facts for {doc['form']}.")
        try:
            text = passages(fetch(doc["url"],agent),doc["form"])
        except (ResearchError, etree.Error, ValueError) as exc:
            if isinstance(exc, ResearchError) and ("403" in str(exc) or "429" in str(exc)):
                raise
            text = []
        if not text:
            notes.append(f"No usable {doc['form']} narrative. Check the filing link directly.")
        blocks.append(data+text)
    market = None
    if include_market:
        try:
            market = quote(symbol)
            if (datetime.now(timezone.utc).date()-date.fromisoformat(market[0][-1][0])).days > 7:
                notes.append("Latest market observation is more than seven days old.")
        except Exception:
            notes.append("Yahoo Finance history unavailable. Market data omitted.")
    return assemble(symbol, subs.get("name") or listing["title"], cik, docs, blocks, notes, market)
