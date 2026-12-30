# Changelog

## Unreleased

- **Public mode, new visitors:** the limit of new sessions per IP is a setting, `PIDTOOLS_RATE_SESSIONS` (60 per minute, 30 at once; was
  fixed at 10 and 5). Ten colleagues can open the application at the same moment.

## 4.0.0 beta 7 – exact dead time, faster calculations, one language at a time

**Identify the models in saved projects again:** they keep the dead time calculated by the older version.

- **Dead time from long records:** models found on a record above 2 500 samples are refined on all samples. Before, the dead
  time came out larger (10.6 s instead of 3 s from a one-day record at 1 s, 4 s from 4 hours) and the proposed Gain too small.
  Results for such records change; identify them again to get the new values.
- **Short segment of a long file:** identification, validation, diagnostics and the loop overview read the selected segment at
  the original data step. Before, the whole file was thinned to 30 000 samples (a week at 1 s = a step of 20 s), so a two-hour
  test inside a week file gave a dead time of 18 s instead of 10 s and a Gain of 0.95 instead of 1.57. Above 200 000 samples in
  the segment the step grows and the application says so. Identify models from long files again.
- **Dead time no longer one sample too long:** identification, the loop simulation, tuning and the live simulation now use the same
  exact calculation (MV is held between samples, the dead time may be a fraction of a sample). On ideal data the dead time was 1 to
  1.5 samples too long; now it is exact, and identification in MAN and AUTO gives the same value. With coarse sampling the proposed
  Gain grows (bundled feedforward example: dead time 1 s instead of 2 s, SIMC Gain −7.1 instead of −4.3). Saved models keep
  their old dead time; identify them again to get the new one.
- **Cascade and gain scheduling:** the inner loop model and the operating points have the right dead time also from long records (10 s
  instead of 26 s from one day at 1 s).
- **Stiction test** gives a conclusion only when the MV–PV correlation and the shape of the oscillation agree. In simulations it no
  longer blames the valve for a sinusoidal disturbance or tight tuning, nor clears a sticking valve; the price is “no conclusion” for
  most loops with stiction. The text asks for a check of the valve.
- **Parallel controller form with a negative gain** keeps its integral action (custom profiles and the *ISA parallel PID*
  preset; PIDConL and the other Siemens presets were not affected).
- **Loop overview:** a low Harris index is now reported as a problem, not a high one – the same rule and threshold as in
  *All loops*.
- **No lost changes on a slow connection:** two quick changes (column assignment, time grid, scenario, excluded data, controller
  from the record) are both kept; a refused one returns with a message. A number typed into a segment field survives a refresh
  from the server.
- **Public mode log:** job messages contain only a fingerprint of the session, never its ID.
- **Web container:** `Dockerfile.web` can be built again (the UI stage lacked `pidtools/i18n`, needed by the type check).
- **Dropping files:** a file dropped anywhere in *Data* or on the start screen is added next to the existing ones (several at once
  too); elsewhere a message says where it belongs and the browser no longer opens the file instead of the application. In *Data
  quality* a dropped file used to replace the whole project.
- **Advanced structures in *Tuning*:** the hint names only what the *APC* tab recommends for the loop.
- **Readable text:** contrast of at least 4.5 : 1 in both themes, including signal names and axis numbers in charts.
- **Public mode:** the default number of parallel jobs follows the CPU limit of the container (`APP_CPUS`).
- **Public mode, more people behind one address:** the default request limit is 1 200 per minute and IP (`PIDTOOLS_RATE_LIMIT`, was
  300). With 300, five colleagues opening the application at once had two thirds of their requests refused.
- **Faster identification:** the models are calculated in parallel on free processor cores and partial simulations are reused. A day
  of data (86 400 samples, one disturbance, 5 models): 5.5 s on 4 cores, 7.6 s on 2 (17 s before); the results are the same. The
  *Model* panel shows finished models with their FIT during the calculation.
- **OPT proposal on a scenario** runs as a job with progress and can be cancelled.
- **Waiting is always visible:** a running calculation shows a spinner and the elapsed time on its button and in the status bar;
  a job waiting for a free place on the server says so. A lost connection or a busy server ends the waiting with a message (the
  *Identify model* button could stay disabled before).
- **Several users at once:** parallel calculations no longer slow each other down (two identifications at once on 4 cores: 6 and
  9 s instead of 24 s each). `PIDTOOLS_JOB_PROCS` limits the processes of all calculations together.
- **Documentation:** new step-by-step deployment guide ([docs/cs/navod-nasazeni.md](docs/cs/navod-nasazeni.md), Czech), user
  guide updated to the current screens, corrected facts about recovery copies and stored data, known limits of the
  identification. Findings of the pre-deployment review with tickets: [docs/cs/audit-2026-12.md](docs/cs/audit-2026-12.md).
- **Faster upload of large files:** the file is sent with a progress bar and processed without blocking the server; a 100 MB
  CSV is read in 1.4 s instead of 3.3 s on the test machine, with the same result.
- **Chart bar in one row:** less used controls of all three charts moved to the menus *Mouse drag*, *View*, *Cursors* and
  *Export*; each panel has one menu *⋯*.
- **Long records in time-series charts:** Trends, Model › Identification and Diagnostics no longer download the whole record.
  They load an overview of the whole record at screen resolution (min / max envelope per pixel – spikes, steps and saturation
  stay visible) and, after zoom or pan, the detail of the visible window (exact samples when the window holds few of them).
  A 3-day record with 60 signals opens with ~0.3 MB instead of 52 MB. The chart bar says whether the envelope or the exact data
  is shown. Cursor values, the table, CSV export, the event list and the analyses (step response, correlation, XY, segment
  comparison) always use all samples (computed on the server or from exact samples of the range, with a clear message when
  the range is too long).
- **OPT on a scenario and *All loops* use all free processor cores.** OPT for a PID on the demo data takes 5 s on 4 cores (13 s
  before); identification of 8 loops with a disturbance 27 s (87 s before). The results are the same. The progress shows the number of
  finished loops and those being calculated. Every simulation of the loop is about 1.7× faster.
