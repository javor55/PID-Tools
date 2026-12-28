// Graf záložky Model › Identifikace: prohlížeč záznamu (viewer.js) s vrstvou úseků identifikace (viewer_spans.js)
// a přepínači průběhu modelu (viewer_model.js). Výchozí rozložení: panel 1 = PV + SP + model, panel 2 = MV, pak panel na
// každou poruchu; uživatel může přidat další signály ze záznamu. Rozložení se ukládá do nastavení smyčky „mview“
// (odděleně od „dview“ Trendů). Data: úrovně detailu (api/lod.ts) – mřížka smyčky, průběhy modelu a ostatní signály záznamu
// v jednom grafu, prohlížeč stahuje jen přehled a detail výřezu; úseky a režim úseků přicházejí z API (okno /windows,
// nastavení win_mode) a ven jdou přes onWins.
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useMemo, useRef } from "react";
import { type LodInfo, type LodSigSpec, makeLodApi, sigInfo } from "../api/lod";
import type { components } from "../api/schema";
import type { ViewerData, ViewerSig, ViewerSpans } from "../legacy/viewer.js";
import { runs, timeUnit } from "../lib/series";
import { useUi } from "../store";
import { DIST_STYLE, MV_STYLE, windowFits } from "../tabs/modelConst";
import { toastError } from "./Toasts";
import { clockOf, recordExtras, uniqueNames, useViewerEnv, useViewerMount, viewerTxt } from "./viewerMount";

type ModelState = components["schemas"]["ModelState"];
type WindowsInfo = components["schemas"]["WindowsInfo"];

export interface WinsOut { mode: string; wins: Record<string, [number, number][]>; common: [number, number] }
export interface ModelChartProps {
  ws: components["schemas"]["WorkspaceInfo"] | undefined;
  grid: LodInfo | undefined; curves: LodInfo | undefined;
  raw: LodInfo | undefined;                                // všechny signály záznamu (ostatní lze přidat do grafu)
  windows: WindowsInfo | undefined; model: ModelState | undefined;
  winMode: "common" | "inputs";
  units: { pv: string; mv: string };                       // jednotky PV a MV z nastavení smyčky
  layout: string | null;                                   // uložené rozložení (nastavení „mview“)
  onWins: (w: WinsOut) => Promise<void>;
  onMode: (mode: string) => void;
  onLayout: (layout: string) => void;
}

const CURVES = ["model", "full", "model_mv", "model_dv", "residual"];
const RESERVED = new Set(["pv", "mv", "sp", "valid", ...CURVES]);
const SPAN_TXT = ["mode", "h_mode", "common", "inputs", "zoom_win", "win", "drag_win", "start", "end", "zoom_one", "del", "add"];
const MODEL_TXT = ["m_all", "m_mv", "m_dv", "r_win", "r_full", "resid"];

