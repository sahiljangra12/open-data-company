# Open Data Company (working name)

An open data site built around one job: get someone from "I need data on X" to a number they can cite or a clean
file they can use, in a few clicks. Light theme by default, dark on request. Site: GitHub Pages from `docs/`.

Five things a visitor can do:

1. **Ask Data AI** in plain words, typed or spoken, and get the answer with its year and its source (`ask.html`).
2. **Take a dataset**: choose variables, places and years, check the table, download CSV, Excel, JSON or TSV (`datasets.html`, `explore.html`).
3. **Test an idea** in Researcher mode: a recommended test with reasons, then the result with charts (`research.html`).
4. **Chat with and analyse their own file**, a table or a document (PDF, Word, text), in the browser, without uploading it (`mydata.html`).
5. **See how fresh the data is** and what each daily check changed (`updates.html`).

| Path | What it is |
|---|---|
| `docs/index.html` | Home: ask box, live Earth with today's daylight and earthquakes, ticker, the four ways in, datasets by topic, world map, counters, featured charts, update clock |
| `docs/ask.html` | Data AI: questions by typing or voice, answered from the datasets with source, chart and citation, and explained by an AI model |
| `docs/datasets.html` | Every dataset and every variable. Generated; readable without JavaScript; carries schema.org Dataset markup |
| `docs/explore.html` | Explorer: chip pickers for variables and places, time presets, conditions, merging, table, chart, summary, download bar |
| `docs/research.html` | Researcher mode: state a hypothesis, get a recommended test with reasons, run it, read results and charts |
| `docs/mydata.html` | Your data: open a local table or document, chat with it ("Ask your file"), see a profile of every column, run nine analysis tools |
| `docs/assets/mydata-chat.js` | "Ask your file": reads PDF, Word and text documents, the built-in answers, the file tools the AI asks for, and the chat window |
| `docs/updates.html` | Last check, next check, and the log of what each check changed |
| `docs/guide.html` | How to use each part, with pictures and common questions |
| `docs/catalog.html` | Source catalog: every open source tracked, and where each stands on the site (loaded, included through another publisher, or not loaded and why) |
| `docs/scorecard.html` | Case study: a US power-grid load forecast scorecard (PJM, summer 2025) |
| `docs/llms.txt`, `docs/sitemap.xml` | Plain-text index of the data for AI systems and scripts; sitemap for search engines. Both generated |
| `docs/assets/core.js` | Shared helpers: light/dark switch, phone menu, dataset loader, chip picker |
| `docs/assets/earth.js` | The home page Earth: NASA day and night imagery with the real day/night line, one WebGL shader |
| `docs/assets/charts.js` | Small chart kit: lines, ranked bars, histogram, scatter, group strips, correlation grid |
| `docs/assets/concepts.js` | Plain words mapped to variables and country nicknames, shared by Data AI and Researcher mode |
| `docs/assets/readers.js` | File readers: delimited text, JSON, SPSS, Stata (own code); spreadsheets and Parquet (via `docs/vendor`) |
| `docs/assets/stats.js` | The statistics used by Researcher mode and Your data, in plain JavaScript |
| `tests/check_stats.py` | Checks `stats.js` against scipy, statsmodels and pymannkendall |
| `tests/check_readers.py` | Writes one table in 11 formats with pandas, pyarrow and pyreadstat and checks `readers.js` reads each back, in three time zones |
| `scripts/build_datasets.py` | Fetches the first nine datasets; writes the CSVs, the manifest, latest values, the sample table and the change log |
| `scripts/sources.py` | The builders for the wider catalog: World Bank sets, IMF, UN, WHO, Our World in Data charts, FRED, US agencies, research and more |
| `scripts/build_site.py` | Stamps the shared header and footer into every page; writes `datasets.html`, `llms.txt`, `sitemap.xml` |
| `scripts/build_catalog.py` | Source list for the catalog, with the standing of each source checked against the datasets that were actually built |
| `scripts/build_scorecard.py` | PJM forecast-versus-actual scorecard |
| `scripts/build_land.mjs`, `scripts/build_worldmap.mjs` | One-off: land points for the fallback globe and country outlines for the map |
| `agent/`, `.github/workflows/data-agent.yml` | The Data Agent: the site's own AI system on GitHub Actions; writes `docs/brief.html` daily and answers questions posted as issues |
| `.github/workflows/refresh.yml` | Rebuilds everything every day and commits changes |
| `.github/workflows/try-sources.yml` | Run by hand: tries chosen builders on GitHub's servers and prints what came back, without saving anything; on a branch it can also rehearse the whole refresh |
| `.github/workflows/check-stats.yml` | Runs both test suites when the statistics, the readers or the vendored libraries change |

