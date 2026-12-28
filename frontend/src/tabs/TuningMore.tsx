// Ladění 2: sdílené dotazy (simulace, scénář, frekvence), karta Scénář simulace v panelu, události scénáře, srovnání
// všech metod (úloha) a frekvenční analýza (Bode, citlivost S / T, Nyquist) pro sadu 1, 2 a návrh.
import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { useEffect, useRef, useState } from "react";
import { binary, request } from "../api/client";
import type { components } from "../api/schema";
import { unframe } from "../api/signals";
import { LineChart, type Series } from "../components/LineChart";
import { affected } from "../queryKeys";
import { useLoopSettings, useObjectEdit, useSettings, useWs, useWsQuery, usePatchSettings } from "../data";
import { N, useDec, useT } from "../i18n";
import { useJobRunner } from "../jobs";
import { timeUnit, UNIT_S } from "../lib/series";
import { useUi } from "../store";
import { CopyTableButton } from "../components/Card";
import { toastError } from "../components/Toasts";
import { Md } from "../components/Ui";
import { type CmpRow, type Suggestion, type Unit, useCalc, useTun } from "./tuningState";
import { rowPick } from "../lib/a11y";
import { RunButton, Waiting } from "../components/Waiting";

type Scenario = components["schemas"]["Scenario"];
type ScenarioSet = components["schemas"]["ScenarioSet"];
type FreqSet = components["schemas"]["FreqSet"];
type SimInfo = components["schemas"]["SimInfo"];
type TuningInfo = components["schemas"]["TuningInfo"];
type Row = [boolean, string, string, number, number | null, number | null, number | null, number | null];
export type Pid = { Kc: number; Ti: number; Td: number };

const TYPES = ["step", "ramp", "sine", "pulse", "rpulse", "noise"] as const;
const SET_COLORS: Record<string, string> = { set1: "#64748b", set2: "#15803d", sug: "#7c3aed" };
/** Jednotka času v Ladění: volba na záložce, jinak Nastavení › Grafy a jednotky, jinak podle délky. */
export function useUnitOf() {
  const pref = useUi((s) => s.tunit);
  return (u: Unit, span: number) => timeUnit(span, u === "auto" ? pref : u).u;
}

/** Číslo v textu podle jazyka (desetinná čárka) a s danou přesností. */
export const fnum = (x: number | null | undefined, dec: string, p = 3) =>
  x === null || x === undefined || !Number.isFinite(x) ? "–" : String(+x.toPrecision(p)).replace(".", dec);

// ---- sdílené dotazy: návrh (preview), simulace s ukazateli a průběhy, scénář, frekvence
export function usePreview(): Pid | null {
  const sug = useTun((s) => s.sug);
  return sug ? { Kc: sug.Kc, Ti: sug.Ti, Td: sug.Td } : null;
}

export function useSim() {
  const wid = useUi((s) => s.wid);
  const st = useSettings().data ?? {};
  const info = useWsQuery<TuningInfo>("tuning", "/tuning");
  const model = useWsQuery<components["schemas"]["ModelState"]>("model", "/model");
  const { spread, robust, ffcmp, tend } = useTun();
  const preview = usePreview();
  const sp = spread && !!model.data?.uncertainty;
  const body = { preview, spread: sp, robust, ff_cmp: ffcmp, T_end: tend };
  const key = ["ws", wid, "sim", info.data?.sets, preview, st, sp, robust, ffcmp, tend];
  // při přepočtu zůstane vidět předchozí výsledek – žádné blikání
  const sim = useQuery({ queryKey: [...key, "kpi"], enabled: !!info.data, placeholderData: keepPreviousData,
    queryFn: () => request<SimInfo>("POST", `/workspaces/${wid}/simulate`, body) });
  const curves = useQuery({ queryKey: [...key, "curves"], enabled: !!info.data, placeholderData: keepPreviousData,
    queryFn: async () => unframe(await binary(`/workspaces/${wid}/simulate/curves`, body)) });
  return { sim, curves, preview, spread: sp, hasUnc: !!model.data?.uncertainty };
}

