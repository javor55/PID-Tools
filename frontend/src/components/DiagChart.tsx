// Graf záložky Diagnostika: prohlížeč záznamu (viewer.js) s vrstvou úseků v režimu „ab“ (viewer_spans.js) – úsek A a volitelně
// B pro srovnání. Výchozí rozložení: panel 1 = PV + SP, panel 2 = MV; ostatní signály záznamu (včetně poruch) lze přidat
// ze seznamu. Rozložení se ukládá do nastavení smyčky „diagview“ (odděleně od „dview“ Trendů a „mview“ Modelu). Data:
// úrovně detailu (api/lod.ts) – mřížka smyčky a ostatní signály záznamu v jednom grafu, prohlížeč stahuje jen přehled a detail
// výřezu; úseky ven jdou přes onWins.
import { useQueryClient } from "@tanstack/react-query";
import { useMemo, useRef } from "react";
import { type LodInfo, type LodSigSpec, makeLodApi, sigInfo } from "../api/lod";
import type { components } from "../api/schema";
import type { ViewerData, ViewerSig, ViewerSpans } from "../legacy/viewer.js";
import { readable } from "../lib/palette";
import { timeUnit } from "../lib/series";
import { type DiagWin, useUi } from "../store";
import { QueryState } from "./QueryState";
import { toastError } from "./Toasts";
import { Help } from "./Ui";
import { clockOf, recordExtras, uniqueNames, useGridInfo, useRawInfo, useViewerEnv, useViewerMount, viewerTxt } from "./viewerMount";

type Ws = components["schemas"]["WorkspaceInfo"];

export interface DiagWinsOut { mode: string; ab?: { a: [number, number]; b: [number, number] | null } }
export interface DiagChartProps {
  ws: Ws | undefined; win: DiagWin;
  units: { pv: string; mv: string };                       // jednotky PV a MV z nastavení smyčky
  layout: string | null;                                   // uložené rozložení (nastavení „diagview“)
  onWins: (a: [number, number], b: [number, number] | null) => void;
  onLayout: (layout: string) => void;
}

const SPAN_TXT = ["zoom_win", "drag_win", "start", "end", "zoom_one"];
const RESERVED = new Set(["pv", "mv", "sp", "valid"]);

function Chart({ ws, win, grid, raw, units, layout, onWins, onLayout }: DiagChartProps & { ws: Ws; grid: LodInfo; raw: LodInfo | undefined }) {
  const { T, texts, dark, pal, col, dec, tunit } = useViewerEnv();
  const box = useRef<HTMLDivElement>(null);
  const wid = useUi((s) => s.wid);
  const qc = useQueryClient();

  const data = useMemo<Omit<ViewerData, "sig"> | null>(() => {
    const pv = grid.sigs.find((q) => q.id === "pv");
    if (!texts || !wid || !pv || !grid.sigs.some((q) => q.id === "mv")) return null;
    const extra = recordExtras(raw, ws, RESERVED);
    const merged = {                                          // společná osa: počátek mřížky; ostatní signály záznamu mají časy od téhož počátku
      ents: [...grid.sigs.map((q) => ({ key: q.id, src: "grid" as const, info: q })), ...extra.map((q) => ({ key: q.id, src: "raw" as const, info: q }))],
      tmin: grid.tmin, hash: `${grid.hash}${extra.length && raw ? raw.hash : ""}`,
      T: Math.max(grid.T, extra.length && raw ? raw.T + (raw.tmin - grid.tmin) : 0),
    };
    const uniq = uniqueNames();
    const disp: Record<string, string> = { pv: uniq(ws.pv ?? "PV"), mv: uniq(ws.mv ?? "MV") };
    if (ws.sp) disp.sp = uniq(ws.sp);
    (ws.dists ?? []).forEach((d, j) => { disp[`d${j}`] = uniq(d); });
    for (const q of extra) disp[q.id] = uniq(q.id);
    const ents = merged.ents.filter((e) => disp[e.key] !== undefined);
    const sigs: ViewerSig[] = ents.map((e, k) => {
      const base = { name: disp[e.key], lod: sigInfo(e.info) };
      if (e.key === "pv") return { ...base, role: "PV", color: pal.pv, unit: units.pv, axis: "pv" };
      if (e.key === "sp") return { ...base, role: "SP", color: pal.sp, unit: units.pv, axis: "pv" };
      if (e.key === "mv") return { ...base, role: "MV", color: pal.mv, unit: units.mv, axis: "mv" };
      if (/^d\d+$/.test(e.key)) return { ...base, role: "DV", color: col(pal.dist[+e.key.slice(1) % pal.dist.length]), unit: "", axis: null };
      return { ...base, role: "", color: col(pal.series[k % pal.series.length]), unit: "", axis: null };   // ostatní signál záznamu
    });
    const specs: LodSigSpec[] = ents.map((e, i) => ({ name: sigs[i].name, src: e.src, apiName: e.info.name, role: sigs[i].role }));
    const Tend = pv.last;
    const tx = (c: string) => readable(c, pal.card, 4.5);     // text štítků úseků: kontrast ≥ 4,5 : 1 proti pozadí štítku
    const spans: ViewerSpans = {
      mode: "ab", step: ws.Ts_src ?? 1, unit: timeUnit(Tend, tunit), inputs: [], excl: [],
      ab: { a: win.a, b: win.cmp ? win.b : null, ca: pal.segA, cb: pal.segB, ta: tx(pal.segA), tb: tx(pal.segB), bg: pal.card,
        la: T("seg_a"), lb: T("seg_b") },
      txt: Object.fromEntries(SPAN_TXT.map((k) => [k, T("mw_" + k)])),
    };
    return {
      key: "diag_view", view_key: `diag|${ws.fname}|${merged.hash}`, sigs, times: [], T: merged.T, decim: 1,
      hash: merged.hash, clock: clockOf(ws, merged.tmin), tunit, dec, dark, txt: viewerTxt(texts),
      fname: ws.fname, layout, b64: null, url: null, spans, compact: true,
      lod: makeLodApi(qc, wid, specs, merged.tmin, merged.T, merged.hash, toastError),
      defaults: { panels: [
        { sigs: [disp.pv, ws.sp ? disp.sp : null].filter((x): x is string => !!x), h: 230 },
        { sigs: [disp.mv], h: 150 },
      ] },
    };
  }, [ws, win, grid, raw, wid, qc, texts, dec, tunit, dark, pal, col, T, layout, units.pv, units.mv]);

  useViewerMount(box, data, {
    onLayout,
    onWins: (w) => { const o = w as DiagWinsOut; if (o.ab) onWins(o.ab.a, o.ab.b); },
  });
  return <div ref={box} className={data ? "viewer-host" : "viewer-host is-busy"} data-testid="diag-trend" aria-busy={!data} />;
}

/** Záznam s úseky A / B: stavy načítání, prázdno a chyba jako v ostatních pohledech (QueryState). */
export function DiagChart(props: DiagChartProps) {
  const { ws } = props;
  const T = useViewerEnv().T;
  const grid = useGridInfo();
  const raw = useRawInfo();
  return (
    <section className="diag-rec" data-testid="diag-rec">
      <div className="diag-rec-head"><h2>{T("diag_rec_title")}<Help text={T("diag_rec_help")} /></h2></div>
      <QueryState q={grid} emptyText={T("ui_no_data")}
        empty={(g) => !g.sigs.some((q) => q.id === "pv") || !g.sigs.some((q) => q.id === "mv")}>
        {(g) => (ws?.has_data ? <Chart {...props} ws={ws} grid={g} raw={raw.data} /> : null)}
      </QueryState>
    </section>
  );
}
