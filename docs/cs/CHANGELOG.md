# Změny

## Nevydáno

- **Veřejný režim, noví návštěvníci:** limit nových relací na IP je nastavení `PIDTOOLS_RATE_SESSIONS` (60 za minutu, 30 naráz; dřív
  pevně 10 a 5). Aplikaci může ve stejné chvíli otevřít deset kolegů.

## 4.0.0 beta 7 – přesné zpoždění, rychlejší výpočty, vždy jeden jazyk

**Modely v uložených projektech identifikujte znovu:** drží si zpoždění spočítané starší verzí.

- **Dopravní zpoždění z dlouhých záznamů:** modely ze záznamu nad 2 500 vzorků se dopočítají na všech vzorcích. Dřív vyšlo
  zpoždění větší (z celého dne po 1 s 10,6 s místo 3 s, ze 4 hodin 4 s) a navržený Gain příliš malý. Výsledky takových záznamů
  se změní; nové hodnoty dostanete novou identifikací.
- **Krátký úsek v dlouhém souboru:** identifikace, ověření, diagnostika i přehled smyček čtou zvolený úsek v původním kroku dat.
  Dřív se celý soubor zhustil na 30 000 vzorků (týden po 1 s = krok 20 s), takže dvouhodinový test v týdenním souboru dal zpoždění
  18 s místo 10 s a Gain 0,95 místo 1,57. Nad 200 000 vzorků v úseku se krok zvětší a aplikace na to upozorní. Model z dlouhého
  souboru identifikujte znovu.
- **Zpoždění už nevychází o vzorek větší:** identifikace, simulace smyčky, ladění i živá simulace používají stejný přesný výpočet (MV mezi
  vzorky drží hodnotu, zpoždění smí být i zlomek vzorku). Na ideálních datech bylo zpoždění o 1 až 1,5 vzorku větší, teď je přesné
  a identifikace v MAN i AUTO dá stejnou hodnotu. U hrubého vzorkování se zvětší navržený Gain (ukázka s dopřednou vazbou:
  zpoždění 1 s místo 2 s, Gain SIMC −7,1 místo −4,3). Uložené modely si drží staré zpoždění; nové dostanete novou identifikací.
- **Kaskáda a gain scheduling:** model vnitřní smyčky a pracovní body mají správné zpoždění i z dlouhých záznamů (z celého dne po 1 s
  10 s místo 26 s).
- **Test stikce** dá závěr, jen když se shodne korelace MV–PV a tvar kmitání. V simulacích už neoznačí ventil za viníka u sinusové
  poruchy ani tvrdého ladění a zadrhávající ventil neprohlásí za zdravý; cenou je „bez závěru“ u většiny smyček se stikcí. Text
  vyzývá k ověření ventilu.
- **Paralelní tvar regulátoru se záporným zesílením** neztratí integraci (vlastní profily a předvolba *ISA parallel PID*;
  PIDConL a ostatní předvolby Siemens chybu neměly).
- **Přehled smyček:** jako problém hlásí nízký Harrisův index, ne vysoký – stejné pravidlo a práh jako *Všechny smyčky*.
- **Na pomalém připojení se neztratí změna:** dvě rychlé změny po sobě (přiřazení sloupce, časová mřížka, scénář, vyřazená data,
  regulátor ze záznamu) se uloží obě; odmítnutá se vrátí s hlášením. Číslo rozepsané v poli úseku přežije obnovení ze serveru.
- **Log veřejného režimu:** zprávy o úlohách obsahují jen otisk relace, nikdy její ID.
- **Webový kontejner:** `Dockerfile.web` jde zase sestavit (ve stupni s UI chyběla složka `pidtools/i18n`, kterou potřebuje
  kontrola typů).
- **Přetažení souboru:** soubor puštěný kdekoli v *Datech* nebo na úvodní obrazovce se přidá ke stávajícím (i víc najednou); jinde
  hlášení řekne, kam patří, a prohlížeč už soubor neotevře místo aplikace. V *Kvalitě dat* puštění dřív nahradilo celý projekt.
- **Pokročilé struktury v *Ladění*:** nápověda jmenuje jen to, co záložka *APC* u smyčky doporučuje.
- **Čitelnost:** kontrast textu aspoň 4,5 : 1 v obou vzhledech, i u názvů signálů a čísel os v grafech.
- **Veřejný režim:** výchozí počet souběžných úloh se řídí limitem CPU kontejneru (`APP_CPUS`).
- **Veřejný režim, víc lidí za jednou adresou:** výchozí limit je 1 200 požadavků za minutu a IP (`PIDTOOLS_RATE_LIMIT`, dřív 300).
  Při 300 server pěti kolegům, kteří aplikaci otevřeli naráz, odmítl dvě třetiny požadavků.
- **Rychlejší identifikace:** modely se počítají souběžně na volných jádrech a dílčí simulace se neopakují. Den dat (86 400 vzorků,
  1 porucha, 5 modelů): 5,5 s na 4 jádrech, 7,6 s na 2 (dřív 17 s), výsledky jsou stejné. Panel *Model* během výpočtu ukazuje
  hotové modely s FIT.
- **Návrh OPT na scénáři** běží jako úloha s průběhem a dá se zrušit.
- **Čekání je vždy vidět:** běžící výpočet ukazuje na tlačítku i ve stavovém řádku kolečko a uplynulý čas; úloha, která čeká na
  volné místo na serveru, to napíše. Přerušené spojení nebo vytížený server ukončí čekání hlášením (dřív mohlo *Identifikovat
  model* zůstat zašedlé).
- **Víc uživatelů najednou:** souběžné výpočty se navzájem nezpomalují (dvě identifikace najednou na 4 jádrech: 6 a 9 s místo
  24 s každá). `PIDTOOLS_JOB_PROCS` omezí procesy všech výpočtů dohromady.
- **Dokumentace:** nový [návod k nasazení](navod-nasazeni.md), příručka podle dnešních obrazovek, opravené údaje o záchranných
  kopiích a ukládání dat, známá omezení identifikace. Nálezy z kontroly před nasazením a tickety: [audit-2026-12.md](audit-2026-12.md).
- **Dlouhé záznamy v grafech:** Trendy, Model › Identifikace a Diagnostika už nestahují celý záznam. Načtou přehled v rozlišení
  obrazovky (obálka min / max – špičky, skoky i saturace zůstanou vidět) a po přiblížení detail výřezu (u malého výřezu přesné
  vzorky). Třídenní záznam se 60 signály se otevře s ~0,3 MB místo 52 MB. Kurzory, tabulka, CSV, události a analýzy počítají
  vždy ze všech vzorků.
- **Rychlejší nahrání velkých souborů:** soubor se posílá s ukazatelem průběhu a zpracuje se bez blokování serveru; CSV o 100 MB se
  na zkušebním stroji načte za 1,4 s místo 3,3 s se stejným výsledkem.
- **Lišta grafu v jednom řádku:** méně používané ovládání všech tří grafů je v nabídkách *Tažení myší*, *Zobrazení*, *Kurzory* a
  *Export*; panel má jednu nabídku *⋯*.
- **OPT na scénáři a *Všechny smyčky* využijí všechna volná jádra procesoru.** OPT pro PID na ukázkových datech trvá na 4 jádrech
  5 s (dřív 13 s), identifikace 8 smyček s poruchou 27 s (dřív 87 s). Výsledky jsou stejné. Průběh ukazuje počet hotových smyček
  a ty, které se právě počítají. Každá simulace smyčky je asi 1,7× rychlejší.