## It is an app

The site is laid out as an app and can be installed as one. On a wide screen every page is in a side bar; on a phone there is a slim
bar on top and four tabs plus More along the foot. **Data AI comes first.** The home page opens on it (the question box, examples and six things it can do), it is the filled, coloured entry in the menu, and every other page has an **Ask Data AI** button in the corner that opens a small composer, with suggestions about the dataset on screen; the question opens in Data AI, where chats are kept. On the home page the button appears once the big box has scrolled away. The side bar groups the pages by what you came to do (Data, Analyse, Read) and has a **Search** box at the top: press `/` or Ctrl/Cmd + K on any page to search every dataset, variable and page at once, or to send the words straight to Data AI (the code is at the end of `docs/assets/core.js`). The Datasets page is a grid of cards with a search that also finds variables, topic chips, a World or United States switch and sorting, all kept in the page address; the Updates page opens on the latest six checks with older ones on request, and its table of datasets scrolls in place and can be filtered. The frame is written once, in `header()` in `scripts/build_site.py`, and stamped
into every page. `docs/manifest.webmanifest` and the icons in `docs/img/` make it installable, and `docs/sw.js` lets the installed
app open offline with the last figures it saw: it always asks the network first, so nothing is stale while you are online, and it
never keeps whole datasets or AI answers. The helper runs only on the public site, never on a developer's machine or in the tests.

## How the portal works

Each dataset is one tidy CSV plus a manifest entry (keys, time column, every variable with its
title, unit and description, source and licence). The explorer reads the manifest and builds all
controls from it, so it needs no code changes when a dataset is added. Everything runs in the
visitor's browser; there is no server.

Two datasets can be merged when they share the same key columns (for example `code + year`).

## Data AI

`docs/ask.html` is a chat window: messages on the right and left, a composer with a microphone at the foot (the browser's
speech recognition), and charts drawn inside the replies. Two engines share the page:

- **The built-in lookup** matches the words of a question to a variable (a fixed list of synonyms in
  `docs/assets/concepts.js`, then a word search over every variable title) and to places, then reads the value from the
  data. It handles one number ("India life expectancy"), comparisons, rankings, a year, world series (oil price, global
  temperature, CO2 in the air) and recent earthquakes. It also draws: "chart India's CO2 emissions since 1990" gives a
  line chart, "map of life expectancy" a world map, "plot life expectancy against GDP per capita" a scatter, "top 5 wind
  power chart" bars. It is instant and involves no AI.
- **The AI** takes everything else: why and how questions, follow-ups, unclear wording, topics outside the data. It is a
  Claude model behind one small serverless function in `ai/` (hosted on Netlify, credentials supplied by Netlify AI
  Gateway, so no key is stored anywhere). The model never holds the data. When it needs a figure it asks for a tool
  (`find_variables`, `get_values`, `rank`, `get_series`, `get_rows`, `show_chart`, `recent_earthquakes`); the visitor's
  browser runs the tool against the same files the rest of the site uses and sends the result back. `show_chart` draws
  a line, bar, scatter or map straight into the reply, and `get_rows` reads the tables that have one row for each state,
  college, food, agency or event. "Data behind this answer" under an AI reply opens what was read.

How an AI answer reaches the page:

