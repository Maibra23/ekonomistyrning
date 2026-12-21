# QA report for v1.0

Before: `main` at d07c215 (see [BASELINE.md](BASELINE.md)). After: `release/v1`, captured 2026-12-20 with the same REA browser scenarios in `qa/rea/` at 1440 x 900 and 390 x 844 against the local app. Each scenario waits for `stMainBlockContainer`, waits 3 s, clicks every tab or step and records a screenshot and the accessibility tree after each step, plus console and page error events. Every before and after pair was compared with REA's capture comparison (`python qa/rea/compare.py before after`).

How to rerun:

```bash
python qa/rea/make_scenarios.py
python qa/rea/run_scenarios.py after          # app running on 127.0.0.1:8501
python qa/rea/summarize.py after
python qa/rea/compare.py before after
python qa/live_check.py https://ekonomistyrning-bqnmaqfp9z6oeh7pv6zuil.streamlit.app live
```

The Live column was filled in on 2026-12-21 after Streamlit Community Cloud redeployed `main` at 7af1d1f (Task 3.5). REA's scenario capture stops at Community Cloud's cross origin login redirect, so live checks use Playwright (`qa/live_check.py`).

## Summary

| Page | Viewport | Console errors before / after | Page errors before / after | Unlabelled inputs before / after | Failed steps after | Live |
| --- | --- | --- | --- | --- | --- | --- |
| Hem | desktop | 1 / 1 | 0 / 0 | 0 / 0 | 0 | loads, 0 page errors |
| Hem | mobile | 1 / 1 | 0 / 0 | 0 / 0 | 0 | loads, 0 page errors |
| Kalkyl | desktop | 1 / 1 | 0 / 0 | 0 / 0 | 0 | loads, 0 page errors |
| Kalkyl | mobile | 1 / 1 | 0 / 0 | 0 / 0 | 0 | loads, 0 page errors |
| Investering | desktop | 1 / 1 | 0 / 0 | 0 / 0 | 0 | loads, 0 page errors |
| Investering | mobile | 1 / 1 | 0 / 0 | 0 / 0 | 0 | loads, 0 page errors |
| Budget | desktop | 1 / 1 | 0 / 0 | 0 / 0 | 0 | loads, 0 page errors |
| Budget | mobile | 1 / 1 | 0 / 0 | 0 / 0 | 0 | loads, 0 page errors |
| Standardkostnadsanalys | desktop | 1 / 1 | 0 / 0 | 0 / 0 | 0 | loads, 0 page errors |
| Standardkostnadsanalys | mobile | 1 / 1 | 0 / 0 | 0 / 0 | 0 | loads, 0 page errors |
| Kunskapstest | desktop | 1 / 1 | 0 / 0 | 0 / 0 | 0 | loads, 0 page errors |
| Kunskapstest | mobile | 1 / 1 | 0 / 0 | 0 / 0 | 0 | loads, 0 page errors |

**The one console error** on every page, before and after, is a `404` for `/<Page>/_stcore/health`. Streamlit's frontend requests its health endpoint relative to a deep link such as `/Kalkyl`. Loading the app from the root URL logs no console error. It comes from Streamlit, not from app code, and has no visible effect. Flagged for review: it can only be removed upstream or by always entering through the root URL.

**REA comparison.** All twelve pairs aligned step by step, except Budget, where the scenario changed on purpose (see below). Differences are in screenshots and accessibility trees, as expected from a redesign. The single `events` difference per page is the same 404 message with a new timestamp, and `action_state` differences are timing.

## Live (2026-12-21)

Every page loaded at both viewports with no page errors, and the redesigned version with per unit figures was served. The live console shows 4 or 5 errors per page, none from app code: the same deep link health `404`, `404` responses from the Community Cloud wrapper, a `403` from the wrapper on three page loads, and Streamlit's notice that `/Hem` is served as the main page. The keep awake workflow ran successfully with the `APP_URL` secret (run 50754649426).

## Per page

### Hem

| Difference | Intended |
| --- | --- |
| New hero "Från kalkyl till uppföljning, med dina egna siffror." with a live calculation tape and the AVSTÄMT stamp | Yes |
| Proof strip: 17 calculation methods, 5 modules, 3 391 tests, SV / EN | Yes |
| The cycle as four cards with "Öppna" links and the return line; the knowledge test as a dark card | Yes |
| Workflow list and "Om appen" expander removed; privacy moved to its own page | Yes |

### Kalkyl

| Difference | Intended |
| --- | --- |
| Header eyebrow "01 · KALKYLERING" and the h1 as the module question | Yes |
| Method tabs drawn as a segmented control | Yes |
| Boxed difficulty and generate panel replaced by the company chip with a popover | Yes |
| Inputs in a sticky Underlag panel; whole numbers without ".00" | Yes |
| Huvudtal row with double rule; formula strips replaced by the tape with the AVSTÄMT stamp | Yes |
| Price split as one stacked bar; cost table as a ledger table with subtotal and total rules | Yes |
| Bidragskalkyl shows one chart (break-even); the revenue bar chart and the flow chart are no longer drawn | Yes |

### Investering

| Difference | Intended |
| --- | --- |
| Huvudtal NPV, IRR and payback in one row | Yes |
| Recommendation as a callout with a computed reason ("7,9 % avkastning men kapitalet kostar 10 %", "cirka 14 000 kr per år") | Yes |
| Cumulative NPV starts at year 0 with the initial outlay; the answer line in brass | Yes |
| Monte Carlo shows a first result (5 000 draws) on first open | Yes |

### Budget

| Difference | Intended |
| --- | --- |
| Stepper items are buttons; only the current step is shown, with Previous and Next | Yes |
| The scenario now clicks steps 2 to 5 in the stepper instead of opening the "Steg 4" expander, so the steps differ from the baseline | Yes |
| Balance sheet as a T account with IB and UB, carried cash highlighted and the I BALANS stamp | Yes |
| Greyed synced inputs replaced by the card "Hämtat från tidigare steg" | Yes |

### Standardkostnadsanalys

| Difference | Intended |
| --- | --- |
| Global sign legend removed; variances shown as chips with amount, glyph and word | Yes |
| Waterfall totals in brass; reconciliation line with the AVSTÄMT stamp | Yes |
| Editor number columns use the browser's locale, so "2.000" never appears for two | Yes |

### Kunskapstest

| Difference | Intended |
| --- | --- |
| A sample question is shown on the first visit | Yes |
| Answer options are full width cards at least 48 px high | Yes |

## Not done or partly done

* At 390 px the Underlag panel comes after the results (verdict first), but it is not wrapped in an expander. Streamlit cannot move a keyed container into an expander by breakpoint.
* The Docker image was written but not built here, because Docker Desktop was not running.