- **Vždy jen jeden jazyk.** Základem je angličtina; ve zvoleném jazyce jsou teď i hlášení serveru, nepodařené výpočty, výpadek
  spojení, názvy a poznámky vestavěných regulátorů, export pro řídicí systém a všechny popisky. Česky se říká „Sada 1“ a „Sada 2“.
  Chyby API nesou stálý kód v `detail` a větu pro uživatele v `message`. Jazykem se řídí i čísla a data (česky 1,5 a 8.10.2024,
  anglicky 1.5 a 8 Oct 2024) v tabulkách, grafech, hlášeních i ve zprávě.
- **Nastavení › Grafy a jednotky:** desetinný oddělovač (čárka / tečka) a jednotka časové osy (s / min / h) teď opravdu fungují:
  v tabulkách, grafech, hlášeních i ve zprávě. „Auto“ nechává vše jako dřív. Volby jednotky Ti a zobrazení zesílení zmizely; nikdy
  neměly účinek a tabulky ladění ukazují jednotky regulátoru. Starší soubory nastavení se načtou dál.
- **Přepnutí jazyka** změní i věty, které počítá server (např. *Další krok*), bez obnovení stránky.
- **Ukázková data:** signál poruchy se jmenuje `FI100.Inflow` (dřív `FI100.Pritok`). Uložené projekty si drží svá jména.

## 4.0.0 beta 6 – jeden graf průběhů, jednotné tabulky modelů

- **Jeden graf průběhů:** Model › Identifikace a Diagnostika používají stejný graf jako Data › Trendy (starý graf úseků
  je odstraněn). Funguje v nich vše z Trendů: časové kurzory A / B (např. dopravní zpoždění), hodnotové kurzory Y₁ / Y₂,
  zoom a posun os, tabulka, CSV / PNG, přidání dalších signálů záznamu. Rozložení se ukládá pro každou smyčku a každý
  graf zvlášť (Trendy, Model, Diagnostika).
- **Graf Modelu:** výchozí rozložení PV + SP + model v prvním panelu, pod ním MV a panel pro každou poruchu; úseky
  identifikace (společný nebo pro každý vstup) se upravují na lištách s táhly pod panely, s políčky a FIT každého úseku;
  části modelu (celý / MV / poruchy, v úsecích / na celém záznamu) a rezidua se přepínají v liště grafu.
- **Graf Diagnostiky:** PV + SP a MV, úseky A a B na liště s táhly; stav načítání a chyba s *Zkusit znovu*.
- **Porovnání typů přenosu:** tabulky poruch mají stejné sloupce a výběr jako tabulka MV – přepínač v řádku, FIT, NRMSE,
  hodnocení a parametry modelu (počítá se při identifikaci; starší projekty mají „–“ do nové identifikace).
- **Hodnotové kurzory Y₁ / Y₂:** měřený signál je uveden ve štítcích kurzorů, jeho osa je zvýrazněná a lze ho zvolit
  výběrem vedle tlačítka.
- Lepší kontrast štítků úseků MV (světlý motiv) a tlačítek v čipech (tmavý motiv).

## 4.0.0 beta 5 – opravy z auditu, funkce pro práci, bezpečnost v desktopu

Realizace auditu z listopadu 2026 (docs/cs/audit-2026-11.md) a návrhů vylepšení
(docs/cs/navrh-vylepseni-2026-11.md); pořadí a stav v docs/cs/plan-exekuce-2026-11.md.

- **Bezpečnější data:** neplatné nastavení smyčky se odmítne s hláškou (422) místo pozdější chyby výpočtu; prázdný soubor
  dá 400; pracovní prostor desktopu po hodině (uspání) nevyprší a ztracený prostor se založí znovu s nabídkou obnovy;
  záchranná kopie se uloží při zavření okna (obal desktopu před ukončením API požádá o uložení) i tlačítkem v kartě chyby.
- **Set 2 výslovně:** „Set 2 zadán“ je příznak místo výchozích hodnot 1 / 100 / 0; APC a Živá simulace počítají se Setem 1,
  dokud Set 2 není zadán, a texty APC uvádějí skutečně použitou sadu. Projekty z bety 4 se převedou.
- **Chyby a stavy:** chyba v záložce ukáže kartu s *Zkusit znovu* místo prázdného okna; neúspěšná změna ukáže hlášku a pole
  se vrátí; číselná pole ukážou důvod pod polem; přepočet je vidět na kartách a ve stavovém řádku.
- **Práce:** klávesové zkratky (Ctrl+S uložit, F5 spočítat, Ctrl+1…6 záložky, Alt+↑/↓ smyčka, Ctrl+Z / Ctrl+Y zpět / znovu);
  Uložit, Zpět a Znovu v hlavičce; značky postupu ✓ / ! na záložkách a *Další krok* v kontextovém řádku; kopírování
  parametrů sad (názvy a jednotky bloku) a tabulek do schránky; odečet, dva kurzory s Δ, export CSV / PNG a skrývání řad
  v grafech výsledků; Model ve třech podzáložkách (Identifikace / Validace / Rezidua) se souhrnným pruhem; přehled všech
  smyček projektu s hromadnou identifikací, laděním (jako návrh), převzetím a exportem sad.
- **Desktop a OPC UA:** odstraněno staré rozhraní v Qt (TICKET-010); desktop je okno Tauri nad API. `asyncua` je přibalené
  v desktopu, takže čtení dat smyček z OPC UA serveru funguje v instalované aplikaci.
- **Rozhraní:** užší pravý panel (340 px, na malých obrazovkách 300 px), čitelné barvy v tmavém vzhledu, ovládání řádků
  tabulek klávesnicí, popisky polí a grafů, zhruba poloviční hlavní soubor (záložky se načítají až při otevření).
- **Pod kapotou:** API jen pod `/api/v1`; cílené obnovení po změně (9 místo 17 požadavků v Ladění); typované nastavení
  smyčky; mypy v CI; sdílené moduly grafů přesunuty do frontendu; odstraněny nepoužité texty (3554 → 2993) s kontrolou;
  položka průvodce „model ověřený na jiném úseku“ nyní funguje.

## 4.0.0 beta 3 – přestavba záložky Data, anglické rozhraní, rychlejší načítání

- **Přestavba záložky Data** (docs/cs/navrh-data.md): *Zdroje a smyčky* jsou jediné místo pro úpravu smyček (klik na
  sloupec → přiřazení do smyčky a role nebo nová smyčka; karty smyček ve dvou řádcích; ukázková data a nastavení čtení
  v Souborech). *Trendy* běží na sdíleném prohlížeči (panely, zoom X / Y, zpět / vpřed, události, tabulka, CSV / PNG,
  vypočtené signály) se seznamem signálů v pravém panelu podle smyček nebo souborů, nezávislými časovými kurzory A / B
  a hodnotovými Y₁ / Y₂ s odečtem obojího, společnou osou Y pro stejnou veličinu a všemi soubory v jednom binárním
  balíku (`GET /signals/all`). *Kvalita dat* odpovídá, zda je záznam smyčky vhodný pro identifikaci: přepínač smyček,
  verdikt s kontrolami a radou, jednoduchý graf smyčky, události posouvající graf a navržené úseky s *Použít v Modelu*
  (`GET /dataquality/summary`). *Diagnostika* ukazuje smyčky jen pro čtení a analyzuje všechny smyčky projektu.
  *Projekt a report* je 6. hlavní záložka. Graf Modelu / Diagnostiky má zoom Y, zpět / vpřed a přehled.
- **Rychlejší načítání:** CSV 20 MB (86 400 řádků × 15 sloupců) se nahraje za ~0,6 s místo ~2 s, přidání další smyčky
  z načteného souboru trvá ~0,03 s místo ~0,5 s (časové sloupce se hledají a převádějí jednou, hodnoty sloupců se
  převedou jednou a smyčky je sdílejí); Excel se čte přes `python-calamine` (4–7× rychleji, stejné hodnoty).
