# Nasazení a provoz

PID Tools běží jako webová aplikace (API FastAPI + UI v Reactu, `python -m pidtools.api` nebo kontejner `Dockerfile.web`)
nebo jako desktopová aplikace (okno pro inženýrské stanice). Obě používají stejné výpočty a stejné projektové soubory.
Původní web ve Streamlitu byl z `main` odstraněn (milník M28) a žije dál ve větvi **`streamlit`**.

> **Chcete nasadit krok za krokem? [Návod k nasazení](navod-nasazeni.md)** – veřejný web, web pro tým i desktop, od hotového
> kódu po kontrolu, aktualizace a návrat k předchozí verzi. Tato stránka je přehled a podrobnosti.

| Způsob | Pro koho | Data |
|---|---|---|
| **Veřejná instance Streamlitu** (stará aplikace, větev `streamlit`) | rychlé vyzkoušení, ukázková a necitlivá data | odcházejí na cizí server |
| **Lokálně na PC** | jednotlivý inženýr | zůstávají na vlastním PC |
| **Offline PC / inženýrská stanice** (instalátor desktopové aplikace přes USB) | PC bez internetu, inženýrské stanice PCS 7 | zůstávají na PC |
| **Interní server / lokální web** (`python -m pidtools.api`) | tým / firma | zůstávají ve firemní síti |
| **Web pro tým** – jeden kontejner, přihlášení přes Cloudflare Access | tým / firma | zůstávají na vašem serveru |
| **Veřejný režim** – stejný kontejner bez přihlášení, na serveru se nic neukládá | veřejná ukázka | jen v paměti po dobu relace |

---

## Veřejná instance (stará aplikace Streamlit)

<https://pidtools.streamlit.app/> – nasazená z větve **`streamlit`** (současná aplikace Streamlit, zmražená od
11. 11. 2026), aktualizuje se automaticky při každém pushi do ní. `main` je vývojová větev nového UI (API, React,
desktop) – opravy aplikace Streamlit patří do větve `streamlit`, která neotevře projekt v3 s daty. Nic se neinstaluje.
Přístup lze v nastavení aplikace na Streamlit Community Cloud omezit na pozvané uživatele (podle podmínek služby).
Než tam nahrajete provozní data, ověřte, že to pravidla vaší firmy dovolují.

## Lokálně na PC

