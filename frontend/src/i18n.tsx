// Texty z API (/i18n/{lang} – stejné soubory jako Python). T(klíč, argumenty) jako v Pythonu.
import { useQuery } from "@tanstack/react-query";
import { useCallback } from "react";
import { api, type Language } from "./api/client";
import { format } from "./lib/format";
import { decOf } from "./lib/locale";
import { useUi } from "./store";

export function useTexts() {
  const lang = useUi((s) => s.lang);
  return useQuery({ queryKey: ["i18n", lang], queryFn: () => api.texts(lang), staleTime: Infinity }).data;
}

export type { Language };
export { dateLocale, dayText, decOf, intlNum, N } from "./lib/locale";

/** Dostupné jazyky (soubory pidtools/i18n/*.json), angličtina první. */
export function useLanguages(): Language[] {
  return useQuery({ queryKey: ["i18n-langs"], queryFn: api.languages, staleTime: Infinity }).data
    ?? [{ code: "en", name: "English", coverage: 1 }];
}

export function useDec(): string {
  const lang = useUi((s) => s.lang);
  useUi((s) => s.decimal);                       // změna oddělovače v Nastavení překreslí čísla i věty (useT)
  return decOf(lang, useTexts());
}

/** Klíče, pro které už vývojový režim varoval (jedno varování na klíč za běh stránky). */
const warned = new Set<string>();

/**
 * Vývojový režim (`import.meta.env.DEV`): chybějící klíč se ohlásí jednou `console.warn`. Ve vitestu
 * (`MODE === "test"`) se nevaruje, aby výstup testů nebyl zahlcen; v produkčním sestavení se nevaruje vůbec.
 * Dokud se texty načítají (`data` je `undefined`), nejde o chybějící klíč.
 */
function warnMissing(key: string) {
  if (!import.meta.env.DEV || import.meta.env.MODE === "test" || warned.has(key)) return;
  warned.add(key);
  console.warn(`i18n: chybí text pro klíč "${key}"`);
}

export function useT() {
  const data = useTexts(), dec = useDec();
  return useCallback(
    (key: string, args?: Record<string, unknown>) => {
      const text = data?.[key];
      if (text === undefined && data) warnMissing(key);
      return format(text ?? key, args, dec);
    },
    [data, dec],
  );
}
