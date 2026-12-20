# Ändringslogg

## 1.0.0 (2026-12-20)

Första fullständiga versionen av Ekonomistyrning.

### Nytt utseende

* Ett gemensamt formspråk med huvudboken som förebild: papper, bläck och mässing, rubriker och huvudtal i Newsreader, text i IBM Plex Sans och alla siffror i IBM Plex Mono.
* Varje modul inleds med frågan den besvarar, till exempel "Lönar sig investeringen?", och har samma upplägg: företagschip, underlag till vänster och rapport till höger.
* Kalkylremsa som visar varje steg med operator, delsumma och slutsumma, och stämpeln AVSTÄMT när remsan stämmer med beräkningen.
* Balansbudgeten som T-konto med ingående och utgående balans och stämpeln I BALANS, eller en röd stämpel med differensen.
* Avvikelser visas alltid med belopp, pil och ord, till exempel "+23 400 kr ▲ Ofördelaktig".
* Ändrade värden och värden som hämtas från ett tidigare steg markeras med överstrykningsgult.
* Numrerad sidomeny, segmenterade val för språk och tema, och länkar till föregående och nästa modul.

### Förbättringar

* Investeringens rekommendation förklarar beslutet i klartext och räknar ut hur mycket kassaflödet behöver ändras för att vända det.
* Det kumulativa nuvärdet börjar år 0 med grundinvesteringen.
* Budgetens steg är riktiga knappar och visas ett i taget, med Föregående och Nästa.
* Monte Carlo visar ett första resultat direkt och kunskapstestet visar en exempelfråga vid första besöket.
* Svenskt sifferformat: hela kronor utan decimaler, belopp från 10 000 kr visas även med mellanslag under fältet och redigerbara tabeller följer webbläsarens språk.
* En ny sida om integritet beskriver vad som händer med dina siffror.
* Om handledaren inte svarar visas en förklaring och en knapp för att försöka igen.

### Drift och kvalitet

* Python 3.12 överallt och separata krav för körning och utveckling.
* Ett schemalagt jobb öppnar den publicerade appen i en webbläsare var sjätte timme och väcker den om den sover.
* Webbläsarscenarier med REA kontrollerar varje sida före release, se `qa/REPORT.md`.
* 3 389 automatiska tester, bland annat kontrastkrav för varje färg i båda teman.
* En valfri Dockerfile för drift utanför Streamlit Community Cloud.
* Interna planeringsdokument är borttagna ur huvudgrenen.
