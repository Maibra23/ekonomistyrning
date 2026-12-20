# Kända begränsningar i Ekonomistyrning

**Version:** 1.0.0
**Uppdaterad:** 2026-12-20

Det här dokumentet listar det som inte fungerar fullt ut, det som saknas och de avvägningar som gjorts i version 1.0. Varje punkt beskriver hur begränsningen hanteras i dag och vad som återstår. Planerade åtgärder finns i [ROADMAP.md](ROADMAP.md).

**Allvarsgrad**

* **Hög:** påverkar en användares första intryck eller förtroendet för siffrorna.
* **Medel:** påverkar upplevelsen eller omfånget men har en fungerande hantering.
* **Låg:** accepterad avvägning som inte påverkar kärnfunktionen.

---

## Förklaringstjänsten (handledaren)

### Svarstid vid första anropet (Hög)

Första förklaringen efter en tids inaktivitet kan ta 10 till 30 sekunder eftersom modellinstansen hos leverantören startas kallt.

**Hantering:** En spinner med svensk text visar att arbetet pågår. Alla beräkningar, diagram och grundförklaringar visas direkt och är oberoende av tjänsten.

**Kvar:** Den första förklaringen kan fortfarande dröja, särskilt på kvällar och helger.

### Svenskans kvalitet i genererad text (Medel)

Modellerna är främst tränade på engelska och kinesiska. Svenska facktermer kan bli fel böjda och engelska låneord kan förekomma.

**Hantering:** En ordlista med svensk terminologi skickas med i systemprompten och en efterbehandling rensar vanliga stelfraser. Appen räknar alltid själv, och modellen beskriver bara siffror som redan är beräknade.

**Kvar:** Enstaka grammatiska fel kan passera.

### Siffror som inte stämmer i förklaringen (Medel)

Modellen kan citera en siffra som inte exakt motsvarar beräkningen.

**Hantering:** Varje svar kontrolleras mot de beräknade talen och en tydlig varning visas när en siffra saknas eller avviker.

**Kvar:** Kontrollen kan ge falsklarm när modellen nämner ett mellansteg. Användaren behöver själv jämföra med tabellerna.

### Kostnadstak per session och per dag (Medel)

En session kan göra högst 50 anrop och alla sessioner delar en daglig budget på servern (`LLM_DAILY_CAP`, standard 300).

**Hantering:** Ett informationskort förklarar taket när det nås. Varje unik fråga debiteras en gång per session, så omritningar och cacheträffar är gratis. Taket kan inte nollställas från gränssnittet.

**Kvar:** En mycket aktiv användare kan nå taket mitt i en övning. Beräkningar och grundförklaringar fungerar som vanligt.

### Leverantörsberoende (Låg)

Anropen går via Hugging Face Inference Providers till DeepInfra eller NextBit, med en reservmodell om den första inte svarar.

**Hantering:** All leverantörslogik ligger i `utils/llm.py`, så ett byte är avgränsat till en modul.

### Promptinjektion i frågechatten (Låg)

Användarens fråga skickas oförändrad till modellen.

**Hantering:** Modellen har ingen verktygsåtkomst, all genererad text escapas innan den visas och svaren påverkar inga beräkningar. Värsta utfallet är ett missvisande textsvar.

---

## Drift på Streamlit Community Cloud

### Kallstart efter inaktivitet (Hög)

Community Cloud söver appar utan besökare. Den som kommer till en sovande app möts av en väckningssida och får vänta medan appen startar.

**Hantering:** Ett schemalagt GitHub Actions-jobb öppnar appen i en riktig webbläsare var sjätte timme, klickar på väckningsknappen om den visas och kontrollerar att innehållet laddas. Jobbet misslyckas synligt om appen inte svarar.

**Kvar:** Mellan körningarna kan appen ändå hinna somna. Kommersiellt spår i roadmapen ersätter detta med drift som alltid är igång.

### Begränsat minne och delad processor (Medel)

Gratisnivån har ungefär 1 GB minne och delad processor.

**Hantering:** Beräkningarna är vektoriserade med NumPy och resultat cachas. Monte Carlo körs första gången med 5 000 dragningar och därefter bara på begäran.

### Inga konton (Medel)