- **Výchozí angličtina, další jazyky:** rozhraní je 100 % anglicky, dokud se v Nastavení nezvolí jiný jazyk (jazyk
  prohlížeče se už nepoužívá). Každý jazyk je soubor `pidtools/i18n/<kód>.json` s `_lang_name` a `_decimal`; nový
  soubor (např. `es.json`) se sám objeví ve výběru jazyků a chybějící texty se doplní anglicky (`GET /api/v1/i18n`
  vrací jazyky a jejich pokrytí). Zbylá čeština v kódu přeložena: obecné profily regulátorů (`Generic · ISA ideal PID`
  …), hlášky kontroly profilů a programů, šablona nového programu; hodnoty režimu mrtvého pásma jsou `cont` / `step`
  (staré české hodnoty v projektech a vlastních profilech dál fungují v Pythonu i v simulaci v prohlížeči). Test
  v Playwrightu projde v angličtině všechny záložky a selže na jakémkoli českém textu.
- **Model: regulátor v záznamu (Set 1)** jde zadat přímo v záložce Model (názvy a jednotky bloku podle profilu
  smyčky) – identifikace v uzavřené smyčce už nepotřebuje nejdřív model; je to tentýž Set 1 jako v Ladění
  (`GET/PUT /tuning/record-set`, funguje i bez modelu).
- Model: průběh modelu se ve výchozím stavu kreslí přes celý záznam („jen v úsecích“ zůstává jako volba).
- Projekt a report: přepínač stavu reportu a další pole už nepřetékají z panelu.
- Nasazení: **veřejná instance na Oracle Cloud Free Tier (ARM64)** – workflow `web-image.yml` při pushi do větve
  `deploy` postaví víceplatformní obraz (amd64 + arm64), odzkouší ho, proskenuje Trivy a nahraje do
  `ghcr.io/javor55/pid-tools` (`deploy`, `latest`, `sha-<hash>`); složka `deploy/` s `compose.yml` (aplikace,
  Cloudflare Tunnel, aktualizace systemd časovačem `install-update-timer.sh`; kořenový souborový systém jen pro čtení, žádné publikované porty), `.env.example`
  a českým návodem. `Dockerfile.web` zapisuje jen do `/tmp`. Nové workflow `audit.yml` (`pip-audit`, `npm audit`)
  na PR a týdně.
- **Veřejný režim** (`PIDTOOLS_AUTH=public`, docs/cs/nasazeni.md): web bez přihlášení. Anonymní relace v cookie
  `HttpOnly; Secure; SameSite=Strict` vlastní prostory a úlohy (cizí relace dostane 404, po nečinnosti se uvolní); na disk
  se nezapisuje nic (nastavení v paměti relace; záchranná kopie, nedávné projekty, logo, přílohy deníku, zápis do knihovny
  regulátorů a OPC UA vrací 403 a rozhraní je skrývá); limity velikosti nahrání, prostorů a úloh na relaci, celkový strop
  úloh s frontou (503), počet relací a omezení četnosti po IP (IP z `CF-Connecting-IP` jen s `PIDTOOLS_TRUST_CF_IP=1`);
  upozornění na soukromí na Startu a v nápovědě; nové `GET /api/v1/config` (režim a limity).
- **Zabezpečení ve všech režimech:** `Content-Security-Policy` a další bezpečnostní hlavičky na každé odpovědi (náhled
  protokolu je v izolovaném rámci `/report-host.html` s vlastním CSP); nahrání loga SVG zrušeno (staré se vrací jako příloha
  v sandboxu); meze řádků a sloupců CSV / Excel a kontrola zip bomby u `.xlsx`; příliš hluboký JSON projektu je 400; chyby
  úloh ve veřejném režimu bez cest k souborům.

## 4.0.0 beta 2 – oprava instalátorů

- Instalátory **4.0.0 beta 1 obsahovaly staré výpočetní jádro a rozhraní** (sestavení z 11. 11. 2026, bez nového
  rozhraní a knihovny regulátorů): CI obnovilo z mezipaměti `desktop/target` starou kopii sidecaru a Tauri ji
  zabalilo. Vydání se nově sestavuje bez této mezipaměti, `desktop.yml` starou kopii maže a oba workflow po sestavení
  ověří, že zabalený sidecar má rozhraní z tohoto běhu i předvolby regulátorů. Betu 1 nepoužívejte.

## 4.0.0 beta 1 – nové rozhraní (FastAPI + React), desktop Tauri, knihovna regulátorů, deník ladění

- Vydání (E11, M24): **release workflow nové desktopové aplikace** (`.github/workflows/release.yml`) – na tag `v*`
  sestaví nepodepsané instalátory NSIS (stažení WebView2 při potřebě), NSIS offline (s přibaleným WebView2 pro PC
  bez internetu) a MSI pro správce, nainstalovanou aplikaci otestuje (`--smoke`), přidá `SHA256SUMS.txt` a nahraje vše
  do GitHub Release. Kontrolní seznam ručního ověření na čistém Windows bez sítě (M25) v `docs/cs/m25-offline-test.md`
  a skript `tools/check_offline.ps1` hlídající síťová spojení aplikace.