- **One language at a time.** English is the base language; in any other language the messages of the server, failed calculations, a lost
  connection, names and notes of the built-in controllers, the export for the control system and all labels are now translated too.
  API errors carry a stable code in `detail` and a sentence for the user in `message`. Numbers and dates follow the language too
  (1.5 and 8 Oct 2024 in English, 1,5 and 8.10.2024 in Czech) in tables, charts, messages and reports.
- **Settings › Charts and units:** the decimal separator (comma / dot) and the unit of the time axis (s / min / h) now work: in tables,
  charts, messages and reports. “Auto” keeps everything as before. The choices for the Ti unit and the gain display were removed;
  they never had any effect and the tuning tables show the units of the controller. Old settings files still load.
- **Switching the language** also changes the sentences calculated by the server (e.g. *Next step*) without reloading the page.
- **Demo data:** the disturbance signal is now called `FI100.Inflow` (was `FI100.Pritok`). Saved projects keep their names.

## 4.0.0 beta 6 – one time-series chart, consistent model tables

- **One chart for time series:** Model › Identification and Diagnostics now use the same chart as Data › Trends
  (the old segment chart was removed). Everything known from Trends works there: time cursors A / B (e.g. dead time),
  value cursors Y₁ / Y₂, axis zoom and pan, table, CSV / PNG, adding other signals of the record. The layout is saved
  per loop and per chart (Trends, Model, Diagnostics separately).
- **Model chart:** by default PV + SP + model in the first panel, MV below and one panel per disturbance; identification
  segments (common or per input) are edited on tracks with handles under the panels, with number fields and FIT per segment;
  model parts (whole / MV / disturbances, in segments / whole record) and residuals are switched in the chart bar.
- **Diagnostics chart:** PV + SP and MV, segments A and B on a track with handles; loading and error states with *Try again*.
- **Transfer type comparison:** the disturbance tables have the same columns and selection as the MV table – radio in the
  row, FIT, NRMSE, rating and model parameters (computed during identification; older projects show “–” until
  re-identified).
- **Value cursors Y₁ / Y₂:** the measured signal is named on the cursor labels, its axis is highlighted and it can be chosen
  in a selector next to the button.
- Better contrast of MV segment labels (light theme) and of the chip buttons (dark theme).

## 4.0.0 beta 5 – audit fixes, workflow features, desktop safety

Implementation of the November 2026 audit (docs/cs/audit-2026-11.md) and feature proposals
(docs/cs/navrh-vylepseni-2026-11.md); order and status in docs/cs/plan-exekuce-2026-11.md.

- **Safer data:** invalid loop settings are rejected with a message (422) instead of breaking calculations later;
  an empty upload gives 400; the desktop workspace no longer expires after an hour (sleep) and a lost workspace is
  recreated with the recovery offer; a recovery copy is written when the window closes (the desktop wrapper asks the API
  to save before stopping it) and from a new button on the error card.
- **Set 2 is explicit:** "Set 2 entered" is a flag instead of the default values 1 / 100 / 0; APC and Live use Set 1 while
  Set 2 is not entered and the APC texts name the set actually used. Projects from beta 4 are migrated.
- **Errors and states:** an error in a tab shows an error card with *Try again* instead of a blank window; failed changes
  show a toast and the field returns to its value; numeric fields show the reason under the field; recalculation is shown
  on cards and in the status bar.
- **Workflow:** keyboard shortcuts (Ctrl+S save, F5 calculate, Ctrl+1…6 tabs, Alt+↑/↓ loop, Ctrl+Z / Ctrl+Y undo / redo);
  Save, Undo and Redo in the header; progress marks ✓ / ! on the tabs and a *Next* step in the context row; copy set
  parameters (block names and units) and tables to the clipboard; readout, two cursors with Δ, CSV / PNG export and
  hiding series in result charts; Model split into Identification / Validation / Residuals with a model summary bar;
  project overview of all loops with batch identify, tune (as proposals), accept and export of sets.
- **Desktop and OPC UA:** the old Qt interface was removed (TICKET-010); the desktop is the Tauri window over the API.
  `asyncua` is packaged with the desktop, so reading loop data from an OPC UA server works in the installed application.
- **UI:** narrower side panel (340 px, 300 px on small screens), readable colours in the dark theme, keyboard access
  to table rows, labels for fields and charts, about 2× smaller main bundle (tabs load on demand).
- **Under the hood:** API only under `/api/v1`; targeted refresh after a change (9 instead of 17 requests in Tuning);
  typed loop settings; mypy in CI; shared chart modules moved into the frontend; unused texts removed (3554 → 2993)
  with a check; the guide item "model verified on another segment" now works.

## 4.0.0 beta 3 – Data tab redesign, English UI, faster loading

- **Data tab redesign** (docs/cs/navrh-data.md): *Sources & loops* is the only place to edit loops (click a column → assign it
  to a loop and role or create a new loop from it; two-row loop cards; demo data and read settings in Files). *Trends* run on
  the shared viewer (panels, zoom X / Y, back / forward, events, table, CSV / PNG, computed signals) with the signal list in
  the side panel grouped by loops or files, independent time cursors A / B and value cursors Y₁ / Y₂ with a readout of both,
  a shared Y axis for signals of the same quantity and all files in one binary pack (`GET /signals/all`). *Data quality*
  answers whether the record of a loop is fit for identification: loop switcher, verdict with checks and advice, a simple
  chart of the loop, events that move the chart and suggested segments with *Use in Model* (`GET /dataquality/summary`).
  *Diagnostics* shows loops read-only and analyses all project loops (`audit/analyse {project: true}`).
  *Project & report* is the 6th main tab. The Model / Diagnostics chart has Y zoom, back / forward and an overview.
- **Faster loading:** a 20 MB CSV (86 400 rows × 15 columns) uploads in ~0.6 s instead of ~2 s, adding another loop
  from an already loaded file takes ~0.03 s instead of ~0.5 s (time columns are detected and parsed once, column values
  are converted once and shared by the loops); Excel files are read with `python-calamine` (4–7× faster, same values).
