import unittest
import json
from unittest.mock import patch, MagicMock
from urllib.error import HTTPError
from io import BytesIO
import sys
from datetime import date

from debate.finance import facts_for, metric, derived
from debate.research import (research, passages, filing_list, ticker, identity, ResearchError,
                             market_summary, read_sec)
from debate.engine import (new_run, advance, totals, validate, DebateError, POINT, STAGES,
                           JUDGE_SCHEMA, numeric_flags, api_call)
from debate.example import example
from debate.report import render, export

ACC = "0000000001-25-000009"
DOC = {"accession":ACC,"form":"10-Q","end":"2025-06-30"}


def obs(val,start="2025-04-01",end="2025-06-30",acc=ACC,form="10-Q"):
    row=dict(val=val,end=end,accn=acc,form=form)
    if start:
        row["start"]=start
    return row


def facts(*rows):
    return {"units":{"USD":list(rows)}}


def mapping(items):
    return {r["title"]:r for r in facts_for(items,DOC)}


def recent():
    return dict(form=["10-Q","10-Q/A","10-K","10-Q"],reportDate=["2025-06-30","2025-06-30","2024-12-31","2025-03-31"],
                filingDate=["2025-07-30","2025-08-01","2025-02-01","2025-04-22"],
                accessionNumber=[ACC,"0000000001-25-000010","0000000001-25-000002","0000000001-25-000004"],
                primaryDocument=["q2.htm","amend.htm","a.htm","q1.htm"])


class Accounting(unittest.TestCase):
    def test_quarter_not_ytd_or_different_filing(self):
        items=mapping({"Revenues":facts(obs(999,acc="wrong"),obs(200,"2025-01-01"),
                                       obs(100),obs(80,"2024-04-01","2024-06-30"),
                                       obs(160,"2024-01-01","2024-06-30")),
                       "OperatingIncomeLoss":facts(obs(20),obs(12,"2024-04-01","2024-06-30"))})
        self.assertEqual(items["Revenue"]["change"],"+25.00%")
        self.assertEqual(items["Operating margin"]["change"],"+5.00 pp")
        self.assertEqual(items["Revenue"]["start"],"2025-04-01")
        self.assertEqual(items["Revenue"]["before_start"],"2024-04-01")

    def test_ytd_cash_matching(self):
        rows=mapping({"NetCashProvidedByUsedInOperatingActivities":facts(obs(20),obs(45,"2025-01-01")),
                      "PaymentsToAcquirePropertyPlantAndEquipment":facts(obs(9,"2025-01-01"))})
        self.assertEqual(rows["Free cash flow"]["value"],36)
        self.assertIn("6M YTD",rows["Free cash flow"]["period"])

    def test_no_mixed_duration_fcf(self):
        rows=mapping({"NetCashProvidedByUsedInOperatingActivities":facts(obs(45,"2025-01-01")),
                      "PaymentsToAcquirePropertyPlantAndEquipment":facts(obs(7))})
        self.assertNotIn("Free cash flow",rows)

    def test_ambiguous_invalid_and_missing(self):
        self.assertEqual(mapping({"Revenues":facts(obs(99),obs(88))}),{})
        self.assertEqual(mapping({"Revenues":facts(obs(float("nan")))}),{})
        rows=mapping({"Revenues":facts(obs(5),obs(5),obs(7,"2024-01-01","2024-06-30"))})
        self.assertIsNone(rows["Revenue"]["prior"])
        self.assertNotIn("Operating margin",rows)

    def test_fiscal_year_53_weeks_and_prior_loss(self):
        annual={"form":"10-K","accession":ACC,"end":"2024-09-28"}
        inc=facts(obs(12,"2023-10-01","2024-09-28",form="10-K"),
                  obs(-10,"2022-09-25","2023-09-30",form="10-K"),
                  obs(201,"2024-06-30","2024-09-28",form="10-K"))
        item=facts_for({"NetIncomeLoss":inc},annual)[0]
        self.assertEqual((item["value"],item["prior"],item["change"]),(12,-10,None))

    def test_balance_and_units(self):
        rows=mapping({"AssetsCurrent":facts(obs(125,None)), "LiabilitiesCurrent":facts(obs(100,None)),
                      "EarningsPerShareDiluted":{"units":{"USD/shares":[obs(1.2)]}}})
        self.assertEqual(rows["Current ratio"]["value"],1.25)
        self.assertEqual(rows["Diluted EPS"]["display"],"$1.20")
        self.assertEqual(mapping({"EarningsPerShareDiluted":facts(obs(4))}),{})

    def test_no_zero_division(self):
        self.assertEqual(derived([metric("Revenue",0,10,"FY","USD",""),metric("Net income",7,4,"FY","USD","")]),[])


