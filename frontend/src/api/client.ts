// Klient API (pidtools.api). Token: desktop ho předá v adrese (#token=…) nebo jako window.__PID__.token;
// uloží se do sessionStorage. Jazyk odpovědí podle zvoleného jazyka (Accept-Language).
import type { components } from "./schema";

export type JobInfo = components["schemas"]["JobInfo"];
export type WorkspaceInfo = components["schemas"]["WorkspaceInfo"];
export type Health = components["schemas"]["Health"];
export type Language = components["schemas"]["Language"];
export type Config = components["schemas"]["Config"];

declare global {
  interface Window { __PID__?: { token?: string; api?: string } }
}

const KEY = "pidtools.token";

function readToken(): string | null {
  const m = /(?:^|[#&])token=([^&]+)/.exec(window.location.hash);
  if (m) {
    try { sessionStorage.setItem(KEY, decodeURIComponent(m[1])); } catch { /* bez úložiště */ }
    history.replaceState(null, "", window.location.pathname + window.location.search);
    return decodeURIComponent(m[1]);
  }
  if (window.__PID__?.token) return window.__PID__.token;
  try { return sessionStorage.getItem(KEY); } catch { return null; }
}

let token: string | null = typeof window !== "undefined" ? readToken() : null;
let lang = "en";
let decimal = "auto";                            // zvolený desetinný oddělovač; „auto“ se neposílá (server ho vezme podle jazyka)
// Stabilní cesty API mají prefix /api/v1 (cesty bez prefixu jsou jen dočasný alias pro starší klienty).
const base = ((typeof window !== "undefined" && window.__PID__?.api) || "") + "/api/v1";

/** Jazyk a desetinný oddělovač textů ze serveru. */
export function setLocale(l: string, dec: string) { lang = l; decimal = dec; }
export function setToken(t: string | null) { token = t; }

/** `message` = věta serveru v jazyce rozhraní (nebo klíč textu), `code` = stálý kód (`detail`), stejný ve všech jazycích. */
export class ApiError extends Error {
  constructor(public status: number, message: string, public code = message) { super(message); }
}
/** Server neodpovídá (výpadek sítě, konec serveru). Zrušený požadavek zůstává `AbortError`. */
const offline = (e: unknown) => (e instanceof TypeError ? new ApiError(0, "api_offline") : e);

/** Text chyby pro uživatele; ukazuje se vždy přes `T()`, protože to může být klíč (`api_offline`, `pub_busy`). */
export const errText = (e: unknown): string => (e instanceof Error ? e.message : String(e));

function headers(extra: Record<string, string> = {}): Record<string, string> {
  const h: Record<string, string> = { "Accept-Language": lang, ...extra };
  if (decimal !== "auto") h["X-Decimal"] = decimal;
  if (token) h.Authorization = `Bearer ${token}`;
  return h;
}

let session: Promise<Config | null> | null = null;

/**
 * Nasazení (`/config`): režim desktop / team / public a limity. Ve veřejném režimu server tímto prvním voláním vydá
 * relaci (cookie), proto všechna další volání čekají – souběžné požadavky bez cookie by dostaly každý jinou relaci.
 */
export function ensureSession(): Promise<Config | null> {
  session ??= fetch(base + "/config", { headers: headers() })
    .then(async (r) => { if (r.ok) return (await r.json()) as Config; session = null; return null; })
    .catch(() => { session = null; return null; });
  return session;
}

/**
 * Chyba z těla odpovědi: `message` = věta v jazyce rozhraní, `detail` = kód (řetězec, jinak JSON se seznamem problémů).
 * Bez čitelného těla (chyba proxy) `api_offline`.
 */
function failure(status: number, body: () => unknown): ApiError {
  try {
    const j = body() as { detail?: unknown; message?: unknown } | null;
    if (j?.detail === undefined) return new ApiError(status, "api_offline");
    const code = typeof j.detail === "string" ? j.detail : JSON.stringify(j.detail);
    return new ApiError(status, typeof j.message === "string" ? j.message : code, code);
  } catch { return new ApiError(status, "api_offline"); }
}

interface CallOpts { json?: unknown; raw?: ArrayBuffer | Blob; signal?: AbortSignal }

/** Jediná cesta všech požadavků: relace, hlavičky, odeslání a jediné čtení chyby. */
async function call(method: string, path: string, opts: CallOpts = {}): Promise<Response> {
  if (path !== "/config") await ensureSession();
  const init: RequestInit = { method, signal: opts.signal };
  if (opts.raw !== undefined) {
    init.headers = headers({ "Content-Type": "application/octet-stream" });
    init.body = opts.raw;
  } else if (opts.json !== undefined) {
    init.headers = headers({ "Content-Type": "application/json" });
    init.body = JSON.stringify(opts.json);
  } else {
    init.headers = headers();
  }
  const r = await fetch(base + path, init).catch((e: unknown) => { throw offline(e); });
  if (!r.ok) {
    const j: unknown = await r.json().catch(() => null);
    throw failure(r.status, () => j);
  }
  return r;
}


export async function request<T>(method: string, path: string, body?: unknown, signal?: AbortSignal): Promise<T> {
  const r = await call(method, path, { json: body, signal });
  if (r.status === 204) return undefined as T;
  const ct = r.headers.get("content-type") ?? "";
  return (ct.includes("json") ? r.json() : r.arrayBuffer()) as Promise<T>;
}

/**
 * POST bez čekání na odpověď, který přežije zavření stránky (`keepalive`). Relaci (`ensureSession`) nečeká – při zavírání
 * na ni není čas. Chyby se tiše zahazují: stránka se zavírá, není komu je hlásit.
 */
export function postKeepalive(path: string): void {
  try {
    fetch(base + path, { method: "POST", headers: headers(), keepalive: true }).catch(() => undefined);
  } catch { /* stránka se zavírá, chybu nemá kdo přijmout */ }
}

/** Požadavek s binárním tělem (soubor, nejlépe přímo `File`: bez kopie do paměti) – odpověď JSON. */
export async function rawRequest<T>(method: string, path: string, body: ArrayBuffer | Blob, signal?: AbortSignal): Promise<T> {
  const r = await call(method, path, { raw: body, signal });
  return r.json() as Promise<T>;
}

/**
 * Nahrání souboru s průběhem odesílání. `fetch` průběh odesílání nezná, proto XMLHttpRequest (`upload.onprogress`);
 * tělem je přímo `File` / `Blob` (prohlížeč ho čte po částech, hlavní vlákno se nezastaví kopií 100 MB do paměti).
 * Relace, hlavičky a chyby (`ApiError` s textem serveru) jako u `rawRequest`; odpověď je JSON.
 */
export async function uploadRequest<T>(method: string, path: string, body: Blob,
  opts: { signal?: AbortSignal; onProgress?: (sent: number, total: number) => void } = {}): Promise<T> {
  await ensureSession();
  return new Promise<T>((resolve, reject) => {
    const x = new XMLHttpRequest();
    const fail = (e: unknown) => reject(e);
    x.open(method, base + path);
    for (const [k, v] of Object.entries(headers({ "Content-Type": "application/octet-stream" }))) x.setRequestHeader(k, v);
    x.responseType = "text";
    x.upload.onprogress = (e) => { if (e.lengthComputable) opts.onProgress?.(e.loaded, e.total); };
    x.onload = () => {
      if (x.status < 200 || x.status >= 300) return fail(failure(x.status, () => JSON.parse(x.responseText)));
      try {
        const out = JSON.parse(x.responseText) as T;
        resolve(out);
      } catch (e) { fail(e); }
    };
    x.onerror = () => fail(new ApiError(0, "api_offline"));
    x.onabort = () => fail(new DOMException("Upload aborted", "AbortError"));
    opts.signal?.addEventListener("abort", () => x.abort(), { once: true });
    x.send(body);
  });
}

/** Binární odpověď (signály, průběhy); s tělem jako POST JSON. */
export async function binary(path: string, body?: unknown, signal?: AbortSignal): Promise<ArrayBuffer> {
  const r = await call(body === undefined ? "GET" : "POST", path, { json: body, signal });
  return r.arrayBuffer();
}

/** Odpověď jako bajty bez ohledu na typ (soubor ke stažení: projekt, protokol); tělo JSON jen u POST. */
export async function bytes(method: string, path: string, body?: unknown, signal?: AbortSignal): Promise<ArrayBuffer> {
  const r = await call(method, path, { json: body, signal });
  return r.arrayBuffer();
}

export const api = {
  health: () => request<Health>("GET", "/health"),
  config: () => ensureSession().then((c) => { if (!c) throw new ApiError(0, "api_offline"); return c; }),
  languages: () => request<Language[]>("GET", "/i18n"),
  texts: (l: string) => request<Record<string, string>>("GET", `/i18n/${l}`),
  createWorkspace: () => request<WorkspaceInfo>("POST", "/workspaces"),
  workspace: (wid: string) => request<WorkspaceInfo>("GET", `/workspaces/${wid}`),
  job: (jid: string) => request<JobInfo>("GET", `/jobs/${jid}`),
  cancelJob: (jid: string) => request<JobInfo>("POST", `/jobs/${jid}/cancel`),
};

/** Jak dlouho smí server neodpovídat, než se čekání na úlohu vzdá [ms]. */
export const JOB_LOST_MS = 60000;
export const isFinal = (j: JobInfo) => j.state !== "queued" && j.state !== "running";

/**
 * Průběh úlohy jako server-sent events (fetch, aby šel poslat token v hlavičce). Vrací funkci pro ukončení. Přerušený
 * proud (proxy, výpadek sítě) se po dotazu na stav naváže znovu; `onLost` = server úlohu nezná (restart) nebo dlouho
 * neodpovídá. Vždy tedy přijde konec úlohy nebo `onLost` – čekání nesmí zůstat viset.
 */
export function watchJob(jid: string, onInfo: (j: JobInfo) => void, onLost: () => void): () => void {
  const ctl = new AbortController();
  let done = false;
  const got = (j: JobInfo) => { if (done) return; done = isFinal(j); onInfo(j); };
  const stream = async () => {
    const r = await fetch(`${base}/jobs/${jid}/events`, { headers: headers(), signal: ctl.signal });
    if (!r.ok || !r.body) return;
    const reader = r.body.pipeThrough(new TextDecoderStream()).getReader();
    let buf = "";
    for (;;) {
      const { value, done } = await reader.read();
      if (done) break;
      buf += value;
      let i: number;
      while ((i = buf.indexOf("\n\n")) >= 0) {
        const ev = buf.slice(0, i);
        buf = buf.slice(i + 2);
        const line = ev.split("\n").find((l) => l.startsWith("data: "));
        if (line) got(JSON.parse(line.slice(6)) as JobInfo);
      }
    }
  };
  void (async () => {
    await ensureSession();
    let since = 0;                                          // odkdy server neodpovídá
    while (!done && !ctl.signal.aborted) {
      await stream().catch(() => undefined);                // spojení přerušeno: dál rozhodne dotaz na stav
      if (done || ctl.signal.aborted) return;
      try {
        got(await request<JobInfo>("GET", `/jobs/${jid}`, undefined, ctl.signal));
        since = 0;
      } catch (e) {
        if (ctl.signal.aborted) return;
        since ||= Date.now();
        if ((e instanceof ApiError && e.status >= 400 && e.status < 500 && e.status !== 429) || Date.now() - since > JOB_LOST_MS) {
          done = true;
          onLost();
          return;
        }
      }
      if (!done) await new Promise((r) => setTimeout(r, 1000));
    }
  })();
  return () => ctl.abort();
}
