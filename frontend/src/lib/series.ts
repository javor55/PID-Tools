// Pomocné funkce pro grafy záznamu: úseky, kde je maska zapnutá (vyloučené části), a jednotka časové osy.
import type { TimeUnit } from "../store";

type Arr = ArrayLike<number>;

/** Úseky [od, do] [s], kde je `mask` nenulová (nejvýš 300). */
export function runs(mask: Arr, t: Arr): [number, number][] {
  const out: [number, number][] = [];
  let a = -1;
  for (let i = 0; i <= mask.length; i++) {
    const on = i < mask.length && !!mask[i];
    if (on && a < 0) a = i;
    if (!on && a >= 0) { out.push([t[a], t[Math.min(i, t.length - 1)]]); a = -1; if (out.length >= 300) break; }
  }
  return out;
}

export const UNIT_S = { s: 1, min: 60, h: 3600 } as const;

/** Jednotka časové osy: volba `pref` (Nastavení › Grafy a jednotky), „auto“ = podle délky `span` [s]. */
export function timeUnit(span: number, pref: TimeUnit = "auto"): { u: keyof typeof UNIT_S; f: number } {
  const u = pref !== "auto" ? pref : span <= 1200 ? "s" : span <= 72000 ? "min" : "h";
  return { u, f: UNIT_S[u] };
}