- **It appears as it is written.** The page asks for a streamed reply and the function sends one line of JSON for each
  piece of text, then a last line with the whole reply and its cost. The Send button reads Stop while this happens;
  pressing it ends the model call. A service that does not stream is still understood, so the page and the function can
  be updated in either order.
- **It knows every dataset.** The function reads `docs/data/datasets.json` from the public site (kept for six hours) and
  lists each dataset in the model's instructions, so a dataset added by the daily refresh is known without a redeploy.
  If the site cannot be reached it falls back to a short list built into the function.
- **It leads on.** The model ends an answer with a line of two or three follow-up questions, which the page turns into
  buttons. Answers from the built-in lookup get the same, worked out from the variable that was read.
- **It can hold a small table.** A Markdown table in an answer is drawn as a table; nothing else in the reply is
  treated as markup.

One function, `visual()` in `docs/assets/ask.js`, draws every chart for both engines; each chart can be saved as a PNG
with its title and source, and its numbers downloaded as CSV.

If the service is unreachable or its allowance is used up, the built-in lookup answers alone and offers the closest
variables, so a question always gets a way forward. Text the AI writes from general knowledge is labelled as such.

**Cost guard.** On Netlify's credit-based plans every project pauses when the monthly credits run out, so the function
limits its own spending four ways: a per-visitor rate limit (30 requests a minute), a cap on model calls a minute across
all visitors (40), a cap on reply length, and a daily and monthly budget kept as an append-only log in Netlify Blobs. A
call's cost is set aside before the model is called and corrected afterwards, so requests arriving together cannot run
past the budget. Defaults: 0.04 USD a day and 0.30 USD a month, which is 54 Netlify credits at most. In the live check an
AI answer cost about 0.0006 USD (the instructions now list every dataset, and most of that text is read from the model's
cache at a tenth of the price), so that is roughly 70 AI answers a day; plain lookups never touch the AI and cost
nothing. Change the limits with the environment variables `DATA_AI_DAILY_USD`, `DATA_AI_MONTHLY_USD` and
`DATA_AI_PER_MINUTE` on the Netlify project and redeploy; `DATA_AI_MODEL`, `DATA_AI_PRICE_IN` and `DATA_AI_PRICE_OUT`
switch the model. Setting `DATA_AI_URL` to an empty string in `docs/assets/core.js` turns AI answers off.

**Deploying the service.** Everything Netlify needs is in `ai/` (`netlify.toml`, the function, a one-line landing page).
The workflow `.github/workflows/deploy-ai.yml` checks the function, uploads `ai/` to the Netlify project `open-data-ai`
when it is given a one-time upload address, and then tests the live service from a real browser. The same workflow run
without an address only tests the live service. Other ways to deploy: run `npx netlify deploy --prod` inside `ai/`, or
link the repository to the project in Netlify with the base directory set to `ai` (Netlify then skips builds for commits
that change nothing in `ai/`, so the daily data refresh costs no deploys).

| Check | What it covers |
|---|---|
| `tests/check_ai_service.mjs` | The real function and the real Anthropic SDK against a stand-in model server: request shape, input checks, streamed replies, budget guard. Spends nothing. |
| `tests/browser/run.sh` | The pages in headless Chromium against the real function and a scripted stand-in model: the chat window, streaming, Stop, follow-up questions, tables, charts, voice, limits, failures (`test_ai.py`), "Ask your file" with a CSV, a PDF, a Word file and a text file (`test_filechat.py`), search everywhere and the Datasets and Updates pages on a computer and a phone (`test_handy.py`), and the wider data on the other pages (`test_data.py`). Spends nothing. Runs on GitHub from `.github/workflows/tests.yml` whenever the scripts, the function or the tests change. |
| `tests/check_ai_live.py` | The real page in a headless browser against the live service: health, cross-site rules, and a set of questions answered end to end. Spends a fraction of a cent. |