// bez nastavení v klíči: po jeho změně se scénář načte znovu zneplatněním (queryKeys.ts), klíč pro úpravy zůstává stejný
const scenarioKey = (wid: string | null) => ["ws", wid, "scenario"];
const SCEN_GROUPS = affected(["scen_kind"]);

export function useScenario() {
  const wid = useUi((s) => s.wid);
  return useQuery({ queryKey: scenarioKey(wid), placeholderData: keepPreviousData,
    queryFn: () => request<Scenario>("GET", `/workspaces/${wid}/scenario`) });
}

export function useFreq(preview: Pid | null) {
  const wid = useUi((s) => s.wid);
  const st = useSettings().data ?? {};
  return useQuery({ queryKey: ["ws", wid, "freq", preview, st], placeholderData: keepPreviousData,
    queryFn: () => request<FreqSet[]>("POST", `/workspaces/${wid}/frequency`, preview ?? undefined) });
}

function NumCell({ v, onCommit, testid, label, className, title }: { v: number | null; onCommit: (x: number | null) => void;
  testid?: string; label?: string; className?: string; title?: string }) {
  const [d, setD] = useState<string | null>(null);
  return (
    <input type="number" step="any" className={className ?? "num"} value={d ?? (v === null ? "" : +v.toPrecision(6))}
      data-testid={testid} aria-label={label} title={title} onChange={(e) => setD(e.target.value)}
      onBlur={() => { if (d !== null) onCommit(d === "" ? null : Number.isFinite(+d) ? +d : v); setD(null); }}
      onKeyDown={(e) => { if (e.key === "Enter") (e.target as HTMLInputElement).blur(); }} />
  );
}

/** Název sloupce (přístupný název pole) podle indexu sloupce řádku scénáře. */
const SC_COL: Record<number, string> = { 3: "sc_amp", 4: "sc_start", 5: "sc_end", 6: "sc_period", 7: "sc_tau" };

/** Nápověda sloupců tabulky událostí (index sloupce řádku scénáře). */
const HELP_COL: Record<number, string> = { 3: "h_sc_amp", 4: "h_sc_start", 5: "h_sc_end", 6: "h_sc_period", 7: "h_sc_tau" };

const setCell = (r: Row[], i: number, j: number, v: unknown): unknown[][] =>
  r.map((q, k) => (k === i ? q.map((x, m) => (m === j ? v : x)) : q));

/** Změny scénáře: vidět jsou hned a každá vychází z poslední uložené podoby (rychlá druhá změna nevrátí první). */
function useEditScenario() {
  const wid = useUi((s) => s.wid);
  const edit = useObjectEdit();
  const save = (change: (s: Scenario) => Scenario, send: (s: Scenario) => Promise<Scenario | void>) =>
    void edit<Scenario>(scenarioKey(wid), change, send, SCEN_GROUPS).catch(toastError);
  const put = (change: (s: Scenario) => Scenario, body: (s: Scenario) => ScenarioSet) =>
    save(change, (s) => request<Scenario>("PUT", `/workspaces/${wid}/scenario`, body(s)));
  const rows = (f: (rows: Row[]) => unknown[][]) =>            // úprava událostí = vlastní scénář
    put((s) => ({ ...s, kind: "custom", rows: f(s.rows as Row[]) }), (s) => ({ rows: s.rows, T_end: s.T_end }));
  return {
    kind: (kind: string) => put((s) => ({ ...s, kind }), () => ({ kind })),
    sp: (k: 0 | 1, x: number) => put((s) => ({ ...s, sp_from_to: s.sp_from_to.map((v, i) => (i === k ? x : v)) }),
      (s) => ({ sp_from_to: s.sp_from_to })),
    rows,
    cell: (i: number, j: number, v: unknown) => rows((r) => setCell(r, i, j, v)),
    /** Amplituda poruchy předvolby: ukládá se do nastavení (předvolba zůstane), ale ve stejné řadě jako ostatní změny scénáře. */
    amp: (key: "scen_d_in" | "scen_d_pv", i: number, v: number) => save((s) => ({ ...s, rows: setCell(s.rows as Row[], i, 3, v) }),
      async () => { await request("PATCH", `/workspaces/${wid}/settings`, { [key]: v }); }),
  };
}

