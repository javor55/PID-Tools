// Dotazy a změny pracovního prostoru (TanStack Query). Po změně dat / sloupců se zneplatní vše o prostoru.
import { hashKey, useMutation, useQuery, type QueryKey, type UseQueryResult, useQueryClient } from "@tanstack/react-query";
import { affected, type Group, invalidateGroups } from "./queryKeys";
import { request, type WorkspaceInfo } from "./api/client";
import type { components } from "./api/schema";
import { toastError } from "./components/Toasts";
import { useUi } from "./store";
import { uploadTracked } from "./upload";

export type Quality = components["schemas"]["Quality"];
export type LoopMode = components["schemas"]["LoopMode"];
export type Columns = components["schemas"]["Columns"];
/** Nastavení smyčky ze serveru: pevné klíče vždy s hodnotou (výchozí z DEFAULTS doplňuje server). */
export type LoopSettings = components["schemas"]["LoopSettings"];
/** Pevné klíče typované, klíče s prefixem (`method|…`) a dynamický přístup `st[k]` zůstávají možné. */
export type SettingsData = LoopSettings & Record<string, unknown>;

export function useWs() {
  const wid = useUi((s) => s.wid);
  return useQuery({
    queryKey: ["ws", wid], enabled: !!wid,
    queryFn: () => request<WorkspaceInfo>("GET", `/workspaces/${wid}`),
  });
}

export function useWsQuery<T>(part: string, path: string, enabled = true) {
  const wid = useUi((s) => s.wid);
  const ws = useWs();
  return useQuery({
    queryKey: ["ws", wid, part, ws.data?.pv, ws.data?.mv, ws.data?.n, ws.data?.rng],
    enabled: !!wid && !!ws.data?.has_data && enabled,
    queryFn: () => request<T>("GET", `/workspaces/${wid}${path}`),
  });
}

/** Klíč dotazu `useWsQuery(part, …)` – pro změnu jeho dat v rozhraní (`useObjectEdit`). */
export function useWsKey(part: string): QueryKey {
  const wid = useUi((s) => s.wid);
  const ws = useWs().data;
  return ["ws", wid, part, ws?.pv, ws?.mv, ws?.n, ws?.rng];
}

interface EditLine { base: unknown; ops: ((x: unknown) => unknown)[]; tail: Promise<unknown> }
const editLines = new Map<string, EditLine>();

/**
 * Změna části objektu, který rozhraní drží jako výsledek jednoho dotazu (mapování smyček, scénář, vyřazení dat …).
 * Změny téhož dotazu jdou na server po jedné a každá vychází z posledního potvrzeného stavu, ne ze staré načtené kopie –
 * rychlá druhá změna tak nevrátí první. V rozhraní jsou vidět hned; odmítnutá změna zmizí a chyba se vyhodí volajícímu.
 * `send` dostane celý objekt se změnou; server, který umí přijmout jen změnu (PATCH), ho nepotřebuje. Vrátí-li `send` nový
 * stav objektu ze serveru, další změna vychází z něj (server může se změnou dopočítat i jiná pole, např. události předvolby).
 * Klíč nesmí obsahovat nic, co se změnou samo mění (např. nastavení), jinak by druhá změna mířila na jiný dotaz.
 * `groups` = které skupiny dotazů se po poslední změně načtou znovu (bez nich vše o prostoru).
 */
export function useObjectEdit() {
  const wid = useUi((s) => s.wid);
  const qc = useQueryClient();
  return async <T>(key: QueryKey, change: (cur: T) => T, send: (next: T) => Promise<T | void>, groups?: readonly Group[]) => {
    const id = hashKey(key);
    // objekt ještě není načtený: počkat na něj, změnu nezahodit (chyba načtení se vyhodí volajícímu)
    if (!editLines.has(id) && qc.getQueryData<T>(key) === undefined) await qc.fetchQuery<T>({ queryKey: key });
    await qc.cancelQueries({ queryKey: key, exact: true });      // rozběhnuté čtení by změnu v rozhraní přepsalo starým stavem
    let line = editLines.get(id);
    if (!line) {
      line = { base: qc.getQueryData<T>(key), ops: [], tail: Promise.resolve() };
      editLines.set(id, line);
    }
    const ln = line, op = change as (x: unknown) => unknown;
    const show = () => qc.setQueryData(key, ln.ops.reduce((x, f) => f(x), ln.base));
    ln.ops.push(op);
    show();
    const job = ln.tail.then(async () => {
      const next = op(ln.base);
      try {
        ln.base = (await send(next as T)) ?? next;
      } finally {
        ln.ops.splice(ln.ops.indexOf(op), 1);
        show();
        if (!ln.ops.length) editLines.delete(id);
      }
    });
    ln.tail = job.catch(() => undefined);
    try { await job; } finally {
      if (!editLines.has(id))                                       // až po poslední změně v řadě
        await (groups ? invalidateGroups(qc, wid, groups) : qc.invalidateQueries({ queryKey: ["ws", wid] }));
    }
  };
}

