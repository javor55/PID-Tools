// Hlavička podle návrhu: název, aktivní smyčka a „+ Další smyčka“, souhrn dat; vpravo Projekt a report, Nastavení a „?“.
// Pod ní řádek záložek s podtržením (Projekt a report není záložka, otevírá se tlačítkem).
import { useEffect, useRef, useState } from "react";
import type { components } from "../api/schema";
import { useWs, useWsQuery } from "../data";
import { dateLocale, intlNum, useLanguages, useT } from "../i18n";
import { type DataSub, isDiagSub, MODEL_SUBS, type ModelSub, NAV_TABS, type Theme, useUi } from "../store";
import { HelpButton } from "./Guide";
import { useSettingsUi } from "../settings/settingsStore";
import { lastSaved, newProject, pickLoop, saveProjectToast, useSaveState } from "../start/project";
import { toastError } from "./Toasts";
import { Seg } from "./Ui";
import { navMark } from "../lib/navStatus";
import { stepUndo } from "../shortcuts";

type LoopsT = components["schemas"]["Loops"];
type Loop = components["schemas"]["Loop"];
type Mapping = components["schemas"]["LoopMapping"];
type Sources = components["schemas"]["Sources"];
type UndoState = components["schemas"]["UndoState"];

/** Délka záznamu stručně: 45 s, 12 min, 2 h, 1,5 h. */
export function fmtDuration(s: number | null | undefined, lang: string) {
  if (!s || !Number.isFinite(s)) return "";
  const nf = (v: number) => intlNum(v, lang, { maximumFractionDigits: v < 10 ? 1 : 0 });
  if (s < 120) return `${nf(s)} s`;
  if (s < 7200) return `${nf(s / 60)} min`;
  return `${nf(s / 3600)} h`;
}

/**
 * Skupiny výběru smyčky. Seskupení je na jednom místě: je-li k dispozici výsledek triáže (E5), smyčky se řadí podle
 * verdiktu (`v_<id>`), jinak podle stavu modelu.
 */
export type LoopGroup = "work" | "nomodel" | "incomplete" | `v_${string}`;
export const LOOP_GROUPS: LoopGroup[] = ["work", "nomodel", "incomplete"];
export const VERDICT_GROUPS: LoopGroup[] = ["valve", "cascade", "foreign", "nonlinear", "tune", "low_auto", "ok"].map((v) => `v_${v}` as LoopGroup);
export function loopGroup(l: Loop, m?: Mapping, verdict?: string): LoopGroup {
  if (m ? !m.has_data || !m.roles.pv || !m.roles.mv : !l.pv || !l.mv) return "incomplete";
  if (verdict) return `v_${verdict}`;
  return l.has_model ? "work" : "nomodel";
}
/** Klíč překladu názvu skupiny a stavu: verdikty mají vlastní popisky. */
const grpKey = (g: LoopGroup, kind: "grp" | "st") => (g.startsWith("v_") ? `tri_v_${g.slice(2)}` : `ui_loop_${kind}_${g}`);
const loopLabel = (l: Loop, m: Mapping | undefined, T: ReturnType<typeof useT>) => {
  const tag = m?.tag || l.name || T("loop_n", { n: l.index + 1 });
  return m?.description ? `${tag} · ${m.description}` : tag;
};