// ---- karta panelu Scénář simulace: druh, SP z → na a čas, porucha (DV), délka s jednotkou
export function ScenarioSide() {
  const T = useT();
  const st = useLoopSettings().data;
  const edit = useEditScenario();
  const sc = useScenario();
  const { sim } = useSim();
  const { tend, lenUnit, set } = useTun();
  const unitOf = useUnitOf();
  if (!sc.data || !st) return null;
  const s = sc.data;
  const rows = s.rows as Row[];
  const uPv = st.u_pv, uMv = st.u_mv;
  const replay = s.kind === "replay";
  const T_end = tend ?? sim.data?.T_end ?? s.T_end;
  const lu = unitOf(lenUnit, T_end), mult = UNIT_S[lu];
  const iSp = rows.findIndex((r) => r[1] === "SP"), iDv = rows.findIndex((r) => r[1] !== "SP");
  const [sp0, sp1] = s.sp_from_to;
  const setRow = edit.cell;
  const tm = (v: number | null) => (v === null ? null : +(v / mult).toPrecision(5));
  const dvAmp = Number(rows[iDv]?.[3] ?? 0);             // amplituda poruchy, se kterou se opravdu simuluje
  const setDv = (x: number) => {
    if (s.kind === "in" || s.kind === "sp_in") edit.amp("scen_d_in", iDv, x);
    else if (s.kind === "pv") edit.amp("scen_d_pv", iDv, x);
    else setRow(iDv, 3, x);
  };
  const dvLabel = iDv >= 0 ? (rows[iDv][1] === "IN" ? uMv : rows[iDv][1] === "PV" ? uPv : "") : "";
  return (
    <div className="tn-scen" data-testid="scenario">
      <label className="trow"><span>{T("dk_sc_kind")}</span>
        <select value={s.kind} data-testid="scen-kind" title={T("dk_sc_kind_help")} onChange={(e) => edit.kind(e.target.value)}>
          {s.kinds.map((k) => <option key={k} value={k}>{T("dk_sc_" + k)}</option>)}
        </select>
      </label>
      <div className="tn-note">{T("dk_sc_note_" + s.kind)}</div>
      {!replay && (
        <div className="tn-grid3">
          <span /><span className="tn-sub">{T("ui_tuning_from_to")}</span><span className="tn-sub">{T("ui_tuning_at")}</span>
          <span className="tn-lab">SP</span>
          <span className="tn-pair">
            <NumCell v={sp0} onCommit={(x) => x !== null && edit.sp(0, x)} testid="scen-sp0"
              label={T("sim_sp_from", { u: uPv })} title={T("h_sim_sp_from")} className="tn-in" />
            <i>→</i>
            <NumCell v={sp1} onCommit={(x) => x !== null && edit.sp(1, x)} testid="scen-sp1"
              label={T("sim_sp_to", { u: uPv })} title={T("h_sim_sp_to")} className="tn-in" />
          </span>
          {iSp >= 0 ? <NumCell v={tm(rows[iSp][4])} onCommit={(x) => x !== null && setRow(iSp, 4, x * mult)} className="tn-in"
            testid="scen-sp-t" label={T("ui_tuning_at")} title={T("h_sc_start")} /> : <span className="tn-sub">–</span>}
          {iDv >= 0 && <>
            <span className="tn-lab dv" title={T("tg_" + rows[iDv][1].replace(/^M\d+$/, "M"))}>DV</span>
            <NumCell v={dvAmp} onCommit={(x) => x !== null && setDv(x)} className="tn-in" testid="scen-dv"
              label={`DV ${dvLabel}`} title={T("h_sc_amp")} />
            <NumCell v={tm(rows[iDv][4])} onCommit={(x) => x !== null && setRow(iDv, 4, x * mult)} className="tn-in"
              testid="scen-dv-t" label={T("ui_tuning_at")} title={T("h_sc_start")} />
          </>}
          <span className="tn-lab">{T("ui_tuning_len")}</span>
          <span className="tn-pair tn-len">
            <NumCell v={tm(T_end)} onCommit={(x) => { if (x !== null && x > 0) set({ tend: x * mult, lenUnit: lu }); }}
              className="tn-in" testid="scen-len" label={T("sim_len")} title={T("h_sim_len")} />
            <select value={lu} aria-label={T("time_unit")} title={T("h_sim_len")} data-testid="scen-len-unit"
              onChange={(e) => set({ lenUnit: e.target.value as Unit })}>
              {(["s", "min", "h"] as const).map((u) => <option key={u} value={u}>{u}</option>)}
            </select>
          </span>
          <label className="tn-check tn-len-auto" title={T("h_sim_len_auto")}>
            <input type="checkbox" checked={tend === null} data-testid="scen-len-auto"
              onChange={(e) => set({ tend: e.target.checked ? null : T_end })} /> {T("sim_len_auto")}
          </label>
        </div>
      )}
      {!replay && tend === null && sim.data?.src && <div className="tn-sub">{T("sim_len_src_" + sim.data.src)}</div>}
    </div>
  );
}