Nainstalujte [Python 3.11](https://www.python.org/downloads/) a [Node.js](https://nodejs.org/) 22.12 nebo novější, pak ve složce
repozitáře:
```bash
python -m venv .venv && source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements-api.txt
npm --prefix frontend ci && npm --prefix frontend run build   # sestaví pidtools/api/ui
python -m pidtools.api                                     # vypíše: token <náhodný>; --port, --host, --token
```
V prohlížeči otevřete `http://127.0.0.1:8765/#token=<vypsaný token>`.

Ve firemní síti s proxy nastavte pro pip proxy (`pip config set global.proxy http://proxy:port`) nebo si
nechte knihovny nainstalovat správcem.

## Offline PC a inženýrská stanice (USB)

Pro PC bez internetu je instalátor desktopové aplikace pro **Windows (x64)** (okno Tauri s přibaleným API;
prohlížeč není potřeba, API naslouchá jen na 127.0.0.1 téhož PC). Obsahuje vše potřebné; nejsou potřeba práva
správce. Stáhněte jej na PC s internetem
z **Releases** repozitáře na GitHubu nebo z posledního běhu workflow *Desktop (Windows)* (záložka *Actions* › běh ›
*Artifacts*).

- `PID-Tools-<verze>-setup.exe` – instalátor pro přihlášeného uživatele (bez práv správce): nainstaluje do
  `%LOCALAPPDATA%\Programs\PID Tools`, přidá PID Tools do nabídky Start a do *Nastavení › Aplikace* pro odinstalaci.
  Spuštění: **PID Tools** v nabídce Start. Datový soubor nebo projekt (`.pidproj`) se otevře dvojklikem.
- `PID-Tools-<verze>-setup-offline.exe` – totéž s vloženým WebView2 (uzavřené sítě).
- `PID-Tools-<verze>-x64.msi` – MSI pro správce (tiše: `msiexec /i … /qn`).

Windows 10 nebo 11 (x64). Aktualizujete novějším instalátorem. Projektové soubory jsou zaměnitelné mezi desktopem
a webem. Balíčky sestavují `release.yml` (u tagu verze) a `desktop.yml` / `sidecar.yml` (viz `desktop/README.md`).

## Interní server

Bez přihlášení je API určené jednomu uživateli (token na příkazové řádce). Pro sdílení v týmu použijte
[Web pro tým](#web-pro-tým-nové-rozhraní-kontejner) níže (kontejner `Dockerfile.web`, přihlášení přes Cloudflare Access)
nebo reverzní proxy s přihlášením (např. přes firemní SSO) a HTTPS.

**Nároky (orientačně):** jedna relace zabere řádově stovky MB paměti (velké exporty víc); identifikace,
optimalizace na scénáři a hromadné akce krátce vytíží všechna jádra kontejneru (identifikace dne dat na 4 jádrech asi 5,5 s),
gain scheduling jedno.
Pro malý tým by měla stačit 2 jádra a 2–4 GB RAM.

## Web pro tým (nové rozhraní, kontejner)

Nové rozhraní (API FastAPI + sestavené UI v Reactu) běží jako **jeden kontejner** s přihlášením: každý pracovní
prostor a úloha patří uživateli, který je vytvořil (cizí ID dává 404). Podrobný návod je anglicky v
[deployment.md](../deployment.md#team-web-new-ui-container); stručně:

```bash
docker build -f Dockerfile.web -t pid-tools-web .
docker run -d --name pid-tools-web --restart unless-stopped -p 127.0.0.1:8080:8080 \
  -e PIDTOOLS_AUTH=cloudflare -e PIDTOOLS_CF_TEAM=vasetym -e PIDTOOLS_CF_AUD=<audience tag> pid-tools-web
```

- **Cloudflare Access** (výchozí volba R3): aplikaci (Self-hosted, hostname za tunelem `cloudflared`) a pravidlo
  *Allow* nastavíte v Zero Trust; **team domain** (`vasetym.cloudflareaccess.com`) je v *Settings*, **AUD tag**
  v nastavení aplikace. Aplikace sama ověří podpis JWT v hlavičce `Cf-Access-Jwt-Assertion` (klíče z JWKS týmu);
  bez platného tokenu odpoví 401.
- Jiné proxy s přihlášením (OIDC): `PIDTOOLS_AUTH=header` důvěřuje hlavičce s uživatelem (`PIDTOOLS_USER_HEADER`) jen po
  výslovném `PIDTOOLS_TRUST_USER_HEADER=1`; hlavička není podepsaná, kontejner proto musí být dostupný jen z proxy.
- Limity: `PIDTOOLS_MAX_WORKSPACES_USER` (5), `PIDTOOLS_MAX_JOBS_USER` (2), `PIDTOOLS_MAX_JOBS` (2),
  `PIDTOOLS_MAX_UPLOAD_MB` (100), `PIDTOOLS_WORKSPACE_TTL` (3600 s nečinnosti), `PIDTOOLS_LOG_LEVEL` (INFO).
  Každý proces výpočtu má jedno vlákno (`OPENBLAS_NUM_THREADS` nenastavujte: víc vláken souběžné výpočty zpomalí).
- `PIDTOOLS_JOB_PROCS` (výchozí = CPU kontejneru): kolik procesů smí mít všechny úlohy dohromady. Identifikace počítá modely
  souběžně na volných procesech, každá běžící úloha má aspoň jeden. Proces zabere 150–250 MB paměti; při nedostatku paměti
  hodnotu snižte.
- Logy (`docker logs`): řádek na požadavek s uživatelem, metodou, cestou, stavem a trváním, a začátek a konec úloh.
- **Trvalé úložiště:** nastavení aplikace a **záchranné kopie projektů včetně dat** se ukládají podle uživatele do
  `PIDTOOLS_CONFIG_DIR` a `PIDTOOLS_DATA_DIR`, v obrazu pod `/tmp`, takže s kontejnerem zmizí (knihovna regulátorů je
  v týmovém režimu jen ke čtení). Pro zachování přidejte
  `-v pidtools-data:/home/pidtools -e PIDTOOLS_CONFIG_DIR=/home/pidtools/config -e PIDTOOLS_DATA_DIR=/home/pidtools/data`
  (do jiné složky uživatel kontejneru nezapíše). Svazek pak obsahuje provozní data, podle toho ho chraňte.
- Běží jeden proces (prostory a úlohy jsou v paměti): po restartu je nutné projekt znovu otevřít, proto uživatelé
  průběžně ukládají projekt.

**Veřejná instance na Oracle Cloud (ARM64, Cloudflare Tunnel, automatické aktualizace):** kompletní návod krok za
krokem, `compose.yml` a `.env.example` jsou ve složce [`deploy/`](../../deploy/README.md). Obraz
`ghcr.io/javor55/pid-tools` (amd64 + arm64) staví workflow *Web image* při pushi do větve `deploy`; systemd časovač na VM (`deploy/install-update-timer.sh`)
jej do 5 minut nasadí.

## Veřejný režim (bez přihlášení)

`PIDTOOLS_AUTH=public` spustí stejný kontejner **bez přihlášení pro kohokoli** – pro ukázkovou / zkušební instanci za
Cloudflare Tunnelem na malém VM. Využívá týmový režim (prostory a úlohy patří *relaci* místo uživatele), ale server
**nic neukládá na disk** a omezuje relaci, IP klienta i server jako celek. Podrobnosti anglicky v
[deployment.md](../deployment.md#public-mode-no-sign-in); stručně:

- **Relace:** první volání rozhraní (`/api/v1/config`) vydá náhodné 256bitové ID v cookie `pidtools_sid`
  (`HttpOnly; Secure; SameSite=Strict`). ID je „uživatel“: cizí prostor nebo úloha dává 404. Po
  `PIDTOOLS_SESSION_TTL` s nečinnosti (7200) se relace zruší i s prostory, úlohami a nastavením. Zápis s cizím `Origin` = 403.
  Pro místní zkoušku přes http: `PIDTOOLS_COOKIE_SECURE=0`.
- **Limity (výchozí):** `PIDTOOLS_MAX_UPLOAD_MB` 20, `PIDTOOLS_MAX_WORKSPACES_USER` 3, `PIDTOOLS_MAX_JOBS_USER` 2
  (429), `PIDTOOLS_MAX_JOBS` = počet CPU, které kontejner smí využít (limit `cpus`
  zaokrouhlený dolů, bez limitu CPU stroje), `PIDTOOLS_MAX_QUEUE` 4 (celkem čekajících úloh; plno = 503),
  `PIDTOOLS_MAX_SESSIONS` 200 (plno = 503), `PIDTOOLS_RATE_LIMIT` 1200 požadavků / min a IP, `PIDTOOLS_RATE_UPLOAD` 10
  nahrání a spuštění úloh / min a IP, `PIDTOOLS_RATE_SESSIONS` 60 nových relací / min a IP (naráz polovina),
  `PIDTOOLS_WORKSPACE_TTL` 3600.
- **IP klienta:** za tunelem nastavte `PIDTOOLS_TRUST_CF_IP=1` (IP z `CF-Connecting-IP`) a port kontejneru
  zpřístupněte jen tunelu; jinak se bere protistrana spojení. `X-Forwarded-For` se ve veřejném režimu nepřijímá.
- **Vypnuto / jen v paměti:** nastavení aplikace jen v paměti relace (bez připojení), logo reportu (403),
  záchranná kopie a nedávné projekty (projekt si uživatel ukládá do souboru), úpravy knihovny regulátorů (jen čtení),
  OPC UA a historiany (403), přílohy deníku (403), `/docs` a `/openapi.json`. Na disk se nezapisuje nic
  (hlídá test); kontejner spusťte s `--read-only --tmpfs /tmp`.
- **Soukromí:** rozhraní na Startu a v nápovědě upozorní, že se data zpracovávají jen na serveru po dobu relace a pak
  se zahodí. V logu je jen krátký otisk ID relace.

**Zabezpečení ve všech režimech:** hlavičky `Content-Security-Policy` (jen vlastní zdroje), `nosniff`,
`Referrer-Policy: no-referrer`, `X-Frame-Options: DENY`, `COOP`, `Permissions-Policy`; logo reportu jen png / jpg (SVG
se nepřijímá, starý se vrací jako příloha v sandboxu); meze vstupů (CSV / Excel 2 000 000 řádků a 500 sloupců,
`.xlsx` se před čtením kontroluje na rozbalenou velikost 128 MB, projekt a nastavení mají strop velikosti); chyby bez
výpisu volání a cest.

## Data a soukromí

- Nahraná data se zpracovávají v paměti serveru a neposílají se žádné externí službě.
- **Záchranná kopie:** lokálně, na desktopu a v týmovém režimu aplikace každou minutu (*Nastavení › Obecné*) uloží
  neuloženou práci jako projekt **včetně dat** do složky uživatelských dat (Windows `%LOCALAPPDATA%\pidtools`, Linux
  `~/.local/share/pidtools`, nebo `PIDTOOLS_DATA_DIR`), spolu s kopiemi nedávných projektů. Ve **veřejném režimu se na disk
  nezapisuje nic**.
- Trvale se práce uloží jen jako projekt (soubor `.pidproj`, obsah JSON).
- Projekt (JSON) a protokol (HTML) se stahují do počítače uživatele. Protokol s volbou „grafy z internetu“ načítá
  knihovnu grafů z CDN při otevření; výchozí volba („vložené“) funguje offline.

## Aktualizace

- Veřejná instance Streamlitu (větev `streamlit`) se aktualizuje sama.
- **Lokálně:** stáhněte novou verzi (nebo `git pull`) a znovu nainstalujte požadavky a sestavte UI.
- **Docker:** znovu sestavte obraz a spusťte kontejner.

Projekty uložené starší verzí aplikace jdou načíst i v nové verzi. Verze aplikace je v *Nápověda › O aplikaci*
a v patičce protokolu; změny popisuje [CHANGELOG](CHANGELOG.md).

## Vývoj a testy

```bash
pip install -r requirements-api.txt -r requirements-dev.txt
npm --prefix frontend ci && npm --prefix frontend run build
python -m playwright install chromium                      # jednou, testy v prohlížeči
python -m pytest
```
Testy pokrývají výpočetní jádro, načítání dat, API, UI v Reactu (Playwright) a shodu živé simulace
v prohlížeči s výpočtem v Pythonu (vyžaduje Node.js; bez něj se test přeskočí).
