# Ekonomistyrning Sandbox

![CI](https://github.com/Maibra23/ekonomistyrning/actions/workflows/ci.yml/badge.svg)

**En interaktiv övningsmiljö i ekonomistyrning: mata in dina egna siffror och se varje beräkning, diagram och slutsats växa fram direkt.**

**[Öppna appen →](https://ekonomistyrning-bqnmaqfp9z6oeh7pv6zuil.streamlit.app)**

*An interactive practice environment for management accounting: product costing, investment appraisal, budgeting and variance analysis, with every calculation shown step by step. Interface in Swedish and English.*

![Startsidan med de fem modulerna](docs/images/startsida.png)
*Startsidan: fem moduler som följer ekonomistyrningens kretslopp, från kalkyl till uppföljning.*

---

## Vad är det här?

Ekonomistyrning lärs ofta från statiska räkneexempel: en uppgift, ett facit, och sedan nästa. Den här appen gör metoderna levande. Du ändrar en siffra och ser direkt hur självkostnaden, nuvärdet eller budgeten förändras, med hela uträkningen redovisad med dina egna tal.

Appen riktar sig till studenter i företagsekonomi och till alla som vill förstå hur kalkylering, investeringsbedömning, budgetering och avvikelseanalys hänger ihop i praktiken.

## Så fungerar det

1. **Välj en modul** i menyn, eller börja från ett genererat exempelföretag på nivån Lätt, Medel eller Svår.
2. **Ange dina siffror.** Varje ändring räknas om direkt.
3. **Läs resultatet.** Nyckeltal, diagram, hela formeln med dina siffror och en tolkning i klartext av vad resultatet betyder.
4. **Ta det vidare.** Exportera till Excel med diagram, eller dela en länk som öppnar exakt samma kalkyl.
5. **Testa dig själv** i kunskapstestet, där svaren räknas fram av appens egna kalkylatorer och lösningen visas steg för steg.

## Modulerna

| Modul | Vad du räknar på |
|-------|------------------|
| **Kalkylering** | Självkostnadskalkyl med påläggsmetoden och prissättning, bidragskalkyl med nollpunkt och känslighetstabell, ABC-kalkyl jämförd med traditionell fördelning |
| **Investering** | NPV, IRR, återbetalningstid och annuitet med restvärde och rörelsekapital, NPV-profil, känslighetsanalys med tornadodiagram, inflation och skatt, Monte Carlo-simulering och jämförelse av två alternativ |
| **Budget** | Resultat-, likviditets- och balansbudget som alltid går ihop, nyckeltal och likviditetsbudget per månad med säsongsprofil |
| **Standardkostnadsanalys** | Volym-, pris- och effektivitetsavvikelser för flera kostnadsslag samt budget- och volymavvikelse för fasta omkostnader |
| **Kunskapstest** | Obegränsat med frågor vars svar räknas fram av kalkylatorerna, med lösning steg för steg och progression per ämnesområde |

## Två exempel

### Exempel 1: Vad kostar en produkt, och vad ska den kosta?

Ett företag tillverkar 5 000 enheter. Du anger:

- direkt material 850 kr och direkt lön 320 kr per styck
- påläggen: materialomkostnad 25 %, tillverkningsomkostnad 80 %, administrationsomkostnad 12 % och försäljningsomkostnad 8 %
- ett vinstpålägg på 15 %

Appen visar:

- **självkostnad 1 966,20 kr per styck** och 9 831 000 kr totalt, med varje påläggssteg redovisat
- **föreslaget pris 2 261,13 kr**, en vinst på 294,93 kr per styck och en vinstmarginal på 13,0 %
- varför marginalen (räknad på priset) blir lägre än pålägget (räknat på självkostnaden)

![Kalkylering med självkostnad, föreslaget pris och nyckeltal](docs/images/kalkylering.png)
*Kalkylering: indata till vänster, resultatet till höger. Varje ändring räknas om direkt.*

### Exempel 2: Är investeringen lönsam?

En maskin kostar 1 000 000 kr och ger 250 000 kr per år i fem år. Kalkylräntan är 10 %.

Appen visar:

- **NPV −52 303 kr**, så investeringen är inte lönsam
- **IRR 7,9 %**, under kalkylräntan
- återbetalningstid 4,0 år
- en förklaring i klartext av varför, och vad som skulle krävas för att vända beslutet

Ändra sedan förutsättningarna: höj kassaflödet till 300 000 kr per år och lägg till ett restvärde på 100 000 kr. Då blir **NPV +199 328 kr** och **IRR 17,2 %**, och investeringen blir lönsam. Känslighetsanalysen och tornadodiagrammet visar vilken parameter som avgör mest, och Monte Carlo-simuleringen visar hur sannolikt det är att NPV blir positiv när kassaflödena varierar.

![Investeringsbedömning med NPV, IRR och rekommendation](docs/images/investering.png)
*Investeringsbedömning: NPV, IRR, återbetalningstid och annuitet, med en tydlig rekommendation och motivering.*

## Funktioner i korthet

- Svenskt och engelskt gränssnitt
- Ljust och mörkt tema
- Fungerar på mobil, surfplatta och dator
- Excel-export i alla moduler, med företagsnamn och diagram
- Delbara länkar: alla inmatningar ligger i webbadressen
- Genererade exempelföretag på tre svårighetsnivåer, som kan följa med mellan modulerna
- Monte Carlo-simulering med upp till 50 000 iterationer
- Inga konton och ingen inloggning

## Byggd med

Python, Streamlit, Plotly, pandas, NumPy och SciPy. Beräkningarna täcks av en omfattande automatiserad testsvit som körs vid varje ändring, och alla formler och antaganden finns beskrivna i [docs/METHODOLOGY.md](docs/METHODOLOGY.md).

## Ansvarsfriskrivning

Appen är ett fristående övningsverktyg. Alla exempelföretag är fiktiva och alla siffror är konstruerade för övning. Appen är inte kopplad till någon lärobok eller något förlag.

## Licens

MIT
