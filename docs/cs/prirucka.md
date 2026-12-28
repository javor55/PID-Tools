# Uživatelská příručka

Příručka prochází aplikaci záložku po záložce. Každá záložka má navíc vlastního **průvodce** (tlačítko **?**
vpravo nahoře nebo F1) s postupem, výběrem metod a kontrolním seznamem podle stavu vašeho projektu. Malé **?** u pole
vysvětluje to pole.

- [Než začnete](#než-začnete) · [Horní lišta](#horní-lišta) · [1 · Data](#1--data) · [2 · Model](#2--model) ·
  [3 · Ladění PIDConL](#3--ladění-pidconl) · [4 · APC](#4--apc) · [5 · Živá simulace](#5--živá-simulace) ·
  [6 · Projekt a report](#6--projekt-a-report) · [Časté otázky](#časté-otázky)

---

## Než začnete

**Jaká data potřebujete.** Záznam smyčky s veličinami **PV** (regulovaná), **MV** (výstup regulátoru) a ideálně
**SP**. Pro identifikaci je nejlepší **skokový test v ručním režimu**: 2–4 skoky MV o 3–10 % z ustáleného stavu,
každý držet tak dlouho, až se PV ustálí (zhruba 4× časová konstanta + zpoždění). Jde to i z provozu v automatu se
skoky SP, ale model bývá méně přesný. Pokud na PV výrazně působí měřitelná porucha (přítok, teplota vstupu),
exportujte ji také.

**Vzorkování.** Perioda dat aspoň 10× kratší než časová konstanta procesu. Historian s kompresí (deadband) vytváří
„schody“ – aplikace na to upozorní; pro identifikaci si pokud možno vyžádejte nekomprimovaná data.

**Délka souboru.** Nevadí ani týden dat: počítá se vždy jen zvolený úsek v původním kroku. Úsek nad 200 000 vzorků (2,3 dne po 1 s)
se počítá s hrubším krokem, aplikace na to upozorní; vyberte pak jen část s testem.

**Formát souboru.** CSV nebo Excel. Podporované uspořádání:

| Uspořádání | Příklad |
|---|---|
| Společný čas | `Čas;TIC101.PV;TIC101.MV;TIC101.SP` |
| Čas u každé veličiny | `Čas PV;PV;Čas MV;MV;…` (každá veličina má vlastní časy, aplikace je srovná na společnou mřížku) |
| Dlouhý formát | `Tag;Čas;Hodnota` (typický export z historianu) |

Čas může být číslo (s, min, h) nebo datum a čas v českém (`1.10.2026 14:05:00`), ISO, US či evropském formátu.
Oddělovač, desetinná čárka i kódování (UTF-8, UTF-16, windows-1250) se rozpoznají automaticky.

---

## Horní lišta

- **Přepínač smyček** a **+ Smyčka** – smyčky projektu; každá má vlastní sloupce, model, ladění i nastavení APC. Smyčky lze
  spojit do kaskády, rozvazbení nebo override.
- **Uložit** (Ctrl+S) – stáhne projekt (`.pidproj`); vedle je čas posledního uložení a **zpět / znovu** (Ctrl+Z / Ctrl+Y).
- **Nový** – nový prázdný projekt. Uložený projekt otevřete na úvodní stránce nebo v *Projekt a report*.
- **Nastavení** – jazyk (čeština / angličtina), světlý / tmavý vzhled, velikost písma, grafy a jednotky, výchozí hodnoty
  nových smyček, knihovna regulátorů, deník a hlavička reportu, připojení OPC UA.
- Řádek pod záložkami ukazuje, na čem pracujete, a doporučený **další krok**; **!** u záložky znamená, že tam něco
  zbývá doplnit.

---

## 1 · Data

Záložka má čtyři části:

1. **Zdroje a smyčky** – přidejte jeden nebo víc souborů (tlačítkem nebo přetažením kamkoli v *Datech*), zkontrolujte čas
   a přiřaďte sloupce smyčkám: **PV, MV, SP**, volitelně **měřené poruchy (DV)**, **polohu ventilu**, režim a rozsahy PV / MV.
   Na sloupec vpravo klikněte, nebo ho přetáhněte do smyčky. Když automatické čtení nevyjde, použijte *Ruční nastavení čtení*.
2. **Trendy** – všechny signály tak, jak byly zaznamenány, pro samotnou analýzu záznamu:
   - **panely**: na začátku PV + SP, MV a poruchy; v seznamu vpravo jsou všechny signály – zaškrtnutím se zobrazí,
     dál panel (nebo nový), barva a jednotka (*⋯*). **Měřítko Y** každého signálu se nastaví tlačítkem vedle něj
     (*auto*) nebo klikem na jeho osu Y: auto podle výřezu, auto z celého záznamu, nebo pevné min / max. V panelu má každý signál vlastní osu Y, nebo
     zaškrtněte **společnou osu Y**. Panely jde posouvat nahoru / dolů a tažením spodního okraje měnit jejich výšku;
   - **zoom X a Y nezávisle**: kolečko = čas, **Shift + kolečko** = Y panelu, kolečko nad osou Y = jen ta osa;
     tažení = posun času (**Shift** = posun Y), tažení osy Y = posun té osy; první nabídka lišty grafu (**Posun ▾**) přepne
     myš na **Zoom ⬚ / X / Y**; dvojklik = celý čas a automatické Y; **↶ / ↷** (Backspace) prochází historii zoomu; lišta pod časovou
     osou je přehled celého záznamu (rámeček jde táhnout);
   - **Zobrazení ▾**: **Automatické Y** podle výřezu nebo celého záznamu; **Křivka** jako čára nebo schody (držené hodnoty); při velkém
     přiblížení se vzorky kreslí jako body;
   - **Kurzory ▾**: časové **A / B** (tažení; klik přesune A, Shift+klik B, ← / → = o vzorek) s časy, Δt, 1/Δt a pro každý
     signál hodnotami, Δ, Δ/Δt a min / max / průměrem / σ mezi nimi; hodnotové **Y₁ / Y₂** pro zvolený signál
     (Alt+klik) s ΔY;
   - **tabulka** hodnot výřezu (*Zobrazení ▾*); **Export ▾**: CSV výřezu nebo mezi kurzory, PNG;
   - dlouhé záznamy se kreslí jako obálka (min / max) a po přiblížení v přesných vzorcích; lišta grafu říká, co vidíte;
   - **vypočtené signály** (*+ ƒ Vypočtený signál* v seznamu): vzorec nad ostatními signály, např. `SP - PV`,
     `lag(TT101, 30)` nebo `avg([FT 1], 60)` – operátory, `abs`, `min`, `max`, `clip`, `if`, filtr `lag`, klouzavý
     průměr `avg`, derivace `der`, `diff`, integrál `integ`, `delay`, čas `t`. Vypočtený signál funguje jako ostatní
     (panely, kurzory, tabulka, CSV, analýza); jazyk vzorců je bezpečný (nespouští se žádný kód);
   - **Analýza** pod grafem:
     - **Události** – nalezené automaticky a označené v grafu: skoky MV, SP a poruch, změny stavových signálů (pár
       hodnot, např. režim), MV na 0 / 100 %, živý signál, který se přestal měnit, výpadky dat; klik na řádek nebo
       *Předchozí / Další událost* v první nabídce lišty grafu přejde na událost;
     - **Odezva na skok** mezi kurzory (*Najít další skok* je umístí): zesílení K, dopravní zpoždění θ a časová
       konstanta T (dvoubodová metoda), doba náběhu, překmit, doba ustálení; u integračního procesu integrační zesílení;
     - **Korelace** cíle (PV) se všemi ostatními signály ve výřezu nebo mezi kurzory: nejsilnější korelace a její
       zpoždění – které signály PV ovlivňují a s jakým zpožděním (*auto* použije přírůstky, nebo přírůstky cíle proti
       hodnotám u integračních procesů);
     - **XY graf** dvou signálů (body obarvené podle času, lineární regrese) – např. MV proti poloze ventilu
       (hystereze, stikce) nebo PV proti MV (statická charakteristika);
     - **Srovnání úseků** – několik úseků (výřez nebo mezi kurzory) přes sebe od začátku, volitelně jako Δ od
       počáteční hodnoty;
   - rozložení (panely, barvy, měřítka, kurzory, vypočtené signály, nastavení analýz) se ukládá do projektu.
   *Úsek pro identifikaci se vybírá v záložce Model.*
3. **Kvalita dat** – hodí se záznam k identifikaci: verdikt, kontroly s radou (počet, směr a rozestup skoků, ustálení po
   posledním skoku, poměr signál/šum, komprese historianu, vzorkování, MV na limitu, rampa SP), statistika, jednotky
   a rozsahy, navržené úseky a tabulka dat.
4. **Diagnostika** – *Všechny smyčky* seřadí smyčky a řekne, co udělat první (ladit, ventil, gain scheduling, víc dat);
   *Detail smyčky* ukáže na zvoleném úseku provozu:
   - **výkon smyčky**: směrodatná odchylka a IAE regulační odchylky, pohyb a reverzace MV, čas na limitu,
     Harrisův index (blízko 1 = regulace na hranici možností, pod 0,5 = prostor ke zlepšení);
   - **oscilace** (perioda, pravidelnost) a **stikce ventilu** (vzájemná korelace MV–PV, fázový graf);
   - **hystereze ventilu** z polohy ventilu (je-li k dispozici);
   - **nelinearita**: lokální zesílení pro každý skok MV – když se liší víc než 1,5×, jedna sada parametrů
     nesedí všude (odkaz na gain scheduling);
   - **porovnání se druhým úsekem** – např. výkon před a po přeladění.

---

## 2 · Model

Části: **Identifikace**, **Validace**, **Rezidua a nejistota**.

**Úsek pro identifikaci** – společný úsek, nebo úseky podle vstupů (MV a každá porucha vlastní); táhly v grafu nebo
zadáním čísel.

1. **Data pro identifikaci** (nad tlačítkem *Identifikovat*): *Automaticky podle záznamu* (výchozí) rozpozná, kdy MV
   mění člověk (ručně, MAN – skoky) a kdy regulátor (AUTO – MV sleduje odchylku), a ukáže podíl AUTO v úseku.
   Převažuje-li AUTO, mění se SP a sada 1 obsahuje skutečný regulátor ze záznamu (ne výchozí Gain 1 / TI 100),
   použije identifikaci v uzavřené smyčce, jinak MV → PV. Model MV → PV z dat se
   smyčkou v AUTO vychází zkreslený (typicky chybí dopravní zpoždění a ladění pak vyjde nesmyslně tvrdé) – aplikace
   upozorní a nabídne *Zúžit na ruční úsek* nebo *Identifikovat v uzavřené smyčce*.
   **Kombinace (úseky podle vstupů):** každý úsek MV má volbu *Ručně* / *AUTO* (výchozí podle rozpoznání v záznamu).
   Jeden model se pak fituje na všechny úseky najednou – ruční úseky jako MV → PV, úseky v AUTO porovnáním se
   simulací smyčky s regulátorem *sady 1* (PV i MV, s rozběhem od skutečného stavu před úsekem). Ruční úseky dají
   dobře zesílení a časovou konstantu, úseky v AUTO pomohou s dopravním zpožděním. Sada 1 (Gain, TI, TD a rozsahy
   NormPV / NormMV) musí odpovídat regulátoru v záznamu – když simulace na úsecích v AUTO sedí se záznamem pod 50 %,
   aplikace upozorní.
   **Modely** – vyberte, které struktury vyzkoušet (výchozí: všechny; nejlepší podle shody se nabídne).
   Integrační modely jsou pro procesy, které se neustálí (hladina). Pomalý proces skoro bez dopravního zpoždění se
   označí jako pravděpodobná chyba identifikace; Ladění navíc upozorní na velmi vysoké zesílení smyčky K·Gain nebo
   návrh víc než 20× jiný než současná sada 1.
2. **Nastavení identifikace**:
   - *Max. θ* – horní mez dopravního zpoždění;
   - *Neměřené poruchy* – žádné / střední (filtr pomalých změn) / silné (odhad pomalé poruchy spolu s modelem);
   - *Znaménko zesílení* – automaticky / kladné / záporné (např. odtokový ventil);
   - *Identifikovat stikci* – odhad pásma stikce ventilu spolu s modelem.
3. **Identifikovat** – výsledkem je tabulka modelů (FIT, NRMSE, hodnocení, parametry) a graf model vs. data.
   Vyberte model pro ladění.
4. **Kontrola** – rezidua (měla by vypadat jako šum), porovnání všech modelů, **úprava parametrů** ručně
   s možností je zafixovat a dofitovat zbytek (např. známé zpoždění).
5. **Nejistota modelu** – bootstrap: rozptyl parametrů a odezev; použije se pro robustní ladění a rozptyl
   simulací.
6. **Ověření modelu** – model na jiném úseku dat a přehrání smyčky se sadou 1 (zda simulace odpovídá tomu, jak
   smyčka skutečně běžela).

Model se ukládá ke konkrétním datům a úseku; při změně dat aplikace upozorní, že je potřeba identifikovat znovu.
Změna rozsahu regulátoru model jen přepočítá.

---

## 3 · Ladění PIDConL

1. **Blok PIDConL** – nastavte přesně jako v PCS 7:
   - **Rozsah regulátoru NormPV / NormMV** – rozsah bloku, ne rozsah dat (např. 0–300 °C). Gain je bezrozměrný
     (odchylka v % NormPV, MV v % NormMV), takže na rozsahu přímo závisí;
   - SampleTime (cyklus OB), DiffGain, PropFacSP (váha SP v P složce, 0–1), D ze zpětné vazby (DiffToFbk),
     deadband, limity MV;
   - prvky smyčky: filtr PV, rychlost MV, rampa SP.
2. **Doporučení D složky** – podle poměru zpoždění a časových konstant (PI vs. PID).
3. **Metoda** – SIMC, iSIMC, Lambda, AMIGO, průměrovací, optimalizace (viz [Metody](metody.md)).
4. **Sady parametrů** – **Sada 1** = současné parametry z faceplatu (srovnání), **Sada 2** = nový návrh
   (tlačítkem *Zapsat do sady 2*). Tabulka robustnosti: Ms, GM, PM, šum MV, případně nejhorší Ms přes nejistotu
   modelu.
5. **Porovnání všech metod** (pohled *Všechny metody*) – všechny metody vedle sebe s Ms a IAE; výběr lze zapsat do sady.
6. **Scénář simulace** – vlastní události (skok, rampa, sinus, pulzy, šum na SP, vstup procesu, PV nebo měřenou
   poruchu) nebo **přehrání naměřených poruch**. Proces a ventil v simulaci: stikce, charakteristika ventilu
   po pásmech, šum PV. Volitelně citlivost na chybu modelu, rozptyl přes nejistotu modelu a **porovnání bez
   dopředné vazby**. Tabulka ukazatelů: IAE, max. odchylka, rozsah a pohyb MV, reverzace ventilu.
7. **Stažení parametrů** (CSV).

Dopředná vazba se nastavuje v APC; v Ladění je jen stav a promítá se do všech simulací.

---

## 4 · APC

Nahoře je **doporučení** podle modelů a vazeb mezi smyčkami projektu. Každá struktura má průvodce
(*kdy použít a kdy ne, příklady, kontrolní seznam, implementace v PCS 7*), simulaci přínosu a hodnoty pro
šablony APL – viz [Implementace v PCS 7](pcs7.md).

| Struktura | Co v aplikaci uděláte |
|---|---|
| **Kaskáda** | vnitřní smyčka z jiné smyčky projektu, z dat nebo ručně; ladění vnitřní a vnější smyčky, kontrola oddělení rychlostí, simulace |
| **Dopředná vazba** | pro každou měřenou poruchu statická / dynamická FF, zesílení v jednotkách MV pro vstup FFwd, limity, simulace skoku poruchy bez FF / statická / dynamická |
| **Rozvazbení** | RGA a doporučení párování, decouplery (statické i lead-lag) z modelů křížových vazeb, simulace se změnami SP obou smyček |
| **Override** | hlavní a omezující smyčka na jednom ventilu, výběr MIN/MAX s externí zpětnou vazbou, simulace s vyznačením, kdy řídí omezení |
| **Smithův prediktor** | návrh τc, citlivost na chybu modelu (zesílení, časy, zpoždění), hodnoty do šablony SmithPredictorControl ve fyzikálních jednotkách vč. offsetu PV0 |
| **Gain scheduling** | podle **PV**: tři pracovní body z úseků dat, model a ladění v každém, tabulka pro blok GainSched, simulace na nelineárním procesu. Podle **ER**: vyšší zesílení při velké odchylce, bezpečný násobek, srovnání s řídicím pásmem ConZone |

---

## 5 · Živá simulace

Smyčka běží přímo v prohlížeči – změny se projeví okamžitě.

- režim **Auto / Ruční**, změna SP, ruční MV, rychlost 1 / 10 / 50 / 200×;
- **porovnání sad** (sada 1 proti sadě 2 současně), zápis upravených parametrů zpět do sad;
- **poruchy**: skok, rampa, sinus, náhodná, pulz – na vstupu nebo výstupu procesu;
- **měření**: šum PV a filtr;
- **změna procesu** (K, T, θ, stikce) – jak smyčka snese chybu modelu;
- ukazatele od poslední události (IAE, max. odchylka, překmit, doba ustálení, pohyb MV), délka okna,
  události v grafu, export CSV / PNG.

---

## 6 · Projekt a report

- **Projekt** – uloží všechny smyčky, modely, ladění a nastavení APC, volitelně i data (soubor `.pidproj`, obsah JSON). Otevřete ho
  tady nebo na úvodní stránce; starší `.json` se otevřou také.
- **Deník ladění** – snímky smyčky se stavem a poznámkami, porovnání a návrat k dřívějšímu stavu.
- **Smyčky** – přehled všech smyček s hromadnou identifikací, laděním a exportem.
- **Protokol z ladění** – zařízení, autor, stav, komentář, výběr sekcí (model, ladění, odezva, APC, podpisy);
  grafy vložené (funguje offline) nebo z internetu (menší soubor). Stáhne se jako HTML; do PDF přes *Tisk › Uložit
  jako PDF*.

---

## Časté otázky

**Musím mít skokový test?** Ne, ale je to nejlepší zdroj. Z provozu v automatu se skoky SP to jde také; z dat bez
změn (jen šum) spolehlivý model nevznikne – kontrola kvality dat to řekne.

**Kde nastavím rozsah PV?** V záložce Ladění › Blok PIDConL (NormPV / NormMV). Data zůstávají v reálných
jednotkách; rozsah určuje, jak se přepočítá Gain.

**Proč je sada 1 „nestabilní“?** Sada 1 má obsahovat současné nastavení z faceplatu. Dokud obsahuje výchozí zástupné
hodnoty, aplikace vás na to upozorní.

**Mám víc smyček v jednom exportu.** Přidejte je tlačítkem *+ Smyčka*; každá si vybere své sloupce.

**Ladí se regulátor jinak, když použiji dopřednou vazbu?** Ne. Dopředná vazba nemění stabilitu smyčky – regulátor
se ladí normálně a dopředná vazba se navrhuje až potom.

**Jak přenesu výsledek do PCS 7?** Tabulka parametrů v Ladění (a v protokolu) odpovídá vstupům PIDConL; hodnoty pro
šablony APC jsou v jednotlivých strukturách – viz [Implementace v PCS 7](pcs7.md).
