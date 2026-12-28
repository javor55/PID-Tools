// Zápis čísel a dat podle zvoleného jazyka – jediné místo; mimo věty z T() (ty si čísla převedou samy).
import { queryClient } from "../queryClient";
import { useUi } from "../store";
import { num } from "./format";

/** Locale pro datum a čas: angličtina s 24h časem (en-GB), jinak kód jazyka. */
export const dateLocale = (lang: string) => (lang === "en" ? "en-GB" : lang);

const seps = new Map<string, string>();
function intlDec(lang: string): string {
  let d = seps.get(lang);
  if (d === undefined) {
    try { d = (1.5).toLocaleString(lang).charAt(1) || "."; } catch { d = "."; }
    seps.set(lang, d);
  }
  return d;
}

/**
 * Desetinný oddělovač jazyka: klíč `_decimal` jazykového souboru (stejně jako Python i18n.decimal), jinak podle Intl –
 * soubor ještě není načtený nebo klíč nemá.
 */
export const decOf = (lang: string, texts = queryClient.getQueryData<Record<string, string>>(["i18n", lang])) =>
  texts?._decimal ?? intlDec(lang);

/** Číslo pro zobrazení (tabulka, dlaždice, osa grafu) s desetinným oddělovačem zvoleného jazyka; jiný text beze změny. */
export const N = (x: number | string): string => num(String(x), decOf(useUi.getState().lang));

const days = new Map<string, Intl.DateTimeFormat>();
/** Den v čase UTC podle jazyka: „8 Oct“ (anglicky), „8.10.“ (česky), s rokem „8 Oct 2024“, „8.10.2024“. */
export function dayText(d: Date, year = false): string {
  const { lang } = useUi.getState(), key = `${lang}|${year}`;
  let f = days.get(key);
  if (!f) {
    f = new Intl.DateTimeFormat(dateLocale(lang), { day: "numeric", month: lang === "en" ? "short" : "numeric", timeZone: "UTC",
      ...(year ? { year: "numeric" as const } : {}) });
    days.set(key, f);
  }
  return f.format(d).replace(/\. /g, ".");
}
