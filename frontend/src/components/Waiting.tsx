// Ukazatel čekání (TICKET-043): stejný u všech výpočtů. Kolečko a uplynulý čas se hýbou, dokud se čeká; po 300 ms,
// aby rychlé odpovědi neblikaly. Úloha, na kterou se nedostalo volné místo na serveru, ukazuje „čeká ve frontě“.
import { type ButtonHTMLAttributes, type ReactNode, useEffect, useState } from "react";
import { useT } from "../i18n";
import { useJobRunner } from "../jobs";
import { useUi } from "../store";
import { toastError } from "./Toasts";
import "../styles/state.css";

export const SHOW_MS = 300;

/** Uplynulý čas čitelně: „7 s“, od minuty „1 min 5 s“. */
export function elapsed(ms: number): string {
  const s = Math.max(0, Math.floor(ms / 1000));
  return s < 60 ? `${s} s` : `${Math.floor(s / 60)} min ${s % 60} s`;
}

/** Právě běžící (nebo čekající) úloha otevřeného projektu; `kind` = cesta, kterou se spouští. Přežije přepnutí záložky. */
export const useJob = (kind: string | undefined) =>
  useUi((s) => (kind ? Object.values(s.jobs).find((j) => j.kind === kind && j.wid === s.wid) : undefined));

export function Spinner() {
  return <i className="wait-spin" aria-hidden="true" data-testid="wait-spin" />;
}

/** Běžící čas od `t0` (čtečka obrazovky ho nečte, měnil by se každou sekundu). */
export function Elapsed({ t0 }: { t0: number }) {
  const [text, setText] = useState(() => elapsed(Date.now() - t0));
  useEffect(() => { const t = setInterval(() => setText(elapsed(Date.now() - t0)), 200); return () => clearInterval(t); }, [t0]);
  return <span className="wait-time" aria-hidden="true" data-testid="wait-time">{text}</span>;
}

/** Kolečko, „Počítám…“ / „Čeká ve frontě…“ nebo vlastní text, a uplynulý čas. */
export function Waiting({ kind, text }: { kind?: string; text?: string }) {
  const T = useT();
  const job = useJob(kind);
  const [t0] = useState(() => Date.now());
  return (
    <span className="waiting" data-testid="waiting">
      <Spinner /><span>{job?.state === "queued" ? T("wait_queue") : text ?? T("wait_calc")}</span><Elapsed t0={job?.t0 ?? t0} />
    </span>
  );
}

/** Obsah až po 300 ms čekání (rychlé odpovědi nesmí problikávat), do té doby `fallback`. */
export function Late({ children, fallback }: { children: ReactNode; fallback: ReactNode }) {
  const [on, setOn] = useState(false);
  useEffect(() => { const t = setTimeout(() => setOn(true), SHOW_MS); return () => clearTimeout(t); }, []);
  return <>{on ? children : fallback}</>;
}

type RunProps = ButtonHTMLAttributes<HTMLButtonElement> & {
  busy?: boolean;
  /** Cesta úlohy (`run(kind)`): tlačítko pozná běžící úlohu i po návratu na záložku. */
  kind?: string;
  /** Text při čekání místo „Počítám…“. */
  wait?: string;
};

/** Tlačítko, které spouští výpočet: během něj ukazuje čekání a nejde stisknout znovu. */
export function RunButton({ busy, kind, wait, disabled, className = "btn", children, ...rest }: RunProps) {
  const on = !!useJob(kind) || !!busy;
  return (
    <button type="button" className={className} {...rest} disabled={disabled || on} aria-busy={on ? "true" : undefined}>
      {on ? <Late fallback={children}><Waiting kind={kind} text={wait} /></Late> : children}</button>
  );
}

/** Tlačítko úlohy, která jen změní data prostoru (výsledek nečte volající). Odmítnutí serverem se ohlásí. */
export function JobButton({ kind, body, label, ...rest }: Omit<RunProps, "onClick" | "busy"> & { kind: string; body?: unknown; label: string }) {
  const run = useJobRunner();
  return <RunButton kind={kind} {...rest} onClick={() => { run(kind, body, label).catch(toastError); }} />;
}