class Sources(unittest.TestCase):
    def test_input_validation(self):
        self.assertEqual(ticker(" brk.b "),"BRK-B")
        for bad in ("AAPL?x","../../oops","", "AAPL\nOther"):
            with self.assertRaises(ResearchError):
                ticker(bad)
        for bad in ("Contact","test a@example.com","bad\nName a@b.co"):
            with self.assertRaises(ResearchError):
                identity(bad)
        self.assertEqual(identity("Test Desk analyst@company.test"),"BullBear/1.0 Test Desk analyst@company.test")

    def test_filing_links_and_amendment(self):
        docs,amends=filing_list(recent(),"0000000001")
        self.assertEqual(len(amends),1)
        self.assertEqual([x["form"] for x in docs],["10-Q","10-K"])
        self.assertTrue(docs[0]["url"].endswith("/1/000000000125000009/q2.htm"))
        data=recent()
        data["reportDate"][2]="2025-12-31"
        docs,_=filing_list(data,1)
        self.assertEqual([x["form"] for x in docs],["10-K"])
        with self.assertRaises(ResearchError):
            filing_list({"form":["20-F"]},1)

    def test_visible_html_and_sections(self):
        blob=("<html><body><ix:header>"+("hidden "*100)+"</ix:header><script>"+("spam "*50)+"</script>"
              "<div>Item 1A. Risk Factors</div><p>"+("Supplier concentration. "*9)+"</p>"
              "<p style='display: none'>"+("secret "*20)+"</p><div>Item 7. Management’s Discussion and Analysis</div>"
              "<p>Sales rose by <ix:nonfraction>15%</ix:nonfraction> "+("due to new product mix. "*8)+"</p>"
              "<table><tr><td>"+("not narrative "*60)+"</td></tr></table></body></html>").encode()
        parts=passages(blob,"10-K")
        self.assertEqual({p["title"] for p in parts},{"Risk factors","Management discussion"})
        self.assertIn("15%",str(parts))
        for word in ("secret","spam","hidden","not narrative"):
            self.assertNotIn(word,str(parts))

    def test_provider_pipeline_with_market_failure(self):
        def fake(url,agent):
            self.assertIn("analyst@company.test",agent)
            if "company_tickers" in url:
                return b'{"0":{"ticker":"DEMO","cik_str":1,"title":"Demo"}}'
            if "submissions" in url:
                return json.dumps({"filings":{"recent":recent()}}).encode()
            if "companyfacts" in url:
                return json.dumps({"facts":{"us-gaap":{"Revenues":facts(obs(120)),
                            "OperatingIncomeLoss":facts(obs(10))}}}).encode()
            return b"<p>Item 1A. Risk Factors</p><p>"+b"Unexpected losses may arise. "*9+b"</p>"
        def no_quote(symbol):
            raise OSError
        p=research("DEMO","Test Desk analyst@company.test",fetch=fake,quote=no_quote)
        self.assertNotIn("analyst@",json.dumps(p))
        self.assertIn("Market data omitted",str(p["notes"]))
        self.assertIn("Amendment exists",str(p["notes"]))
        self.assertEqual(p["evidence"]["F1"]["value"],120)
        self.assertIn("T1",p["evidence"])
        self.assertIn("T2",p["evidence"])

    def test_market_pricing(self):
        fake=MagicMock()
        asset=fake.Ticker.return_value
        asset.history.return_value.iterrows.return_value=[
            (MagicMock(**{"date.return_value":date(2025,1,n)}),{"Close":v+1,"Adj Close":v})
            for n,v in enumerate([100,120,90,110],1)]
        asset.get_info.return_value={"trailingPE":20}
        with patch.dict(sys.modules,{"yfinance":fake}):
            rows,items=market_summary("DEMO")
        self.assertEqual(len(rows),4)
        self.assertIn("+10.00%",items[1]["text"])
        self.assertIn("-25.00%",items[2]["text"])
        self.assertIn("20.00",items[3]["text"])

    @patch("debate.research.urlopen",side_effect=HTTPError("url",429,"rate limit",{},None))
    def test_rate_limit_stops(self,opener):
        with self.assertRaisesRegex(ResearchError,"429"):
            read_sec("https://www.sec.gov/files/company_tickers.json","name contact@domain.test")
        self.assertEqual(opener.call_count,1)


