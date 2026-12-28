# Architecture

PID Tools is split into three layers. The aim is that the same computations and the same workflow can be used
by more than one frontend – today the React web UI over the FastAPI API (also the Tauri desktop window for engineering stations). The former Qt desktop (`pidtools/desktop`) was removed (TICKET-010). The old Streamlit web app was removed from `main` (M28) and lives on in the branch `streamlit`.

The history of the move to one UI over the Python API is in [docs/cs/plan-jednotne-ui.md](cs/plan-jednotne-ui.md) and
[docs/cs/milniky.md](cs/milniky.md) (Czech).

```
frontend   pidtools/api + frontend/ (FastAPI + React; Tauri window in desktop/)
              │
application   pidtools/app  – workflow, project format, report      (no UI framework)
              │
core          pidtools/core – identification, tuning, simulation, APC  (numpy / scipy)
```

## Rules

- `core` knows nothing about the application: it works in % of the controller ranges (NormPV, NormMV), with arrays
  and plain dictionaries.
- `app` holds everything a frontend would otherwise have to re-implement: unit scaling, the PIDConL block
  configuration and parameter sets, identification settings and rescaling, tuning proposals and comparison,
  the scenario, feedforward, the APC structures, the project file and the protocol. Functions take explicit
  arguments (no session state) and return plain data.
- Expensive calls (identification, optimizations, simulations) are passed in as parameters where a frontend wants
  to cache them – e.g. `app.tuning.suggest(..., solvers=...)`, `app.model.identify(..., fn=...)`. The API caches
  results of jobs by input key (`app.jobs`).
- `i18n.T()` has no UI dependency: the API registers a language provider (language of the request), scripts call
  `i18n.set_lang()`.
- `app.report` and `app.plots` use Plotly (the protocol is an HTML file with Plotly charts); the rest of `app`,
  `core` and `i18n` must import without Plotly or Qt (`tests/test_app_layer.py`).
- The project file (`app.project`) is shared – a project saved in one frontend opens in the other.
- `pidtools/api` (FastAPI, `requirements-api.txt`) wraps the workspace for the UI. Locally and for the desktop it
  listens on 127.0.0.1 with a token. `openapi.json` next to it is generated
  (`python -m pidtools.api --openapi pidtools/api/openapi.json`) and checked by a test.
  `api/deploy.py` adds the team mode (env `PIDTOOLS_*`): Cloudflare Access JWT or trusted-header sign-in, per-user
  workspaces and jobs, limits and access / job logs; `Dockerfile.web` packages API + UI (see `docs/deployment.md`).
- `app/domain` (plan v2, E3) is the domain model of a project, without data and without UI: `Project` → `Source[]`
  (file / OPC UA, layout, time zone, time offset, own sampling) · `LoopSpec[]` (tag, description, role → `SourceRef`
  `source › column` for PV, SP, MV, position, DV[], mode; NormPV / NormMV; cascade link) · `TimeGrid` (overlap / union,
  manual period, gap threshold). Everything is a dataclass with `to_dict` / `from_dict` and an explicit `format`
  (`pidtools.project`) and `version`. Registries (`app.registry.Registry`: id, i18n description, parameter schema,
  function, sample for a test) replace `if` chains – the first is the registry of data sources (`domain.registry`:
  CSV, TXT, XLSX, OPC UA, over `app.dataio.read_table`). `domain.timegrid` is the pure common time grid,
  `domain.suggest` proposes loops from tag names (`TIC101.PV`, PCS 7 `…/PV_Out`, DeltaV `…/PV.CV`) and imports a mapping
  from CSV, `domain.trend` decimates and summarises signals for the Trends view, `domain.migrate` is the chain of
  project migrations (v1 → v2 → v3, tests on old sample files).
- `app.workspace.loops.Project` holds the sources (`SourceRT`, `app.workspace.sources`) and the loops. `Workspace` stays
  the façade of the calculations of one loop and is fed through the mapping: a loop whose roles use one source gets
  that source's table directly (results identical to the single-file flow), a loop that uses several sources gets a
  table merged on the common grid (time zone and offset applied, overlap, period, gaps as NaN); the calculations do
  not change. Project file version 3 = the loop records of version 2 plus `format`, `sources` (with the data used by
  loops as `sources[i].data`, SHA-256 in `data_ref`), `time_grid` and a `spec` per loop; version 1 and 2 files open
  through the migrations. A `.pidproj` written now is not read with data by the old Streamlit app in branch `streamlit` (no top-level `data`).
