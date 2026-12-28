// Upozornění na dlouhý úsek identifikace: počítá se s hrubším krokem, než mají data (TICKET-041), a dopravní zpoždění
// je proto méně přesné. Ukazuje se u souborů (hned po nahrání) a u tlačítka Identifikovat.
import { useWs } from "../data";
import { useDec, useT } from "../i18n";

export function IdStepWarn() {
  const T = useT();
  const dec = useDec();
  const ws = useWs().data;
  if (!ws?.has_data || !ws.Ts_id || !ws.Ts_src || ws.Ts_id <= ws.Ts_src * 1.001) return null;
  const num = (x: number) => String(+x.toPrecision(3)).replace(".", dec);
  return <div className="small warn" role="status" data-testid="id-step-warn">{T("id_step_warn", { ts: num(ws.Ts_id), t0: num(ws.Ts_src) })}</div>;
}
