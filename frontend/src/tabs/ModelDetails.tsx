// Záložka Model, část 2 (M15): parametry vybraného modelu (procesu i poruch) s ruční úpravou a zafixováním,
// dofitování a návrat k nafitovaným hodnotám; ověření modelu (shoda, rezidua), křížové ověření, nejistota.
import { useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { request } from "../api/client";
import type { components } from "../api/schema";
import { Help } from "../components/Ui";
import { toastError } from "../components/Toasts";
import { useSettings, useWsQuery } from "../data";
import { N, useT } from "../i18n";
import { useUi } from "../store";
import { ModelResiduals } from "./ModelResiduals";
import { LoadingSkeleton } from "../components/QueryState";
import { JobButton } from "../components/Waiting";

type ModelState = components["schemas"]["ModelState"];
type ModelRes = components["schemas"]["ModelRes"];
type Validation = components["schemas"]["Validation"];

// Porovnání struktur přenosu měřené poruchy (jako tabulka modelů MV): FIT jen jejích parametrů, NRMSE a hodnocení celého
// modelu s danou strukturou; výběr struktury přepínačem v řádku
export function DistCompare({ code, j, d }: { code: string; j: number; d: ModelRes["dists"][number] }) {
  const T = useT();
  const wid = useUi((s) => s.wid);
  const qc = useQueryClient();
  const use = async (struct: string) => {
    const key = ["ws", wid, "model"];
    const prev = qc.getQueriesData<ModelState>({ queryKey: key });
    // hned v rozhraní (optimisticky); při chybě se vrátí a ohlásí
    qc.setQueriesData<ModelState>({ queryKey: key }, (old) => old && {
      ...old, results: old.results.map((r) => r.code !== code ? r : {
        ...r, dists: r.dists.map((x, k) => k === j ? { ...x, struct } : x) }) });
    try {
      await request("PUT", `/workspaces/${wid}/model/dist`, { code, index: j, struct });
    } catch (e) {
      for (const [k, v] of prev) qc.setQueryData(k, v);
      toastError(e);
      return;
    }
    await qc.invalidateQueries({ queryKey: ["ws", wid] });
  };
  return (
    <div data-testid={`dist-cmp-${j}`}>
      {d.flat && <div className="muted small">{T("ms_dv_flat")}</div>}
      <table className="tbl"><thead><tr><th /><th>{T("ms_cmp_type")}</th><th>FIT [%]</th><th>NRMSE [%]</th>
        <th>{T("col_status")}</th><th>{T("ui_model_params")}</th></tr></thead><tbody>
        {d.cmp.map((c) => (
          <tr key={c.struct} className={c.struct === d.struct ? "sel" : ""} data-struct={c.struct}
            data-current={c.struct === d.struct ? 1 : 0} title={c.fit == null ? c.error ?? undefined : undefined}>
            <td><input type="radio" name={`dist-${code}-${j}`} checked={c.struct === d.struct} disabled={c.fit == null}
              onChange={() => void use(c.struct).catch(toastError)} aria-label={T("model_" + c.struct)}
              title={c.fit == null ? c.error ?? undefined : T("ui_dist_use")} data-testid={`dist-use-${j}-${c.struct}`} /></td>
            <td>{T("model_" + c.struct)}{c.struct === d.ident ? ` · ${T("ms_dist_ident")}` : ""}</td>
            <td className="mono" data-testid={`dist-fit-${j}-${c.struct}`}>{c.fit == null ? "–" : N(c.fit.toFixed(1))}</td>
            <td className="mono">{c.nrmse == null ? "–" : N(c.nrmse.toFixed(2))}</td>
            <td>{c.status == null ? "–" : T("st_" + c.status)}</td>
            <td className="mono small">{(c.p ?? []).map((x, i) => `${c.names?.[i] ?? "p" + (i + 1)} = ${N(+x.toPrecision(4))}`).join(" · ")}</td>
          </tr>))}
      </tbody></table>
    </div>
  );
}

export function ModelDetails({ model }: { model: ModelState }) {
  const T = useT();
  const st = useSettings().data ?? {};
  const val = useWsQuery<Validation>("validation", "/model/validation", !!model.current && !model.stale);
  const [n, setN] = useState(15);
  const r: ModelRes | undefined = model.results.find((x) => x.code === model.selected);
  if (!r || !model.current) return null;
  const cur = model.current as { code: string; p: number[]; pdl: number[][] };
  const code = r.code;
  const m = val.data?.metrics as Record<string, number> | undefined;
  const unc = model.uncertainty as { code: string; ps: number[][] } | null | undefined;
  const q = (a: number[], f: number) => { const s = [...a].sort((x, y) => x - y); return s[Math.min(s.length - 1, Math.floor(f * (s.length - 1) + 0.5))]; };

  return (
    <div className="grid2">
      <div className="card" data-testid="validation">
        <h3>{T("val_sum_title")}</h3>
        {m ? (
          <table className="tbl"><tbody>
            <tr><td>FIT</td><td className="mono">{m.FIT == null ? "–" : N(m.FIT.toFixed(1))} %</td></tr>
            <tr><td>NRMSE</td><td className="mono">{m.NRMSE == null ? "–" : N(m.NRMSE.toFixed(2))} %</td></tr>
            <tr><td>R²</td><td className="mono">{m.R2 == null ? "–" : N(m.R2.toFixed(4))}</td></tr>
            <tr><td>{T("resid")} · ACF</td><td className="mono">{(100 * (m.frac_acf ?? 0)).toFixed(0)} %</td></tr>
            <tr><td>{T("resid")} · CCF (MV)</td><td className="mono">{(100 * (m.frac_ccf ?? 0)).toFixed(0)} %</td></tr>
            <tr><td>{T("col_status")}</td><td>{T("st_" + m.status)}</td></tr>
          </tbody></table>
        ) : <LoadingSkeleton />}
        {model.crossval && (
          <div className="small" data-testid="crossval">{T("ms_cmp_cv")}: {Object.entries(model.crossval).map(([c, v]) =>
            `${c} ${v.map((x) => (x === null ? "–" : x.toFixed(0))).join(" / ")}`).join(" · ")}</div>
        )}
        <div className="row">
          {st.win_mode === "inputs" && <Help text={T("h_cv")} />}
          {st.win_mode === "inputs" && <JobButton kind="/model/crossval" label={T("cv_run")} data-testid="crossval-run">{T("cv_run")}</JobButton>}
        </div>
      </div>
      <div className="card" data-testid="uncertainty">
        <h3>{T("unc_title")} <Help text={T("unc_help")} /></h3>
        <div className="row">
          <label className="small">{T("unc_n")} <Help text={T("h_unc_n")} /> <input className="num" type="number" min={3} max={100} value={n}
            onChange={(e) => setN(Math.max(3, Math.min(100, +e.target.value || 15)))} /></label>
          <JobButton kind="/model/uncertainty" body={{ n }} label={T("unc_title")} data-testid="unc-run">{T("unc_run")}</JobButton>
        </div>
        {unc && unc.code === code && unc.ps.length > 0 && (
          <table className="tbl" data-testid="unc-table"><thead><tr><th /><th>{T("unc_nominal")}</th><th>{T("unc_p05")}</th>
            <th>{T("unc_p95")}</th><th>{T("unc_rel")}</th></tr></thead><tbody>
            {r.names.map((nm, i) => {
              const col = unc.ps.map((p) => p[i]);
              return <tr key={nm}><td>{nm}</td><td className="mono">{N(cur.p[i].toPrecision(4))}</td>
                <td className="mono">{N(q(col, 0.05).toPrecision(4))}</td><td className="mono">{N(q(col, 0.95).toPrecision(4))}</td>
                <td className="mono" data-testid={`unc-rel-${i}`}>± {(100 * (q(col, 0.95) - q(col, 0.05)) / 2 / Math.max(Math.abs(cur.p[i]), 1e-12)).toFixed(0)} %</td></tr>;
            })}
          </tbody></table>
        )}
      </div>
      <ModelResiduals model={model} />
      {model.warnings.length > 0 && (
        <div className="card">{model.warnings.map(([k, c]) => <div key={k + c} className="warn small">⚠ {T(k, { m: T("model_" + c) })}</div>)}</div>
      )}
    </div>
  );
}
