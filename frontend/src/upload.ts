// Nahrání souboru s průběhem: stav pro rozhraní (Zustand) a odeslání přes `uploadRequest`. Fázi zpracování na serveru
// (čtení souboru, čas, smyčky) čte `UploadProgress` dotazem na `GET /uploads/{id}` (TanStack Query).
import { create } from "zustand";
import { uploadRequest } from "./api/client";

export type UploadStage = "uploading" | "reading" | "time" | "loops";
export interface UploadInfo { id: string; name: string; stage: UploadStage; pct: number }

interface UploadStore { cur: UploadInfo | null; set: (u: UploadInfo | null) => void }
export const useUploads = create<UploadStore>((set) => ({ cur: null, set: (cur) => set({ cur }) }));

/** Náhodné id nahrávání (24 hex znaků; server ho jen používá jako klíč fáze). */
export function uploadId(): string {
  return Array.from(crypto.getRandomValues(new Uint8Array(12)), (b) => b.toString(16).padStart(2, "0")).join("");
}

/**
 * Pošle soubor jako tělo požadavku a po dobu nahrávání i zpracování drží `useUploads` (procenta, pak fáze serveru).
 * Chybu serveru (`ApiError`) vyhodí dál; stav se uklidí vždy.
 */
export async function uploadTracked<T>(method: string, path: string, file: File): Promise<T> {
  const id = uploadId();
  const set = useUploads.getState().set;
  set({ id, name: file.name, stage: "uploading", pct: 0 });
  try {
    return await uploadRequest<T>(method, `${path}${path.includes("?") ? "&" : "?"}upload=${id}`, file, {
      onProgress: (sent, total) => {
        const pct = total > 0 ? Math.min(100, Math.floor((sent * 100) / total)) : 0;
        set({ id, name: file.name, stage: sent >= total ? "reading" : "uploading", pct });
      },
    });
  } finally {
    if (useUploads.getState().cur?.id === id) set(null);
  }
}