- **English by default, more languages possible:** the UI is 100 % English unless another language is chosen in Settings
  (the browser language is no longer used). Each language is a file `pidtools/i18n/<code>.json` with `_lang_name` and
  `_decimal`; a new file (e.g. `es.json`) appears in the language lists automatically and missing texts fall back to
  English (`GET /api/v1/i18n` lists the languages and their coverage). Remaining Czech in the code was translated:
  generic controller profiles (`Generic · ISA ideal PID` …), validation messages of profiles and programs, the new
  program template; deadband mode values are now `cont` / `step` (old Czech values in projects and custom profiles still
  work, in Python and in the browser simulation). A Playwright test walks all tabs in English and fails on any Czech text.
- **Model: controller in the record (Set 1)** can be entered right in the Model tab (block names and units of the loop's
  controller profile) – closed-loop identification no longer needs a model first; it is the same Set 1 as in Tuning
  (`GET/PUT /tuning/record-set`, works without a model).
- Model: the model curve is shown over the whole record by default ("segments only" stays as an option).
- Project & report: the report status switch and other fields no longer overflow the side panel.
- Deployment: **public instance on Oracle Cloud Free Tier (ARM64)** – the workflow `web-image.yml` builds a multi-arch
  (amd64 + arm64) image on a push to the branch `deploy`, smoke-tests it, scans it with Trivy and pushes it to
  `ghcr.io/javor55/pid-tools` (`deploy`, `latest`, `sha-<hash>`); `deploy/` with `compose.yml` (app, Cloudflare
  Tunnel, updates by a systemd timer `install-update-timer.sh`; read-only root filesystem, no published ports), `.env.example` and a Czech guide. `Dockerfile.web`
  writes only to `/tmp`. New workflow `audit.yml` (`pip-audit`, `npm audit`) on PRs and weekly.
- **Public mode** (`PIDTOOLS_AUTH=public`, docs/deployment.md): the web container without sign-in. Anonymous sessions in an
  `HttpOnly; Secure; SameSite=Strict` cookie own workspaces and jobs (other sessions get 404, idle expiry frees them);
  nothing is written to disk (settings in session memory, no autosave / recent projects / logo upload / journal
  attachments / controller library writes / OPC UA, which return 403 and are hidden in the UI); limits for upload size,
  workspaces and jobs per session, a global job cap with a queue (503), sessions in total and a per-IP token-bucket rate
  limit (client IP from `CF-Connecting-IP` only with `PIDTOOLS_TRUST_CF_IP=1`); a privacy notice on the Start screen and in
  the help; new `GET /api/v1/config` (mode and limits).
- **Security hardening (all modes):** `Content-Security-Policy` and the other security headers on every response (the report
  preview moved to a sandboxed frame `/report-host.html` with its own CSP); SVG logo upload removed (old SVG logos are
  served as attachments in a sandbox); row / column limits for CSV and Excel and a zip-bomb check for `.xlsx`; deeply nested
  project JSON is a 400; job errors in public mode carry no file paths.

## 4.0.0 beta 2 – installer fix

- The **4.0.0 beta 1 installers contained the old backend and UI** (a build from 2026-11-11, without the new UI and the
  controller library): CI restored a stale sidecar copy from the `desktop/target` cache and Tauri bundled it. Releases
  are now built without that cache, `desktop.yml` deletes the stale copy, and both workflows verify after the build
  that the bundled sidecar carries this run's UI and the controller presets. Do not use beta 1.

## 4.0.0 beta 1 – new UI (FastAPI + React), Tauri desktop, controller library, tuning journal

- Release (E11, M24): **release workflow of the new desktop application** (`.github/workflows/release.yml`) – on a
  `v*` tag it builds unsigned installers: NSIS (downloads WebView2 if needed), NSIS offline (WebView2 bundled, for PCs
  without internet) and MSI for administrators, smoke-tests the installed app, adds `SHA256SUMS.txt` and publishes
  everything to the GitHub release. Manual clean-Windows offline checklist (M25) in `docs/cs/m25-offline-test.md` and
  `tools/check_offline.ps1`, which watches the app's network connections.
