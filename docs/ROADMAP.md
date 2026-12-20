# Roadmap för Ekonomistyrning

**Version:** 1.0.0
**Uppdaterad:** 2026-12-20

Planen beskriver vad som kommer efter version 1.0 och i vilken ordning. Prioriteten anges som Hög, Medel eller Låg. De begränsningar som åtgärderna svarar mot finns i [LIMITATIONS.md](LIMITATIONS.md).

## Version 1.0 (denna release)

* Fem moduler i ekonomistyrningens kretslopp: kalkylering, investering, budget, avvikelseanalys och kunskapstest.
* Ett gemensamt formspråk med huvudboken som förebild: kalkylremsa, T-konto, avstämningsstämpel och markering av ändrade värden.
* Svenskt och engelskt gränssnitt, ljust och mörkt tema, delningslänkar och Excelexport i alla moduler.
* Handledare med förklaringar och frågechatt, reservmodell och kostnadstak, och grundförklaringar som fungerar utan tjänsten.
* Integritetssida, svenskt sifferformat och webbläsarscenarier som kontrollerar varje sida före release.

## Kort sikt, 1 till 3 månader

### Delade sparade övningar (Hög)

Möjlighet att spara ett exempelföretag och dess siffror under ett namn och öppna det igen, utan konto, via en kort länk. Förbereder kontona i det kommersiella spåret.

### Effektivitet och kvalitetsstyrning (Medel)

En ny modul för produktivitetsmått, kvalitetskostnader och enkla nyckeltal för effektivitet, med samma formspråk och tester som övriga moduler.

### Engelska förklaringar och frågor (Medel)

Engelska promptar för handledaren och översatta frågemallar i kunskapstestet, så att hela upplevelsen finns på båda språken.

### PDF-rapport (Medel)

En utskriftsfärdig rapport per modul med huvudtal, kalkylremsa och tabeller, som komplement till Excelexporten.

### Utvärdering av svensk text (Medel)

En samling referensfrågor med förväntade svar som körs mot varje ny modellversion, så att svenskans kvalitet kan mätas i stället för bedömas.

## Medellång sikt, 3 till 6 månader

### Fler ämnesområden (Medel)

Internprissättning, kalkylering i tjänsteföretag och balanserat styrkort.

### Webbläsartester i CI (Medel)

De REA- och Playwrightscenarier som i dag körs före release flyttas in i CI, så att varje ändring kontrolleras i en riktig webbläsare.

### Bättre mobilupplevelse (Låg)

Inmatning anpassad för pekskärm i stället för reglage och redigerbara tabeller på små skärmar.

### Licensierade övningsuppgifter (Låg)

Samarbete med lärosäten om övningsuppgifter som kan användas med tillstånd.

## Lång sikt, 6 till 12 månader

### Tentamenssimulator (Medel)

Tidsbegränsade prov med blandade frågor från alla moduler och en sammanställning per område.

### Integration med lärplattformar (Låg)

Stöd för LTI 1.3 så att modulerna kan läggas in i en kurs på en lärplattform.

## Kommersiellt spår

Tre steg som gör appen användbar för kurser och organisationer, i den ordning de bygger på varandra.

1. **Drift som alltid är igång.** Flytt från Community Cloud till en betald driftmiljö utan kallstarter, med övervakning och en container som redan finns förberedd. Ersätter det schemalagda väckningsjobbet.
2. **Frivilliga konton för sparat arbete.** Inloggning för den som vill spara övningar, progression i kunskapstestet och egna exempelföretag mellan enheter. Appen fungerar fortsatt utan konto.
3. **Lärarvy för kurser.** En lärare skapar en kurs, delar ut exempelföretag och följer klassens resultat i kunskapstestet per område, utan att se enskilda studenters inmatningar.

## Principer för prioritering

* Korrekta beräkningar går före nya funktioner. Varje ny metod får tester mot handräknade exempel.
* Allt som fungerar utan handledaren ska fortsätta göra det.
* Inga personuppgifter samlas in utan att användaren uttryckligen väljer ett konto.
* Nya moduler följer samma formspråk och samma krav på tillgänglighet som de befintliga.
