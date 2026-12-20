# Baseline before v1.0

Captured 2026-12-20 on `main` at d07c215, before any app change.

* Local: REA browser scenarios in `qa/rea/` against `http://127.0.0.1:8501`, at 1440 x 900 and 390 x 844. Each scenario waits for `stMainBlockContainer`, waits 3 s, clicks every tab or step and records a screenshot and the accessibility tree after each step, plus console and page error events. Run with `python qa/rea/run_scenarios.py before`, summarised with `python qa/rea/summarize.py before`.
* Live: REA's scenario capture stops at Streamlit Community Cloud's cross origin login redirect (`/-/login`), so the live baseline uses Playwright instead (`python qa/live_check.py <url> before`).

Raw output lives in `qa/out/` (not tracked).

## Local

| Page | Viewport | Console errors | Page errors | Unlabelled inputs | Failed steps |
| --- | --- | --- | --- | --- | --- |
| Hem | desktop | 1 | 0 | 0 | 0 |
| Hem | mobile | 1 | 0 | 0 | 0 |
| Kalkyl | desktop | 1 | 0 | 0 | 0 |
| Kalkyl | mobile | 1 | 0 | 0 | 0 |
| Investering | desktop | 1 | 0 | 0 | 0 |
| Investering | mobile | 1 | 0 | 0 | 0 |
| Budget | desktop | 1 | 0 | 0 | 0 |
| Budget | mobile | 1 | 0 | 0 | 0 |
| Standardkostnadsanalys | desktop | 1 | 0 | 0 | 0 |
| Standardkostnadsanalys | mobile | 1 | 0 | 0 | 0 |
| Kunskapstest | desktop | 1 | 0 | 0 | 0 |
| Kunskapstest | mobile | 1 | 0 | 0 | 0 |

The one console error on every page is `404` for `/<Page>/_stcore/health`: Streamlit's frontend asks for the health endpoint relative to a deep link. It comes from Streamlit itself, not from app code, and has no visible effect.

## Live

| Page | Viewport | Loaded | Console errors | Page errors |
| --- | --- | --- | --- | --- |
| Hem | desktop | yes | 5 | 0 |
| Kalkyl | desktop | yes | 4 | 0 |
| Investering | desktop | yes | 5 | 0 |
| Budget | desktop | yes | 5 | 0 |
| Standardkostnadsanalys | desktop | yes | 4 | 0 |
| Kunskapstest | desktop | yes | 4 | 0 |
| Hem | mobile | yes | 5 | 0 |
| Kalkyl | mobile | yes | 4 | 0 |
| Investering | mobile | yes | 4 | 0 |
| Budget | mobile | yes | 4 | 0 |
| Standardkostnadsanalys | mobile | yes | 4 | 0 |
| Kunskapstest | mobile | yes | 4 | 0 |

Live console errors are 404 responses from the Community Cloud wrapper and the same deep link health check. `/Hem` also logs "The page that you have requested does not seem to exist" because the home page is the default page and is served at the root.

## Visible breakage and findings

* Number inputs show a decimal point, for example "850.00" and "25.0" on Kalkyl, which reads as English formatting.
* The scenario panel (difficulty plus "Generera ett exempelföretag") is a large boxed row above every module and pushes the inputs down.
* KPI cards are boxed tiles in two rows; values and units are consistent.
* Unlabelled inputs: none found in the accessibility trees. Streamlit labels every widget; the language and theme radios are labelled "Språk / Language" and "Tema / Theme".
* No page errors and no failed scenario steps on any page.
