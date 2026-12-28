// Společný základ grafů nad prohlížečem záznamu (viewer.js) s úrovněmi detailu – Model › Identifikace (ModelChart) a Diagnostika
// (DiagChart): popisy zdrojů signálů (mřížka smyčky, ostatní signály záznamu), prostředí (texty, jazyk, vzhled, paleta), hodiny
// a připojení modulu k prvku stránky. Obaly si jen složí signály (zdroj, název, popis), výchozí rozložení a úseky a předají je sem.
import { type RefObject, useCallback, useEffect, useMemo, useRef, useState } from "react";
import { type LodInfo, useLodInfo } from "../api/lod";
import type { components } from "../api/schema";
import mountViewer, { type ViewerData } from "../legacy/viewer.js";
import PIDViewAn from "../legacy/viewer_an.js";
import "../legacy/viewer.css";
import { useWs } from "../data";
import { useDec, useT, useTexts } from "../i18n";
import { readable, usePalette } from "../lib/palette";
import { useUi } from "../store";

(window as unknown as { PIDViewAn?: unknown }).PIDViewAn ??= PIDViewAn;

type Ws = components["schemas"]["WorkspaceInfo"];

/** Mřížka smyčky (PV, MV, SP, poruchy): popis zdroje signálů; stejný dotaz sdílejí všechny grafy (mezipaměť dotazů). */
export function useGridInfo() {
  const wid = useUi((s) => s.wid);
  const ws = useWs().data;
  return useLodInfo("grid", ["ws", wid, "grid", ws?.pv, ws?.mv, ws?.sp, ws?.dists, ws?.n], !!ws?.has_data);
}

/** Všechny signály záznamu smyčky ze souboru: ostatní signály (mimo smyčku) lze přidat do grafu. */
export function useRawInfo() {
  const wid = useUi((s) => s.wid);
  const ws = useWs().data;
  return useLodInfo("raw", ["ws", wid, "rawsignals", ws?.fname, ws?.n, ws?.layout], !!ws?.has_data);
}

/** Texty, jazyk, oddělovač, jednotka času, vzhled a paleta; `col` upraví barvu řady podle čitelnosti na tmavém pozadí. */
export function useViewerEnv() {
  const T = useT();
  const texts = useTexts();
  const lang = useUi((s) => s.lang), tunit = useUi((s) => s.tunit), dec = useDec();
  const dark = useUi((s) => s.theme) === "dark" || document.documentElement.dataset.theme === "dark";
  const pal = usePalette();
  const card = pal.card;
  const col = useCallback((c: string) => (dark ? readable(c, card) : c), [dark, card]);
  return { T, texts, lang, dark, pal, col, dec, tunit };
}

/** Texty vw_* bez prefixu (tvar, který čte viewer.js). */
export const viewerTxt = (texts: Record<string, string>): Record<string, string> =>
  Object.fromEntries(Object.entries(texts).filter(([k]) => k.startsWith("vw_")).map(([k, v]) => [k.slice(3), v]));

/** Čas t = 0 balíku jako ms epochy (čas ze souboru je „jak na hodinách“, proto UTC), nebo null bez počátku záznamu. */
export function clockOf(ws: Ws, tmin: number): number | null {
  const c = ws.origin ? Date.parse(ws.origin.replace(" ", "T") + "Z") + tmin * 1000 : NaN;
  return Number.isFinite(c) ? c : null;
}

/**
 * Ostatní signály záznamu, které lze přidat do grafu k signálům smyčky: ty, které nepatří smyčce a jejichž název nekoliduje
 * s `reserved` ani s názvy poruch d0, d1…
 */
export function recordExtras(raw: LodInfo | undefined, ws: Ws, reserved: Set<string>): LodInfo["sigs"] {
  const loopNames = new Set([ws.pv, ws.mv, ws.sp, ...(ws.dists ?? [])].filter((x): x is string => !!x));
  return (raw?.sigs ?? []).filter((s) => !loopNames.has(s.id) && !reserved.has(s.id) && !/^d\d+$/.test(s.id));
}

/** Jedinečné zobrazené názvy signálů (shoda názvů, např. SP = PV, se rozliší tečkou). */
export function uniqueNames() {
  const used = new Set<string>();
  return (n: string) => { let k = n || "?"; while (used.has(k)) k += "·"; used.add(k); return k; };
}

export interface ViewerHandlers {
  onLayout: (layout: string) => void;
  /** Změna úseků uživatelem; slib doběhne, až je zápis i obnovení dat hotové (odmítnutí = graf se vrátí ke stavu serveru). */
  onWins?: (w: unknown) => void | Promise<void>;
  onMode?: (mode: string) => void;
}

/**
 * Připojí viewer.js k prvku `box` s daty `data` (null = zatím není co kreslit). Stejný otisk dat = jen aktualizace stávající
 * instance (zoom zůstane); úseky a rozložení se aktualizují v modulu. Odpojení až s komponentou, ne při každé změně dat.
 * Dokud uživatel píše číslo do čipu úseku, nová data počkají (jinak by se pole vytvořilo znovu a rozepsané číslo zmizelo);
 * doplní se po opuštění pole, a když uživatel číslo potvrdil, až po jeho uložení.
 */
export function useViewerMount(box: RefObject<HTMLElement | null>, data: Omit<ViewerData, "sig"> | null, handlers: ViewerHandlers) {
  const destroy = useRef<(() => void) | null>(null);
  const h = useRef(handlers);
  const [round, setRound] = useState(0);                 // pokyn doplnit do grafu data, která čekala
  const [fails, setFails] = useState(0);                 // odmítnutý zápis úseků: graf se postaví znovu podle serveru
  const sent = useRef(false);                            // uživatel mezitím změnu potvrdil: čekat na její uložení
  const apply = useCallback(() => setRound((n) => n + 1), []);
  useEffect(() => { h.current = handlers; });
  const sig = useMemo(() => (data
    ? [data.hash, data.dec, data.tunit, data.dark, JSON.stringify(data.sigs.map((s) => [s.name, s.role, s.color, s.unit])), fails].join("|") : ""), [data, fails]);
  useEffect(() => {
    if (!box.current || !data) return;
    const inp = document.activeElement;
    const chips = inp instanceof HTMLInputElement && box.current.contains(inp) ? inp.closest(".pidv-chips") : null;
    if (chips) {
      sent.current = false;
      const out = (e: Event) => {
        const to = (e as FocusEvent).relatedTarget;
        if (!sent.current && !(to instanceof Node && chips.contains(to))) apply();
      };
      chips.addEventListener("focusout", out);
      return () => chips.removeEventListener("focusout", out);
    }
    destroy.current = mountViewer({
      data: { ...data, sig }, parentElement: box.current,
      setStateValue: (key, value) => {
        if (key === "layout" && typeof value === "string" && value.length <= 65536) h.current.onLayout(value);
        else if (key === "wins") {
          sent.current = true;
          Promise.resolve(h.current.onWins?.(value)).then(apply, () => setFails((n) => n + 1));
        }
      },
      setTriggerValue: (key, value) => { if (key === "mode") h.current.onMode?.(String(value)); },
    });
  }, [box, data, sig, round, apply]);
  useEffect(() => () => { destroy.current?.(); destroy.current = null; }, []);
}