/** Aktivní smyčka (výběr s hlavičkami skupin, stav) a „+ Smyčka“ (otevře Data › Zdroje a smyčky). */
function Loops() {
  const T = useT();
  const setDataSub = useUi((s) => s.setDataSub);
  const ws = useWs().data;
  const loops = useWsQuery<LoopsT>("loops", "/loops").data;
  const maps = useWsQuery<Mapping[]>("mappings", "/loops/mappings").data;
  const tri = useWsQuery<components["schemas"]["TriageResult"]>("triage", "/triage").data;
  const pick = pickLoop;                      // stejná cesta jako zkratky Alt+↑ / Alt+↓
  if (!ws?.has_data || !loops) return null;
  const mapOf = (l: Loop) => maps?.find((m) => m.index === l.index);
  const act = loops.loops.find((l) => l.index === loops.active);
  const verdictOf = (l: Loop) => (tri?.ready && tri.loops.length === loops.loops.length ? tri.loops[l.index]?.verdict : undefined);
  const groupOf = (l: Loop) => loopGroup(l, mapOf(l), verdictOf(l));
  const groups = tri?.ready ? [...VERDICT_GROUPS, "incomplete" as LoopGroup] : LOOP_GROUPS;
  const stText = (g: LoopGroup) => T(grpKey(g, "st"));
  const pill = act ? groupOf(act) : null;
  return (
    <div className="hloops" role="group" aria-label={T("ui_loops_group")}>
      <select aria-label={T("dk_loop")} title={T("h_loop_sel")} value={loops.active} data-testid="loop-select"
        onChange={(e) => { pick(+e.target.value).catch(toastError); }}>
        {groups.map((g) => {
          const ls = loops.loops.filter((l) => groupOf(l) === g);
          return ls.length > 0 && (
            <optgroup key={g} label={T(grpKey(g, "grp"))}>
              {ls.map((l) => <option key={l.index} value={l.index}>{loopLabel(l, mapOf(l), T)} — {stText(g)}</option>)}
            </optgroup>
          );
        })}
      </select>
      {pill && <span className={`hpill ${pill.startsWith("v_") ? "v-" + pill.slice(2) : pill}`} data-testid="loop-status" title={T("ui_loop_st_pill", { s: stText(pill) })}>{stText(pill)}</span>}
      <button type="button" className="hbtn small" onClick={() => setDataSub("sources")} title={T("ui_loop_add_go")}
        data-testid="loop-add-head">{T("ui_loop_add_short")}</button>
    </div>
  );
}

/** „3 soubory“ – tvar podle počtu (český tvar 1 | 2–4 | 5+ je v textu oddělený svislítkem). */
export function plural(T: ReturnType<typeof useT>, key: string, n: number) {
  const forms = T(key).split("|");
  const f = n === 1 ? forms[0] : n >= 2 && n <= 4 ? forms[1] : forms[2] ?? forms[1] ?? forms[0];
  return (f ?? "").replace("{n}", String(n));
}

/** Souhrn projektu: „3 soubory · 9 smyček · uloženo 10:32“ (čas ručního uložení nebo záchranné kopie ze serveru). */
function Summary() {
  const T = useT();
  const ws = useWs().data;
  const src = useWsQuery<Sources>("sources", "/sources").data;
  const loops = useWsQuery<LoopsT>("loops", "/loops").data;
  const lang = useUi((s) => s.lang);
  const st = useSaveState().data;
  if (!ws?.has_data) return null;
  const nf = src?.sources.length ?? 1;
  const at = lastSaved(st);
  const t = at ? new Date(at * 1000).toLocaleTimeString(dateLocale(lang), { hour: "2-digit", minute: "2-digit" }) : "";
  const a = { f: plural(T, "ui_n_files", nf), l: plural(T, "ui_n_loops", loops?.loops.length ?? 1), t };
  return <span className="hsum" data-testid="data-sum" data-dirty={st?.dirty ? "1" : "0"} title={T("app_hsum_h")}>{T(at ? "app_hsum" : "app_hsum_unsaved", a)}{st?.dirty && at ? " •" : ""}</span>;
}

/** Tlačítko „Uložit“ (Ctrl+S): primární, když jsou neuložené změny; bez dat nedostupné; chyba jde do toastu. */
function SaveButton() {
  const T = useT();
  const st = useSaveState().data;
  const [busy, setBusy] = useState(false);
  const onClick = () => { setBusy(true); void saveProjectToast().finally(() => setBusy(false)); };
  return (
    <button type="button" className={st?.dirty ? "hbtn small primary" : "hbtn small"} data-testid="head-save" onClick={onClick}
      disabled={!st?.has_data || busy} aria-busy={busy} title={`${T("app_save_h")} (Ctrl+S)`}>{T("app_save")}</button>
  );
}

