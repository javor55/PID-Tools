// Stav nahrávání souboru: „Uploading x %“, pak fáze zpracování na serveru (čtení souboru, čas, smyčky).
import { useQuery } from "@tanstack/react-query";
import { request } from "../api/client";
import type { components } from "../api/schema";
import { useT } from "../i18n";
import { useUploads } from "../upload";
import "../styles/state.css";

type Status = components["schemas"]["UploadStatus"];

const KEYS = { reading: "src_ui_up_reading", time: "src_ui_up_time", loops: "src_ui_up_loops" } as const;

/** Fáze zpracování, která právě běží na serveru (dotaz se opakuje, dokud soubor nedoběhne). */
function useServerPhase(id: string | undefined, active: boolean): Status["phase"] | undefined {
  return useQuery({
    queryKey: ["upload", id], enabled: active && !!id, refetchInterval: 400, retry: false, gcTime: 0,
    queryFn: () => request<Status>("GET", `/uploads/${id}`),
  }).data?.phase;
}

export function UploadProgress() {
  const T = useT();
  const cur = useUploads((s) => s.cur);
  const processing = !!cur && cur.stage !== "uploading";
  const phase = useServerPhase(cur?.id, processing);
  if (!cur) return null;
  const stage = processing && phase && phase in KEYS ? (phase as keyof typeof KEYS) : null;
  const text = cur.stage === "uploading" ? T("src_ui_up_uploading", { name: cur.name, pct: cur.pct })
    : T(KEYS[stage ?? "reading"], { name: cur.name });
  return (
    <div className="up-status" role="status" aria-busy="true" data-testid="upload-status" data-stage={stage ?? cur.stage}>
      <span data-testid="upload-text">{text}</span>
      <progress aria-label={T("src_ui_up_label")} max={100} value={cur.stage === "uploading" ? cur.pct : undefined}
        data-testid="upload-bar" />
    </div>
  );
}