// ---- události scénáře (tabulka pod grafem – potřebuje šířku)
export function ScenarioEvents() {
  const T = useT();
  const ws = useWs().data;
  const edit = useEditScenario();
  const sc = useScenario();
  if (!sc.data || sc.data.kind === "replay") return null;
  const s = sc.data;
  const rows = s.rows as Row[];
  const targets = ["SP", "IN", "PV", ...(ws?.dists ?? []).map((_, j) => `M${j}`)];
  const tgLabel = (t: string) => (t.startsWith("M") ? `${T("tg_M")}: ${ws?.dists[+t.slice(1)] ?? t}` : T("tg_" + t));
  const setRow = edit.cell;
  return (
    <section className="tn-card" data-testid="scenario-events">
      <div className="tn-head"><h2>{T("scen_title")}</h2></div>
      <div className="tn-scroll">
        <table className="tn-tbl" data-testid="scen-rows"><thead><tr>
          <th title={T("h_sc_on")}>{T("sc_on")}</th><th title={T("h_sc_target")}>{T("sc_target")}</th>
          <th title={T("h_sc_type")}>{T("sc_type")}</th><th title={T("h_sc_amp")}>{T("sc_amp")}</th>
          <th title={T("h_sc_start")}>{T("sc_start")}</th><th title={T("h_sc_end")}>{T("sc_end")}</th>
          <th title={T("h_sc_period")}>{T("sc_period")}</th><th title={T("h_sc_tau")}>{T("sc_tau")}</th><th /></tr></thead>
          <tbody>{rows.map((r, i) => (
            <tr key={i} data-testid="scen-row">
              <td><input type="checkbox" checked={!!r[0]} aria-label={T("sc_on")} title={T("h_sc_on")} onChange={(e) => setRow(i, 0, e.target.checked)} /></td>
              <td><select value={r[1]} aria-label={T("sc_target")} title={T("h_sc_target")} onChange={(e) => setRow(i, 1, e.target.value)}>
                {targets.map((t) => <option key={t} value={t}>{tgLabel(t)}</option>)}</select></td>
              <td><select value={r[2]} aria-label={T("sc_type")} title={T("h_sc_type")} onChange={(e) => setRow(i, 2, e.target.value)}>
                {TYPES.map((t) => <option key={t} value={t}>{T("ty_" + t)}</option>)}</select></td>
              {[3, 4, 5, 6, 7].map((j) => (
                <td key={j}><NumCell v={r[j] as number | null} testid={`scen-${i}-${j}`} label={T(SC_COL[j])} title={T(HELP_COL[j])}
                  onCommit={(x) => setRow(i, j, j === 3 || j === 4 ? (x ?? 0) : x)} /></td>))}
              <td><button className="btn" title="×" onClick={() => edit.rows((q) => q.filter((_, k) => k !== i))}>×</button></td>
            </tr>))}
          </tbody></table>
      </div>
      <div className="row">
        <button className="btn" data-testid="scen-add"
          onClick={() => edit.rows((q) => [...q, [true, "IN", "step", 1, Math.round(s.T_end / 2), null, null, null]])}>
          + {T("ui_sc_add")}</button>
      </div>
      <div className="tn-note">{T("scen_help")}</div>
      <Md text={T("sc_where_help")} />
    </section>
  );
}

