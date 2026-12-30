# Návod k nasazení PID Tools

Postup od hotového kódu k běžící aplikaci. Každý krok má příkaz a kontrolu. Podrobnosti a všechny proměnné jsou
v [nasazeni.md](nasazeni.md), kompletní příprava virtuálního stroje a Cloudflare v [deploy/README.md](../../deploy/README.md).

## 0. Co nasazujete

| Cesta | Pro koho | Přihlášení | Kapitola |
|---|---|---|---|
| **A. Veřejný web** | ukázka pro kohokoli, nic se neukládá | ne | [2](#2-veřejný-web) |
| **B. Web pro tým** | firma, provozní data | ano (Cloudflare Access nebo firemní proxy) | [3](#3-web-pro-tým) |
| **C. Desktop pro Windows** | inženýrská stanice, i bez internetu | není potřeba | [4](#4-desktop-pro-windows) |

A i B jsou tentýž kontejner (`Dockerfile.web`), liší se jen nastavením. Stará aplikace ve Streamlitu je samostatná,
nasazuje se z větve `streamlit` a tento návod se jí netýká.

## 1. Než začnete (společné)

1. **Zkontrolujte otevřené tickety** v [audit-2026-12.md](audit-2026-12.md#přehled-ticketů): žádný nesmí mít ve sloupci *Brání
   nasazení* „ano“ (stav 27. 12. 2026: žádný).
2. **Zelené CI** nad commitem, který nasazujete: *Tests*, *Desktop (Windows)*, *Sidecar*. Záložka *Actions* na GitHubu.
3. **Slučte pull request do `main`.** Větev `deploy` i vydání desktopu vycházejí z `main`; bez sloučení nasadíte starý kód.
4. **Zkouška kontejneru na vašem PC** (volitelná, potřebuje Docker; první sestavení trvá několik minut):

   ```bash
   git switch main && git pull
   ```
   ```bash
   docker build -f Dockerfile.web -t pid-tools-web .
   ```
   ```bash
   docker run --rm --name pidtools-zkouska -p 127.0.0.1:8080:8080 --read-only --tmpfs /tmp -e PIDTOOLS_AUTH=public -e PIDTOOLS_COOKIE_SECURE=0 pid-tools-web
   ```
   Otevřete <http://127.0.0.1:8080> a projděte [kontrolu po nasazení](#5-kontrola-po-nasazení). Ukončení: `Ctrl+C`.
   `PIDTOOLS_COOKIE_SECURE=0` patří **jen** k této zkoušce bez HTTPS.

## 2. Veřejný web

Potřebujete: virtuální stroj s Dockerem (návod počítá s Oracle Cloud, Ubuntu, ARM64), doménu v Cloudflare, práva
k repozitáři.

1. **Stroj a tunel** – [deploy/README.md](../../deploy/README.md), body 1 a 2. Výsledek: přihlášení přes SSH funguje, máte
   **token tunelu** a veřejný hostname míří na `http://app:8080`.
2. **Sestavení obrazu** – vytvořte větev `deploy` z `main`:

   ```bash
   git switch main && git pull && git switch -c deploy && git push -u origin deploy
   ```
   Spustí se workflow **Web image**: sestaví, vyzkouší a nahraje `ghcr.io/javor55/pid-tools:deploy`.
   *Kontrola:* běh je zelený (první trvá zhruba 15–25 minut).
3. **Zpřístupněte balíček** – GitHub › *Packages* › `pid-tools` › *Package settings* › *Change visibility* › **Public**.
   Stačí jednou. Soukromý balíček: [deploy/README.md](../../deploy/README.md), bod 3.3.
4. **Soubory na stroji:**

   ```bash
   git clone --depth 1 --filter=blob:none --sparse --branch deploy https://github.com/javor55/PID-Tools.git
   ```
   ```bash
   cd PID-Tools && git sparse-checkout set deploy && cd deploy && cp .env.example .env && chmod 600 .env
   ```
5. **Vyplňte `.env`** (`nano .env`):

   | Řádek | Hodnota |
   |---|---|
   | `TUNNEL_TOKEN` | token z bodu 1 |
   | `PIDTOOLS_AUTH` | `public` (už je vyplněno) |
   | `PIDTOOLS_TRUST_CF_IP` | `1` (už je vyplněno) |

   Do `compose.yml` nepřidávejte `ports`: aplikace věří hlavičce s IP adresou od Cloudflare, takže na ni smí jen tunel.
6. **Spuštění:**

   ```bash
   docker compose up -d
   ```
   ```bash
   docker compose ps
   ```
   *Kontrola:* `app` je do minuty `healthy`, `cloudflared` běží, tunel je v Cloudflare *Healthy*.
7. **Automatické aktualizace:**

   ```bash
   ./install-update-timer.sh
   ```
8. Pokračujte [kontrolou po nasazení](#5-kontrola-po-nasazení).

## 3. Web pro tým

Každý uživatel vidí jen své prostory a úlohy. Doporučená varianta je Cloudflare Access: aplikace sama ověřuje podpis
přihlášení. Nejdřív proveďte kapitolu 2 až po bod 4 a pak:

1. **Cloudflare Access** – Zero Trust › *Access* › *Applications* › *Self-hosted*, hostname aplikace, pravidlo *Allow* pro vaše
   e-maily. Opište **team domain** (`vasetym.cloudflareaccess.com`) a **AUD tag** aplikace.
   Podrobně: [deployment.md](../deployment.md#cloudflare-access-setup) (anglicky).
2. **V `.env` nahraďte režim** (řádek `PIDTOOLS_AUTH=public` a `PIDTOOLS_TRUST_CF_IP=1` smažte):

   ```bash
   PIDTOOLS_AUTH=cloudflare
   PIDTOOLS_CF_TEAM=vasetym
   PIDTOOLS_CF_AUD=<AUD tag>
   PIDTOOLS_CONFIG_DIR=/home/pidtools/config
   PIDTOOLS_DATA_DIR=/home/pidtools/data
   ```
3. **Trvalé úložiště.** V týmovém režimu server ukládá nastavení uživatelů a **záchranné kopie projektů včetně dat**. Bez
   svazku jsou v `/tmp` a při každé aktualizaci zmizí. Vedle `compose.yml` vytvořte `compose.override.yml`:

   ```yaml
   services:
     app:
       volumes:
         - pidtools-data:/home/pidtools
   volumes:
     pidtools-data:
   ```
   Cestu neměňte: složka `/home/pidtools` patří uživateli kontejneru, do jiné by nemohl zapisovat. Svazek obsahuje provozní
   data, zálohujte ho a chraňte podle pravidel firmy.
4. **Spuštění** jako v kapitole 2, bod 6 a 7.
5. **Kontrola přihlášení:** v anonymním okně se ukáže přihlášení Cloudflare; nepovolený e-mail se dovnitř nedostane.

**Místo Cloudflare firemní proxy** (oauth2-proxy, Authelia, nginx): režim `header`. Hlavička s uživatelem není podepsaná,
proto smí být kontejner dostupný **jen** z proxy a ta musí hlavičku vždy přepsat. Nastavení a rizika:
[deployment.md](../deployment.md#other-proxy-oidc--header-mode).

## 4. Desktop pro Windows

1. **Číslo verze** musí být stejné ve všech souborech:

   | Soubor | Tvar |
   |---|---|
   | `pidtools/__init__.py` | `4.0.0b7` |
   | `desktop/tauri.conf.json`, `desktop/Cargo.toml` (a `Cargo.lock`) | `4.0.0-beta.7` |
   | `pidtools/api/openapi.json` | vygenerovat: `python -m pidtools.api --openapi pidtools/api/openapi.json` |
   | `CHANGELOG.md`, `docs/cs/CHANGELOG.md` | oddíl *Unreleased* přejmenovat na novou verzi |

2. **Vydání** – GitHub › *Actions* › **Release (desktop)** › *Run workflow* › větev `main`, pole *tag* `v4.0.0-beta.7`.
   Workflow sestaví instalátory, jeden nainstaluje a vyzkouší a teprve pak vydání zveřejní.
   *Kontrola:* v *Releases* jsou `-setup.exe`, `-setup-offline.exe`, `-x64.msi` a `SHA256SUMS.txt`.
3. **Instalace:** běžné PC `-setup.exe`; stanice bez internetu `-setup-offline.exe`; hromadně správcem
   `msiexec /i PID-Tools-<verze>-x64.msi /qn`.
4. Instalátory **nejsou podepsané**. Windows SmartScreen ukáže „neznámý vydavatel“: *Další informace* › *Přesto spustit*.
   Předem ověřte kontrolní součet proti `SHA256SUMS.txt`:

   ```bash
   certutil -hashfile PID-Tools-<verze>-setup.exe SHA256
   ```

## 5. Kontrola po nasazení

Trvá asi 5 minut. Projděte ji po prvním nasazení i po každé větší aktualizaci.

- [ ] `https://<adresa>/health` vrátí `{"status":"ok","version":"…"}` se správnou verzí (web pro tým: podle
      nastavení Access může i tato adresa chtít přihlášení).
- [ ] Úvodní stránka se načte, v patičce je zelené „Připojeno k výpočtům“.
- [ ] *Data*: ukázková data, graf v *Trendech*.
- [ ] *Model*: **Identifikovat model** – do půl minuty model s FIT nad 95 %.
- [ ] *Ladění*: **Vypočítat** (F5) – fialový návrh v grafu.
- [ ] *Projekt a report*: uložit projekt, vytvořit protokol, projekt znovu otevřít.
- [ ] Nahrát vlastní CSV.
- [ ] Veřejný web: na Startu je upozornění na veřejný režim a tlačítko OPC UA chybí.
- [ ] Web pro tým: druhý uživatel nevidí projekt prvního.
- [ ] Log bez chyb:

      docker compose logs --since 10m app

## 6. Aktualizace

**Web:** sloučit změny do `main` a posunout větev `deploy`:

```bash
git fetch origin && git switch deploy && git merge --ff-only origin/main && git push
```

Workflow sestaví obraz a stroj ho do 5 minut sám nasadí. Aplikace se přitom restartuje a **rozpracované relace zmizí**.
V týmu to předem oznamte; uživatelé si uloží projekt. Změnu v `compose.yml` nebo `.env.example` časovač nepřenese: na
stroji spusťte `git pull` a `docker compose up -d`.

**Desktop:** nové vydání podle kapitoly 4, uživatelé nainstalují novější verzi přes starou.

Projekty ze starší verze se v nové otevřou. Obráceně to zaručené není.

## 7. Návrat k předchozí verzi

1. Na GitHubu › *Packages* › `pid-tools` najděte tag poslední dobré verze (`sha-` a 7 znaků commitu).
2. Na stroji do `.env` doplňte řádek:

   ```bash
   PIDTOOLS_IMAGE=ghcr.io/javor55/pid-tools:sha-<hash>
   ```
3. Spusťte vybranou verzi:

   ```bash
   docker compose up -d
   ```

Trvá to asi minutu a automatické aktualizace verzi nezmění, dokud řádek v `.env` je. Po opravě v `main` ho smažte
a znovu spusťte `docker compose up -d`. Desktop: odinstalujte a nainstalujte starší instalátor z *Releases*.

## 8. Když něco nejde

| Příznak | Co udělat |
|---|---|
| Workflow *Web image* selže | log běhu; stejnou chybu ukáže `docker build` z kapitoly 1 |
| `doplňte TUNNEL_TOKEN do .env` | v `.env` chybí token |
| `app` se stále restartuje | `docker compose logs app`; poslední řádek pojmenuje chybnou proměnnou `PIDTOOLS_…` |
| Chyba 1033 nebo 502 od Cloudflare | `docker compose ps`; služba tunelu musí být `http://app:8080` |
| Každý požadavek vrací 401 (tým) | nesedí `PIDTOOLS_CF_TEAM` nebo `PIDTOOLS_CF_AUD` |
| „Server je právě vytížený“, 503 (veřejný web) | plno relací nebo úloh; zvyšte limity v `.env` podle paměti a CPU |
| Výpočet skončí „process exited (-9)“ | došla paměť kontejneru; zvyšte `APP_MEM_LIMIT`, nebo snižte `PIDTOOLS_JOB_PROCS` (jeden proces zabere 150–250 MB) |
| 429 | limit požadavků na IP; kolegové za jednou firemní adresou ho sdílejí – v `.env` zvyšte `PIDTOOLS_RATE_LIMIT` (požadavky), `PIDTOOLS_RATE_UPLOAD` (výpočty a nahrání), `PIDTOOLS_RATE_SESSIONS` (noví návštěvníci) a spusťte `docker compose up -d`; zkontrolujte i pravidlo v Cloudflare |
| 413 při nahrání | soubor nad `PIDTOOLS_MAX_UPLOAD_MB` (veřejný web 20, tým 100) |

Další případy jsou v [deploy/README.md](../../deploy/README.md), bod 7.

## Co je v tomto návodu vyzkoušené

Prosinec 2026: sestavení kontejneru (amd64), spuštění přes `compose.yml`, režimy veřejný, s hlavičkou a s tokenem,
odmítnutí neplatného přihlášení Cloudflare, trvalý svazek po výměně kontejneru, hlášení o chybné konfiguraci a celý postup
z kapitoly 5 ve veřejném režimu na ukázkových datech. Workflow *Web image* prošlo na GitHubu celé: sestavení amd64 i ARM64, obě
zkoušky (na amd64), sken Trivy a nahrání obrazu do balíčků. Deset lidí za jednou adresou otevře aplikaci ve stejné vteřině a běžným
tempem v ní pracuje bez odmítnutého požadavku.
**Nevyzkoušené:** spuštění na ARM64, skutečný stroj v Oracle Cloud, tunel a Access v Cloudflare.
Při prvním nasazení je proto berte jako zkoušku a adresu rozešlete až po kapitole 5.
