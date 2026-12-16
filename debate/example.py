"""A manually authored historical example. No simulated Claude responses in live mode."""
from .finance import metric, derived
from .research import assemble
from .engine import RUBRIC, STAGES, new_run, totals, validate, build_turn


def example():
    doc = dict(form="10-K",end="2024-09-28",filed="2024-11-01",accession="0000320193-24-000123",
               url="https://www.sec.gov/Archives/edgar/data/320193/000032019324000123/aapl-20240928.htm")
    income,flow,md = "Item 8 · Statements of operations","Item 8 · Cash flows","Item 7 · Net sales"
    data = [
        ("Revenue",391035,383285,income),("Gross profit",180683,169148,income),
        ("Operating income",123216,114301,income),("Net income",93736,96995,income),
        ("Diluted EPS",6.08,6.13,income),("Operating cash flow",118254,110543,flow),
        ("Capital spending",9447,10959,flow),("Services revenue",96169,85200,md),
        ("Products revenue",294866,298085,income),("Greater China sales",66952,72559,"Item 7 · Segments"),
        ("iPhone sales",201183,200583,md)]
    rows = []
    for title,now,before,source in data:
        eps = title=="Diluted EPS"
        scale = 1 if eps else 1_000_000
        rows.append(metric(title,now*scale,before*scale,"FY 2024-09-28","USD/shares" if eps else "USD",
                           source,"2023-10-01",doc["end"],"2023-09-30","2022-09-25"))
    rows.extend(derived(rows))
    for heading, text in [
        ("Gross margin","Services earned a 73.9% gross margin in FY2024 against 37.2% for Products. The prior-year figures were 70.8% and 36.5%."),
        ("Income taxes","Apple recorded a $10.2B net, one-time tax charge related to the State Aid decision."),
        ("Greater China","Apple attributed the regional decline mainly to iPhone and iPad sales. A weaker renminbi also reduced reported revenue."),
        ("Margin risk","Apple cautioned that gross margins could fluctuate and face downward pressure.")]:
        rows.append(dict(title=heading,detail="Item 7 · Summary of disclosure",text=text))
    packet = assemble("AAPL","Apple Inc.","0000320193",[doc],[rows],[],demo=True)
    state = new_run(packet)
    state.update(model="Written example",judge_model="Written example",started=doc["filed"])
    def p(text,*refs):
        return dict(text=text,refs=list(refs))
    result = {
        "bull_open":{
            "headline":"Services can lift profit even when devices stall.",
            "driver":p("Services sales grew from $85.2B to $96.169B. At a 73.9% gross margin, each dollar of Services revenue generated almost twice the gross profit of a dollar of products.","F8","T1"),
            "economics":p("Operating income rose to $123.216B on just 2.02% revenue growth. Free cash flow also rose, so the improvement shows up in cash as well as operating profit.","F3","F1","F15"),
            "valuation":p("A shareholder could justify paying more per dollar of profit if that mix shift persists. Without a share price, I can defend the earnings mechanism but cannot say how much upside remains.","F8","T1"),
            "question":p("If device weakness is already hurting the franchise, why did operating cash flow rise from $110.543B to $118.254B?","F6")},
        "bear_open":{
            "headline":"One growing segment is carrying the business.",
            "driver":p("Products revenue shrank from $298.085B to $294.866B. Services added more revenue than the entire company did. A slowdown there would leave little room for another weak device year.","F9","F8","F1"),
            "economics":p("Greater China sales fell to $66.952B. Currency played a part, but Apple also cited lower iPhone and iPad sales. A currency recovery alone may leave the product problem intact.","F10","T3"),
            "valuation":p("A premium would depend on sustained margin gains. If Services margins level off while product sales keep falling, the profit growth a premium requires could be hard to deliver. The filing alone cannot establish that premium.","T1","T4","F9"),
            "question":p("How long can Services offset weaker product sales when the product base is still so much larger?","F8","F9")},
        "bull_reply":{
            "answer":p("We cannot infer a duration from one comparison. But even flat product revenue would leave room for profit growth if high-margin Services keep expanding.","F8","F9","T1"),
            "rebuttal":p("The regional decline is real. Globally, iPhone revenue held up at $201.183B against $200.583B a year earlier. That weakens the argument that a regional setback signals a broad device decline.","F11","F10"),
            "concession":p("Lower capital spending helped free cash flow. I would put more weight on the improvement in operating cash flow than on the full change in free cash flow.","F6","F7","F15"),
            "test":p("I would revisit the case if Services sales grew but consolidated operating margin fell year over year. That would challenge the mix argument directly.","F8","F13")},
        "bear_reply":{
            "answer":p("Operating cash flow improved. The bear case rests on what has to repeat to sustain that improvement, especially when consolidated sales growth depends on Services.","F6","F8","F1"),
            "rebuttal":p("Services already earn a 73.9% gross margin. Another year of improvement is possible, but treating the last increase as repeatable ignores Apple's own margin warning.","T1","T4"),
            "concession":p("The fall in net income overstates the operating weakness. A $10.2B one-time tax charge affected the comparison, while operating income increased.","F4","T2","F3"),
            "test":p("If product sales return to year-over-year growth and Services hold their margin, the dependence on a single source of growth would ease.","F9","T1")},
    }
    scores = [
        (9,9,p("Both sides use the segment disclosures and separate the change in profit from the change in sales.","F8","F9","F3")),
        (9,8,p("The bull connects business mix to realised operating profit. The bear explains concentration but has less evidence about when Services might slow.","T1","F3","F8")),
        (9,8,p("The bull answers the device objection with worldwide iPhone sales. The bear acknowledges stronger cash flow without explaining its source.","F11","F6")),
        (8,9,p("The bear separates tax effects from operations and gives a clear test for a broader recovery. The bull still relies on sustained Services growth.","T2","F9","F8"))]
    result["judge"] = dict(scores={k:dict(bull=a,bear=b,**point) for k,(a,b,point) in zip(RUBRIC,scores)},
        synthesis=p("The bull better explains why profit grew faster than sales. The bear shows how much depends on Services, but gives less evidence that this source of growth is about to weaken.","F3","F1","F8"),
        audit=p("Neither side has a market price in this example. The filing supports a debate about earnings quality, but cannot establish whether the stock was cheap or expensive.","F5","F15"),
        watch=p("Compare Services gross margin, product sales and consolidated operating margin in the next report. If Services keep growing while operating margin slips, the bull will need a different explanation.","T1","F9","F13"))
    for k in STAGES:
        validate(result[k],build_turn(k,packet,state)["output_config"]["format"]["schema"],packet["evidence"])
        state["results"][k] = result[k]
    state["score"] = totals(result["judge"])
    return packet,state