- Odstraněno (M28a): **starý web ve Streamlitu** z `main` – `app.py`, Python moduly a stránky `pidtools/ui`, `.streamlit/`, Streamlit `Dockerfile`, `start.bat`, offline balíček webu (`tools/build_offline.py`, `tools/smoke_test.py`, job `web` v `offline-package.yml`), testy Streamlitu (`test_app.py`, `test_browser.py`, `test_loops.py`, `test_offline_build.py`) a závislost `streamlit`. Žije dál ve větvi `streamlit` (veřejná instance se nasazuje z ní; neotevře projekt v3 s daty). Zůstává: `pidtools/ui/static` (sdílené JS/CSS pro React UI i desktop v Qt), `plotly`, `Dockerfile.web` a desktop PySide6. Dokumentace popisuje FastAPI + React (`python -m pidtools.api`, `Dockerfile.web`) a desktop v Tauri.
- Deník ladění a report (E10-A, plán v2): **neměnné snímky smyčky** (`app/journal.py`, `app/domain/journal.py`, formát `pidtools.journal.snapshot` v1 s migracemi) v klíči `journal` souboru projektu (v3; starší projekty se načtou s prázdným deníkem, `live_runs` se při otevření převedou do deníku): otisky dat SHA-256, mapování, úseky, model, profil regulátoru s verzí, blok, sady, metoda, scénář, výsledky (Ms, GM, PM, IAE …), APC; stav Návrh → Nasazeno → Ověřeno / Zamítnuto s historií (čas, autor = uživatel týmového režimu, jinak „local“), poznámky, přílohy (base64, 1,5 MB / 8 MB), porovnání dvou verzí, „Otevřít tento stav“ (aktuální stav se předtím uloží jako „autosave před obnovením“) a report z verze. API `/api/v1/workspaces/{wid}/journal` (+ `/live`, `/compare`, `/{sid}`, `/attachments`, `/restore`, `/report`), `/report/sections` (registr sekcí reportu), `/report/summary` (souhrnný report smyček). Report: nové sekce Data a signály, Regulátor a blok, Scénář, Ověření v provozu (A / B z Diagnostiky), Historie změn; jazyk reportu `?lang=cs|en`; stav Zamítnuto. UI: Projekt › Deník ladění (historie, detail, porovnání, stav, poznámky, přílohy) a volba sekcí / jazyka reportu; „Zapsat výsledek do deníku“ v Živé simulaci zapisuje do deníku.
- Aplikace (E10-B, plán v2): **globální nastavení aplikace na serveru** (`GET/PUT /api/v1/app-settings`, `GET /app-settings/export`, `POST /app-settings/import`, `POST/GET/DELETE /app-settings/logo`; JSON `pidtools.settings` v1 v uživatelské konfigurační složce `PIDTOOLS_CONFIG_DIR`, v týmovém režimu po uživatelích): jazyk, vzhled, velikost písma, výška grafů a jednotky, prahy diagnostiky, výchozí regulátor a volby simulace pro nové smyčky (nový prostor / smyčka je převezme, stávající projekty se nemění), autor deníku, firma / logo / jazyk reportu, adresy OPC UA a historianů (bez hesel), poslední výsledky testů regulátorů (klíče prohlížeče `pid.defctl` / `pid.ctltests` se jednou převedou). **Automatické ukládání a Start**: `POST /workspaces/{wid}/autosave` zapíše záchrannou kopii do složky uživatelských dat (`PIDTOOLS_DATA_DIR`), `GET /autosave/latest` + `POST /workspaces/{wid}/autosave/restore` ji po pádu nabídnou, `GET /workspaces/{wid}/save-state` (neuloženo, čas uložení / kopie), nedávné projekty (`GET /recent`, `POST /workspaces/{wid}/recent/{id}/open`), ukázková data `POST /workspaces/{wid}/data/example?name=ff`. UI: **Start** (načtení souborů, otevření projektu, OPC UA, ukázka a APC příklad, nedávné projekty, Jak začít, nabídka obnovy), **Nastavení** – Obecné, Vzhled a jazyk, Grafy a jednotky, Diagnostika, Výchozí hodnoty nových smyček, Deník, Report, Připojení, Export / import; hlavička ukazuje „uloženo HH:MM“ ze skutečného času uložení a tlačítko **Nový** (při neuložených změnách se zeptá).
- Živá simulace (E9-B, plán v2): regulátor běží na **`ctrl_engine.js`** s profilem regulátoru smyčky (výchozí PIDConL, `GET /workspaces/{wid}/live` vrací `profile` a `pctrl` = Sada 1 / Sada 2 v jednotkách bloku; shoda s dřívějším `live_engine.js` < 1e-9, starý Streamlit zůstává na dřívějším jádru). **APC struktury sady 2**: obyčejný PID / + dopředná vazba (zesílení, lead-lag a zpoždění z návrhu v APC) / **kaskáda** (vnitřní PI + vnější regulátor z návrhu kaskády v APC; shoda s `core.cascade_sim`); override, Smith a další jsou označené „brzy“. **Měřené poruchy (DV)** působí přes přenosy poruch modelu (`Kam: DV`, skok / rampa / sinus / náhodná / puls). Rychlosti 1 / 10 / 50 / 200×; stikce, charakteristika ventilu a šum se berou z Ladění „Proces a ventil“. „Zapsat výsledek do deníku“ uloží souhrn běhu (ukazatele sady 1 / 2, scénář, struktura) do nastavení projektu `live_runs` a vypíše ho v Projektu; deník z E10 ho převezme.
- APC (E9-A, plán v2): **inner PV kaskády z dat** (oprava chyby: pole Od / Do ukazovala pevných 0 a 100, identifikace přitom brala rozsah z dat – nově `GET /apc/cascade/irange`, pole ukazují a použijí rozsah z dat), **štítky doporučení** „doporučeno / nevhodné / není potřeba“ (`GET /apc/recommend` má `status`; pravidla v `app/apc/recommend.assess` s důkazem v textu: Smith u integrace nevhodný a při θ/(θ+T) < 0,2 zbytečný, gain scheduling při rozptylu zesílení ≤ 1,5 zbytečný, FF bez měřené poruchy nevhodné, rozvazbení při |λ₁₁ − 1| ≤ 0,2 zbytečné; GS se nově doporučí i v API), **popisy metod** („?“ u každé struktury), **jednosměrné rozvazbení** (`way` = both / ab / ba), graf **úseků gain schedulingu** s pásmy, **Ms bodů** v tabulce GS a **pásma override** (doba řízení omezujícím regulátorem). Číselné výsledky návrhů beze změny (zlaté případy).
- UI (E8-A, plán v2): **Nastavení › Regulátory** na celou stránku (tlačítko „Všechna nastavení…“ v hlavičce) – knihovna regulátorů (skupiny, hledání, štítky ověřeno / neověřeno / vlastní, detail Rovnice · Parametry · Speciální funkce · Vstupy a výstupy · Test, Import / Export `.pidctrl`, „Vytvořit vlastní z této předvolby“, „Výchozí pro nové smyčky“ zatím jen v prohlížeči), **editor regulátoru** (Skládání z částí nebo Rovnice (text) s řádky, značkami chyb řádek:sloupec, úryvky, živou rovnicí, schématem, rychlými kontrolami a přepočtem návrhu) a **test použitelnosti** (verdikt, 12 kontrol, tisk / uložení protokolu).
- Ladění (E8-B, plán v2): záložka podle **profilu regulátoru smyčky**. Návrh a Sada 1 / Sada 2 se zobrazují a zadávají v názvech a jednotkách bloku (`values`, varování mapování `warnings`, robustnost včetně Mt v `GET /tuning`, `POST /tuning/suggest`, `PUT /tuning/sets/{n}` s `values`); simulace a robustnost počítají přes profil (výchozí PIDConL beze změny, zlaté případy se nemění). Nově: τc (SIMC / iSIMC / Lambda), „Proces a ventil“ (`GET/PUT /tuning/plant`: stikce, skluz, šum PV, charakteristika ventilu), upozornění ladění (`GET /tuning/warnings`), tabulka robustnosti (`POST /tuning/robustness`: Ms, Mt, GM, PM, šum MV, nejhorší Ms), CSV srovnání metod a **Export pro řídicí systém** (`GET /tuning/export?fmt=csv|pcs7|tia|deltav`, registr `app/tuning_export.py`). UI: karta „Regulátor smyčky“ (výběr z knihovny, nastavení bloku generované z profilu, „Otevřít v knihovně“ vyvolá událost `pid:open-settings`).
- Regulátory (E7b, plán v2, R3 + R4): **speciální funkce** jako položky registrů v Pythonu i `ctrl_engine.js` (shoda < 1e-9): gap, nelineární zesílení (kvadrát odchylky, tabulka / gain scheduling podle PV, SP, MV nebo odchylky), rychlostní (přírůstkový) algoritmus, externí reset (BKCAL), dynamické meze výstupu, výstupní stupně split range / ohřev–chlazení, 3-step (práh, min. puls a pauza) a PWM (na středním / ekvivalentním výstupu); katalog částí s popisy a schématy parametrů – `GET /api/v1/controllers/parts`; test použitelnosti označí nelineární části „Jen optimalizací“, robustnost nelineárního profilu se počítá z linearizované části a má příznak `approximate`. **Jazyk rovnic** pro vlastní regulátory: bezpečný výrazový jazyk (param / state s jednotkami a mezemi, přiřazení, podmínka `?:`, clamp, lag, ddt, deadband, gap, rate, lead_lag, table …) s chybami řádek:sloupec, přeložený do stromu JSON, který vykonává rychlá generovaná funkce Pythonu (~1 µs/krok) a `ctrl_engine.js`; profil `kind: "program"`, bloky `map` / `unmap` pro pravidla ladění; `POST /api/v1/controllers/compile` (chyby / program + rychlé kontroly); test použitelnosti běží i nad programem.
- Regulátory (E7a, plán v2, R2 + R5): **formát `.pidctrl`** (JSON s `format` / `version`, kontrola s cestou k chybě, migrace) a **knihovna** – `GET/POST /api/v1/controllers` (předvolby jen ke čtení + vlastní profily; „Vytvořit vlastní“ = kopie), `PUT/DELETE /controllers/{id}`, `POST /controllers/import`, `GET /controllers/{id}/export`, složka vlastních profilů `PIDTOOLS_CONTROLLERS_DIR` (výchozí uživatelská konfigurační složka); **jednotky** (K / PB / inženýrské, Ti s · min · opakování/min · Ki, Td · Kd, N · Tf · α) a **mapování** kanonického PID na ideální / paralelní / sériovou formu (limit Ti ≥ 4·Td s varováním) – `POST /controllers/{id}/map` a `/canonical`; robustnost podle profilu (`core.robustness_for`), ladění s převodem na parametry profilu; **test použitelnosti** o 12 kontrolách simulací proti referenčním procesům – `POST /controllers/{id}/test` → „Vhodný pro ladění / Jen optimalizací / Nevhodný“ s protokolem; profil smyčky `GET/PUT /workspaces/{wid}/controller` (kopie v projektu, výchozí PIDConL); nové předvolby ISA ideální / paralelní / sériový (ověřené) a Siemens CONT_C, PID_Compact (neověřené koncepty).
- Model (E6, plán v2): **ověření na jiném úseku** – `GET /api/v1/workspaces/{wid}/model/validate` (úsek, predikce z MV nebo simulace smyčky se Sadou 1 / 2, tabulka hodnocení úseku identifikace a ověřovacího, verdikt); **uzavřená smyčka** – `GET /model/loop`, `POST /model/set1/estimate`, `GET /model/set1/check`, `POST /windows/narrow` (odhad Sady 1 ze záznamu, kontrola Sady 1, hint „málo buzení“, zúžení na ruční úsek), CL FIT a model v otevřené smyčce v tabulce modelů; odezva na skok (`GET /model/step`) a porovnání všech modelů (`GET /model/compare`), stikce S v kartě MV (`ed|kód|stic`, `fx|kód|stic`), sloupec nejistoty ±, migrace nastavení projektu `idf|` → `fx|`, uložený ověřovací úsek `val_rng`.
- Diagnostika (E5, plán v2): **triáž smyček** – `POST/GET /api/v1/workspaces/{wid}/triage` (úloha na pozadí) spočítá pro všechny smyčky podíl AUTO, Harrisův index (zpoždění z modelu, zadané nebo odhadnuté), oscilaci, stikci a hysterezi, nelinearitu, kvalitu dat a společnou oscilaci a určí verdikt z registru pravidel s nastavitelnými prahy (`/triage/thresholds`): Ladit · Nejdřív ventil · V pořádku · Nelineární → gain scheduling · Málo dat v AUTO · Kaskáda · Porucha z jiné smyčky, vždy s důkazy. UI: Data › Diagnostika › Všechny smyčky (dlaždice-filtry, Kde začít, tabulka, společná oscilace, detail s důkazy), verdikty ve výběru smyčky v hlavičce, zadání zpoždění θ pro Harrise v Detailu smyčky.
- UI (E4-A, plán v2): nová struktura záložek **1 Data · 2 Model · 3 Ladění · 4 APC · 5 Živá simulace**; Diagnostika a Přehled
  smyček jsou podzáložky Data (vedle Zdroje a smyčky, Trendy a Kvalita dat). Hlavička má výběr smyčky seskupený podle stavu,
  stavový štítek, „+ Smyčka“ a souhrn projektu; Model, Ladění, APC a Živá simulace mají řádek „Pracujete na…“ s odkazem
  Změnit data / smyčku.