**Site search for the other sites.** The same function also serves the "Ask" box on Sahil's other websites
(`https://sahiljangra12.github.io/ask/ask.js`, kept in the `sahiljangra12.github.io` repository). That box finds the
passages of its own site that fit a question inside the visitor's browser, which is free and has no limit, and shows the
best one. When this service reports allowance left (`"site_search": true` and `"ai": true` on a GET), the box posts
`{mode: "site", site, question, passages}` and shows the model's short answer instead. One answer is one small call with no
tools, paid from the same daily and monthly budget; when the budget is used the box keeps answering from the passages.

## The chat app: one window, two brains

Data AI (`docs/ask.html`) is a full-window chat product, built from the same parts as the large assistants: a
conversation window, saved chats, a model that asks for tools, visible steps, and a choice of which model answers.
The answering is `docs/assets/ask.js`, described under "Data AI" above; this section covers what is around it.
(`docs/chat.html` only forwards to `ask.html`: the app was first published at that address.)

| Part | File | What it does |
|---|---|---|
| Window | `docs/ask.html`, the "chat app" block of `site.css` | Side panel of chats beside the conversation; a drawer on a phone |
| Saved chats | `docs/assets/chat.js` | Each chat is kept in the visitor's browser (localStorage, newest 40): how it looked, plus the short memory the model carries, so it can be reopened and carried on. Nothing is stored on a server. Saved HTML is cleaned before it is shown again |
| Hosted brain | `ai/` (unchanged) | The Claude model behind the Netlify function, with its budget limits |
| On-device brain | `docs/assets/brain-local.js`, `docs/vendor/web-llm.js` | A small open model (Qwen2.5 1.5B, Apache 2.0, or Phi-3.5 mini, MIT) that runs in the visitor's browser on WebGPU. Downloaded once from Hugging Face on request, kept in the browser, free, and questions it answers do not leave the device |
| Switch | `brainTurn()` in `ask.js` | **Automatic:** the hosted model answers; if its allowance is used up or it cannot be reached and the on-device model is on, that one takes over. **This device only:** the hosted model is never called |

The on-device model is small, so it works under the Data Agent's rules. It reads data only through the page's own tools,
asked for with one line (`CALL {"tool": ..., "args": ...}`), and every figure it writes is matched against what the tools
returned (allowing for rounding and for thousands, millions and billions). Unmatched figures go back to the model twice at
most; an answer that still fails is dropped and the page answers straight from the data.

A shared link (`ask.html?q=...`) asks its question once and then clears the address, so a reload does not ask it again.

`bash tests/browser/run.sh chat` checks the app in headless Chromium: saving, reopening, renaming and deleting chats,
tampered storage, the phone layout, and the on-device loop against a scripted stand-in for WebLLM (tool calls, the figure
check, Stop, falling back from the hosted model, and "this device only" sending nothing). A real model download is not
part of the tests: it needs a graphics chip and about 1 GB.

## Data Agent: the site's own AI system, run on GitHub

`agent/` is a small AI agent that lives in this repository and runs on GitHub Actions. It is separate from Data AI
(which answers in the visitor's browser through Netlify): this one needs no outside AI service at all.

| Part | File | What it is |
|---|---|---|
| Tools | `agent/tools.py` | Ten plain Python functions written for this site, no connectors and no packages: `search_datasets`, `find_variables`, `describe_dataset`, `get_values`, `rank`, `get_series`, `recent_changes` read the files in `docs/data`; `world_bank_live`, `earthquakes_live`, `weather_live` call public APIs that need no key |
| Brain | `agent/brain.py`, `agent/start_model.sh` | An open model (Qwen3 4B, Apache 2.0) that the workflow runs on GitHub's own runner with Ollama. No key, no outside AI service, no cost; the model file is cached between runs. The loop keeps its history short to suit a small model on a CPU. (GitHub Models, GitHub's hosted model service, was retired on 30 July 2026, so the agent does not depend on it.) |
| Runner | `agent/run.py` | Gives the model its task and rules (every figure must come from a tool result), runs the loop, publishes the result |
| Workflow | `.github/workflows/data-agent.yml` | When it runs, below |
| Check | `tests/check_agent.py` | The real loop and tools against a stand-in model server. Spends nothing; runs before every brief |