// ---- Všechny metody pro tento model (klepnutím na řádek se metoda převezme do Návrhu)
export function CompareCard({ withRun = true }: { withRun?: boolean }) {
  const T = useT();
  const cmpRef = useRef<HTMLTableElement>(null);
  const run = useJobRunner();
  const st = useLoopSettings().data;
  const patch = usePatchSettings();
  const calc = useCalc();
  const dec = useDec();
  const info = useWsQuery<TuningInfo>("tuning", "/tuning");
  const { cmp: rows, cmpBusy: busy, method, view, set, sug } = useTun();
  const m = method ?? info.data?.default_method;
  const mr = st ? (st.mv_hi - st.mv_lo) / 100 : NaN;    // šum MV v % rozsahu → jednotky MV
  const go = async () => {
    set({ cmpBusy: true });
    try {
      const j = await run("/tuning/compare", undefined, T("cmp_title"));
      if (j.state === "done") set({ cmp: await request<CmpRow[]>("GET", `/jobs/${j.id}/result`) });
    } catch (e) { toastError(e); } finally { set({ cmpBusy: false }); }
  };
  useEffect(() => { if (view === "all" && !rows && !busy && info.data) void go(); }, [view, info.data]);   // eslint-disable-line react-hooks/exhaustive-deps
  const pick = async (q: Pick<CmpRow, "method" | "crit" | "ctype"> & Partial<CmpRow>) => {
    set({ method: q.method });
    if (q.Kc !== undefined && q.Ti !== undefined && q.Td !== undefined)
      set({ sug: { method: q.method, Kc: q.Kc, Ti: q.Ti, Td: q.Td, notes: [], checks: [], values: {}, warnings: [], approximate: false, fromRow: true } as Suggestion });
    await patch({ ctype: q.ctype, ...(q.crit ? { opt_crit: q.crit } : {}) });
    if (q.Kc === undefined) await calc(q.method);
  };
  const cur = (q: CmpRow) => q.method === m && q.ctype === st?.ctype && (m !== "OPT" || q.crit === st?.opt_crit);
  const use = (q: { method: string; crit: string | null }) => {
    const k = "use_" + (q.crit ?? q.method);
    const v = T(k);
    return v === k ? "" : v;
  };
  const f = (x: number | null, p = 4) => fnum(x, dec, p);
  const csv = () => {                                  // srovnání metod jako CSV (středník, desetinná čárka podle jazyka)
    const n = (x: number | null) => (x === null ? "" : String(x).replace(".", dec));
    const lines = ["method;crit;type;Kc;Ti;Td;Ms;iae_load;iae_sp;overshoot;noise", ...(rows ?? []).map((q) =>
      [q.method, q.crit ?? "", q.ctype, q.Kc, q.Ti, q.Td, q.Ms, q.iae_load, q.iae_sp, q.ovs, q.noise]
        .map((x) => (typeof x === "string" ? x : n(x))).join(";"))];
    const el = document.createElement("a");
    el.href = URL.createObjectURL(new Blob(["\ufeff" + lines.join("\n") + "\n"], { type: "text/csv;charset=utf-8" }));
    el.download = "tuning_comparison.csv";
    el.click();
    URL.revokeObjectURL(el.href);
  };
  return (
    <section className="tn-card" data-testid="compare">
      <div className="tn-head"><h2>{T("tn_methods")}</h2><span className="tn-sub">{T("tn_methods_note")}</span>
        {rows && <button type="button" className="btn tn-right" data-testid="cmp-csv" title={T("tun_ui_cmp_csv_help")} onClick={csv}>
          {T("tun_ui_cmp_csv")}</button>}
        {rows && <CopyTableButton target={() => cmpRef.current} />}
        {withRun && <RunButton className={"btn" + (rows ? "" : " tn-right")} busy={busy} kind="/tuning/compare" onClick={() => void go()}
          data-testid="cmp-run">{T("tn_methods_run")}</RunButton>}
        {!withRun && busy && <Waiting kind="/tuning/compare" />}
      </div>
      <div className="tn-scroll">
        <table ref={cmpRef} className="tn-tbl" data-testid="cmp-table"><thead><tr><th>{T("col_method")}</th>
          <th className="r">Gain</th><th className="r">TI [s]</th><th className="r">TD [s]</th><th className="r">Ms</th>
          <th className="r">{T("iae_load")}</th><th className="r">{T("iae_sp")}</th><th className="r">{T("ovs_col")}</th>
          <th className="r">{T("noise_col", { u: st?.u_mv || "MV" })}</th><th>{T("use_col")}</th></tr></thead>
          <tbody>{rows ? rows.map((q, i) => (
            <tr key={i} className={"pick" + (cur(q) ? " sel" : "")} data-testid="cmp-row" {...rowPick(() => void pick(q), cur(q))}>
              <td>{T("m_" + q.method) + (q.crit ? ` · ${T("crit_" + q.crit)}` : "")} <span className="tn-sub">{q.ctype}</span>
                {cur(q) && <b className="tn-ok"> ✓</b>}</td>
              <td className="r mono">{f(q.Kc)}</td><td className="r mono">{f(q.Ti)}</td><td className="r mono">{f(q.Td)}</td>
              <td className="r mono">{f(q.Ms, 3)}</td><td className="r mono">{f(q.iae_load)}</td><td className="r mono">{f(q.iae_sp)}</td>
              <td className="r mono">{q.ovs === null ? "–" : N(q.ovs.toFixed(1))}</td>
              <td className="r mono">{q.noise === null ? "–" : f(q.noise * mr, 3)}</td><td className="tn-sub">{use(q)}</td>
            </tr>)) : (st ? info.data?.methods ?? [] : []).map((x) => (
              <tr key={x} className={"pick" + (x === m ? " sel" : "")} data-testid="cmp-pending"
                {...rowPick(() => void pick({ method: x, crit: x === "OPT" && st ? st.opt_crit : null, ctype: st!.ctype }), x === m)}>
                <td>{T("m_" + x)}{x === m && <b className="tn-ok"> ✓</b>}</td>
                {sug && !sug.fromRow && sug.method === x ? (<>        {/* spočítaný návrh této metody (zbytek až s „Spočítat vše“) */}
                  <td className="r mono" data-testid="cmp-sug">{f(sug.Kc)}</td><td className="r mono">{f(sug.Ti)}</td><td className="r mono">{f(sug.Td)}</td>
                  <td className="r mono">{f(sug.robust?.Ms ?? null, 3)}</td>
                  <td colSpan={4} className="tn-faint">{T("ui_tuning_pending_rest")}</td></>)
                  : <td colSpan={8} className="tn-faint">{x === "OPT" ? T("ui_tuning_pending_opt") : T("ui_tuning_pending")}</td>}
                <td className="tn-sub">{use({ method: x, crit: x === "OPT" && st ? st.opt_crit : null })}</td></tr>))}
          </tbody></table>
      </div>
      {rows && <div className="tn-note">{T("cmp_help")}</div>}
    </section>
  );
}

