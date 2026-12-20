# Ekonomistyrning

![CI](https://github.com/Maibra23/ekonomistyrning/actions/workflows/ci.yml/badge.svg)
![Tester](https://img.shields.io/badge/tester-__TESTS__-1B2433)
![Täckning](https://img.shields.io/badge/t%C3%A4ckning-__COVERAGE__%25-1D6B44)
![Python](https://img.shields.io/badge/python-3.12-4F6D8F)

> **In English.** A Swedish learning app for management accounting: product costing, investment appraisal, budgeting and variance analysis.
> Change a number and every result, chart and reconciliation is recalculated, with each step shown in a ledger style layout.
> Interface in Swedish and English, Excel export in every module, an optional AI tutor with cost caps.

Ekonomistyrning är en övningsmiljö där du räknar med dina egna siffror och ser varje steg från kalkyl till uppföljning redovisat.

**[Öppna appen](https://ekonomistyrning-bqnmaqfp9z6oeh7pv6zuil.streamlit.app)**

![Ett ändrat materialpris flödar genom kalkylremsan till självkostnad och pris](docs/images/demo.gif)

## Fem moduler i kretsloppet

| Nr | Modul | Frågan modulen besvarar | Metoder |
| --- | --- | --- | --- |
| 01 | Kalkylering | Vad kostar produkten, och vad ska den kosta? | Självkostnad med påläggsmetoden, bidragskalkyl med nollpunkt, ABC-kalkyl |
| 02 | Investering | Lönar sig investeringen? | Nuvärde, internränta, återbetalning, annuitet, känslighet, inflation och skatt, Monte Carlo |
| 03 | Budget | Går budgeten ihop? | Resultat, likviditet och balans som T-konto, nyckeltal, månadsbudget |
| 04 | Avvikelseanalys | Var uppstod avvikelserna? | Volym, pris och effektivitet per kostnadsslag, fasta omkostnader, regression, styrdiagram |
| 05 | Kunskapstest | Hur säker är du på metoderna? | Frågor vars facit räknas fram av appens kalkylatorer, med lösning steg för steg |

![Kalkylering med underlag, huvudtal, kalkylremsa och kostnadssammanställning](docs/images/kalkylering.png)

## Ett räknat exempel

Ett företag tillverkar 5 000 enheter. Direkt material kostar 850 kr och direkt lön 320 kr per styck. Påläggen är 25 % materialomkostnad, 80 % tillverkningsomkostnad, 12 % administrationsomkostnad och 8 % försäljningsomkostnad, och vinstpålägget är 15 %.

Kalkylremsan visar tillverkningskostnaden 1 638,50 kr, självkostnaden **1 966,20 kr per styck** och priset **2 261,13 kr**. Appen stämmer av remsan mot kalkylatorn och stämplar den AVSTÄMT. Höjer du materialet till 935 kr markeras fältet, huvudtalen räknas om och anteckningen visar hur mycket självkostnaden ändrades mot förra värdet.

Samma princip gäller i investeringsmodulen. En maskin för 1 000 000 kr som ger 250 000 kr per år i fem år har nuvärdet −52 303 kr vid 10 % kalkylränta. Rekommendationen förklarar att maskinen ger 7,9 % avkastning medan kapitalet kostar 10 %, och att kassaflödet behöver öka med cirka 14 000 kr per år för att vända beslutet.

![Budgetens balansbudget som T-konto med stämpeln I BALANS](docs/images/budget.png)

## Så hänger delarna ihop

```mermaid
flowchart LR
    subgraph Sidor["pages/"]
        H[Hem] --> K[Kalkylering]
        K --> I[Investering] --> B[Budget] --> A[Avvikelseanalys]
        A -. underlag .-> K
        Q[Kunskapstest]
    end
    subgraph Kalkylatorer["utils/ (rena funktioner)"]
        KC[kalkyl.py]
        IC[investering.py]
        BC[budget.py]
        SC[standardkost.py]
        QG[quiz_generator.py]
    end
    K --> KC
    I --> IC
    B --> BC
    A --> SC
    Q --> QG
    subgraph Handledare["utils/llm.py"]
        R1[Qwen3 14B via DeepInfra] -->|svarar inte| R2[Qwen3 14B via NextBit]
        R2 -->|svarar inte| R3[Qwen3 Next 80B via DeepInfra]
        CAP[Tak: 50 anrop per session, dagsbudget på servern]
    end
    K & I & B & A -->|förklaring och frågor| Handledare
    Handledare -->|svar kontrolleras mot beräknade tal| K
    K & I & B & A --> X[Excelexport, export.py]
    UI[ui.py: tokens, remsa, T-konto, stämpel] --> Sidor
```

Kalkylatorerna i `utils/` importerar inte Streamlit och testas fristående. Handledaren beskriver bara tal som redan är beräknade, och allt fungerar utan den.

## Kvalitet

* **__TESTS__ automatiska tester** med pytest, bland annat handräknade exempel för varje formel, sidtester med Streamlits AppTest på svenska och engelska, kontrastkrav för varje färgtoken och kontroller av tabellernas regler.
* **CI** kör ruff, mypy och hela testsviten på Python 3.12 vid varje push.
* **Webbläsarscenarier.** Före release öppnar REA varje sida i en riktig webbläsare vid 1 440 och 390 px bredd, klickar igenom alla flikar och steg och sparar skärmbild, tillgänglighetsträd, konsolfel och sidfel. Jämförelsen före och efter finns i [qa/REPORT.md](qa/REPORT.md).
* Formler och antaganden beskrivs i [docs/METHODOLOGY.md](docs/METHODOLOGY.md) och kända begränsningar i [docs/LIMITATIONS.md](docs/LIMITATIONS.md).

## Kör lokalt

```bash
git clone https://github.com/Maibra23/ekonomistyrning.git
cd ekonomistyrning
python -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt
streamlit run streamlit_app.py
pytest
```

Handledaren kräver en `HF_TOKEN` i miljön eller i `.streamlit/secrets.toml`. Utan token fungerar alla beräkningar, diagram, exporter och grundförklaringar. En container finns också: `docker build -t ekonomistyrning .` och `docker run -p 8501:8501 -e HF_TOKEN=... ekonomistyrning`.

Jobbet som håller den publicerade appen vaken kräver att `APP_URL` är satt som repository secret i GitHub.

## Integritet

Appen har inga konton och sparar inga personuppgifter. När handledaren används skickas dina siffror och frågor till Hugging Face Inference Providers och behandlas av DeepInfra eller NextBit. Delningslänkar innehåller dina siffror i adressen. Läs mer på sidan Integritet i appen. Alla exempelföretag är fiktiva och appen är inte kopplad till någon lärobok.

## Licens

MIT, se [LICENSE](LICENSE). Typsnitten Newsreader och IBM Plex används under SIL Open Font License, se [static/fonts/OFL.txt](static/fonts/OFL.txt).