- UI (E4): **Data › Zdroje a smyčky** – soubory s časovou osou (formát, perioda, rozsah, časové pásmo a posun, čtení, odebrání, přidání výběrem i přetažením), časové pokrytí se společným úsekem a nastavením společné mřížky (překryv / sjednocení, perioda auto / ručně), tabulka smyček s rolemi „soubor › sloupec“, rozsahy, kaskádou a stavem mapování, návrh podle názvů tagů a import mapování z CSV s kontrolou před použitím a panel sloupců s minigrafy (přetažení do role i výběr „Použít jako…“).
- Data › Trendy (E4, plán v2): prohlížeč všech signálů všech zdrojů na společné časové ose podle desky `DataTrends`: strom
  signálů (smyčky / zdroje, hledání, barvy podle rolí), panely 1 / na smyčku / na veličinu, kurzory A–B s odečtem (hodnoty,
  Δ, min, max, průměr, σ), přehledový pruh a zoom, vypočtený signál (jazyk vzorců prohlížeče záznamu), export PNG / CSV
  a označení úseku A–B pro Model (identifikační úsek) a Diagnostiku. Průběhy se zřeďují na serveru. API: nové
  `PUT /workspaces/{wid}/range/common` (úsek ze společné osy zdrojů → čas aktivní smyčky).
- Data (E3, plán v2): **více zdrojů dat a skládání smyček** (`pidtools/app/domain`). Projekt má zdroje (soubor CSV / XLSX /
  TXT, OPC UA) s časovým pásmem, posunem a vlastním vzorkováním a smyčky s mapováním rolí (PV, SP, MV, poloha, DV, režim)
  na `zdroj › sloupec`, rozsahy NormPV / NormMV, popisem a vazbou kaskády; jeden sloupec může být ve více smyčkách. Data
  více zdrojů se skládají na společnou časovou mřížku (překryv nebo sjednocení, automatická nebo ruční perioda, mezery
  dlouhé nad práh se nepřenášejí). Smyčka z jednoho zdroje počítá nad jeho tabulkou jako dřív, výsledky se nemění (zlaté
  případy projdou i novou cestou). Automatický návrh smyček z názvů tagů (`TIC101.PV / .SP / .OUT`, PCS 7 `…/PV_Out`, DeltaV
  `…/PV.CV`) a import mapování z CSV. Soubor projektu má `format` a `version` 3 (starší verze 1 a 2 se otevřou řetězcem
  migrací bez změny výsledků); nový `.pidproj` nese data ve zdrojích, starý Streamlit ho s daty nenačte.
- API: všechny cesty mají stabilní prefix **`/api/v1`** (jen ty jsou v `openapi.json`); cesty bez prefixu zůstávají jako
  dočasný alias. Nové: `/sources` (GET / POST / PATCH / DELETE), `/time-grid`, `/loops/{i}/mapping`, `/loops/mappings`,
  `/loops/suggest`, `/loops/import`, `/signals/trend` (zředění min / max, statistika, hodnoty v kurzorech). React
  rozhraní volá `/api/v1`.
- Vývoj: obecný registr (`app/registry.py`), test hranic vrstev pokrývá `app/domain`, test, že `schema.d.ts` odpovídá
  `openapi.json`.
- Regulátor (E1, plán v2): **obecný regulátor ze skládaných částí** `core/controller.py` řízený profilem
  (`pidtools/controllers`, soubor `.pidctrl` = JSON s `format` a `version`; registry formy ideální / paralelní / sériová,
  zdroje a filtru D, mrtvého pásma, anti-windupu podmíněná integrace / zpětný výpočet / bez). `PIDConL` v
  `core.simulation` je tenký obal s dodaným profilem `pcs7_pidconl`; veřejné rozhraní a klíče bloku (`block_ctrl`,
  `set_ctrl`) se nemění a výsledky jsou stejné jako dřív (zlaté případy bit po bitu, max. odchylka 0). Krok regulátoru
  je přibližně 0,7–1,1 µs. Stejný interpret v JS: `ui/static/ctrl_engine.js` (shoda s Pythonem na ~50 signálech
  < 1e-9; živá simulace zatím zůstává na `live_engine.js`). Nové testy: zlaté případy regulátoru
  (`tools/golden_controller.py`, `tests/golden/controller_golden.npz`), Python × JS, hranice vrstev (`core` neimportuje
  `app` ani `api`). Beze změny v rozhraní.