/** Tlačítka Zpět / Znovu (FEATURE-006, Ctrl+Z / Ctrl+Y): `title` nese popisek kroku ze serveru, bez kroku jsou neaktivní. */
function UndoButtons() {
  const T = useT();
  const q = useWsQuery<UndoState>("undo", "/undo");
  const [busy, setBusy] = useState(false);
  const go = (kind: "undo" | "redo") => { setBusy(true); stepUndo(kind).catch(toastError).finally(() => setBusy(false)); };
  const one = (kind: "undo" | "redo", icon: string) => {
    const label = q.data?.[kind];
    const text = label ? T(`${kind}_title`, { label }) : T(`${kind}_empty`);
    return (
      <button type="button" className="hbtn small" data-testid={`head-${kind}`} onClick={() => go(kind)} disabled={!label || busy}
        aria-label={text} title={text}>{icon}</button>
    );
  };
  return <span className="hundo">{one("undo", "\u21b6")}{one("redo", "\u21b7")}</span>;
}

/** Nastavení (jazyk, vzhled) jako rozbalovací panel pod tlačítkem. */
function Settings() {
  const T = useT();
  const { lang, setLang, theme, setTheme } = useUi();
  const langs = useLanguages();
  const openSettings = useSettingsUi((s) => s.openSettings);
  const ref = useRef<HTMLDetailsElement>(null);
  useEffect(() => {
    const close = (e: MouseEvent) => {
      if (ref.current?.open && !ref.current.contains(e.target as Node)) ref.current.open = false;
    };
    document.addEventListener("mousedown", close);
    return () => document.removeEventListener("mousedown", close);
  }, []);
  return (
    <details className="pop" ref={ref} data-testid="settings">
      <summary className="hbtn">{T("tb_settings")}</summary>
      <div className="pop-body">
        <label className="field">
          <span>{T("ui_lang")}</span>
          <select aria-label={T("ui_lang")} data-lang-select value={lang} onChange={(e) => setLang(e.target.value)}>
            {langs.map((l) => <option key={l.code} value={l.code}>{l.name}</option>)}
          </select>
        </label>
        <label className="field">
          <span>{T("ui_theme")}</span>
          <select aria-label={T("ui_theme")} data-theme-select value={theme} onChange={(e) => setTheme(e.target.value as Theme)}>
            <option value="system">{T("ui_theme_system")}</option>
            <option value="light">{T("ui_theme_light")}</option>
            <option value="dark">{T("ui_theme_dark")}</option>
          </select>
        </label>
        <button type="button" className="hbtn" data-testid="open-settings" title={T("rg_ui_open_settings_h")}
          onClick={() => { if (ref.current) ref.current.open = false; openSettings("controllers"); }}>{T("rg_ui_open_settings")}</button>
      </div>
    </details>
  );
}

/** „Nový“ projekt: s neuloženými změnami se nejdřív zeptá. */
function NewButton() {
  const T = useT();
  const st = useSaveState().data;
  return (
    <button type="button" className="hbtn" data-testid="new-project" title={T("app_new_h")}
      onClick={() => { if (!st?.dirty || window.confirm(T("app_new_confirm"))) void newProject(); }}>{T("app_new")}</button>
  );
}

/** Záložky hlavní navigace: za názvem značka stavu postupu (✓ vše splněno, ! varování) a shrnutí v `title` / `aria-label`. */
function NavTabs() {
  const T = useT();
  const { tab, setTab } = useUi();
  const closeSettings = useSettingsUi((s) => s.close);
  const st = useWsQuery<components["schemas"]["GuideStatus"]>("guide-status", "/guide/status").data;
  return (
    <nav className="tabs" role="tablist" aria-label={T("ui_tabs")}>
      {NAV_TABS.map((t) => {
        const s = st?.tabs[t.id];
        const mark = navMark(s);
        const n = s ? s.ok + s.warn + s.todo : 0;
        const sum = s && n > 0 ? T(s.warn > 0 ? "nav_prog_warn" : "nav_prog", { ok: s.ok, n, w: s.warn }) : "";
        return (
          <button key={t.id} role="tab" className="tab" aria-selected={tab === t.id} onClick={() => { closeSettings(); setTab(t.id); }}
            data-tab={t.id} aria-label={sum ? `${T(t.label)}: ${sum}` : undefined} title={sum || undefined}>
            {T(t.label)}
            {mark && <span className={`tab-mark ${mark}`} aria-hidden="true" data-testid={`tab-mark-${t.id}`}>{mark === "ok" ? "✓" : "!"}</span>}
          </button>
        );
      })}
    </nav>
  );
}

