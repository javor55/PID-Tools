// Úrovně detailu signálů pro prohlížeč záznamu (api/lod.py): popis zdroje a požadavky na obálku / přesné vzorky / odečty /
// události / průměry. Prohlížeč (legacy/viewer_lod.js) volá objekt `LodApi` – požadavky jdou přes TanStack Query
// (`fetchQuery`: mezipaměť posledních úseků, zrušení staršího požadavku), klíč nese otisk dat zdroje, takže se po změně dat
// nikdy nepoužije stará odpověď.
import { type QueryClient, isCancelledError, useQuery } from "@tanstack/react-query";
import { binary, request } from "./client";
import type { components } from "./schema";
import { type PackMeta, unframe } from "./signals";
import { useUi } from "../store";

type S = components["schemas"];
export type LodInfo = S["LodInfo"];
export type LodSrc = S["LodItem"]["src"];
export type LodEventOut = S["LodEvent"];

/** Signál prohlížeče a jeho místo na serveru: `name` = název v grafu, `apiName` = název ve zdroji (`all`: zdroj:sloupec). */
export interface LodSigSpec { name: string; src: LodSrc; apiName: string; role?: string }

/** Data jednoho signálu z úseku: časy (Float64), hodnoty (Float32), příznak úplných vzorků a skutečný rozsah úseku. */
export interface LodRaw {
  t: Float64Array; v: Float32Array; exact: boolean; nRange: number; lo: number | null; hi: number | null; tooLong: boolean;
}
export interface LodProbeOut {
  at: ({ t: number; v: number } | null)[];
  stats: { min: number; max: number; mean: number; sd: number; n: number; above: number[] } | null;
}
export interface LodEvent { t: number; t1?: number; kind: string; sig: string; d?: number; a?: number; b?: number }

/** Rozhraní, které čte legacy/viewer_lod.js. */
export interface LodApi {
  T: number;
  window(names: string[], a: number, b: number, buckets: number, tag: "ov" | "detail"): Promise<Record<string, LodRaw>>;
  exact(names: string[], a: number, b: number, maxPoints: number): Promise<Record<string, LodRaw>>;
  probe(spec: { names: string[]; at: number[]; a: number | null; b: number | null; above: number[] }): Promise<Record<string, LodProbeOut>>;
  events(): Promise<LodEvent[]>;
  steps(name: string, frac: number): Promise<LodEvent[]>;
  bins(names: string[], a: number, dt: number, n: number): Promise<Record<string, Float64Array>>;
  cancel(tag: "ov" | "detail"): void;
}

/** Popis zdroje (`GET /signals/lod/info`); klíč `key` určuje, kdy se načte znovu (část klíče určuje skupinu zneplatnění). */
export function useLodInfo(src: LodSrc, key: readonly unknown[], enabled: boolean) {
  const wid = useUi((s) => s.wid);
  return useQuery({
    queryKey: [...key, "lodinfo", src], enabled: !!wid && enabled, staleTime: Infinity,
    queryFn: ({ signal }) => request<LodInfo>("GET", `/workspaces/${wid}/signals/lod/info?src=${src}`, undefined, signal),
  });
}

function parseWindow(buf: ArrayBuffer): Record<string, LodRaw> {
  const { meta, blob } = unframe(buf);
  const out: Record<string, LodRaw> = {};
  for (const s of meta.sigs) {
    const tm = meta.times[s.ti];
    out[s.name] = {
      t: new Float64Array(blob, tm.off, tm.n), v: new Float32Array(blob, s.off, s.n), exact: !!s.exact, nRange: s.n_range ?? 0,
      lo: s.lo ?? null, hi: s.hi ?? null, tooLong: !!s.too_long,
    };
  }
  return out;
}

function parseBins(buf: ArrayBuffer): Record<string, Float64Array> {
  const { meta, blob } = unframe(buf);
  return Object.fromEntries(meta.sigs.map((s) => [s.name, new Float64Array(blob, s.off, s.n)]));
}