- Nápověda a průvodci (E2, plán v2): **„?“ u každého pole** (`LabelHelp`: tlačítko s bublinou, Esc / opuštění zavře,
  text i v `title`) v `NumSetting`, `SelectSetting`, `CheckSetting`, `TextSetting` a v přepínači `Seg`; zapojené dříve
  nepoužité texty nápovědy (rozvržení a čas dat, Norm, tag, nejistota, CV, scénář a události, blok PIDConL, FF,
  Smith, GS, override, RGA …) a nové texty tam, kde chyběly. Test pokrytí v prohlížeči (`tests/test_frontend_help.py`)
  projde všechny záložky, struktury APC i jejich varianty a hlídá, že každý ovládací prvek s popiskem má „?“ nebo
  `title`. `Md` umí tabulky v zápisu GitHub. Nové API `GET /workspaces/{wid}/guide/{tab}` (postup, kontrolní seznam
  počítaný živě ze stavu projektu s tlačítky akcí, tabulky „která volba kdy“, slovníček; logika v `app/guides.py`) a
  dialog **Průvodce** podle návrhu (? v hlavičce nebo F1; karty Postup, Kontrolní seznam, Tabulka, Slovníček, hledání;
  akce přepne záložku a zaostří prvek). APC: dopředná vazba, Smithův prediktor a RGA mají kontrolní seznam a
  implementaci v PCS 7 (`checks`, `impl_text` v API). Výpočty se nemění.
- Nasazení (M26): nový web běží jako jeden kontejner pro tým (`Dockerfile.web`) s přihlášením přes Cloudflare Access
  (nebo důvěryhodnou hlavičku proxy), pracovními prostory a úlohami po uživatelích, limity (prostory, úlohy, velikost
  nahrání, vypršení nečinnosti) a logy požadavků a úloh – nastavuje se proměnnými `PIDTOOLS_*`, viz
  `docs/deployment.md`. Desktop a režim s tokenem se nemění.
- Načtení CSV: velké soubory se čtou jen jednou (desetinná čárka se rozpozná na prvních řádcích) – 1 mil. řádků
  zhruba 5× rychleji.
- Vývoj: texty CZ / EN jsou v `pidtools/i18n/cs.json` a `en.json` (jeden zdroj i pro budoucí rozhraní v TS).
- Web: fonty IBM Plex jsou přibalené (`static/fonts`, licence OFL) – aplikace nestahuje nic z internetu, offline
  balíček má správné písmo i bez sítě.
- Model: režim dat *Automaticky* použije uzavřenou smyčku (i u úseků v AUTO) jen tehdy, když je Set 1 vyplněný
  regulátor ze záznamu; s výchozími hodnotami (Gain 1, TI 100) zůstane u otevřené smyčky a upozorní.
- Projekt: uložení s daty a opětovné načtení už neubírá poslední vzorek.
- Vývoj: zlaté případy (`tools/golden.py`, `tests/golden`) – výsledky na pevné sadě dat hlídané v CI.
- Model (web i desktop): **kombinovaná identifikace** – u úseků podle vstupů lze u každého úseku MV zvolit *Ručně*
  (otevřená smyčka) nebo *AUTO* (uzavřená smyčka s regulátorem Set 1); jeden model se fituje na všechny úseky
  najednou (ruční úseky jako MV → PV, úseky v AUTO simulací smyčky). Varování, když simulace v AUTO se záznamem
  nesedí (Set 1 nebo rozsahy NormPV / NormMV neodpovídají regulátoru).
- Model (web i desktop): režim dat pro identifikaci je **automatický** – v záznamu se rozpozná MAN / AUTO, ukáže
  se podíl AUTO v úseku a při převaze AUTO se zvolí identifikace v uzavřené smyčce; když by model MV → PV použil data
  v AUTO, varování s *Zúžit na ruční úsek* / *Identifikovat v uzavřené smyčce*. Kontroly věrohodnosti: pomalý proces
  skoro bez dopravního zpoždění (model), zesílení smyčky K·Gain > 20 a návrh víc než 20× jiný než Set 1 (ladění).
- Prohlížeč záznamu: měřítko Y pro každý signál – auto podle výřezu, auto z celého záznamu nebo pevné min / max
  (tlačítko v seznamu signálů nebo klik na osu Y).
- Web, záložka Data: **prohlížeč záznamu** – všechny signály souboru bez převzorkování v panelech s vlastními osami Y;
  zoom času a Y nezávisle (kolečko, Shift + kolečko, nad osou, výběr obdélníkem / X / Y, historie zoomu), kurzory
  jako na osciloskopu (C1 / C2 s Δt, hodnotami, Δ, Δ/Δt, min / max / průměrem / σ; vodorovné H1 / H2), tabulka
  výřezu synchronní s kurzorem, CSV výřezu nebo úseku mezi kurzory, lišta s přehledem; rozložení se ukládá do
  projektu. Dlouhé záznamy jdou do prohlížeče jednou jako binární data.
- Prohlížeč záznamu: **analýza** – události nalezené v záznamu a označené v grafu (skoky MV / SP / poruch, změny
  stavu, MV na limitu, signál beze změny, výpadky dat; přechod na předchozí / další), **odezva na skok** mezi kurzory
  (K, θ, T, náběh, překmit, ustálení; integrační zesílení), **korelace se zpožděním** PV se všemi signály, **XY graf**
  s regresí, **srovnání úseků** přes sebe a **vypočtené signály** z bezpečného jazyka vzorců (filtr, klouzavý průměr,
  derivace, integrál, zpoždění…).

## 3.3.0 beta – nový vzhled webu, identifikace z úseků podle vstupů, poruchy jako MV

**Beta:** k testování; problémy prosím hlaste.

- Web: nový vzhled podle návrhu (hlavička se záložkami, panel nastavení vpravo, karty, tabulky, dlaždice) a hustota
  pro práci na PC; plocha a panel rolují každý zvlášť.
- Model (web i desktop): **úseky podle vstupů** – MV i každá měřená porucha mají vlastní úseky (víc úseků na vstup),
  model se fituje společně přes všechny; vyřazení dat podle mezí, odhad zesílení po úsecích, křížové ověření.
- Přenosy poruch se fitují **stejně jako MV**: struktury 0. řád, 1. řád, 2. řád, integrační, integrační + 1. řád;
  volba „Jako MV“, „Auto – nejlepší shoda“ nebo konkrétní struktura; po identifikaci výběr struktury podle FIT.
- Robustnější hledání minima při identifikaci (další starty přes celý rozsah, zesílení dopočtená regresí); porucha,
  která se v datech nemění, dostane nulový účinek místo náhodných parametrů.
- Model na **celém záznamu** (přepínač u grafu PV) – kontrola i mimo úseky, model průběžně navazuje na data.
- Procenta FIT jsou všude stejná a počítají se na aktuálních úsecích; po změně PV nebo MV se starý model nepoužije.
- Web: společný graf průběhů pro Data, Model a Diagnostiku (táhla úseků, dvojklik přitáhne mez, posun celého úseku),
  rychlejší běhy (počítá se jen otevřená záložka a podzáložka), ukazatel výpočtu; čas v grafu bez posunu časové zóny.
- Web: rychlejší Ladění (lehčí simulace, uložené srovnání metod), CSV ke stažení se připraví až po klepnutí;
  automatické ukládání a automaticky nalezené úseky odstraněny (i z desktopu; desktop si automatické ukládání nechává).
- Kontrola projektu při načtení (neplatné položky se přeskočí), menší nároky na paměť, test vzhledu v prohlížeči v CI.

Dříve nevydané změny:

- Desktop: PySide6 omezeno na < 6.12 – verze 6.12.0 při zavření aplikace shodí Python (chyba počítání referencí
  v shiboken6, „Fatal Python error: bool_dealloc“).
- Grafy na webu a v reportu: velké hodnoty s malými změnami (např. tlak 101 325 Pa ± 0,5) se v grafu zaokrouhlily
  na celá čísla; přesnost grafu se teď řídí rozpětím průběhu. Identifikace a ladění vždy počítaly s plnou přesností.
