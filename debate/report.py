"""Render the same portable, self-contained report in Streamlit and offline."""
import json
from pathlib import Path
from .engine import RUBRIC, numeric_flags


def export(packet, run=None):
    results = (run or {}).get("results",{})
    return dict(schema_version=1,research=packet,run=run,rubric=RUBRIC,
                flags=numeric_flags(results,packet["evidence"]))


def render(packet, run=None):
    raw = json.dumps(export(packet,run),ensure_ascii=True,allow_nan=False)
    safe = raw.replace("<",r"\u003c").replace(">",r"\u003e").replace("&",r"\u0026")
    template = Path(__file__).with_name("report.html").read_text(encoding="utf-8")
    return template.replace("__PAYLOAD__",safe)