export function ModelChart({ ws, grid, curves, raw, windows, model, winMode, units, layout, onWins, onMode, onLayout }: ModelChartProps) {
  const { T, texts, dark, pal, col, dec, tunit } = useViewerEnv();
  const box = useRef<HTMLDivElement>(null);

  const wid = useUi((s) => s.wid);
  const qc = useQueryClient();
  // signály grafu: mřížka + průběhy modelu (bez duplicit pv / mv) + ostatní signály záznamu; názvy signálů podle smyčky
  const built = useMemo(() => {
    if (!ws?.has_data || !grid) return null;
    const extra = recordExtras(raw, ws, RESERVED);          // názvy mřížky / modelu nesmí kolidovat
    const merged = {                                          // společná osa: počátek mřížky; ostatní signály záznamu mají časy od téhož počátku
      sigs: [
        ...grid.sigs.map((q) => ({ key: q.id, src: "grid" as const, info: q })),
        ...(curves ? curves.sigs.filter((q) => CURVES.includes(q.id)).map((q) => ({ key: q.id, src: "curves" as const, info: q })) : []),
        ...extra.map((q) => ({ key: q.id, src: "raw" as const, info: q })),
      ],
      tmin: grid.tmin, hash: `${grid.hash}${curves?.hash ?? ""}${extra.length && raw ? raw.hash : ""}`,
      T: Math.max(grid.T, curves?.T ?? 0, extra.length && raw ? raw.T + (raw.tmin - grid.tmin) : 0),
    };
    const uniq = uniqueNames();
    const disp: Record<string, string> = {};
    disp.pv = uniq(ws.pv ?? "PV"); disp.mv = uniq(ws.mv ?? "MV");
    if (ws.sp) disp.sp = uniq(ws.sp);
    (ws.dists ?? []).forEach((d, j) => { disp[`d${j}`] = uniq(d); });
    disp.full = uniq(T("mw_sig_model")); disp.model = uniq(T("mw_sig_model_win"));
    disp.model_mv = uniq(T("mw_sig_mv")); disp.model_dv = uniq(T("mw_sig_dv")); disp.residual = uniq(T("mw_sig_resid"));
    for (const q of extra) disp[q.id] = uniq(q.id);
    const has = (k: string) => merged.sigs.some((s) => s.key === k);
    // „celý model“ je průběh na celém záznamu (full); jen v úsecích (model) je druhá volba; bez full je celým modelem model
    const all = has("full") ? "full" : has("model") ? "model" : null;
    const win = all === "full" && has("model") ? "model" : null;
    return { merged, disp, all, win, has };
  }, [ws, grid, curves, raw, T]);

  // vyloučené části záznamu (maska „valid“ mřížky) jen pro režim úseků podle vstupů: z přehledu signálu, ne z celého záznamu
  const validQ = useQuery({
    queryKey: ["lodvalid", wid, grid?.hash], staleTime: Infinity,
    enabled: !!wid && !!grid && winMode === "inputs" && !!grid.sigs.some((q) => q.id === "valid"),
    queryFn: async () => {
      if (!wid || !grid) return [];
      const api = makeLodApi(qc, wid, [{ name: "valid", src: "grid", apiName: "valid" }], grid.tmin, grid.T, grid.hash, toastError);
      const r = (await api.window(["valid"], 0, grid.T, 2000, "ov")).valid;
      return r ? runs(Array.from(r.v, (x) => (x > 0.5 ? 0 : 1)), r.t) : [];
    },
  });
  const validRuns = validQ.data ?? null;

  const spans = useMemo<ViewerSpans | null>(() => {
    if (!ws?.has_data || !grid || !windows) return null;
    const pvInfo = grid.sigs.find((q) => q.id === "pv");
    if (!pvInfo) return null;
    const Tend = pvInfo.last, Ts = ws.Ts_src ?? 1;
    const sel = model?.results.find((x) => x.code === model.selected);
    const wf = winMode === "inputs" && sel?.method === "win" && curves ? windowFits(windows.wins, sel.window_fits, Ts) : {};
    const ids = ["MV", ...(ws.dists ?? [])];                 // klíče úseků: MV a názvy poruch (jako v API /windows)
    const inputs = ids.map((id, k) => {
      const sty = k === 0 ? MV_STYLE : DIST_STYLE[(k - 1) % 4];
      const w = windows.wins?.[id] ?? [];
      const nm = k === 0 ? ws.mv ?? "MV" : (ws.dists ?? [])[k - 1];
      return { id, sig: "", wins: w, fits: wf[id] ?? [], wcol: sty[0], wtx: sty[1], wbg: sty[2], wbd: sty[3],
        badge: winMode === "inputs" ? T("mw_badge", { k: k + 1, n: w.length }) : null,
        note: winMode === "inputs" ? T("mw_note_in") : null, nm };
    });
    const excl = winMode === "inputs" && validRuns ? validRuns : [];
    return {
      mode: winMode, common: ws.rng ?? [0, Tend], step: Ts, unit: timeUnit(Tend, tunit),
      ccol: MV_STYLE[0], cbd: MV_STYLE[1], ctx: MV_STYLE[1], cbg: MV_STYLE[2],
      inputs: inputs.map(({ nm, ...r }) => ({ ...r, sig: nm })), excl: excl as number[][],
      txt: Object.fromEntries(SPAN_TXT.map((k) => [k, T("mw_" + k)])),
    };
  }, [ws, grid, curves, windows, model, winMode, validRuns, tunit, T]);

  const data = useMemo<Omit<ViewerData, "sig"> | null>(() => {
    if (!built || !spans || !ws || !texts) return null;
    const { merged, disp, all, win } = built;
    if (!wid) return null;
    const ents = merged.sigs.filter((s) => s.key !== "valid" && (disp[s.key] !== undefined));
    const sigs: ViewerSig[] = ents.map((e, k) => {
      const nm = disp[e.key];
      const j = /^d(\d+)$/.exec(e.key)?.[1];
      const base = { name: nm, lod: sigInfo(e.info) };
      if (e.key === "pv") return { ...base, role: "PV", color: pal.pv, unit: units.pv, axis: "pv" };
      if (e.key === "sp") return { ...base, role: "SP", color: pal.sp, unit: units.pv, axis: "pv" };
      if (e.key === "mv") return { ...base, role: "MV", color: pal.mv, unit: units.mv, axis: "mv" };
      if (j !== undefined) return { ...base, role: "DV", color: col(DIST_STYLE[+j % 4][0]), unit: "", axis: null };
      if (!CURVES.includes(e.key)) return { ...base, role: "", color: col(pal.series[k % pal.series.length]), unit: "", axis: null };   // ostatní signál záznamu
      if (e.key === "residual") return { ...base, role: "", color: pal.model, unit: units.pv, axis: null };
      return { ...base, role: "", color: pal.model, unit: units.pv, axis: "pv", dash: "6 4" };
    });
    const specs: LodSigSpec[] = ents.map((e, i) => ({ name: sigs[i].name, src: e.src, apiName: e.info.name, role: sigs[i].role }));
    const nm = (k: string | null) => (k && disp[k] && merged.sigs.some((s) => s.key === k) ? disp[k] : null);
    const ds = (ws.dists ?? []).map((_, j) => disp[`d${j}`]).filter((x) => sigs.some((s) => s.name === x));
    const model_ = all ? {
      pv: disp.pv, all: nm(all) as string, win: nm(win), mv: nm("model_mv"), dv: nm("model_dv"), resid: nm("residual"),
      txt: Object.fromEntries(MODEL_TXT.map((k) => [k, T("mw_" + k)])),
    } : undefined;
    return {
      key: "model_view", view_key: `model|${ws.fname}|${merged.hash}`, sigs, times: [], T: merged.T, decim: 1,
      hash: merged.hash, clock: clockOf(ws, merged.tmin), tunit, dec, dark, txt: viewerTxt(texts),
      fname: ws.fname, layout, b64: null, url: null, spans, model: model_,
      lod: makeLodApi(qc, wid, specs, merged.tmin, merged.T, merged.hash, toastError),
      defaults: { panels: [
        { sigs: [disp.pv, nm("sp"), nm(all)].filter((x): x is string => !!x), h: 230 },
        { sigs: [disp.mv], h: 150 },
        ...ds.map((d) => ({ sigs: [d], h: 130 })),
      ] },
      groups: undefined,
      compact: true,
    };
  }, [built, spans, ws, wid, qc, texts, dec, tunit, dark, pal, col, T, layout, units.pv, units.mv]);

  useViewerMount(box, data, { onLayout, onWins: (w) => onWins(w as WinsOut), onMode });

  return <div ref={box} className={built && spans ? "viewer-host" : "viewer-host is-busy"} data-testid="model-trend" aria-busy={!built || !spans} />;
}