- Removed (M28a): the old **Streamlit web app** is gone from `main` - `app.py`, the Python modules and pages of `pidtools/ui`, `.streamlit/`, the Streamlit `Dockerfile`, `start.bat`, the offline web package (`tools/build_offline.py`, `tools/smoke_test.py`, job `web` of `offline-package.yml`), the Streamlit tests (`test_app.py`, `test_browser.py`, `test_loops.py`, `test_offline_build.py`) and the `streamlit` requirement. It lives on in the branch `streamlit` (the public instance is deployed from it; it cannot open project v3 with data). Kept: `pidtools/ui/static` (shared JS/CSS of the React UI and the Qt desktop), `plotly`, `Dockerfile.web` and the PySide6 desktop. Docs now describe FastAPI + React (`python -m pidtools.api`, `Dockerfile.web`) and the Tauri desktop.
- Tuning journal and report (E10-A, plan v2): **immutable loop snapshots** (`app/journal.py`, `app/domain/journal.py`, format `pidtools.journal.snapshot` v1 with migrations) in the project file key `journal` (v3; older projects load with an empty journal, `live_runs` are moved into the journal on open): SHA-256 data fingerprints, mapping, segments, model, controller profile with version, block, sets, method, scenario, results (Ms, GM, PM, IAE ...), APC; status Draft → Deployed → Verified / Rejected with history (time, author = team user or "local"), notes, attachments (base64, 1.5 MB / 8 MB), comparison of two versions, "Open this state" (the current state is saved first as "autosave before restore") and a report from a version. API `/api/v1/workspaces/{wid}/journal` (+ `/live`, `/compare`, `/{sid}`, `/attachments`, `/restore`, `/report`), `/report/sections` (report section registry), `/report/summary` (multi-loop summary report). Report: new sections Data and signals, Controller and block, Scenario, Field verification (A / B from Diagnostics), Change history; report language `?lang=cs|en`; status Rejected. UI: Project › Tuning journal (history, detail, comparison, status, notes, attachments) and report section / language choice; "Write result to journal" in the live simulation writes to the journal.
- App (E10-B, plan v2): **global app settings on the server** (`GET/PUT /api/v1/app-settings`, `GET /app-settings/export`, `POST /app-settings/import`, `POST/GET/DELETE /app-settings/logo`; JSON `pidtools.settings` v1 in the user config dir `PIDTOOLS_CONFIG_DIR`, per user in team mode): language, theme, font size, chart height and units, diagnostics thresholds, default controller and simulation options for new loops (a new workspace / loop takes them; existing projects are untouched), journal author, report company / logo / language, OPC UA and historian endpoints (no secrets), last controller test results (the browser keys `pid.defctl` / `pid.ctltests` are migrated once). **Autosave and Start**: `POST /workspaces/{wid}/autosave` writes a recovery copy to the user data dir (`PIDTOOLS_DATA_DIR`), `GET /autosave/latest` + `POST /workspaces/{wid}/autosave/restore` offer it after a crash, `GET /workspaces/{wid}/save-state` (dirty, saved / autosaved time), recent projects (`GET /recent`, `POST /workspaces/{wid}/recent/{id}/open`), example data `POST /workspaces/{wid}/data/example?name=ff`. UI: **Start screen** (upload, open project, OPC UA, demo and APC example, recent projects, How to start, recovery banner), **Settings** sections General, Appearance, Charts and units, Diagnostics, Defaults of new loops, Journal, Report, Connections, Export / import, the header shows "saved HH:MM" from the real save time and a **New** button (asks when there are unsaved changes).
- Live simulation (E9-B, plan v2): the controller runs on **`ctrl_engine.js`** with the loop controller profile (default PIDConL, `GET /workspaces/{wid}/live` returns `profile` and `pctrl` = Set 1 / Set 2 in block units; equivalence with the previous `live_engine.js` < 1e-9, the old Streamlit page keeps the previous engine). **APC structures of Set 2**: plain PID / + feedforward (gain, lead-lag, delay from the APC design) / **cascade** (inner PI + outer controller from the APC cascade design; equal to `core.cascade_sim`); override, Smith and others are marked "soon". **Measured disturbances (DV)** acting through the model disturbance transfers (`Where: DV`, step / ramp / sine / random / pulse). Speeds 1 / 10 / 50 / 200x; stiction, valve characteristic and noise come from Tuning "Process and valve". "Write result to journal" stores a run summary (KPIs of Set 1 / Set 2, scenario, structure) in the project setting `live_runs` and lists it in Project; the journal of E10 takes it over.
- APC (E9-A, plan v2): **inner PV range of the cascade from data** (bug fix: the From / To fields showed a fixed 0 and 100 while the fit used the data range - new `GET /apc/cascade/irange`, the fields now show and use the data range), **recommendation labels** "recommended / unsuitable / not needed" (`GET /apc/recommend` has `status`; rules in `app/apc/recommend.assess` with evidence in the text: Smith unsuitable for integrators and not needed at theta/(theta+T) < 0.2, gain scheduling not needed at a gain spread <= 1.5, FF unsuitable without a measured disturbance, decoupling not needed at |lambda11 - 1| <= 0.2; gain scheduling is now also recommended by the API), **method descriptions** ("?" at every structure), **one-way decoupling** (`way` = both / ab / ba), a **gain-scheduling segments** chart with bands, **point Ms** in the GS table and **override bands** (time the limiting controller is in control). Numerical results of the designs unchanged (golden cases).
- UI (E8-A, plan v2): full-page **Settings › Controllers** ("All settings…" in the header) - controller library (groups, search, verified / unverified / custom tags, detail tabs Equation · Parameters · Special functions · Inputs and outputs · Test, `.pidctrl` import / export, "Create custom from this preset", "Default for new loops" kept in the browser only for now), **controller editor** (Compose from parts or Equations (text) with line numbers, line:column error marks, snippets, live equation, block chain, quick checks and design conversion) and **suitability test** (verdict, 12 checks, printable / saveable protocol).
- Tuning (E8-B, plan v2): the tab follows the **loop controller profile**. Suggestions and Set 1 / Set 2 are shown and entered in the block's names and units (`values`, mapping `warnings`, robustness incl. Mt in `GET /tuning`, `POST /tuning/suggest`, `PUT /tuning/sets/{n}` with `values`); simulation and robustness run through the profile (PIDConL default unchanged, golden cases untouched). New: tau_c input (SIMC / iSIMC / Lambda), "Process and valve" (`GET/PUT /tuning/plant`: stiction, slip, PV noise, valve characteristic), tuning warnings (`GET /tuning/warnings`), robustness table (`POST /tuning/robustness`: Ms, Mt, GM, PM, MV noise, worst Ms), method comparison CSV and **Export for the control system** (`GET /tuning/export?fmt=csv|pcs7|tia|deltav`, registry `app/tuning_export.py`). UI: "Loop controller" card (library pick, block settings generated from the profile, "Open in library" fires `pid:open-settings`).
- Controllers (E7b, plan v2, R3 + R4): **special functions** as registry parts in Python and `ctrl_engine.js` (equivalence < 1e-9): gap dead band, nonlinear gain (error squared, table / gain scheduling by PV, SP, MV or error), velocity (incremental) algorithm, external reset (BKCAL), dynamic output limits, split range / heat-cool, 3-step (threshold, minimum pulse and pause) and PWM output stages (evaluated on the averaged / equivalent output); parts catalogue with descriptions and parameter schemas - `GET /api/v1/controllers/parts`; suitability test marks nonlinear parts "Optimisation only", robustness of a nonlinear profile comes from the linearised part and is flagged `approximate`. **Equation language** for custom controllers: safe expression/statement language (param / state with units and limits, assignments, ternary, clamp, lag, ddt, deadband, gap, rate, lead_lag, table, ...) with line:column errors, compiled to a JSON tree run by a fast generated Python function (~1 us/step) and by `ctrl_engine.js`; profile `kind: "program"`, `map` / `unmap` blocks for tuning rules; `POST /api/v1/controllers/compile` (errors / program + quick checks); the suitability test also runs on programs.
- Controllers (E7a, plan v2, R2 + R5): **`.pidctrl` format** (JSON with `format` / `version`, validation with the path to the error, migration hook) and **library** – `GET/POST /api/v1/controllers` (read-only presets + custom profiles; "Create custom" = copy), `PUT/DELETE /controllers/{id}`, `POST /controllers/import`, `GET /controllers/{id}/export`, custom folder `PIDTOOLS_CONTROLLERS_DIR` (default: user config dir); **units** (K / PB / engineering, Ti s · min · repeats/min · Ki, Td · Kd, N · Tf · alpha) and **mapping** of the canonical PID to the ideal / parallel / series form (Ti >= 4*Td limit with a warning) - `POST /controllers/{id}/map` and `/canonical`; robustness from the profile (`core.robustness_for`), tuning converted to profile parameters; **suitability test** of 12 simulation checks against reference processes - `POST /controllers/{id}/test` -> "Suitable for tuning / Optimisation only / Unsuitable" with a protocol; loop profile `GET/PUT /workspaces/{wid}/controller` (copy stored in the project, default PIDConL); new presets ISA ideal / parallel / series (verified) and Siemens CONT_C, PID_Compact (unverified drafts).
- Model (E6, plan v2): **validation on another segment** – `GET /api/v1/workspaces/{wid}/model/validate` (range, prediction from MV or loop simulation with Set 1 / Set 2, rating table of the identification vs. validation segment, verdict); **closed loop** – `GET /model/loop`, `POST /model/set1/estimate`, `GET /model/set1/check`, `POST /windows/narrow` (Set 1 from the record, Set 1 check, small-excitation hint, narrowing to the manual segment), closed-loop FIT and the open-loop model in the model table; step response (`GET /model/step`) and comparison of all models (`GET /model/compare`), stiction S in the MV card (`ed|code|stic`, `fx|code|stic`), uncertainty ± column, project settings `idf|` migrate to `fx|`, saved validation range `val_rng`.
- Diagnostics (E5, plan v2): **loop triage** – `POST/GET /api/v1/workspaces/{wid}/triage` (background job) computes AUTO share, Harris index (delay from the model, user-entered or estimated), oscillation, stiction/hysteresis, nonlinearity, data quality and common oscillation for all loops, and assigns a verdict from a registry of rules with configurable thresholds (`/triage/thresholds`): Tune · Valve first · OK · Nonlinear → gain scheduling · Too little data in AUTO · Cascade · Disturbance from another loop, each with evidence. UI: Data › Diagnostics › All loops (verdict tiles as filters, where to start, table, common oscillation, evidence detail), verdicts in the header loop selector, delay θ input for Harris in the loop detail.
- UI (E4-A, plan v2): new tab structure **1 Data · 2 Model · 3 Tuning · 4 APC · 5 Live simulation**; Diagnostics and the loop
  overview are subtabs of Data (next to Sources & loops, Trends and Data quality). The header has a loop selector grouped by
  status, a status pill, "+ Loop" and a project summary; Model, Tuning, APC and Live simulation show a "Working on…" row
  with a Change data / loop link.