Three ways it runs:

1. **Daily brief.** After each "Refresh datasets" run it reads the change log, checks the newest figures with its tools and
   writes `docs/brief.html` and `docs/data/brief.json` (the last 30 briefs).
2. **Questions as issues.** An issue titled `Ask: ...` (the "Ask the Data Agent" template) gets its answer as a comment.
3. **By hand.** Actions, "Data Agent", Run workflow: type a question to read the answer in the run summary, or leave it
   empty to rewrite the brief.

**Figure check.** A small model can miscopy a number, so nothing it writes is published unchecked: every figure in a
brief or an answer is matched against what the tools returned in that run (allowing for rounding and for thousands,
millions and billions). Unmatched figures are sent back to the model to correct, up to twice. A brief that still fails is
replaced by a plain summary of the change log; an answer that still fails is posted with the unmatched figures named.

A run takes five to ten minutes, since the model thinks on a 4-core machine. If the model cannot be started, the agent still
answers from the data alone and says so. Optional repository variables: `AGENT_MODEL` picks another open model
from the Ollama library (for example `qwen3:8b`); `AGENT_PUBLIC=false` makes it answer only issues
opened by the owner and collaborators.

**Add a tool:** write a function in `agent/tools.py` that returns a dict, add it to `TOOLS`, and describe it in `SPEC`.
The model can use it on the next run. To try it on your own computer, run `bash agent/start_model.sh` (or any server
that speaks the OpenAI chat protocol, set in `AGENT_API_URL`), then `python agent/run.py ask "..."`.

## Your data

`mydata.html` reads a file in the visitor's browser. The file itself is never uploaded; only the hosted AI chat (below) sends
what it reads to answer, and the visitor can switch that off. `readers.js` reads CSV and other
delimited text (delimiter, encoding and header row are worked out), JSON, JSON Lines, GeoJSON, SPSS `.sav`/`.zsav`
and Stata `.dta` itself; Excel, OpenDocument, Numbers and dBase go through SheetJS and Parquet through hyparquet,
both loaded only when needed (see `docs/vendor/README.md`). SAS and R files are not supported.

### Ask your file

The page is a Data AI studio from the start: a full-height canvas with a slow aurora of blue, violet and pink, a greeting ("Hello. What shall we find in your data?"), a floating glass composer and four starter cards (upload, two samples, paste). Once a file is attached it shows as a chip at the top (name, rows and columns or pages, who answers), answers sit as plain text on the canvas with charts as cards, and a shimmer shows while it reads. In short: the drop zone, the samples and Paste a table are the chat's empty state, the composer has a paperclip to attach a file, and a question asked before any file explains how to attach one and offers Data AI for the world's open data. Once a file is open the chat takes the whole window, and the column profile and nine tools follow below as "Deeper analysis". The corner Ask Data AI button is left off this page, since the page is the chat. Questions are typed or
spoken, and the answers come with charts, test results and, for documents, page numbers. `docs/assets/mydata-chat.js`.