export function Header() {
  const { tab } = useUi();
  return (
    <header className="header">
      <div className="hrow">
        <div className="hleft">
          <h1>PID Tools</h1>
          <Loops />
          <Summary />
          <SaveButton />
          <UndoButtons />
        </div>
        <div className="hright">
          <NewButton />
          <Settings />
          <HelpButton />
        </div>
      </div>
      <NavTabs />
      {tab === "data" && <DataSubNav />}
      {tab === "model" && <ModelSubNav />}
    </header>
  );
}

/** Položka lišty podzáložek: `to` = cíl kliknutí, `id` = hodnota `data-sub`, `help` = klíč textu pro `title`. */
interface SubItem { id: string; label: string; help: string; on: boolean; to: () => void }

/** Společná lišta podzáložek (Data, Model): stejný vzhled a role `tablist`; `children` = doplňkové ovládání vpravo. */
function SubTabs({ items, label, testid, children }: { items: SubItem[]; label: string; testid: string; children?: React.ReactNode }) {
  const T = useT();
  return (
    <nav className="subtabs" role="tablist" aria-label={label} data-testid={testid}>
      {items.map((t) => (
        <button key={t.label} role="tab" className="subtab" aria-selected={t.on} title={T(t.help)} data-sub={t.id}
          onClick={t.to}>{T(t.label)}</button>
      ))}
      {children}
    </nav>
  );
}

/** Podzáložky Data (Zdroje a smyčky · Trendy · Kvalita dat · Diagnostika) + u Diagnostiky přepínač Všechny smyčky / Detail. */
function DataSubNav() {
  const T = useT();
  const { dataSub, setDataSub } = useUi();
  const item = (id: string, to: DataSub, on: boolean): SubItem =>
    ({ id, label: `ui_dsub_${id}`, help: `h_dsub_${id}`, on, to: () => setDataSub(to) });
  const items = [
    item("sources", "sources", dataSub === "sources"),
    item("trends", "trends", dataSub === "trends"),
    item("quality", "quality", dataSub === "quality"),
    item("diag", isDiagSub(dataSub) ? dataSub : "diag-all", isDiagSub(dataSub)),
  ];
  return (
    <SubTabs items={items} label={T("ui_dsubs")} testid="data-subtabs">
      {isDiagSub(dataSub) && (
        <Seg value={dataSub} options={["diag-all", "diag-detail"] as const} label={T("ui_dsub_diag")} small testid="diag-sub"
          fmt={(v) => T(v === "diag-all" ? "ui_dsub_diag_all" : "ui_dsub_diag_detail")}
          titles={(v) => T(v === "diag-all" ? "h_dsub_diag_all" : "h_dsub_diag_detail")} help="h_dsub_diag" onChange={setDataSub} />
      )}
    </SubTabs>
  );
}

/** Podzáložky Modelu (FEATURE-005): Identifikace · Validace · Rezidua a nejistota. */
function ModelSubNav() {
  const T = useT();
  const { modelSub, setModelSub } = useUi();
  const items = MODEL_SUBS.map((id: ModelSub): SubItem =>
    ({ id, label: `ui_msub_${id}`, help: `h_msub_${id}`, on: modelSub === id, to: () => setModelSub(id) }));
  return <SubTabs items={items} label={T("ui_msubs")} testid="model-subtabs" />;
}