/** Nastavení smyčky s typovanými pevnými klíči (server posílá vždy všechny, i s výchozími hodnotami). */
export function useLoopSettings() {
  const wid = useUi((s) => s.wid);
  return useQuery({
    queryKey: ["ws", wid, "settings"], enabled: !!wid,
    queryFn: () => request<SettingsData>("GET", `/workspaces/${wid}/settings`),
  });
}

/**
 * Totéž pro záložky, které čtou klíče dynamicky a při načítání si dosud pomáhají `?? {}`: typ klíčů je volnější
 * (`Partial`), aby `data ?? {}` dál procházelo. Nové kódy používají `useLoopSettings()`.
 */
export function useSettings(): UseQueryResult<Partial<LoopSettings> & Record<string, unknown>> {
  return useLoopSettings();
}

/** Změna prostoru (POST / PUT / PATCH) – po úspěchu znovu načíst dotazy uvedených skupin (bez `groups` vše o prostoru). */
export function useWsMutation<B = unknown>(method: string, path: string, groups?: Group[]) {
  const wid = useUi((s) => s.wid);
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (body?: B) => request<WorkspaceInfo>(method, `/workspaces/${wid}${path}`, body),
    onSuccess: () => groups ? invalidateGroups(qc, wid, groups) : qc.invalidateQueries({ queryKey: ["ws", wid] }),
  });
}

/** Soubor jako data smyčky (`POST /data/file`); tělo je přímo soubor, průběh v `useUploads`. */
export function uploadFile(wid: string, file: File): Promise<WorkspaceInfo> {
  return uploadTracked<WorkspaceInfo>("POST", `/workspaces/${wid}/data/file?name=${encodeURIComponent(file.name)}`, file);
}

let patchesInFlight = 0;     // souběžné změny: odpověď serveru nesmí přepsat novější optimistickou hodnotu

/**
 * Změna nastavení smyčky: hned v rozhraní (optimisticky), pak PATCH /settings a znovu načíst dotazy dotčené změnou.
 * Při chybě se vrátí předchozí hodnoty měněných klíčů, ukáže se toast a chyba se znovu vyhodí.
 */
export function usePatchSettings() {
  const wid = useUi((s) => s.wid);
  const qc = useQueryClient();
  return async (patch: Record<string, unknown>) => {
    const key = ["ws", wid, "settings"];
    const prev = qc.getQueryData<SettingsData>(key);
    qc.setQueryData<SettingsData>(key, (old) => (old ? { ...old, ...patch } : old));
    patchesInFlight++;
    let fresh: SettingsData | undefined;
    try {
      fresh = await request<SettingsData>("PATCH", `/workspaces/${wid}/settings`, patch);
    } catch (e) {
      // Vrátit jen měněné klíče (souběžná změna jiného klíče zůstane).
      qc.setQueryData<SettingsData>(key, (cur) => {
        if (!cur) return cur;
        const out: Record<string, unknown> = { ...cur };
        for (const k of Object.keys(patch)) {
          if (prev && k in prev) out[k] = prev[k]; else delete out[k];
        }
        return out as SettingsData;
      });
      toastError(e);
      throw e;
    } finally {
      patchesInFlight--;
    }
    // PATCH vrací celé nastavení (po normalizaci serverem): když nic jiného neběží, zapíše se do cache a `settings`
    // se nemusí číst znovu; jinak se přečte ze serveru
    const single = patchesInFlight === 0 && !!fresh;
    if (single) qc.setQueryData<SettingsData>(key, fresh);
    // jen dotazy, kterých se změna týká (tabulka v queryKeys.ts)
    await invalidateGroups(qc, wid, affected(Object.keys(patch)), { settings: !single });
  };
}
