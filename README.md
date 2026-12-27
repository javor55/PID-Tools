# PID Tools

**Process identification from plant data and tuning of the PIDConL controller (SIMATIC PCS 7 APL) – including
advanced process control (APC) structures.**

A web application (FastAPI + React) and a desktop application for process and automation engineers. From a historian or PCS 7 export it identifies a process
model, proposes controller parameters, shows their robustness and expected behaviour, and creates a tuning protocol
stating exactly what to set in PCS 7. The methods apply to industrial PID controllers in general; terminology,
controller structure and implementation steps follow the **PIDConL** block and the templates of the **APL** library.

- **UI:** FastAPI API + React web UI (`python -m pidtools.api`, container `Dockerfile.web`) and a Tauri desktop window;
  the old Streamlit web app was removed from `main` and lives on in the branch **`streamlit`**
  (public instance <https://pidtools.streamlit.app/>, deployed from that branch – it cannot open project v3 with data)
- **Documentation:** [User guide](docs/user-guide.md) · [Methods](docs/methods.md) ·
  [Implementation in PCS 7](docs/pcs7.md) · [Deployment](docs/deployment.md)
  ([step by step, Czech](docs/cs/navod-nasazeni.md)) · [Changelog](CHANGELOG.md)
- The user interface is in **English and Czech** (Settings › Language). Czech documentation: [docs/cs](docs/cs/README.md).

---

## What it is for

| Task | What the app does |
|---|---|
| **Retuning a loop** | identifies a model from a step test or operating data, proposes PI/PID and compares it with the current settings (robustness and simulation) |
| **Loop oscillates / is sluggish** | operating diagnostics: loop performance, oscillation, valve stiction, nonlinearity – shows whether retuning helps or the problem is elsewhere |
| **APC design** | cascade, feedforward, 2×2 decoupling, override, Smith predictor, gain scheduling – with guidance on *when to use* and values for the APL templates |
| **Documenting the change** | tuning protocol (HTML → PDF): original and new parameters, robustness, expected response, models, sign-off |

## Main features

- **Data** – CSV / Excel from a historian or PCS 7: common time column, a time column per variable, or long format
  (tag, time, value); time as a number or a date in ISO, Czech, US or European format; UTF-8, UTF-16 and
  windows-1250 encodings. PV / MV / SP are pre-filled from tag names. Data-quality check (historian compression,
  number and size of steps, noise) and automatic search for segments suitable for identification. **OPC UA**
  (read only, local / desktop version): browse the server, read the history of chosen tags or record live values.
- **Identification** – zero-, first-, second-order and integrating models, all with dead time and with models of
  measured disturbances; suppression of unmeasured disturbances, forced gain sign, valve stiction estimation, fixing
  of known parameters, model uncertainty (bootstrap), validation on another segment and detailed evaluation
  (FIT, residuals). **Closed-loop identification** from normal operation with the loop in AUTO (SP changes,
  indirect method with the controller from the record).
- **PIDConL tuning** – SIMC, iSIMC, Lambda, AMIGO, averaging level control and numerical optimization (MIGO, IAE,
  ISE, ITAE, overshoot limit, the whole scenario), always with a robustness constraint (Ms). Block configuration as
  in PCS 7 (NormPV/NormMV, SampleTime, DiffGain, PropFacSP, D on feedback, deadband, MV limits and rate, PV filter, SP ramp).
  Two parameter sets (current / new), comparison of all methods, scenario simulation with valve, stiction and noise
  (scenario first – setpoint step, load or output disturbance, measured disturbances, custom events – the suggestion
  is calculated on request and shown next to both sets), **frequency analysis** (Bode, Nyquist with the Ms circle,
  sensitivity |S| and |T|, bandwidth) and a tuning history.
- **Live simulation** in the browser – smooth, instant response to SP, manual MV, disturbances and noise, up to 200×
  speed.
- **APC** – cascade, feedforward (static and lead-lag), 2×2 decoupling (RGA, decouplers), override (MIN/MAX
  selector with external reset), Smith predictor, gain scheduling by PV or by control error, **split range**
  (balanced breakpoint), **valve position control** (small and large actuator), **ratio with cross-limiting**
  (fuel / air) and **N×N interaction** (RGA, Niederlinski index, pairing); each with a guide, a simulation of the
  benefit and values for the implementation.
- **Loop overview** – many loops from one file: mark PV / MV / SP of each loop (proposed from the tag names), the
  loops are ranked by their problems (oscillation, stiction, saturation, Harris index, valve wear, manual mode) and
  common oscillations are grouped with their likely source.
- **Several loops in one project** (e.g. the inner and outer loop of a cascade from one export).
- **Project file** (JSON) with models, tuning and optionally data.
- **Tuning protocol** (HTML, print to PDF) for all loops of the project.
- **A guide in every tab** – purpose, procedure, which method to choose when, practical tips and a checklist based
  on the state of your project.

## Quick start

### Web UI (FastAPI + React)
```bash
pip install -r requirements-api.txt
npm --prefix frontend ci && npm --prefix frontend run build      # writes pidtools/api/ui
python -m pidtools.api                                           # prints: token <random>
```
Open `http://127.0.0.1:8765/#token=<token>`. You need Python 3.11 and Node.js 22.12 or newer.
Or as one container: `docker build -f Dockerfile.web -t pid-tools-web .` (see [docs/deployment.md](docs/deployment.md)).
In the app choose **Demo** on the Start screen and go through the tabs – each has its own guide.

### Windows application and offline PC (USB)
From Releases / Actions artifacts: **`PID-Tools-<version>-setup.exe`** installs the desktop application for the current
user (Start menu, no admin rights); `-setup-offline.exe` embeds WebView2 for closed networks, `-x64.msi` is for administrators
– no internet needed (the Tauri desktop with the bundled API is built by `desktop.yml` / `release.yml`). See [docs/deployment.md](docs/deployment.md#offline-pc-usb).

The desktop application is the Tauri window around the same API (`desktop/`, installer from the section above);
there is no other desktop frontend (the former Qt application was removed). It offers the same features as the web UI:
Data, Model (validation, uncertainty), Tuning (method comparison, scenario simulation), live simulation, APC (cascade,
feedforward, decoupling, override, Smith predictor, gain scheduling by PV and by control error), operating
diagnostics, several loops in one project, projects (the same project files as the web app) and the tuning protocol.

Running on an internal server, the team web and updates: [docs/deployment.md](docs/deployment.md).

## Workflow in brief

1. **Data** – upload an export, check the PV / MV / SP columns (and measured disturbances, if any) and select
   a segment with clear MV changes (step test in manual) or SP changes (in auto).
2. **Model** – run the identification, pick a model with a good fit, check the residuals and validate it on
   another segment.
3. **Tuning** – configure the PIDConL block as in PCS 7 (above all the **range NormPV / NormMV**), enter the current
   faceplate parameters into Set 1, choose a method and take the new proposal into Set 2. Compare Ms and the
   simulation.
4. **APC** – look at the recommendations; advanced structures are optional.
5. **Live simulation** – try both sets interactively.
6. **Project & report** – save the project and create the tuning protocol.

In detail: [User guide](docs/user-guide.md).

## Methods in brief

**Models** (all with dead time θ): zero order (K), first order (K, T1 – FOPDT), second order (K, T1, T2 – SOPDT),
integrating (Ki) and integrating with first order (Ki, T1). Chosen by fit and by whether the process settles.

| Tuning method | When to use it |
|---|---|
| **SIMC** | universal default; one parameter τc (default = θ, larger = slower and more robust) |
| **iSIMC** | self-regulating process with significant dead time, where SIMC is needlessly cautious |
| **Lambda (IMC)** | calm response without overshoot, interacting loops; rejects disturbances more slowly |
| **AMIGO** | safe first setting without a tuning parameter (Ms ≈ 1.4); uncertain or time-varying process |
| **Averaging** | surge tanks – smooth outflow, the level may vary within limits |
| **Optimization** | a validated model and the aim to get the most out of it; MIGO (fastest disturbance rejection at given robustness), IAE / ISE / ITAE, overshoot limit, or directly your scenario |

**Robustness:** Ms (maximum sensitivity) 1.4 very robust, 1.6 usual, 2.0 borderline; plus gain margin (GM), phase
margin (PM) and MV noise.

| APC structure | When to use it |
|---|---|
| **Cascade** | the disturbance passes through a faster measurable variable (flow, pressure); valve stiction or nonlinearity |
| **Feedforward** | a measured disturbance with a strong effect on PV; tune the controller as usual, feedforward afterwards |
| **2×2 decoupling** | two loops affect each other (RGA far from 1) |
| **Override** | one valve, a main task plus a limit on another variable (pressure, temperature, load) |
| **Smith predictor** | dead time dominates (θ/(θ+T) ≳ 0.5) and is constant |
| **Gain scheduling** | nonlinear process over a wide range (by PV) or a faster return from large deviations (by ER) |

All methods, criteria and indicators explained: [docs/methods.md](docs/methods.md).

## Data and security

- Uploaded data are processed on the server running the app and are not sent to any external service.
- Unsaved work is kept as a **recovery copy** (project incl. data) in the user data folder of the PC or team server; in
  public mode nothing is written to disk. Save your work as a project file (`.pidproj`).
- OPC UA access is **read only** – the application never writes to the server.
- The public Streamlit instance (branch `streamlit`) runs on Streamlit Community Cloud. If you may not upload plant data
  to a third-party server, run the app **locally or on an internal server** ([docs/deployment.md](docs/deployment.md)).

## Disclaimer

The results are **proposals derived from a model**, which is always only an approximation of the process. Review the
parameters before deployment, introduce changes gradually and verify them on the plant according to your site rules.
The user is responsible for deployment. Parameter names of APL blocks may differ between library versions – check
them in the documentation of your version.

## License

[MIT](LICENSE) – free to use, modify and share, provided the copyright notice is kept. The software is provided
without any warranty.

## For developers

```bash
pip install -r requirements-api.txt -r requirements-dev.txt
python -m pytest                                          # everything (~25 min, incl. browser tests)
python -m pytest tests/test_core.py tests/test_basic.py   # computation core only (fast)
```

```
pidtools/
  core/                    computations – numpy/scipy only
    models.py              model structures, response simulation, prediction
    identification.py      model fitting, stiction, unmeasured disturbances, evaluation, uncertainty, range rescaling
    tuning.py              tuning rules and optimizations
    robustness.py          frequency analysis (stability, Ms, GM, PM), MV noise
    simulation.py          PIDConL / valve / process step by step (batch, cascade, live)
    apc.py                 decoupling (RGA), override, Smith predictor, feedforward design
    gainsched.py           gain scheduling (GainSched block), control zone
    diagnostics.py         loop performance, oscillation, stiction, data quality, segments, nonlinearity
    demo.py, util.py
  app/                     application layer – workflow shared by all frontends, no UI framework
    dataio.py guess.py     data loading, time parsing, resampling, PV/MV/SP role guessing
    dataset.py             table layouts (common time, time per variable, long format) → common time grid
    loop.py                NormPV/NormMV scaling, PIDConL block configuration, parameter sets
    model.py               identification settings, rescaling, edits, evaluation, validation, uncertainty
    tuning.py              methods, proposals (rules and optimizations), comparison, robustness of sets
    scenario.py            scenario events → signals, automatic length, plant, indicators
    feedforward.py         feedforward defaults and simulation parameters
    apc/                   one module per structure: recommend, cascade, feedforward, decouple, override,
                           smith, gainsched
    project.py             project file format (JSON)
    report.py plots.py     tuning protocol (HTML) and Plotly figure helpers
    workspace/             one loop without UI (data, identification, tuning, diagnostics, project) and loops.py
  i18n/                    texts: cs.json, en.json, T() – the frontend sets the language
  api/                     FastAPI API (/api/v1) serving the built React UI (api/ui); sidecar of the desktop
frontend/                  React + TypeScript web UI (Vite); desktop/ – Tauri window around the API sidecar
  src/legacy/              plain JS/CSS modules (record viewer, trend, live simulation, controller engine)
tests/                     pytest: core, app layer, API, frontend (Playwright), data loading, loops, APC
tools/                     builds (build_sidecar.py), golden cases
docs/                      user documentation (English; Czech in docs/cs), architecture.md
```

Layers: `core` ← `app` ← frontend (`api` + React `frontend/`). `core`,
`app` (except the Plotly-based `report.py` and `plots.py`) and `i18n` must not import Plotly or any UI framework – a test
checks it. See [docs/architecture.md](docs/architecture.md).

Inside the core all process quantities are in % of the controller ranges (NormPV, NormMV), so the process gain and
the controller Gain are dimensionless as in PIDConL. Data and results are shown to the user in real units.
Code comments are in Czech.
