"""Optional terminal runner. Only --debate sends requests to Anthropic."""
import argparse
from datetime import datetime,timezone
import json
import os
from pathlib import Path
import sys

from .engine import DEFAULT_MODEL, STAGES, LABELS, DebateError, new_run, advance
from .example import example
from .research import ResearchError, research
from .report import export, render


def main(argv=None):
    parser=argparse.ArgumentParser(description="Generate a self-contained equity debate report.")
    parser.add_argument("ticker", nargs="?", help="Omit for the offline Apple example.")
    parser.add_argument("--no-market",action="store_true",help="Skip Yahoo Finance.")
    parser.add_argument("--debate",action="store_true",help="Run five paid Claude calls.")
    parser.add_argument("--months",type=int,choices=(3,6,12,24,36),default=12)
    parser.add_argument("--out",type=Path,default=Path("reports"))
    options=parser.parse_args(argv)
    if not options.ticker and options.debate:
        parser.error("--debate requires a ticker")
    key=os.getenv("ANTHROPIC_API_KEY","").strip()
    if options.debate and not key:
        parser.error("Set ANTHROPIC_API_KEY before using --debate")
    run=None
    try:
        if options.ticker:
            packet=research(options.ticker,os.getenv("SEC_USER_AGENT",""),not options.no_market)
        else:
            packet,run=example()
    except ResearchError as error:
        print(error,file=sys.stderr)
        return 1
    stamp=datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S-%f")
    options.out.mkdir(parents=True,exist_ok=True)
    base=options.out/(packet["symbol"]+"-"+stamp)
    def save():
        base.with_suffix(".json").write_text(json.dumps(export(packet,run),indent=2),encoding="utf-8")
        base.with_suffix(".html").write_text(render(packet,run),encoding="utf-8")
    if options.debate:
        try:
            run=new_run(packet,options.months,os.getenv("CLAUDE_MODEL",DEFAULT_MODEL),os.getenv("CLAUDE_JUDGE_MODEL"))
            for i,stage in enumerate(STAGES):
                print(f"{i+1}/5  {LABELS[i]}",flush=True)
                advance(packet,run,key)
                save()
        except DebateError as error:
            save()
            print(f"{error} Partial data saved in {base.with_suffix('.json')}",file=sys.stderr)
            return 1
    save()
    print(base.with_suffix(".html").resolve())
    return 0


if __name__=="__main__":
    raise SystemExit(main())