- UI (E4): **Data › Sources and loops** – files with a time axis (format, period, span, time zone and offset, reading options, remove, add by picking or dropping), time coverage with the common span and the common grid settings (overlap / union, period auto / manual), a loop table with `file › column` roles, ranges, cascade and mapping status, suggestion from tag names and mapping import from CSV with a review before applying, and a columns panel with sparklines (drag onto a role or the “Use as…” select).
- Data › Trends (E4, plan v2): a browser of all signals of all sources on the common time axis (board `DataTrends`):
  signal tree (loops / sources, search, role colours), panels 1 / per loop / per quantity, cursors A-B with a readout
  (values, delta, min, max, mean, sigma), overview strip and zoom, computed signals (the record viewer's formula
  language), PNG / CSV export and marking the A-B span for Model (identification span) and Diagnostics. Curves are
  decimated on the server. API: new `PUT /workspaces/{wid}/range/common` (span on the common source axis to the active
  loop's time).
- Data (E3, plan v2): **several data sources and loop assembly** (`pidtools/app/domain`). A project has sources (CSV /
  XLSX / TXT file, OPC UA) with a time zone, a time offset and an own sampling period, and loops whose roles (PV, SP, MV,
  position, DV, mode) map to `source › column`, with NormPV / NormMV ranges, a description and a cascade link; a column
  may be used by several loops. Several sources are merged on a common time grid (overlap or union, automatic or manual
  period, gaps longer than a threshold are not bridged). A loop from one source calculates over its table as before and
  the results do not change (golden cases also pass through the new path). Automatic loop suggestion from tag names
  (`TIC101.PV / .SP / .OUT`, PCS 7 `…/PV_Out`, DeltaV `…/PV.CV`) and mapping import from CSV. The project file carries
  `format` and `version` 3 (versions 1 and 2 open through a chain of migrations with identical results); a new `.pidproj`
  stores the data in the sources, the old Streamlit app does not load its data.
- API: every route has the stable prefix **`/api/v1`** (the only paths in `openapi.json`); the paths without the prefix
  stay as a temporary alias. New: `/sources` (GET / POST / PATCH / DELETE), `/time-grid`, `/loops/{i}/mapping`,
  `/loops/mappings`, `/loops/suggest`, `/loops/import`, `/signals/trend` (min / max decimation, statistics, cursor
  values). The React UI calls `/api/v1`.
- Development: a generic registry (`app/registry.py`), the layer-boundary test covers `app/domain`, a test that
  `schema.d.ts` matches `openapi.json`.
- Help and guides (E2, plan v2): a **"?" next to every field** (`LabelHelp`: a button with a bubble, closed by Esc /
  blur, text also in `title`) in `NumSetting`, `SelectSetting`, `CheckSetting`, `TextSetting` and the `Seg` switch;
  previously unused help texts are wired (data layout and time, Norm, tag, uncertainty, CV, scenario and events,
  PIDConL block, FF, Smith, GS, override, RGA …) and new texts were added where missing. A browser coverage test
  (`tests/test_frontend_help.py`) walks all tabs, APC structures and their variants and checks that every labelled
  control has a "?" or a `title`. `Md` renders GitHub-style tables. New API `GET /workspaces/{wid}/guide/{tab}`
  (steps, a checklist computed live from the project state with action buttons, "which choice when" tables, glossary;
  logic in `app/guides.py`) and the **Guide** dialog from the design ("?" in the header or F1; Steps, Checklist,
  Table, Glossary cards and search; an action switches the tab and focuses the field). APC: feedforward, Smith
  predictor and RGA have a checklist and a PCS 7 implementation (`checks`, `impl_text` in the API). Numerical
  results are unchanged.
- Deployment (M26): the new web runs as one container for a team (`Dockerfile.web`) with sign-in through Cloudflare
  Access (or a trusted proxy header), per-user workspaces and jobs, limits (workspaces, jobs, upload size, idle
  expiry) and access / job logs – configured by `PIDTOOLS_*` environment variables, see `docs/deployment.md`.
  The desktop / token mode is unchanged.
- CSV loading: large files are parsed only once (the decimal comma is detected on the first lines) – about 5× faster
  for 1 million rows.
- Development: the CZ / EN texts are in `pidtools/i18n/cs.json` and `en.json` (one source, also for the future TS UI).
- Web: the IBM Plex fonts are bundled (`static/fonts`, OFL licence) – the app downloads nothing from the internet and
  the offline package shows the right typeface without a network.
- Model: the *Automatic* data mode uses the closed loop (also for AUTO segments) only when Set 1 holds the
  controller from the record; with the default values (Gain 1, TI 100) it stays in open loop and shows a warning.
- Project: saving with data and loading again no longer drops the last sample.
- Development: golden cases (`tools/golden.py`, `tests/golden`) – results on a fixed data set checked in CI.
- Model (web and desktop): **combined identification** – with per-input segments, each MV segment can be set to
  *Manual* (open loop) or *AUTO* (closed loop with controller Set 1); one model is fitted to all segments at once
  (manual segments as MV → PV, AUTO segments by a loop simulation). A warning when the AUTO simulation does not
  match the record (Set 1 or the NormPV / NormMV ranges do not match the controller).
- Model (web and desktop): the identification data mode is **automatic** – MAN / AUTO is recognised in the
  record, the share of AUTO in the segment is shown, closed-loop identification is chosen when AUTO prevails; a
  warning with *Narrow to the manual span* / *Identify in closed loop* when an MV → PV model would use AUTO data.
  Plausibility checks: a slow process with almost no dead time (model), loop gain K·Gain > 20 and a proposal more
  than 20× away from Set 1 (tuning).
- Record viewer: Y scale per signal – auto from the view, auto from the whole record or fixed min / max (button in
  the signal list or a click on the Y axis).
- Web, Data tab: **record viewer** – every signal of the file without resampling, in panels with their own Y axes;
  zoom of time and Y independently (wheel, Shift + wheel, over an axis, rectangle / X / Y selection, zoom history),
  oscilloscope cursors (C1 / C2 with Δt, values, Δ, Δ/Δt, min / max / mean / σ; horizontal H1 / H2), a table of the
  view synchronised with the cursor, CSV of the view or between the cursors, overview strip; the layout is saved
  with the project. Long records are sent to the browser once as binary data.
- Record viewer: **analysis** – events found in the record and marked in the chart (MV / SP / disturbance steps,
  state changes, MV at a limit, unchanged signal, data gaps; jump to previous / next), **step response** between the
  cursors (K, θ, T, rise, overshoot, settling; integrating gain), **correlation with lag** of the PV with every
  signal, **XY plot** with regression, **compare spans** over each other, and **calculated signals** from a safe
  formula language (filter, moving average, derivative, integral, delay…).

## 3.3.0 beta – new web look, per-input identification segments, disturbances like the MV

**Beta:** for testing; please report problems.

- Web: new look per the design (header with tabs, settings panel on the right, cards, tables, tiles) and desktop
  density; the main area and the panel scroll independently.
- Model (web and desktop): **per-input segments** – the MV and every measured disturbance have their own segments
  (several per input), the model is fitted over all of them together; data exclusion by limits, gain per segment,
  cross-validation.
- Disturbance transfers are fitted **like the MV**: 0th order, 1st order, 2nd order, integrating, integrating + 1st
  order; choose "Like MV", "Auto – best fit" or a structure; after identification pick the structure by FIT.
- More robust minimum search in identification (extra starts across the whole range, gains solved by regression);
  a disturbance that does not change in the data gets zero effect instead of arbitrary parameters.
- Model on the **whole record** (toggle at the PV chart) – a check outside the segments, the model re-anchors to data.
- FIT values agree everywhere and use the current segments; after a PV or MV change the old model is not used.
- Web: one trend chart for Data, Model and Diagnostics (segment handles, double-click pulls a limit, drag a whole
  segment), faster reruns (only the open tab and sub-tab are computed), busy indicator; chart time without a time
  zone shift.
- Web: faster Tuning (lighter simulation, cached method comparison), CSV downloads prepared on click; autosave and
  auto-found segments removed (auto-found segments also from the desktop; the desktop keeps its autosave).
- Project validation on load (invalid entries skipped), lower memory use, browser UI test in CI.

Earlier unreleased changes:

- Desktop: PySide6 limited to < 6.12 – 6.12.0 aborts Python when the application closes (refcount bug in shiboken6,
  "Fatal Python error: bool_dealloc").
- Web charts and report: values with a large magnitude and small changes (e.g. pressure 101 325 Pa ± 0.5) were
  rounded to whole numbers in the chart; the chart precision now follows the span of the curve. Identification and
  tuning always used the full precision.
- APC › Feedforward: **Recalculate from the model** sets the gain, lead, lag and delay back to the design from the
  model after manual edits (FF on/off and dynamics stay); the design values are shown under each disturbance.
- APC: every technique has **Restore defaults** for its settings – cascade (inner model, inner range, inner and
  outer tuning), decoupling, override, Smith predictor (τc, manual controller, model error), gain scheduling (incl.
  error-ratio), split range, VPC and ratio control (also the models of the second actuator / air). The button is
  active only after manual edits.
- Report: the model chart shows the measured disturbances (DV) in their own row, and every loop has **APC in use** –
  feedforward switched on in set 2 with the FFwd values (gain in MV units, static / dynamic, lead, lag, delay), or a
  note that set 2 is a plain PIDConL. The summary table has an APC column.
- Data: WinCC trend exports (UTF-16, `;`, pairs `X Time` / `X ValueY`) load; empty columns (unused trend curves)
  are skipped and the signals are named after the curve (`PV_Out`, not `PV_Out ValueY`). Loading long records is
  faster (time format detected on a sample, fast CSV parser when the separator is clear).
- Web: long records (e.g. 24 h at 1 s) no longer make every interaction take 15+ s – the automatically found
  segments are drawn into the chart at once (at most 40 shaded); charts thin out curves with gaps too.
- Controller range (NormPV / NormMV) typed in the PIDConL block is kept, also 0–100 with data outside it (e.g. to
  compare with the block in the PLC); before, an untouched-looking 0–100 was replaced by the guess from the data.
  Data a hair outside 0–100 (MV −0.004 %) no longer turn the guess into −10–100.
- Automatically found segments: without a model a segment now continues until PV has clearly responded to the step
  (2.5× the time to the response); with a long dead time it used to end before PV moved. The warning "T1 longer than
  the segment" also points to segments dominated by disturbances and control in AUTO.
- Data quality: MV saturated at a limit in historian data (0.00 … 0.2 %, not exactly 0) is counted as MV at the
  limit, so a segment with a long saturation gets the warning.
- APC › Smith predictor: **Based on** line (model and its parameters, PIDConL ranges, operating point, SampleTime),
  a table of the general predictor values (model without dead time, θ, operating point and offset, controller –
  usable in any system, not only the PCS 7 template) with the formulas, and a choice of the controller design
  method: SIMC (τc), Lambda / IMC (λ), robust optimisation (smallest IAE over the nominal model and models with
  dead-time and gain errors) or manual Gain / TI / TD. Default SIMC τc = θ/2 instead of θ (with the predictor the
  controller can be faster than a normal PID).
- Tuning: the KPI table shows the response to the SP change – time until PV covers 90 % of the change, overshoot
  and settling time (±5 %), with durations in s / min / h.
- Charts (web and desktop): the time axis is shown in s, min or h – automatically by the visible span or fixed
  (Settings › Time in charts on the web, the selector in the chart toolbar in the desktop app), with round tick
  steps also after zooming. Every chart has measuring cursors (web: the **Measure** button in the chart's top
  left corner): two draggable lines with t₁, t₂, Δt in readable units and the change of each curve.
- Tuning: simulation length in s / min / h in the desktop app too (as on the web); until the unit is chosen it
  follows the length (seconds for fast processes, min / h for slow ones).

## 3.2.1 beta – faster desktop start, set 1 check for closed-loop identification

**Beta:** for testing; please report problems.

- Closed-loop identification (loop in AUTO, web and desktop): warning when set 1 does not match the controller in
  the record (the loop simulated with the model and set 1 fits PV < 50 % or is unstable), and the button
  **Estimate set 1 from the record** (PI controller from the MV moves against the error, least squares).
- Desktop starts faster: SciPy and Plotly are loaded only when first needed, and a splash screen with the icon
  appears at once.
- Desktop charts: the cursor readout no longer resizes the charts (e.g. in the frequency analysis).

## 3.2.0 beta 1 – Windows application (installer), UI feedback, data loading

**Beta:** first build of the Windows installer and the separate web offline package – please report problems.

- Data: files whose time is not recognised (or does not change) open with one row = one sample; the sample period
  per row is set under File layout and time (s, ms, min, h). Times with month names (Aug-04-07 20:47:20) are
  recognised; CSV exports with whole lines in quotes (IP.21 via Excel) are unwrapped; empty rows are skipped.
- Desktop starts about twice as fast (APC panels are created on first use; the offline package ships bytecode).
- Desktop charts: text buttons (Full range, Cursor, Measure, PNG, CSV, Copy, Window); Full range shows the whole
  record at once; zoom and pan in time only with the y axis following the visible data; double-click = full range.
- Model (desktop and web): one chart set – record with the segment, model, residuals and measured disturbances;
  editable parameters one per row.
- Tuning: the PIDConL block is section 1 and NormPV / NormMV are estimated from the data while still at the
  0–100 default; the scenario with the current sets is shown immediately; the default suggestion is optimisation,
  PI, IAE + overshoot limit, set-point step and disturbance.
- Side panel sections start collapsed; feedforward parameters one per row.
- Data: statistics of the loop signals (min, max, mean, σ) in the side panel (desktop and web).
- Desktop: the mouse wheel no longer changes number fields and drop-down lists (the panel scrolls instead).
- Loop overview: a list of loops with the selected loop's settings one per row (instead of a wide table) on the web
  and in the desktop; loops are found also with suffixes after the role (".PV IP_ANALOGMAP") and, without tags,
  one loop is proposed from the column roles (CV / MV / SP); loop names keep the original tag spelling.
- Desktop: switching to APC no longer freezes the window – simulations of very slow processes are limited to a
  bounded number of steps (feedforward, gain scheduling, cascade, split range, VPC, ratio and the report).
- Live simulation (desktop and web): in AUTO the MV field is greyed out and shows the live MV, in MAN the SP field
  is greyed out; switching to MAN keeps the current MV (bumpless).
- Windows: the desktop application is a classic Windows application with its own icon – installer
  `PID-Tools-<version>-setup.exe` (current user, no admin rights, Start menu, uninstall in Settings) and portable
  ZIP with `PID Tools.exe`; the web app has its own offline package (`PID-Tools-<version>-web-win64-offline.zip`,
  with the OPC UA source). Application icon in the desktop window and the browser tab.
- Tuning: explanation of where SP, process input and PV (output) events act, in the scenario and the event editor.
- Live simulation pauses when another tab (or browser tab) is shown or the window is minimised.
- Several loops (web and desktop): a new loop gets its own name (Loop n) and opens on the Data tab to choose its
  signals; the loop can be renamed directly (web: ⋮ menu next to the loop switch, desktop: Rename loop).
- Desktop tuning: editing set 1 / 2 updates the scenario chart at once; TI and TD cannot be negative.
- Desktop diagnostics: nonlinearity chart (local gain vs. MV), verdict and a link to gain scheduling, as on the web.

## 3.1.0 – frequency analysis, loop overview, OPC UA, APC extensions

**Development**
- Offline package for Windows contains the desktop application (`PID-Tools-desktop.bat`, PySide6-Essentials).
- Fix: the gain sign options in the Model tab showed the gain-scheduling button text.
- Desktop application (preview, `python -m pidtools.desktop`, PySide6 + pyqtgraph): Data, Model, Tuning with the
  scenario and method comparison, model validation and uncertainty, live simulation, APC (cascade, feedforward,
  decoupling, override, Smith predictor, gain scheduling by PV and ER), operating diagnostics, several loops,
  projects interchangeable with the web app, tuning protocol export, help window with tab guides (content shared
  with the web app), autosave with restore on the next start, clickable APC recommendations.
- APC structure checklists computed in the shared layer – identical on the web and in the desktop.
- Desktop layout: every tab has the largest possible area for charts and data on the left and a settings panel
  on the right with collapsible sections (state and panel width are remembered); compact number fields.
- Desktop tuning: scenario first (default setpoint step; load or output disturbance, measured disturbance step,
  replay of measured disturbances, custom events), then the suggestion; nothing is computed until **Calculate (F5)**,
  changes mark the result as out of date; the suggestion is shown as a third curve before it is written to a set;
  the optimisation targets the scenario by default; tuning history with return to a set (saved in the project).
- Desktop charts: cursor with the values of all curves, two measuring cursors (Δt, ΔY), full range, PNG / CSV
  export, copy to clipboard, separate window (second monitor), hiding curves via the legend.
- Desktop: recent files, drag and drop of data and project files, Ctrl+1…7 tab shortcuts, remembered window size,
  keyboard shortcut overview in Help.
- Frequency analysis (Bode, Nyquist with the Ms circle, |S| and |T|, bandwidth) of set 1, set 2 and the suggestion –
  web and desktop.
- Closed-loop identification from data with the loop in AUTO (SP changes): indirect method simulating the whole
  loop with the controller from the record; the open-loop model is shown for comparison.
- Loop overview (tab 7): several loops from one file, ranking by problems, common oscillations and their source,
  opening a loop as a project loop.
- APC: split range, valve position control, ratio with cross-limiting, N×N interaction (RGA, Niederlinski index,
  recommended pairing).
- OPC UA (read only): browsing, history and live recording in the desktop; OPC UA data source in the local web.
- Web interface in the desktop layout: charts on the left, settings in collapsible sections on the right on every
  tab; tuning with scenario presets and Calculate; Model, Data with diagnostics, APC, live simulation and project.
- Application layer `pidtools/app` shared by all frontends (workflow, project format, protocol) – preparation for a
  desktop version for engineering stations; the web app is unchanged.
- APC page split into one module per structure.
- Deployment readiness: CI workflow with lint and tests on every push, user-supplied names escaped in HTML
  output, no Session State warnings in the web, the demo preselects its measured disturbance.

## 3.0.0 – first release for sharing within a team

**Data**
- Preview of loaded data, a time column per variable, long format (tag, time, value), time in ISO, Czech, US and
  European formats, PV / MV / SP role guessing from tag names.
- CSV encodings: UTF-8, UTF-16 (WinCC, Excel "Unicode text") and windows-1250; support for older `.xls` files.
- Safe switching between demo, file and project (settings are not reset, a model belongs to its data, the uploaded
  file is remembered).
- Controller range NormPV / NormMV moved to the PIDConL block in Tuning; warnings when the data lie outside the range
  or it is still the default 0–100; a range change only rescales the model.

**Tuning and simulation**
- Live simulation directly in the browser: smooth, comparison of sets, various disturbance shapes, noise and filter,
  process change, indicators, events, CSV / PNG export.
- "Set 2 without feedforward" comparison in the scenario; ConZone control zone in the PIDConL simulation.

**APC**
- Cascade, feedforward (moved from Tuning; gain in MV units for FFwd, simulation without / static / dynamic), 2×2
  decoupling (RGA, decouplers), override with external reset, Smith predictor (values for the SmithPredictorControl
  template), gain scheduling by PV and by control error.
- Structure recommendations from the models and couplings between loops, guides with implementation using APL
  templates.

**Project and protocol**
- Several loops in one project, one-click project save, autosave in the browser.
- Tuning protocol (HTML → PDF) for all loops: what to set in PCS 7, robustness, expected response, APC, sign-off.

**User interface and documentation**
- Native light / dark theme, guides in all tabs (collapsed by default), updated help with glossary and an *About*
  section (version, disclaimer, data handling).
- Documentation in `docs/` (user guide, methods, implementation in PCS 7, deployment; Czech version in `docs/cs`),
  new README.
- Operation: Streamlit telemetry off, developer options hidden, `Dockerfile` for an internal server, fixed
  devcontainer, bounded library versions.

## 2.0.0
- Identification of models with dead time and measured disturbances, PIDConL tuning (SIMC, iSIMC, Lambda, AMIGO,
  averaging, optimization), robustness, scenario simulation, diagnostics, project and report, Czech and English UI.