Det finns inga användarkonton. Inmatningar sparas i sessionen och speglas till webbadressen, så de överlever en omladdning och kan delas som länk.

**Hantering:** Integritetssidan förklarar att länken innehåller siffrorna. Förklaringar och chatthistorik följer inte med länken.

---

## Omfång

### Ämnesområden som saknas (Medel)

Appen täcker produktkalkylering, investeringsbedömning, budgetering och avvikelseanalys. Effektivitet och produktivitet, kvalitetsstyrning, internprissättning och strategisk styrning saknas.

### Kvalitativa delar av ämnet (Medel)

Organisationskultur, beslutspsykologi och strategiska överväganden ryms inte i ett räkneverktyg. Appen kompletterar undervisningen i de räknebara delarna.

### Förenklade modeller (Låg)

* Stegkalkylen är generisk och användaren definierar själv stegen.
* Monte Carlo antar normalfördelade parametrar. Årens kassaflöden kan dras med konstant parvis korrelation.
* Likviditetsbudgeten antar att inköpen motsvarar de rörliga kostnaderna, vilket står på sidan.

### Förklaringar och frågor på svenska (Låg)

Gränssnitt, uträkningar och grundförklaringar finns på svenska och engelska. Genererade förklaringar och kunskapstestets frågor är på svenska, vilket sidan anger.

---

## Teknik

### Sifferfält följer webbläsarens format (Låg)

`st.number_input` kan inte visa mellanslag som tusentalsavgränsare eller decimalkomma.

**Hantering:** Hela kronor visas utan decimaler och procent utan onödiga nollor. Under fält på 10 000 kr eller mer visas beloppet i svenskt format, till exempel "= 1 000 000 kr". Redigerbara tabeller använder webbläsarens språkinställning, och alla resultat och tabeller visas i svenskt format.

### Metodval med flikar (Låg)

Inom varje modul väljs metod med Streamlits flikar, formade som en segmenterad kontroll. Alla flikar beräknas vid varje körning eftersom delningslänken och flera flikar bygger på varandras värden.

### Skript för sidspråk, tema och mobilmeny (Låg)

Streamlit saknar API för `<html lang>`, för att byta tema från Python och för att stänga sidomenyn efter ett klick på mobil. Små skript sköter detta och läser Streamlits interna `data-testid`.

**Kvar:** Byter Streamlit namn på attributen slutar de automatiska stegen att fungera, medan navigering och beräkningar fungerar som vanligt.

### Diagramrubriker utanför Plotly (Låg)

Rubriken ritas som text ovanför diagrammet så att den kan radbrytas. En bild som exporteras från diagrammets verktygsrad saknar därför rubrik.

### Webbläsartester körs före release, inte i CI (Låg)

CI kör enhetstester och sidtester med Streamlits AppTest. Webbläsarscenarier med REA och Playwright (`qa/`) körs före varje release och resultatet dokumenteras i `qa/REPORT.md`.

### Ingen mobilapp (Låg)

Appen är anpassad för mobil webbläsare men är ingen installerbar app. Reglage och redigerbara tabeller är mindre bekväma på små skärmar.

---

## Pedagogik

### Ingen användarstudie före release (Medel)

Designen bygger på erfarenhet av undervisning i ämnet men har inte prövats i en formell studie med studenter.

**Hantering:** Synpunkter tas emot via GitHub. En lärarvy med enkel uppföljning finns i roadmapens kommersiella spår.

### Risk för beroende av handledaren (Medel)

Den som alltid frågar handledaren lär sig mindre.

**Hantering:** Kunskapstestet kräver ett svar innan lösningen visas, och frågechatten används bara på begäran.

---

## Juridik och integritet

### Leverantören ser det som skickas (Medel)

När handledaren används passerar siffrorna och frågan leverantörens infrastruktur.

**Hantering:** Integritetssidan beskriver flödet och uppmanar användaren att inte skriva personuppgifter.

### Inga läroboksreferenser (Låg)

Appen namnger ingen lärobok och återger inga övningsuppgifter. Alla exempelföretag är fiktiva. `tests/test_no_book_references.py` stoppar bygget om en kapitelhänvisning hamnar i en levererad fil.

### Personuppgifter (Låg)

Appen lagrar inga personuppgifter och har ingen inloggning. Utöver Streamlits egna sessionskakor används inga kakor.