- APC › Dopředná vazba: **Znovu spočítat z modelu** vrátí po ručních úpravách zesílení, lead, lag a zpoždění na návrh
  z modelu (zapnutí FF a dynamika zůstanou); návrh z modelu je vidět u každé poruchy.
- APC: každá technika má u nastavení **Původní hodnoty** – kaskáda (vnitřní model, rozsah vnitřní PV, ladění
  vnitřní a vnější smyčky), decoupling, override, Smithův prediktor (τc, ruční regulátor, chyba modelu), plánování
  zesílení (i podle ER), split range, VPC a poměrová regulace (i modely druhého akčního členu / vzduchu). Tlačítko
  je aktivní jen po ručních úpravách.
- Report: graf modelu ukazuje měřené poruchy (DV) ve vlastním řádku a každá smyčka má **Použité APC** – dopřednou
  vazbu zapnutou v sadě 2 s hodnotami pro FFwd (zesílení v jednotkách MV, statická / dynamická, lead, lag, zpoždění),
  nebo poznámku, že sada 2 je čistý PIDConL. Tabulka shrnutí má sloupec APC.
- Data: načte se export trendu z WinCC (UTF-16, `;`, dvojice `X Time` / `X ValueY`); prázdné sloupce (nepoužité
  křivky) se vynechají a veličiny se jmenují podle křivky (`PV_Out`, ne `PV_Out ValueY`). Dlouhé záznamy se načítají
  rychleji (formát času se rozpozná na vzorku, rychlý parser CSV při jednoznačném oddělovači).
- Web: u dlouhých záznamů (např. 24 h po 1 s) už každé kliknutí netrvá 15+ s – automaticky nalezené úseky se
  do grafu vloží najednou (vyznačí se nejvýš 40); grafy zřeďují i průběhy s mezerami.
- Rozsah regulátoru (NormPV / NormMV) zadaný v bloku PIDConL zůstane, i jako 0–100 při datech mimo něj (např. pro
  srovnání s blokem v PLC); dřív ho odhad z dat přepsal. Data těsně mimo 0–100 (MV −0,004 %) už odhad nezmění
  na −10–100.
- Automaticky nalezené úseky: bez modelu úsek pokračuje, dokud PV na skok zřetelně nezareaguje (2,5× doba do odezvy);
  při velkém zpoždění dřív skončil dřív, než se PV pohnulo. Varování „T1 delší než úsek“ upozorní i na úsek tvořený
  hlavně poruchami a regulací v AUTO.
- Kvalita dat: MV saturovaná na limitu v datech z historianu (0,00 … 0,2 %, ne přesně 0) se počítá jako MV na
  limitu, takže úsek s dlouhou saturací dostane varování.
- APC › Smithův prediktor: řádek **Vychází z** (model a jeho parametry, rozsahy PIDConL, pracovní bod, SampleTime),
  tabulka obecných hodnot prediktoru (model bez zpoždění, θ, pracovní bod a offset, regulátor – použitelné v
  jakémkoli systému, nejen v šabloně PCS 7) se vzorci a volba metody návrhu regulátoru: SIMC (τc), Lambda / IMC (λ),
  robustní optimalizace (nejmenší IAE přes nominální model a modely s chybou zpoždění a zesílení) nebo ruční
  Gain / TI / TD. Výchozí SIMC τc = θ/2 místo θ (s prediktorem smí být regulátor rychlejší než běžné PID).
- Ladění: tabulka ukazatelů ukazuje odezvu na změnu SP – dobu, než PV ujde 90 % změny, překmit a dobu ustálení
  (±5 %), doby v s / min / h.
- Grafy (web i desktop): časová osa v s, min nebo h – automaticky podle zobrazeného úseku nebo pevně (na webu
  Nastavení › Čas v grafech, v desktopu výběr v liště grafu), s kulatými dílky i po přiblížení. Každý graf má
  měřicí kurzory (web: tlačítko **Měření** vlevo nahoře v grafu): dvě přetahovatelné čáry s t₁, t₂, Δt v čitelných
  jednotkách a změnou každé křivky.
- Ladění: délka simulace v s / min / h i v desktopu (jako ve webu); dokud jednotku nezvolíš, řídí se délkou
  (sekundy u rychlých procesů, min / h u pomalých).

## 3.2.1 beta – rychlejší start desktopu, kontrola Set 1 u identifikace v uzavřené smyčce

**Beta:** k testování; problémy prosím hlaste.

- Identifikace se smyčkou v AUTO (web i desktop): upozornění, když Set 1 neodpovídá regulátoru v záznamu (simulace
  smyčky s modelem a Set 1 sedí na PV pod 50 % nebo je nestabilní), a tlačítko **Odhadnout Set 1 ze záznamu**
  (PI regulátor z pohybů MV proti odchylce, metoda nejmenších čtverců).
- Desktop startuje rychleji: SciPy a Plotly se načtou až při prvním použití a hned se ukáže úvodní obrazovka
  s ikonou.
- Grafy v desktopu: odečet kurzoru už nemění velikost grafů (např. ve frekvenční analýze).

## 3.2.0 beta 1 – aplikace pro Windows (instalátor), připomínky k ovládání, načítání dat

**Beta:** první sestavení instalátoru pro Windows a samostatného webového offline balíčku – problémy prosím hlaste.

- Data: soubor, u kterého se nepodaří rozpoznat čas (nebo se čas nemění), se otevře po řádcích – co řádek, to
  vzorek; periodu řádku nastavíte v Rozložení souboru a čas (s, ms, min, h). Rozpozná se čas s názvem měsíce
  (Aug-04-07 20:47:20), CSV s celými řádky v uvozovkách (IP.21 přes Excel) a přeskočí se prázdné řádky.
- Desktop startuje zhruba dvakrát rychleji (panely APC vznikají až při otevření, offline balíček obsahuje bytecode).
- Grafy v desktopu: tlačítka s textem (Celý rozsah, Kurzor, Měření, PNG, CSV, Kopírovat, Okno); Celý rozsah
  zobrazí celý záznam najednou; zoom a posun jen v čase, osa y se přizpůsobí viditelným datům; dvojklik = celý rozsah.
- Model (desktop i web): jedna sada grafů – záznam s úsekem, model, rezidua a měřené poruchy; parametry pod sebou.
- Ladění: blok PIDConL je sekce 1 a NormPV / NormMV se odhadnou z dat, dokud jsou na výchozích 0–100; scénář se
  současnými sadami je vidět hned; výchozí návrh je optimalizace, PI, IAE s omezením překmitu, skok SP i porucha.
- Sekce panelu nastavení jsou na začátku sbalené; parametry dopředné vazby pod sebou.
- Data: statistika veličin smyčky (min, max, průměr, σ) v pravém panelu (desktop i web).
- Desktop: kolečko myši už nemění číselná pole ani výběry (posune se panel).
- Přehled smyček: seznam smyček a pod ním nastavení vybrané smyčky pod sebou (místo široké tabulky) na webu
  i v desktopu; smyčky se najdou i s příponou za rolí („.PV IP_ANALOGMAP“) a bez tagů se navrhne jedna smyčka
  z rolí sloupců (CV / MV / SP); názvy smyček zůstávají v původním zápisu tagu.
- Desktop: přepnutí na APC už okno nezamrazí – simulace velmi pomalých procesů mají omezený počet kroků
  (dopředná vazba, gain scheduling, kaskáda, split range, VPC, poměr i protokol).
- Živá simulace (desktop i web): v AUTO je pole MV zašedlé a ukazuje živou hodnotu MV, v MAN je zašedlá SP;
  přepnutí do MAN ponechá současné MV (bez rázu).
