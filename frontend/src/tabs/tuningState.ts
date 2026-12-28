// Stav záložky Ladění sdílený mezi hlavní plochou a pravým panelem: zvolená metoda, návrh, pohled, časová osa,
// kurzory měření, přepínače simulace, porovnání metod. Patří k pracovnímu prostoru (při jeho změně se vynuluje).
import { useEffect } from "react";
import { create } from "zustand";
import { request, errText } from "../api/client";
import type { components } from "../api/schema";
import { useSettings } from "../data";
import { useJobRunner } from "../jobs";
import { useUi } from "../store";
import { dateLocale, useT } from "../i18n";

export type Suggestion = components["schemas"]["Suggestion"] & { sig?: string; t?: string; fromRow?: boolean };
export type CmpRow = { method: string; crit: string | null; ctype: string; Kc: number; Ti: number; Td: number;
  Ms: number | null; iae_load: number | null; iae_sp: number | null; ovs: number | null; noise: number | null };
export type View = "time" | "freq" | "all";
export type Unit = "auto" | "s" | "min" | "h";

interface TunState {
  wid: string | null;
  method: string | null;
  sug: Suggestion | null;
  err: string | null;
  busy: boolean;
  view: View;
  unit: Unit;
  measure: boolean;
  cur: number[];                     // kurzory t1, t2 [s] (nejvýše dva)
  spread: boolean;
  robust: boolean;
  ffcmp: boolean;
  tend: number | null;               // vlastní délka simulace [s]; null = automaticky
  lenUnit: Unit;
  cmp: CmpRow[] | null;
  cmpBusy: boolean;
  calc: (() => void) | null;        // akce „Vypočítat“ (nastaví ji karta s tlačítkem, volá ji zkratka F5)
  set: (p: Partial<TunState>) => void;
}

const fresh = (wid: string | null) => ({ wid, method: null, sug: null, err: null, busy: false, cur: [], tend: null,
  cmp: null, cmpBusy: false });

export const useTun = create<TunState>((set) => ({
  ...fresh(null), view: "time", unit: "auto", measure: false, spread: false, robust: false, ffcmp: false, lenUnit: "auto", calc: null,
  set: (p) => set(p),
}));

/** Při změně pracovního prostoru zahodí návrh a výsledky (volá hlavní plocha i panel). */
export function useTunSync() {
  const wid = useUi((s) => s.wid);
  const cur = useTun((s) => s.wid);
  useEffect(() => { if (wid !== cur) useTun.setState(fresh(wid)); }, [wid, cur]);
}

/** Otisk nastavení, které ovlivňuje návrh (změna = návrh je neaktuální); sady a scénář do něj nepatří. */
export function settingsSig(st: Record<string, unknown>): string {
  return JSON.stringify(Object.keys(st).filter((k) => !/^(set\d|tune_hist|scen|sim_|tend|dsel|ed\||method\|)/.test(k)).sort()
    .map((k) => [k, st[k]]));
}

/** Dlouhá optimalizace (na scénáři) jako úloha. */
export const SUGGEST_JOB = "/tuning/suggest/job";

/** Výpočet návrhu zvolenou metodou (tlačítko Vypočítat, automaticky u rychlých metod, převzetí řádku porovnání). */
export function useCalc() {
  const wid = useUi((s) => s.wid);
  const run = useJobRunner();
  const T = useT();
  const st = useSettings().data ?? {};
  const sig = settingsSig(st);
  return async (method: string) => {
    useTun.setState({ err: null, busy: true });
    try {
      const tcv = Number(st[`tc|${String(st.mcode ?? "")}|${method}|${String(st.ctype ?? "PI")}`]);      // τc zadané uživatelem
      const body = { method, ...(tcv > 0 ? { tc: tcv } : {}) };
      let sug: Suggestion;
      if (method === "OPT" && st.opt_target === "scen" && st.opt_crit !== "MIGO") {      // trvá sekundy: úloha, dá se zrušit
        const j = await run(SUGGEST_JOB, body, T("m_OPT"), { silent: true, groups: [] });
        if (j.state !== "done") {
          useTun.setState({ err: j.state === "cancelled" ? null : T(j.error ?? "job_lost"), busy: false });
          return;
        }
        sug = await request<Suggestion>("GET", `/jobs/${j.id}/result`);
      } else sug = await request<Suggestion>("POST", `/workspaces/${wid}/tuning/suggest`, body);
      if (useUi.getState().wid !== wid) return;                // mezitím otevřený jiný projekt (stav už je vynulovaný)
      useTun.setState({ sug: { ...sug, sig: `${method}|${sig}`, t: new Date().toLocaleTimeString(dateLocale(useUi.getState().lang)) }, busy: false });
    } catch (e) { useTun.setState({ err: T(errText(e)), busy: false }); }
  };
}
