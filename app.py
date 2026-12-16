"""Local Streamlit entry point. The report also works as an offline HTML file."""
import os
import json
import streamlit as st

from debate.research import research, ResearchError, identity, ticker
from debate.engine import DEFAULT_MODEL, STAGES, LABELS, DebateError, advance, new_run
from debate.example import example
from debate.report import render, export

st.set_page_config(page_title="Bull vs Bear", page_icon="⚖️", layout="wide",
                   initial_sidebar_state="expanded")
st.markdown("""<style>
.block-container{padding:3.5rem 1.25rem 1rem;max-width:1380px}
[data-testid="stSidebar"] h2{font-family:Georgia,serif;font-weight:500;letter-spacing:-.5px}
[data-testid="stSidebar"] .stButton button{width:100%}
</style>""",unsafe_allow_html=True)


@st.cache_data(ttl=900, max_entries=20, show_spinner=False)
def snapshot(symbol, market, _contact):
    # The cached object only contains public financial data. Never cache API keys.
    return research(symbol,_contact,market)


def process(packet, run, key):
    progress = st.progress(len(run["results"])/5,text="Preparing the record")
    for i, stage in enumerate(STAGES):
        if stage in run["results"]:
            continue
        progress.progress(i/5,text=f"{i+1} / 5   ·   {LABELS[i]}")
        try:
            advance(packet,run,key)
        except DebateError as exc:
            progress.empty()
            st.error(f"{LABELS[i]} paused. {exc}")
            return
        finally:
            st.session_state.session_run = run
    progress.empty()
    st.rerun()


with st.sidebar:
    st.header("Research desk")
    demo = st.radio("Workspace",["Apple example","Live research"],horizontal=True,
                    label_visibility="collapsed",key="mode")=="Apple example"
    if demo:
        packet,run = example()
        st.caption("A written example based on Apple's FY2024 10-K. No key or network required.")
        st.divider()
        st.markdown("**Explore the case**")
        st.markdown("1. Read both openings and rebuttals.\n2. Open a reference to check a claim.\n3. Change the judge’s weights.\n4. Stress-test the earnings argument.")
        st.info("Select Live research to load a US ticker and run Claude.")
    else:
        packet = st.session_state.get("packet")
        run = st.session_state.get("session_run")
        st.markdown("**1  ·  Gather evidence**")
        with st.form("fetch"):
            symbol = st.text_input("US ticker",value="MSFT",max_chars=14)
            contact = st.text_input("SEC name and contact email",
                value=os.getenv("SEC_USER_AGENT",""),placeholder="Your name name@domain.com",
                help="Used only in the User-Agent for SEC requests. No SEC API key is required.")
            market = st.checkbox("Include Yahoo Finance",value=True)
            load = st.form_submit_button("Load filings",width="stretch")
        st.caption("Public data cached for 15 minutes. Loading filings makes no Claude calls.")
        if load:
            try:
                symbol = ticker(symbol)
                identity(contact)
                with st.spinner(f"Reading {symbol} disclosures…"):
                    loaded = snapshot(symbol,market,contact)
            except ResearchError as exc:
                st.error(str(exc))
                if packet:
                    st.caption(f"Still showing the last successful snapshot for {packet['symbol']}.")
            except (ValueError, TypeError, KeyError, IndexError, AttributeError):
                st.error("Unexpected data from EDGAR. Previous data, if any, is unchanged.")
            else:
                packet = st.session_state.packet = loaded
                run = st.session_state.session_run = None
        if packet:
            st.divider()
            st.markdown(f"**2  ·  Debate {packet['symbol']}**")
            st.caption(f"{len(packet['evidence'])} source records · {packet['captured'][:16].replace('T',' ')} UTC")
            key = os.getenv("ANTHROPIC_API_KEY","").strip()
            if not key:
                key = st.text_input("Anthropic API key",type="password",key="claude_key",
                            help="Use your own key locally. It is excluded from downloads and prompts.")
            else:
                st.caption("Using ANTHROPIC_API_KEY from the environment.")
            if not run:
                months = st.selectbox("Investment horizon",[3,6,12,24,36],index=2,format_func=lambda n:f"{n} months")
                with st.expander("Claude models"):
                    model = st.text_input("Bull and bear",os.getenv("CLAUDE_MODEL",DEFAULT_MODEL))
                    judge = st.text_input("Judge",os.getenv("CLAUDE_JUDGE_MODEL",""),
                                        placeholder="Same as advocates")
                    st.caption("Use IDs with structured output support. You can choose a different judge.")
                st.caption("Five paid Claude API calls. Selected public evidence and arguments are sent to Anthropic.")
                if st.button(f"Run {packet['symbol']} debate",type="primary",disabled=not key.strip()):
                    try:
                        run = st.session_state.session_run = new_run(packet,months,model.strip(),judge.strip() or None)
                    except DebateError as exc:
                        st.error(str(exc))
                    else:
                        process(packet,run,key)
            if run:
                done=len(run["results"])
                usage=run["usage"]
                st.caption(f"{done}/5 turns complete · {run['horizon']} months")
                if usage:
                    st.caption(f"Reported tokens · {sum(u['input'] for u in usage):,} in / {sum(u['output'] for u in usage):,} out")
                if done<5:
                    st.caption("Resuming may incur additional API charges. Accepted turns are preserved in this tab.")
                    if st.button(f"Resume at {LABELS[done]}",disabled=not key.strip(),type="primary"):
                        process(packet,run,key)
                if st.button("Reset debate, keep evidence"):
                    st.session_state.session_run=None
                    st.rerun()
    if packet:
        st.divider()
        html = render(packet,run)
        prefix = packet["symbol"] + ("-example" if demo else "-"+packet["captured"][:10])
        st.download_button("Save interactive report",html,prefix+".html","text/html",on_click="ignore",width="stretch")
        st.download_button("Save data and transcript",json.dumps(export(packet,run),ensure_ascii=False,indent=2),
                           prefix+".json","application/json",on_click="ignore",width="stretch")
    st.caption("Research tool only. Check the filings before relying on any claim.")

if not packet:
    st.title("Bull vs Bear")
    st.subheader("Start with a company’s filings")
    st.write("Enter a US ticker and your SEC contact in the sidebar. You can inspect the financials and read selected disclosures before using Claude.")
    with st.container(border=True):
        st.markdown("**How the debate works**")
        st.write("The bull and bear each receive the same source records. Both openings are complete before the analysts see each other’s work. Each then answers a question, challenges a claim and states what would change their mind.")
        st.write("A separate judge evaluates the arguments. Python calculates the result from four disclosed weights. You can change the weights in the report without another API call.")
    st.caption("Coverage includes US 10-K and 10-Q filings. Try MSFT, AAPL, NVDA or AMZN.")
else:
    if run and "judge" not in run["results"]:
        st.warning("The debate is incomplete. The source review below remains available. Resume in the sidebar.")
        if run["results"]:
            with st.expander("Read completed turns"):
                st.json(run["results"])
    if hasattr(st,"iframe"):
        st.iframe(html,height="content")
    else:
        from streamlit.components.v1 import html as embed
        embed(html,height=1050,scrolling=True)