- Windows: desktopová aplikace je klasická aplikace pro Windows s vlastní ikonou – instalátor
  `PID-Tools-<verze>-setup.exe` (pro uživatele, bez práv správce, nabídka Start, odinstalace v Nastavení) a přenosný
  ZIP s `PID Tools.exe`; webová aplikace má vlastní offline balíček (`PID-Tools-<verze>-web-win64-offline.zip`,
  se zdrojem OPC UA). Ikona aplikace v okně desktopu i na kartě prohlížeče.
- Ladění: vysvětlení, kam působí události SP, vstup procesu a PV (výstup) – u scénáře i v editoru událostí.
- Živá simulace se pozastaví, když se přepne na jinou záložku (nebo kartu prohlížeče) či okno minimalizuje.
- Více smyček (web i desktop): nová smyčka dostane vlastní název (Smyčka n) a otevře se na záložce Data pro výběr
  signálů; smyčku lze přímo přejmenovat (web: menu ⋮ vedle přepínače smyček, desktop: Přejmenovat smyčku).
- Ladění v desktopu: přepsání sady 1 / 2 hned přepočítá graf scénáře; TI a TD nemohou být záporné.
- Diagnostika v desktopu: graf nelinearity (lokální zesílení podle MV), hodnocení a odkaz na gain scheduling jako na webu.

## 3.1.0 – frekvenční analýza, přehled smyček, OPC UA, rozšíření APC

**Vývoj**
- Offline balíček pro Windows obsahuje desktopovou aplikaci (`PID-Tools-desktop.bat`, PySide6-Essentials).
- Oprava: volby znaménka zesílení v záložce Model ukazovaly text tlačítka gain schedulingu.
- Desktopová aplikace (náhled, `python -m pidtools.desktop`, PySide6 + pyqtgraph): Data, Model, Ladění se
  scénářem a srovnáním metod, validace a nejistota modelu, živá simulace, APC (kaskáda, dopředná vazba,
  rozvazbení, override, Smithův prediktor, gain scheduling podle PV a ER), diagnostika provozu, více smyček,
  projekty zaměnitelné s webovou aplikací, export protokolu, okno nápovědy s průvodci záložek (obsah sdílený
  s webem), automatické ukládání s nabídkou obnovení při dalším spuštění, proklik z doporučení APC.
- Kontrolní seznamy struktur APC počítané ve sdílené vrstvě – na webu i v desktopu stejné.
- Rozložení desktopu: každá záložka má vlevo co největší plochu pro grafy a data a vpravo panel nastavení se
  sbalitelnými sekcemi (stav i šířka panelu se pamatují); kompaktní číselná pole.
- Ladění v desktopu: nejdřív scénář (výchozí skok SP; porucha na vstupu či výstupu, skok měřené poruchy, přehrání
  naměřených poruch, vlastní události), potom návrh; nic se nepočítá před stiskem **Vypočítat (F5)**, změny označí
  výsledek jako neaktuální; návrh se ukáže jako třetí křivka ještě před zápisem do sady; optimalizace ve výchozím
  stavu cílí na scénář; historie ladění s návratem do sady (ukládá se do projektu).
- Grafy v desktopu: kurzor s hodnotami všech křivek, dva měřicí kurzory (Δt, ΔY), celý rozsah, export PNG / CSV,
  kopie do schránky, samostatné okno (druhý monitor), skrytí křivky kliknutím na legendu.
- Desktop: nedávné soubory, přetažení dat a projektů do okna, zkratky Ctrl+1…7 pro záložky, zapamatovaná velikost
  okna, přehled klávesových zkratek v Nápovědě.
- Frekvenční analýza (Bode, Nyquist s kružnicí Ms, |S| a |T|, šířka pásma) sady 1, sady 2 a návrhu – web i desktop.
- Identifikace v uzavřené smyčce z dat se smyčkou v AUTO (změny SP): nepřímá metoda se simulací celé smyčky
  s regulátorem ze záznamu; pro srovnání se ukáže model z otevřené smyčky.
- Přehled smyček (záložka 7): více smyček z jednoho souboru, pořadí podle problémů, společné oscilace a jejich
  zdroj, otevření smyčky jako smyčky projektu.
- APC: split range, regulace polohy ventilu, poměrová regulace s křížovým omezením, interakce N×N (RGA,
  Niederlinskiho index, doporučené párování).
- OPC UA (jen čtení): procházení, historie a záznam živých hodnot v desktopu; zdroj dat OPC UA v lokálním webu.
- Webové rozhraní v rozložení desktopu: grafy vlevo, nastavení ve sbalitelných sekcích vpravo na všech záložkách;
  ladění s předvolbami scénáře a tlačítkem Vypočítat; Model, Data s diagnostikou, APC, živá simulace a projekt.
- Aplikační vrstva `pidtools/app` sdílená všemi frontendy (pracovní postup, formát projektu, protokol) – příprava
  desktopové verze pro inženýrské stanice; webová aplikace beze změny.
- Stránka APC rozdělená na moduly po strukturách.
- Připravenost k nasazení: CI s lintem a testy při každém pushi, uživatelské názvy escapované ve výstupu HTML,
  žádná varování Session State na webu, ukázka předvybírá měřenou poruchu.

## 3.0.0 – první verze pro sdílení v týmu

**Data**
- Náhled načtených dat, vlastní časový sloupec u každé veličiny, dlouhý formát (tag, čas, hodnota), časy v českém,
  ISO, US a evropském formátu, odhad rolí PV / MV / SP podle názvů tagů.
- Kódování CSV: UTF-8, UTF-16 (WinCC, Excel „Unicode text“) i windows-1250; podpora starších souborů `.xls`.
- Bezpečné přepínání mezi ukázkou, souborem a projektem (nastavení se nenulují, model patří ke svým datům,
  nahraný soubor se pamatuje).
- Rozsah regulátoru NormPV / NormMV přesunutý do bloku PIDConL v Ladění; upozornění, když data leží mimo rozsah
  nebo zůstal výchozí 0–100; změna rozsahu model jen přepočítá.

**Ladění a simulace**
- Živá simulace přímo v prohlížeči: plynulá, porovnání sad, poruchy různých tvarů, šum a filtr, změna procesu,
  ukazatele, události, export CSV / PNG.
- Porovnání „Sada 2 bez dopředné vazby“ ve scénáři; řídicí pásmo ConZone v simulaci PIDConL.

**APC**
- Kaskáda, dopředná vazba (přesunutá z Ladění; zesílení v jednotkách MV pro FFwd, simulace bez / statická /
  dynamická), rozvazbení 2×2 (RGA, decouplery), override s external reset, Smithův prediktor (hodnoty pro šablonu
  SmithPredictorControl), gain scheduling podle PV i podle regulační odchylky.
- Doporučení struktur podle modelů a vazeb mezi smyčkami, průvodce s implementací pomocí šablon APL.

**Projekt a protokol**
- Více smyček v jednom projektu, projekt jedním kliknutím, automatické ukládání v prohlížeči.
- Protokol z ladění (HTML → PDF) pro všechny smyčky: co nastavit v PCS 7, robustnost, očekávaná odezva, APC, podpisy.

**Rozhraní a dokumentace**
- Nativní světlý / tmavý vzhled, průvodci ve všech záložkách (výchozí sbalení), aktualizovaná nápověda s glosářem
  a částí *O aplikaci* (verze, upozornění, data).
- Dokumentace v `docs/` (anglicky; česká verze v `docs/cs`): příručka, metody, implementace v PCS 7, nasazení; nové README.
- Provoz: vypnutá telemetrie Streamlitu, skryté vývojářské volby, `Dockerfile` pro interní server, opravený
  devcontainer, ohraničené verze knihoven.

## 2.0.0
- Identifikace modelů s dopravním zpožděním a měřenými poruchami, ladění PIDConL (SIMC, iSIMC, Lambda, AMIGO,
  průměrovací, optimalizace), robustnost, simulace scénářů, diagnostika, projekt a report, čeština a angličtina.