- The API serves every route under `/api/v1` only (paths without the prefix were removed in 4.0 beta 5). Routes of the
  sources and loops: `/sources`,
  `/time-grid`, `/loops/{i}/mapping`, `/loops/mappings`, `/loops/suggest`, `/loops/import`, `/signals/trend`
  (min / max decimation, statistics, cursor values). Signals of the sources are addressed `source:column`.
- `pidtools/api/sidecar.py` runs the API as a standalone program for the Tauri window (`--port 0 --token --parent-pid`,
  one `PIDTOOLS_READY {json}` line on stdout, exits with its parent, `--smoke` self-test). `tools/build_sidecar.py`
  packs it with PyInstaller (onedir, no Qt, named `pidtools-api-<target triple>`); CI: `sidecar.yml`.
- `desktop/` (Tauri 2, Rust) is the desktop window (`desktop/README.md`). It spawns the sidecar from a bundled resource
  folder (`--port 0 --token <random> --parent-pid`), waits for the READY line and navigates the window to
  `http://127.0.0.1:<port>/#token=…`, so the UI comes from the sidecar and the window has no Tauri IPC. One instance;
  `.pidproj` is associated and a double-click hands the file to the sidecar (`PUT /pending-open`), from which the UI opens it
  (older `.json` projects still open). `pidtools-desktop --smoke` is the headless self-test; CI:
  `desktop.yml` (NSIS installer, not code-signed).
- `frontend/` (React + TypeScript, Vite) is the only UI over the API. `npm run build` writes it to
  `pidtools/api/ui`, which the API serves at `/`. Types come from `openapi.json`, and CI builds and tests it.
  See `frontend/README.md`.
- Long computations for the API run as jobs (`app.jobs`): one process per job (a job made of independent parts, such as the
  models of an identification, takes more processes while some are free – `parts`, `max_procs`), progress, cancel, timeout and a
  result cache by input key.
- Golden cases (`tools/golden.py`, `tests/golden/`, checked by `tests/test_golden.py`) hold the results of the
  whole workflow on a fixed data set. A deliberate change of results is regenerated with
  `python tools/golden.py --update` and explained in the PR.

## Web frontend (`pidtools/api`, `frontend/`)

The React UI (`frontend/`, Vite) talks to the FastAPI API (`pidtools/api`, `/api/v1`); `npm run build` writes it to
`pidtools/api/ui`, which the API serves. The plain browser JS of the frontend lives in `frontend/src/legacy`
(record viewer, trend, live simulation `live_engine.js` = port of `core/simulation.py`, controller engine
`ctrl_engine.js`; checked by `tests/test_live_js.py`, `test_viewer_js.py`, `test_ctrl_engine_js.py`) and is imported
by the React components (`pidtools/ui` no longer exists).

Shared modules of the application layer: `app.frequency` (Bode, Nyquist, sensitivity), `app.closedloop`
(identification with the loop in AUTO), `app.audit` (loop overview), `app.apc.splitrange`, `app.apc.vpc`,
`app.apc.ratio`, `app.apc.rgan` and `app.opc` (OPC UA, read only; dependency `asyncua` in
`requirements-api.txt`).

## Application state (`pidtools.app.workspace`)

The state lives in the application layer, **`pidtools.app.workspace`**:
- `Workspace` holds one loop: data, columns, ranges, identification segment, models, PIDConL block, parameter sets,
  scenario and diagnostics.
- Its settings are a `settings` dictionary with the same keys as the web app, so projects are interchangeable.
- It is split by area into mixins: `data`, `ident`, `tuning`, `analysis` and `project`.
- `workspace.loops.Project` holds the loops of a project over one data file.

Both have no UI dependency. They are used by the API (`pidtools/api`) and by the golden cases; long computations
run as jobs (`app/jobs.py`).

## Deployment

The web is one container (`Dockerfile.web`: Node builds the UI, Python 3.11 runs `pidtools.api`), see `docs/deployment.md`. The Tauri desktop (`desktop/`) packs the API as a PyInstaller sidecar (`tools/build_sidecar.py`). 