const noNull = <T extends object>(e: T): Partial<T> => Object.fromEntries(Object.entries(e).filter(([, v]) => v !== null)) as Partial<T>;

/**
 * Rozhraní úrovní detailu pro prohlížeč: `specs` = signály grafu, `t0` počátek osy (z popisu zdroje), `T` délka záznamu,
 * `ver` otisk dat (součást klíčů mezipaměti). `onError` dostane chybu zrušení / zavření, kterou nemá kdo zachytit.
 */
export function makeLodApi(qc: QueryClient, wid: string, specs: LodSigSpec[], t0: number, T: number, ver: string,
  onError: (e: unknown) => void): LodApi {
  const by = new Map(specs.map((s) => [s.name, s]));
  const item = (n: string) => {
    const s = by.get(n);
    if (!s) throw new Error(`unknown signal: ${n}`);
    return { id: s.name, src: s.src, name: s.apiName, role: s.role ?? "" };
  };
  const base = `/workspaces/${wid}/signals/lod`;
  const key = (...p: unknown[]) => ["lodwin", wid, ver, ...p];
  /** Dotaz přes mezipaměť; zrušení vrací chybu s názvem CancelledError (prohlížeč ji nehlásí). */
  const fetchQ = <R>(k: unknown[], fn: (signal: AbortSignal) => Promise<R>): Promise<R> =>
    qc.fetchQuery({ queryKey: k, queryFn: ({ signal }) => fn(signal), staleTime: Infinity, gcTime: 120_000 })
      .catch((e: unknown) => { throw isCancelledError(e) || (e instanceof DOMException && e.name === "AbortError") ? Object.assign(new Error("cancelled"), { name: "CancelledError" }) : e; });
  return {
    T,
    window: (names, a, b, buckets, tag) => fetchQ(key("win", tag, names, a, b, buckets), async (signal) =>
      parseWindow(await binary(`${base}/window`, { items: names.map(item), t0, a, b, buckets, exact: false }, signal))),
    exact: (names, a, b, maxPoints) => fetchQ(key("exact", names, a, b), async (signal) =>
      parseWindow(await binary(`${base}/window`, { items: names.map(item), t0, a, b, buckets: 8, exact: true, max_points: maxPoints }, signal))),
    probe: ({ names, at, a, b, above }) => fetchQ(key("probe", names, at, a, b, above), async (signal) => {
      const r = await request<S["Probe"]>("POST", `${base}/probe`, { items: names.map(item), t0, at, a, b, above }, signal);
      return Object.fromEntries(r.signals.map((s) => [s.id, { at: s.at, stats: s.stats ?? null }]));
    }),
    events: () => fetchQ(key("events"), async (signal) => {
      const r = await request<S["LodEvents"]>("POST", `${base}/events`, { items: specs.map((s) => item(s.name)), t0, mode: "events" }, signal);
      return r.events.map((e) => noNull(e) as LodEvent);
    }),
    steps: (name, frac) => fetchQ(key("steps", name, frac), async (signal) => {
      const r = await request<S["LodEvents"]>("POST", `${base}/events`, { items: [item(name)], t0, mode: "steps", frac }, signal);
      return r.events.map((e) => noNull(e) as LodEvent);
    }),
    bins: (names, a, dt, n) => fetchQ(key("bins", names, a, dt, n), async (signal) =>
      parseBins(await binary(`${base}/bins`, { items: names.map(item), t0, a, dt, n }, signal))),
    cancel: (tag) => { qc.cancelQueries({ queryKey: ["lodwin", wid, ver, "win", tag] }).catch(onError); },
  };
}

/** Popis balíku ve tvaru, který čte prohlížeč u signálů s úrovněmi detailu (bez binárních odkazů). */
export type LodSigInfo = { n: number; lo: number | null; hi: number | null; dt: number };
export const sigInfo = (s: S["LodSignalInfo"]): LodSigInfo => ({ n: s.n, lo: s.lo, hi: s.hi, dt: s.dt });
export type { PackMeta };