// ---- frekvenční analýza
export function FreqCard({ data }: { data: FreqSet[] }) {
  const T = useT();
  const name = (n: string) => (n === "sug" ? T("dk_suggest") : n === "set1" ? T("set_1") : T("set_2"));
  const line = (key: "mag_db" | "phase_deg" | "S_db" | "T_db", dash?: string): Series[] =>
    data.map((r) => ({ name: `${name(r.name)}${key === "T_db" ? " |T|" : ""}`,
      x: r.w, y: r[key], color: SET_COLORS[r.name] ?? "#888", dash }));
  const n = (x: number | null | undefined, d: number) => (x === null || x === undefined ? "–" : N(x.toFixed(d)));
  return (
    <section className="tn-card" data-testid="freq">
      <div className="tn-head"><h2>{T("fq_title")}</h2></div>
      <div className="tn-scroll">
        <table className="tn-tbl" data-testid="freq-table"><thead><tr><th /><th>{T("fq_stable")}</th><th className="r">Ms</th><th className="r">GM</th>
          <th className="r">PM [°]</th><th className="r">ωc [rad/s]</th><th className="r">{T("fq_bw")}</th></tr></thead>
          <tbody>{data.map((r) => (
            <tr key={r.name}><td>{name(r.name)}</td><td>{r.stable ? "✓" : "✗"}</td><td className="r mono">{n(r.Ms, 2)}</td>
              <td className="r mono">{n(r.GM, 2)}</td><td className="r mono">{n(r.PM, 0)}</td>
              <td className="r mono">{r.wc ? N(r.wc.toPrecision(3)) : "–"}</td><td className="r mono">{r.bw ? N(r.bw.toPrecision(3)) : "–"}</td></tr>))}
          </tbody></table>
      </div>
      <div className="tn-note">{T("fq_bode")}</div>
      <LineChart series={line("mag_db")} height={180} logX yLabel={T("fq_mag")} testid="freq-mag" />
      <LineChart series={line("phase_deg")} height={160} logX yLabel={T("fq_phase")} xLabel={T("fq_w")} testid="freq-phase" />
      <div className="tn-note">{T("fq_sens")}</div>
      <LineChart series={[...line("S_db"), ...line("T_db", "5 4")]} height={180} logX yLabel="dB" xLabel={T("fq_w")}
        testid="freq-sens" />
      <div className="tn-note">{T("fq_nyquist")}</div>
      <LineChart series={nyq(data, name)} height={696} xDomain={[-NYQ_LIM, 1.5]} yDomain={[-NYQ_LIM, 1.5]} xLabel="Re L"
        yLabel="Im L" testid="freq-nyq" />
      <div className="tn-note">{T("fq_help")}</div>
    </section>
  );
}

