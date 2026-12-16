"""Exercise UI control flow with a substitute widget layer, plus real CLI file generation."""
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import MagicMock, patch
import sys
import runpy
import io
import contextlib

from debate.example import example
from debate.__main__ import main
from debate.engine import advance,STAGES


class Session(dict):
    __getattr__=dict.__getitem__
    __setattr__=dict.__setitem__


class Entrypoints(unittest.TestCase):
    def test_cli(self):
        with TemporaryDirectory() as d, contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(main(["--out",d]),0)
            html,=Path(d).glob("*.html")
            record=json.loads(html.with_suffix(".json").read_text(encoding="utf8"))
            self.assertEqual(record["run"]["score"]["bull"],88.5)
            self.assertIn("Apple Inc.",html.read_text(encoding="utf8"))

    def interface(self,st):
        st.cache_data.side_effect=lambda **kwargs:lambda f:f
        with patch.dict(sys.modules,{"streamlit":st}):
            runpy.run_path(str(Path(__file__).resolve().parents[1]/"app.py"))

    def test_example_screen(self):
        st=MagicMock()
        st.radio.return_value="Apple example"
        self.interface(st)
        self.assertEqual(st.download_button.call_count,2)
        self.assertIn("Apple Inc.",st.iframe.call_args.args[0])
        st.form_submit_button.assert_not_called()

    def test_live_screen_with_stubbed_providers(self):
        st=MagicMock()
        st.radio.return_value="Live research"
        st.session_state=Session()
        st.form_submit_button.return_value=True
        st.text_input.side_effect=["AAPL","Desk valid@domain.test","gpt-4.1",""]
        st.selectbox.return_value=12
        st.checkbox.return_value=False
        st.button.side_effect=lambda label,**kw:label=="Run AAPL debate"
        packet,example_run=example()
        packet["demo"]=False
        def next_turn(p,r,key):
            def send(*_):
                stage=STAGES[len(r["results"])]
                return {"output":[{"type":"message","content":[{"type":"output_text","text":json.dumps(example_run["results"][stage])}]}],
                        "status":"completed"}
            advance(p,r,key,send)
        with patch.dict(os.environ,{"OPENAI_API_KEY":"test-only-credential"}), \
                patch("debate.research.research",return_value=packet) as load, \
                patch("debate.engine.advance",side_effect=next_turn) as turn:
            self.interface(st)
        load.assert_called_once_with("AAPL","Desk valid@domain.test",False)
        self.assertEqual(turn.call_count,5)
        self.assertEqual(st.session_state.session_run["score"]["winner"],"bull")
        self.assertNotIn("test-only-credential",st.iframe.call_args.args[0])
        self.assertNotIn("valid@domain.test",st.iframe.call_args.args[0])
        st.rerun.assert_called_once()
