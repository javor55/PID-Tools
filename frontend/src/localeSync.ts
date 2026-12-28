// Jazyk a desetinný oddělovač pro texty ze serveru. Mimo komponenty: hlavičky požadavků se musí změnit dřív, než se komponenty
// překreslí a pošlou nové dotazy (efekty potomků běží před efektem v App).
import { setLocale } from "./api/client";
import { queryClient } from "./queryClient";
import { useUi } from "./store";

/** Dotazy, v jejichž odpovědích jsou věty nebo čísla ve větách ze serveru. */
const TEXTS = new Set(["ws", "ctl", "ctl-parts", "controllers"]);

export function startLocaleSync(): () => void {
  const apply = () => {
    const { lang, decimal } = useUi.getState();
    setLocale(lang, decimal);
    document.documentElement.lang = lang;
  };
  apply();
  return useUi.subscribe((s, prev) => {
    if (s.lang === prev.lang && s.decimal === prev.decimal) return;
    apply();
    void queryClient.invalidateQueries({ predicate: (q) => TEXTS.has(String(q.queryKey[0])) });
  });
}