// Nyquist: pohled a kružnice Ms (střed −1, poloměr 1/Ms), kritický bod −1 (kříž; NaN přeruší čáru)
const NYQ_LIM = 3, MS_T = 1.6;
const inView = (x: number, y: number) => x >= -NYQ_LIM && x <= 1.5 && y >= -NYQ_LIM && y <= 1.5;
const MS_CIRCLE = { x: Array.from({ length: 200 }, (_, i) => -1 + Math.cos((2 * Math.PI * i) / 199) / MS_T),
  y: Array.from({ length: 200 }, (_, i) => Math.sin((2 * Math.PI * i) / 199) / MS_T) };
const CRIT = { x: [-1.06, -0.94, NaN, -1, -1], y: [0, 0, NaN, -0.06, 0.06] };

// Nyquistův diagram L: body mimo pohled se vynechají (NaN); výška 696 = stejné měřítko os, kružnice je kruh
function nyq(data: FreqSet[], name: (n: string) => string): Series[] {
  return [{ name: `Ms = ${N(MS_T)}`, x: MS_CIRCLE.x, y: MS_CIRCLE.y, color: "#9aa5b1", dash: "4 3" },
    ...data.map((r) => ({ name: name(r.name),
      x: r.re.map((x, i) => (inView(x, r.im[i]) ? x : NaN)), y: r.im.map((y, i) => (inView(r.re[i], y) ? y : NaN)),
      color: SET_COLORS[r.name] ?? "#888" })),
    { name: "−1", x: CRIT.x, y: CRIT.y, color: "#b91c1c" }];
}
