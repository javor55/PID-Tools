// Stav rozhraní (Zustand): jazyk, vzhled, záložka, pracovní prostor, běžící úlohy. Výsledky výpočtů drží
// TanStack Query (cache dotazů na API), sem patří jen to, co patří rozhraní.
import { create } from "zustand";
import type { JobInfo } from "./api/client";
import type { components } from "./api/schema";

export const TABS = [
  { id: "data", label: "tab1", milestone: "M13" },
  { id: "model", label: "tab2", milestone: "M14" },
  { id: "tuning", label: "ui_tab_tuning", milestone: "M16" },
  { id: "apc", label: "ui_tab_apc", milestone: "M19" },
  { id: "live", label: "ui_tab_live", milestone: "M18" },
  { id: "project", label: "ui_tab_project", milestone: "M21" },
  // Dřívější samostatné záložky: v návrhu v2 jsou podzáložky Data › Diagnostika (setTab je přesměruje).
  { id: "diag", label: "ui_dsub_diag_detail", milestone: "M20" },
  { id: "loops", label: "ui_dsub_diag_all", milestone: "M20" },
] as const;
/** Záložky v řádku pod hlavičkou (Projekt a report je šestá záložka – připomínky k návrhu Data, 2026-11). */
export const NAV_TABS = TABS.filter((t) => t.id !== "diag" && t.id !== "loops");
export type TabId = (typeof TABS)[number]["id"];
/** Podzáložky Data (návrh v2): Zdroje a smyčky, Trendy, Kvalita dat, Diagnostika (Všechny smyčky / Detail smyčky). */
export const DATA_SUBS = ["sources", "trends", "quality", "diag-all", "diag-detail"] as const;
export type DataSub = (typeof DATA_SUBS)[number];
export const isDiagSub = (s: DataSub): s is "diag-all" | "diag-detail" => s === "diag-all" || s === "diag-detail";
/** Podzáložky Modelu (FEATURE-005): identifikace, validace, rezidua a nejistota. */
export const MODEL_SUBS = ["ident", "validate", "residuals"] as const;
export type ModelSub = (typeof MODEL_SUBS)[number];

/**
 * Které podzáložce Modelu patří prvek hlavní plochy (`data-testid`): akce průvodce a „Další krok“ podle toho před
 * zvýrazněním přepnou podzáložku. Prvky pravého panelu tu nejsou (panel je vidět v každé podzáložce).
 */
const MODEL_SUB_IDS: Record<ModelSub, { exact: string[]; prefix: string[] }> = {
  ident: { exact: ["model-trend", "model-cmp", "models", "dist-cmp", "no-model", "stale", "mix-set1-bad", "model-check"],
    prefix: ["dist-cmp-", "dist-fit-", "dist-use-", "fit-cl-", "open-model-"] },
  validate: { exact: ["val-seg", "model-views", "views-seg", "step-chart", "compare-chart"], prefix: ["val-"] },
  residuals: { exact: ["validation", "crossval", "crossval-run", "uncertainty", "unc-run", "unc-table", "residuals", "acf-chart", "ccf-chart"],
    prefix: ["unc-", "resid-"] },
};
export function modelSubOf(testid: string): ModelSub | null {
  for (const sub of MODEL_SUBS) {
    const m = MODEL_SUB_IDS[sub];
    if (m.exact.includes(testid) || m.prefix.some((p) => testid.startsWith(p))) return sub;
  }
  return null;
}
export type Theme = "system" | "light" | "dark";
export type Decimal = "auto" | "comma" | "dot";
export type TimeUnit = "auto" | "s" | "min" | "h";

function load<T>(k: string, d: T): T {
  try { const v = localStorage.getItem(k); return v === null ? d : (JSON.parse(v) as T); } catch { return d; }
}
function save(k: string, v: unknown) {
  try { localStorage.setItem(k, JSON.stringify(v)); } catch { /* bez úložiště */ }
}

/** Úseky provozních dat v Diagnostice (A, B, porovnání) – podle záznamu (`key`), jen v prohlížeči jako v desktopu. */
export interface DiagWin { key: string; a: [number, number]; b: [number, number]; cmp: boolean }

/** Výsledek přehledu smyček (`POST /audit/analyse`) pro pracovní prostor – zůstane při přepnutí záložky. */
export interface AuditState { wid: string; res: components["schemas"]["Audit"] }

/** Úloha, na kterou se čeká: k údajům serveru prostor a cesta, kterou se spustila, popis pro uživatele a začátek čekání. */
export type UiJob = JobInfo & { wid: string | null; kind: string; label: string; t0: number };

