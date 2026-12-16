# Bull vs Bear

Choose a US company and inspect its filings. Two OpenAI analysts make opposing cases, then answer each other. A third OpenAI role evaluates the arguments. Every substantive point has a link to one or more records in the evidence panel.

## Start on Windows

1. Extract the ZIP to a folder. You can open **Apple_Debate.html** immediately in a browser. This is a written historical example with interactive controls. It works offline.
2. For live research, install [Python](https://www.python.org/downloads/) if needed. Python 3.11 or 3.12 is recommended. Double-click **Start_BullBear.cmd**. The first launch creates a private Python environment under `%LOCALAPPDATA%\BullBear\python-env`, installs the dependencies from PyPI and starts Streamlit on the loopback interface. Keep the terminal open. Press Ctrl+C to stop.
3. Choose **Live research**. Enter a ticker such as MSFT, NVDA or BRK.B and your real name or organisation followed by a contact email. For example, replace both parts of `Your Name you@your-domain.com`. The SEC receives this identity in the User-Agent header. Select **Load filings**. You can inspect the evidence at this point without a model key.
4. To run the debate, enter an [OpenAI API key](https://platform.openai.com/api-keys) in the password field. Set a horizon and click **Run** for the selected ticker. This sends five billable requests to OpenAI. [Check API prices](https://openai.com/api/pricing/) for your selected models. The key is never needed for the example. API billing is separate from a ChatGPT subscription; signing into ChatGPT does not authorize these API calls.
5. Download the HTML report for interactive use or the JSON for the complete evidence, exact numerical inputs, transcript, scores and reported token usage. Save before reloading the tab, resetting a debate or loading a different snapshot.

The local app is intended for a single user. Do not expose a server containing an API key publicly. Do not include secrets in a shared folder or chat.

## Manual installation

From this folder in PowerShell, with Python on PATH, run

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m streamlit run app.py --server.headless false
```

On macOS or Linux, run

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements.txt
python -m streamlit run app.py --server.headless false
```

Use the local address shown in the terminal if the browser does not open automatically. Run all commands from the extracted project root so Streamlit loads the included configuration.

## Optional terminal mode

The terminal runner writes timestamped HTML and JSON files under `reports/`. It uses the active Python environment. The default example and SEC-only research require only Python and lxml. Use environment variables through your shell or secret manager for live runs. No .env file is read.

| Command | Behaviour |
| --- | --- |
| `python -m debate` | Rebuild the offline Apple example |
| `python -m debate MSFT --no-market` | Inspect SEC filings alone |
| `python -m debate MSFT` | Include optional Yahoo data without calling OpenAI |
| `python -m debate MSFT --debate --months 12` | Run five paid calls and save after each turn |
| `python -m debate --help` | See flags and output options |

| Environment variable | Use |
| --- | --- |
| SEC_USER_AGENT | Real name or organisation and contact email for live SEC access |
| OPENAI_API_KEY | Private OpenAI API key, only for a paid debate |
| OPENAI_MODEL | Optional advocate model ID. Defaults to gpt-4.1-mini |
| OPENAI_JUDGE_MODEL | Optional judge model ID, for example gpt-4.1. Defaults to the advocate model |

Use models enabled on your account that support [structured output](https://developers.openai.com/api/docs/guides/structured-outputs). Both advocates see identical public evidence. The judge may be set to a different OpenAI model. All roles use the [Responses API](https://developers.openai.com/api/reference/resources/responses/methods/create) over HTTPS with response storage disabled for these requests. A separate key for each role is unnecessary.

## How to read the result

Start with **Debate** and switch from openings to rebuttals. Click F, T or M references to inspect a figure, disclosure or market observation. The scorecard explains each criterion. Try changing the weights to see how much the conclusion depends on your priorities. In **Stress test**, vary sales growth and margin separately. The grid shows implied operating income for a range of assumptions when a usable annual baseline exists.

For the Apple example, compare the growth of Services with total growth, then read the bear’s concession about income taxes. Next, assign all the weight to uncertainty. The result changes because the analysts have different strengths. The dialogue, scores and 12-month horizon were written for this illustration. No subsequent prices or later filings enter it.

### Five turns

| Turn | Role | What it receives | What it returns |
| --- | --- | --- | --- |
| 1 and 2 | Bull, then bear | The same frozen evidence and horizon, with no other opening | Business driver, earnings or cash argument, valuation caveat and a question |
| 3 and 4 | Bull, then bear | The same two openings and source records, with no other rebuttal | Answer, rebuttal, concession and a test that could weaken its own case |
| 5 | Judge | Both rounds, original source records and rubric | Scores, evidence check, central issue and what to watch |

The host computes each total as the sum of criterion score × weight ÷ 10. Scores range from 0 to 10. The default weights are 35% evidence, 30% reasoning, 20% rebuttal and 15% uncertainty. Equal totals give a tie. Custom slider weights are normalised and displayed to one decimal place. They only affect the current view.

Every cited point must reference at least one known filing record. A number checker flags figures absent from the linked text. This can flag rounded or hypothetical numbers and miss reversed signs, mistaken attribution or false inferences. Read the source in context. The judge can share biases with both advocates. Winning a debate gives no probability of a stock rising.

## Research method and boundaries

- [SEC access guidance](https://www.sec.gov/search-filings/edgar-search-assistance/accessing-edgar-data) covers ticker mapping, the filing archive and identity requirements. This app spaces requests at least 250 ms apart within one Python process. It stops on HTTP 403 or 429 and retries selected transient failures. Streamlit caches public snapshots for 15 minutes.
- [EDGAR APIs](https://www.sec.gov/search-filings/edgar-application-programming-interfaces) supply recent submissions and Company Facts. The latest original 10-K and any more recent 10-Q are selected by report date. The app flags matching amendments but does not merge them. Check amended filings and later 8-K events separately. Foreign forms, funds and custom tags can have limited coverage.
- Each XBRL observation must match the filing accession, form, report end, unit and expected period length. The previous year comes from the same filing with comparable duration. Cash flow selects the longest available qualifying period. Each row shows whether it is annual, quarterly, year to date or a balance-sheet date. Missing values remain unavailable. A prior loss or zero suppresses percentage growth.
- Gross, operating and net margins divide the relevant profit by revenue. Margin changes use percentage points. Free cash flow subtracts purchases of property, plant and equipment from operating cash flow. Current ratio divides current assets by current liabilities. The stress test uses annual revenue × (1 + assumed growth) × assumed operating margin. These measures may be less informative for banks and insurers.
- Narrative extraction excludes hidden XBRL, scripts and tables. It selects a limited sample from management discussion, risk factors and business descriptions. Section labels are inferred. The analyst roles see a compact version of the selected evidence. Missing passages, custom facts, later events and the full set of footnotes remain outside that context.
- [yfinance history](https://ranaroussi.github.io/yfinance/reference/yfinance.price_history.html) supplies the last available close, adjusted return and peak-to-trough drawdown over available observations in a one-year request. A positive trailing P/E is shown when available from Yahoo. Dates can differ from filing dates. Market observations may be delayed, incomplete or unavailable. Use the data for personal research in accordance with provider terms.
- The example uses [Apple’s FY2024 10-K](https://www.sec.gov/Archives/edgar/data/320193/000032019324000123/aapl-20240928.htm), filed 1 November 2024. Figures come from Items 7 and 8. Narrative records are summaries. This example includes hand-selected segment facts that the general Company Facts parser may not supply for live tickers.

## Troubleshooting

| Symptom | Action |
| --- | --- |
| Package installation fails | Check your Python version and access to PyPI. Use the manual commands to see the exact error. |
| SEC access denied | Check the contact format and wait before retrying. Avoid running several copies. |
| No supported reports | Choose a US 10-K or 10-Q filer. Check the SEC website for foreign forms. |
| Market history unavailable | Continue with SEC evidence, or load again after the cache expires. |
| OpenAI rejects a key or model | Check API credits, key access and structured output support. Reset the debate to change model IDs. |
| A turn fails validation or times out | Use Resume in the same Streamlit tab. Only the missing and later turns are requested. Failed calls may still be billable. Terminal mode preserves partial files but does not resume from disk. |
| HTML appears blank in a preview | Save the file, open it in a JavaScript-enabled browser and use the report tabs. |

## Project map and tests

| File | Responsibility |
| --- | --- |
| app.py | Streamlit workspace, session state, downloads |
| debate/research.py | Ticker lookup, SEC ingestion, HTML extraction and market observations |
| debate/finance.py | Period matching and calculations |
| debate/engine.py | Agent prompts, transport, validation, scoring and numeric checks |
| debate/report.py and report.html | Escaped data, chart, evidence browser and interactive report |
| debate/example.py | Historical source records and authored transcript |
| debate/__main__.py | Terminal runner |

Run `python -m unittest discover -s tests -v` for the offline Python suite. With Node.js installed, run `node tests/report.test.cjs` for the report logic. Tests use controlled provider responses and a substitute for Streamlit widgets. They require no paid calls. To smoke-test a live installation, load one company, compare the selected dates to the SEC links and open a cited record before starting a paid debate.