| Brain | What it is | What leaves the browser |
|---|---|---|
| Data AI (hosted, the default) | The same Claude model and Netlify function as Data AI, in `mode: "file"` with its own instructions and tools | A brief of the file (columns with their profile and four sample rows, or a document's opening and outline; a document under 7,000 characters is sent whole), then only what each tool returns |
| This device only | The chat app's on-device model (`brain-local.js`, WebLLM), with the same figure check | Nothing |
| Built-in, no AI | Rules over the file: counts, totals, averages, highest and lowest, figures by group, top rows, correlation, trend, missing values, charts; for documents, BM25 search over the passages with the matches highlighted | Nothing |

The model never sees the file. It asks for tools and the browser runs them on the file: `describe_columns`, `aggregate`
(count, sum, mean, median, min, max, sd or distinct, overall or by group or by period, with filters), `get_rows` (filtered
and sorted), `run_test` (relationship, compare groups, trend, cross-table, regression, all from `stats.js`), `show_chart`
(bar, line, scatter, histogram), and for documents `search_document` and `read_pages`. "What was read from your file" under
each AI answer lists every tool call and what it returned. If the AI is resting or its allowance is used, the on-device
model answers when it is on, otherwise the built-in reader, with a note saying so. The choice of brain is remembered in the
browser.

Documents: PDF through PDF.js (`docs/vendor`, loaded only for a PDF), Word `.docx` through SheetJS's zip reader, and text,
Markdown, HTML and RTF directly. A scanned PDF has no text layer and is refused with a note to run it through OCR first.
A `.txt` file is tried as a table first and opened as a document when it has a single column. A file chat costs from the
same daily and monthly budget as Data AI. `bash tests/browser/run.sh file` checks all of it in headless Chromium.

### The picture and the tools

Each column is typed (number, date, category, text), profiled and drawn. Nine tools then run on any columns:
summary table, one column, compare groups, relationship, correlations, over time, two categories, totals by group,
before and after. Each picks its test from the shape of the data (for example rank-based tests for small or lopsided
groups) and says why. Results stack on the page so they can be compared.

```
pip install numpy pandas openpyxl pyarrow pyreadstat
python tests/check_readers.py
```

## Updates and the change log

Before each build the workflow keeps a copy of the current CSVs; afterwards `diff_dataset()` compares old and new by
key columns and appends one entry to `docs/data/changelog.json`: rows added and dropped, values revised, new
variables, the newest period, and a few examples of old and new values. The log keeps the most recent 120 checks.
`updates.html` and the home page read it. The schedule shown on the site (`CRON` in `build_datasets.py`) must match
the cron line in `.github/workflows/refresh.yml`.

`python scripts/build_datasets.py --derive` rebuilds only the derived files (latest values, sample, home page data)
from the CSVs already on disk, without fetching anything.

## Being found by search engines and AI systems

- `datasets.html` is plain HTML with schema.org `DataCatalog` and `Dataset` markup, which Google Dataset Search reads.
- Every page has a canonical address, a description and share-card tags; `sitemap.xml` lists the pages.
- `llms.txt` describes every dataset, variable and file address in plain text for AI systems and scripts.
- Search engines only read `robots.txt` at the root of a host, which for GitHub Pages is the `username.github.io`
  repository, not this one. To point crawlers here, add `Sitemap: https://sahiljangra12.github.io/open-data-company/sitemap.xml`
  to that repository's `robots.txt`, and submit the sitemap in Google Search Console.

## Researcher mode

A visitor picks (or types) a hypothesis of one of three kinds: a relationship, a trend, or a difference between groups.
The page loads the data, looks at its shape (how many places and years, skew, sample size) and recommends a method with
its reasons, for example fixed effects with errors clustered by country for a panel, a regression on changes for two
trending series, or a rank-based test for small or skewed groups. Alternatives are one click away. Running it gives a
plain-language result, the numbers, charts, checks on the method's assumptions and a list of what the result does not show.

The recommendations are rules written in `docs/assets/research.js`, not a language model. The typed-sentence reader
matches words to variables with a fixed list of synonyms.

Every statistic is computed in the browser by `docs/assets/stats.js`. Run the check after changing it:

```
pip install numpy scipy statsmodels pymannkendall
python tests/check_stats.py
```

It compares about 5,800 numbers with the reference libraries; they agree to better than one part in a billion.

Country groups (region, income group) come from the World Bank's country list (CC BY 4.0), fetched by the workflow into
`docs/data/countries.json`. The same list is used to leave regional totals out of cross-country analyses.

## What is live, and what is not

- **Live:** the Earth on the home page shows daylight and night-time lights where they are at this minute (the sun's
  position is computed in the browser), and reads the US Geological Survey's public earthquake feed directly in the visitor's
  browser and re-reads it every minute. If the feed cannot be reached, the globe shows the last saved 24 hours instead and says so.
- **Daily:** every dataset, the ticker values and the featured charts are rebuilt once a day by the workflow
  (`docs/data/pulse.json` holds the small set of numbers the home page needs).
- **Estimates:** the three running counters spread the latest full-year figure evenly across the current year.
  They are labelled as estimates on the page.

## Add a dataset

A dataset has one of three shapes, and the shape decides what the site can do with it:

| Shape | Keys | Helper in `scripts/sources.py` | What it can do |
|---|---|---|---|
| Country table | `code`, `year` | `country_year(...)` | Lookups, rankings, maps, scatters, Researcher mode, Data AI |
| Series | `date` (with a step: day, week, month, quarter or year) | `series(...)` | "What is it now", history, charts, trends, Data AI |
| List or table | anything else | `table(...)` | The explorer, and Data AI's AI answers (through `get_rows`) |

1. In `scripts/sources.py`, write a function that fetches the data and returns one of the helpers above (or a list of them).
2. Add it to `BUILDERS` and its name to `NAMES`; give it a place in `ORDER` and a line in `CADENCE` in `scripts/build_datasets.py`.
3. Try it on GitHub's servers before it joins the daily run: Actions, "Try data sources", with the builder's name.
4. Record the source in `STATUS` in `scripts/build_catalog.py`, so the catalog says where it stands.

### Sources that ask for a free key

A few sources hand out data only to callers with a free key. Their loaders are written and read the key from a GitHub
secret (repository Settings, Secrets and variables, Actions). Until a secret exists its loader is skipped, which is not a
failure, and the catalog page says the source is waiting for its key.

| Secret | Where to get the key | What it turns on |
|---|---|---|
| `EIA_API_KEY` | https://www.eia.gov/opendata/register.php | Daily electricity demand for PJM, MISO, ERCOT, CAISO, SPP, NYISO and ISO New England |
| `DATA_GOV_API_KEY` | https://api.data.gov/signup/ | Bills and laws by Congress (Congress.gov); documents and comments by year (Regulations.gov) |
| `CENSUS_API_KEY` | https://api.census.gov/data/key_signup.html | Every US state by year: population, income, housing, poverty, education, businesses |

Keys are never written to the repository or printed in a log. These three loaders could not be tested without a key, so
run "Try data sources" with `eia_grid,us_lawmaking,census_states` after adding one.

A builder that fails keeps the last good version. Projections are kept in datasets of their own, so "the latest value"
is never a year that has not happened. A yearly count whose last point is the year in progress sets `partial`, and the
site then reports the last full year.

Only add sources whose licence allows redistribution, and record the licence in the spec.

## Run locally

```
pip install openpyxl
python scripts/build_datasets.py
python scripts/build_site.py
python -m http.server -d docs
```

## Scorecard method

Forecast: summer peak for year Y from the January Y PJM Load Forecast Report (Table B-1, normal weather).
Actual: weather-normalized summer peak for year Y from the January Y+1 report (Table F-3).
Error = (forecast - normalized actual) / normalized actual. Positive means the forecast was too high.

## Third-party code

`docs/vendor/` holds SheetJS Community Edition 0.20.3 (Apache 2.0; reads and writes spreadsheets) and hyparquet
(MIT; reads Parquet), WebLLM 0.2.89 (Apache 2.0; runs the chat app's on-device model), and PDF.js 6.5.438 (Apache 2.0; reads PDFs for "Ask your file"). Versions and where each file
came from are in `docs/vendor/README.md`.
The Earth photographs in `docs/img/` (the globe textures and the night-lights band) are NASA
Earth Observatory's Blue Marble and Black Marble imagery, which NASA releases without copyright; they were taken from the
`three-globe` package's examples and cropped. The pictures in the guide (`shot-*.jpg`) are screenshots of the site's own
pages; the four pictures in "Four ways to use it" on the home page are drawn as inline SVG in `docs/index.html`,
and the four topic pictures above the dataset list (`topic-*.svg`) are drawn for this site.
The fallback globe's land outline and the world map's country shapes come from Natural Earth (public domain) through the `world-atlas` package.
The typefaces are Barlow and Barlow Condensed (SIL Open Font License), served from `docs/fonts/`.
