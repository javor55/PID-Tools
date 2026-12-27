// Soubor puštěný kamkoli na stránku (TICKET-028): jeden společný posluchač pro celou aplikaci. Prohlížeč soubor nikdy
// neotevře místo aplikace. Kde se data načítají (`loads`: záložka Data a úvodní obrazovka), přidá se jako další zdroj
// stejně jako v kartě Soubory; jinde se jen ukáže, kam patří. Co zachytí vlastní plocha karty, sem už nepatří.
import { useEffect, useRef, useState } from "react";
import { ApiError } from "../api/client";
import { useWs } from "../data";
import { useT } from "../i18n";
import { useAddSource } from "../tabs/data/sources/api";
import { useToasts } from "./Toasts";
import { UploadProgress } from "./UploadProgress";
import "../styles/pagedrop.css";

const TYPES = /\.(csv|txt|xlsx|xls)$/i;

/** `progress` = průběh ukázat tady (pohled sám nahrávání neukazuje). */
export function PageDrop({ loads, progress }: { loads: boolean; progress: boolean }) {
  const T = useT();
  const had = !!useWs().data?.has_data;
  const add = useAddSource();
  const push = useToasts((s) => s.push);
  const [over, setOver] = useState(false);
  const [mine, setMine] = useState(false);

  const load = async (files: File[]) => {
    if (!loads) { push({ kind: "err", text: T("drop_elsewhere") }); return; }
    setMine(true);
    for (const f of files) {
      if (!TYPES.test(f.name)) { push({ kind: "err", text: T("drop_type", { name: f.name }) }); continue; }
      try {
        await add.mutateAsync(f);
        if (had) push({ kind: "ok", text: T("drop_added", { name: f.name }) });      // prázdný projekt se rovnou vyplní
      } catch (e) {
        push({ kind: "err", text: `${f.name}: ${e instanceof ApiError ? T(e.message) : String(e)}` });
      }
    }
    setMine(false);
  };
  const cur = useRef(load);
  useEffect(() => { cur.current = load; });

  useEffect(() => {
    const has = (e: DragEvent) => Array.from(e.dataTransfer?.types ?? []).includes("Files");
    let depth = 0;
    // potvrzuje se i dragenter: když se obsah pod kurzorem překreslí, přijde znovu a puštění bez potvrzení se zahodí
    const enter = (e: DragEvent) => { if (has(e)) { e.preventDefault(); depth++; setOver(true); } };
    const leave = (e: DragEvent) => { if (has(e) && --depth <= 0) { depth = 0; setOver(false); } };
    const moved = () => { if (depth) { depth = 0; setOver(false); } };      // myš se při tažení nehlásí: tažení skončilo jinde
    const dragover = (e: DragEvent) => { if (has(e)) e.preventDefault(); };
    const drop = (e: DragEvent) => {
      if (!has(e)) return;
      depth = 0; setOver(false);
      if (e.defaultPrevented) return;                                  // soubor už převzala plocha pod kurzorem
      e.preventDefault();
      void cur.current(Array.from(e.dataTransfer?.files ?? []));       // chyby ukazuje `load`
    };
    window.addEventListener("dragenter", enter); window.addEventListener("dragleave", leave);
    window.addEventListener("dragover", dragover); window.addEventListener("drop", drop);
    window.addEventListener("pointermove", moved);
    return () => {
      window.removeEventListener("dragenter", enter); window.removeEventListener("dragleave", leave);
      window.removeEventListener("dragover", dragover); window.removeEventListener("drop", drop);
      window.removeEventListener("pointermove", moved);
    };
  }, []);

  return (
    <>
      {over && <div className="pagedrop" aria-hidden="true" data-testid="page-drop" data-loads={loads}>
        <span>{T(loads ? "ui_data_drop_active" : "drop_elsewhere")}</span></div>}
      {mine && progress && <div className="pagedrop-progress"><UploadProgress /></div>}
    </>
  );
}