class Debate(unittest.TestCase):
    def setUp(self):
        self.packet,self.written=example()
        self.run=new_run(self.packet,judge_model="gpt-4.1")

    def response(self,k):
        return {"status":"completed","output":[{"type":"message","content":[{"type":"output_text","text":json.dumps(self.written["results"][k])}]}],
                "usage":{"input_tokens":55,"output_tokens":33}}

    def test_full_sequence_isolated_context(self):
        requests=[]
        def provider(body,key):
            self.assertNotIn(key,json.dumps(body))
            requests.append(body)
            return self.response(STAGES[len(requests)-1])
        for _ in range(6):
            advance(self.packet,self.run,"not-a-real-secret",send=provider)
        self.assertEqual(len(requests),5)
        self.assertTrue(all(not r["store"] and r["text"]["format"]["strict"] for r in requests))
        self.assertEqual(requests[0]["input"],requests[1]["input"])
        self.assertEqual(requests[2]["input"],requests[3]["input"])
        self.assertNotIn("bull_reply",requests[3]["input"][0]["content"])
        self.assertIn("bull_reply",requests[4]["input"][0]["content"])
        self.assertEqual(requests[4]["model"],"gpt-4.1")
        self.assertEqual(self.run["score"],{"winner":"bull","bull":88.5,"bear":85.0})
        self.assertEqual(len(self.run["usage"]),5)
        self.assertNotIn("not-a-real-secret",render(self.packet,self.run))

    def test_interrupted_run_and_resume(self):
        advance(self.packet,self.run,"",send=lambda *_:self.response("bull_open"))
        with self.assertRaises(DebateError):
            advance(self.packet,self.run,"",send=lambda *_:{"status":"incomplete"})
        with self.assertRaisesRegex(DebateError,"declined"):
            advance(self.packet,self.run,"",send=lambda *_:{"status":"completed","output":[{"type":"message","content":[{"type":"refusal","refusal":"test"}]}]})
        self.assertEqual(list(self.run["results"]),["bull_open"])
        advance(self.packet,self.run,"",send=lambda *_:self.response("bear_open"))
        self.assertIn("bear_open",self.run["results"])
        self.packet["symbol"]="OTHER"
        with self.assertRaisesRegex(DebateError,"changed"):
            advance(self.packet,self.run,"")

    def test_bad_references(self):
        for ids in ([],["F900"],["F1","F1"],["M1"],["F1","F2","F3","F4","F5"]):
            with self.assertRaises(DebateError):
                validate({"text":"Test","refs":ids},POINT,dict(self.packet["evidence"],M1={}))
        validate({"text":"Supported","refs":["F1"]},POINT,self.packet["evidence"])

    def test_bad_score_and_tie(self):
        judge=self.written["results"]["judge"]
        for row in judge["scores"].values():
            row["bull"]=row["bear"]
        self.assertEqual(totals(judge)["winner"],"tie")
        for score in [11,-2,False,7.4]:
            judge["scores"]["evidence"]["bull"]=score
            with self.assertRaises(DebateError):
                validate(judge,JUDGE_SCHEMA,self.packet["evidence"])

    def test_xss_and_numeric_triage(self):
        self.assertFalse(export(self.packet,self.written)["flags"])
        self.packet["company"]='</script><img src=x onerror=alert(1)>'
        self.assertNotIn("</script><img",render(self.packet))
        flags=numeric_flags({"driver":{"text":"Margin was 990%","refs":["F1"]}},self.packet["evidence"])
        self.assertEqual(flags[0]["numbers"],["990%"])

    @patch("debate.engine.urlopen")
    def test_http_request_and_safe_errors(self,opener):
        opener.return_value.__enter__.return_value=BytesIO(b'{"status":"completed"}')
        self.assertEqual(api_call({"test":1},"private-key")["status"],"completed")
        request=opener.call_args.args[0]
        self.assertEqual(request.get_header("Authorization"),"Bearer private-key")
        self.assertEqual(request.full_url,"https://api.openai.com/v1/responses")
        self.assertNotIn(b"private-key",request.data)
        opener.side_effect=HTTPError("url",401,"private-key",{},None)
        with self.assertRaises(DebateError) as ctx:
            api_call({},"private-key")
        self.assertNotIn("private-key",str(ctx.exception))


if __name__=="__main__":
    unittest.main()