interface UiState {
  lang: string;                                  // kód jazyka z /i18n (výchozí angličtina)
  theme: Theme;
  tab: TabId;
  dataSub: DataSub;
  modelSub: ModelSub;
  apcTech: string;
  wid: string | null;
  /** Výška grafů z nastavení aplikace (výchozí výška LineChart). */
  chartH: number;
  /** Desetinný oddělovač a jednotka časové osy z nastavení aplikace (auto = podle jazyka / podle grafu). */
  decimal: Decimal;
  tunit: TimeUnit;
  setUnits: (u: { decimal: Decimal; tunit: TimeUnit }) => void;
  jobs: Record<string, UiJob>;
  diag: DiagWin | null;
  setDiag: (d: DiagWin) => void;
  audit: AuditState | null;
  setAudit: (a: AuditState | null) => void;
  setLang: (l: string) => void;
  setTheme: (t: Theme) => void;
  setTab: (t: TabId) => void;
  setDataSub: (s: DataSub) => void;
  setModelSub: (s: ModelSub) => void;
  setApcTech: (t: string) => void;
  setWid: (w: string | null) => void;
  putJob: (j: UiJob) => void;
  /** Příkaz kartám panelu „Rozbalit vše / Sbalit vše“ (n roste s každým kliknutím). */
  sideCmd: { n: number; open: boolean };
  sideAll: (open: boolean) => void;
  dropJob: (id: string) => void;
}

export const useUi = create<UiState>((set) => ({
  lang: load("pid.lang", "en"),               // výchozí vždy angličtina; jazyk se volí v Nastavení
  theme: load<Theme>("pid.theme", "system"),
  tab: ((t) => (t === "diag" || t === "loops" ? "data" : t))(load<TabId>("pid.tab", "data")),
  dataSub: load<DataSub>("pid.dsub", "sources"),
  // neplatná hodnota z úložiště (starší verze, ruční úprava) = výchozí podzáložka
  modelSub: ((v) => (MODEL_SUBS.includes(v) ? v : "ident"))(load<ModelSub>("pid.msub", "ident")),
  apcTech: load("pid.apc", "ff"),
  wid: (() => { try { return sessionStorage.getItem("pid.wid"); } catch { return null; } })(),
  chartH: 220,
  // zapamatované v prohlížeči: první požadavky po startu odejdou dřív, než se načte nastavení ze serveru
  decimal: load<Decimal>("pid.decimal", "auto"),
  tunit: load<TimeUnit>("pid.tunit", "auto"),
  setUnits: (u) => set((s) => {
    if (s.decimal === u.decimal && s.tunit === u.tunit) return s;
    save("pid.decimal", u.decimal); save("pid.tunit", u.tunit);
    return u;
  }),
  jobs: {},
  diag: null,
  setDiag: (diag) => set({ diag }),
  audit: null,
  setAudit: (audit) => set({ audit }),
  setLang: (lang) => { save("pid.lang", lang); set({ lang }); },
  setTheme: (theme) => { save("pid.theme", theme); set({ theme }); },
  // „diag“ a „loops“ (staré odkazy, akce průvodce) otevřou podzáložky Data › Diagnostika.
  setTab: (tab) => {
    if (tab === "diag" || tab === "loops") { const dataSub = tab === "diag" ? "diag-detail" : "diag-all"; save("pid.tab", "data"); save("pid.dsub", dataSub); set({ tab: "data", dataSub }); return; }
    save("pid.tab", tab); set({ tab });
  },
  setDataSub: (dataSub) => { save("pid.dsub", dataSub); save("pid.tab", "data"); set({ dataSub, tab: "data" }); },
  setModelSub: (modelSub) => { save("pid.msub", modelSub); save("pid.tab", "model"); set({ modelSub, tab: "model" }); },
  setApcTech: (apcTech) => { save("pid.apc", apcTech); set({ apcTech }); },
  setWid: (wid) => { try { if (wid) sessionStorage.setItem("pid.wid", wid); else sessionStorage.removeItem("pid.wid"); } catch { /* */ } set({ wid }); },
  putJob: (j) => set((s) => ({ jobs: { ...s.jobs, [j.id]: j } })),
  sideCmd: { n: 0, open: true },
  sideAll: (open) => set((s) => ({ sideCmd: { n: s.sideCmd.n + 1, open } })),
  dropJob: (id) => set((s) => { const jobs = { ...s.jobs }; delete jobs[id]; return { jobs }; }),
}));
