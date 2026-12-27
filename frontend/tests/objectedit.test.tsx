// Změny objektu drženého jedním dotazem (useObjectEdit): rychlá druhá změna nevrátí první, chyba vrátí jen svou změnu.
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, renderHook } from "@testing-library/react";
import type { ReactNode } from "react";
import { describe, expect, it, vi } from "vitest";
import { useObjectEdit } from "../src/data";

type Obj = { a: number; b: number };
type Send = (x: Obj) => Promise<void>;
const KEY = ["ws", null, "obj"];

function setup() {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  qc.setQueryData<Obj>(KEY, { a: 1, b: 1 });
  const wrapper = ({ children }: { children: ReactNode }) => <QueryClientProvider client={qc}>{children}</QueryClientProvider>;
  const { result } = renderHook(() => useObjectEdit(), { wrapper });
  return { qc, edit: result.current, now: () => qc.getQueryData<Obj>(KEY) };
}
const defer = () => { let ok!: () => void, bad!: (e: Error) => void; const p = new Promise<void>((r, j) => { ok = r; bad = j; }); return { p, ok, bad }; };
const tick = () => act(async () => { await new Promise((r) => setTimeout(r, 0)); });

describe("useObjectEdit", () => {
  it("druhá změna počká na první a vychází z ní; v rozhraní jsou obě hned", async () => {
    const { edit, now } = setup();
    const d1 = defer(), s1 = vi.fn<Send>(() => d1.p), s2 = vi.fn<Send>(() => Promise.resolve());
    const e1 = edit<Obj>(KEY, (x) => ({ ...x, a: 2 }), s1), e2 = edit<Obj>(KEY, (x) => ({ ...x, b: 3 }), s2);
    await tick();
    expect(now()).toEqual({ a: 2, b: 3 });
    expect(s1).toHaveBeenCalledWith({ a: 2, b: 1 });
    expect(s2).not.toHaveBeenCalled();
    d1.ok();
    await Promise.all([e1, e2]);
    expect(s2).toHaveBeenCalledWith({ a: 2, b: 3 });
    expect(now()).toEqual({ a: 2, b: 3 });
  });

  it("odmítnutá změna se vrátí a ohlásí, následující se uloží bez ní", async () => {
    const { edit, now } = setup();
    const d1 = defer(), s2 = vi.fn<Send>(() => Promise.resolve());
    const e1 = edit<Obj>(KEY, (x) => ({ ...x, a: 9 }), () => d1.p), e2 = edit<Obj>(KEY, (x) => ({ ...x, b: 3 }), s2);
    const bad = expect(e1).rejects.toThrow("422");
    await tick();
    d1.bad(new Error("422"));
    await bad; await e2;
    expect(s2).toHaveBeenCalledWith({ a: 1, b: 3 });
    expect(now()).toEqual({ a: 1, b: 3 });
  });

  it("další změna vychází z odpovědi serveru, když ji server posílá celou", async () => {
    const { edit, now } = setup();
    const s2 = vi.fn<Send>(() => Promise.resolve());
    const e1 = edit<Obj>(KEY, (x) => ({ ...x, a: 2 }), (x) => Promise.resolve({ ...x, b: 10 }));     // server dopočítal b
    const e2 = edit<Obj>(KEY, (x) => ({ ...x, b: x.b + 1 }), s2);
    await Promise.all([e1, e2]);
    expect(s2).toHaveBeenCalledWith({ a: 2, b: 11 });
    expect(now()).toEqual({ a: 2, b: 11 });
  });

  it("změna před prvním načtením objektu na něj počká a nezahodí se", async () => {
    const { qc, edit, now } = setup();
    qc.removeQueries({ queryKey: KEY });
    const read = defer();
    void qc.fetchQuery({ queryKey: KEY, queryFn: async () => { await read.p; return { a: 5, b: 5 }; } });
    const send = vi.fn<Send>(() => Promise.resolve());
    const e1 = edit<Obj>(KEY, (x) => ({ ...x, a: 6 }), send), e2 = edit<Obj>(KEY, (x) => ({ ...x, b: 7 }), send);
    await tick();
    expect(send).not.toHaveBeenCalled();
    read.ok();
    await Promise.all([e1, e2]);
    expect(send.mock.calls.map((c) => c[0])).toEqual([{ a: 6, b: 5 }, { a: 6, b: 7 }]);
    expect(now()).toEqual({ a: 6, b: 7 });
  });

  it("rozběhnuté čtení se starým stavem změnu nepřepíše a dotazy se obnoví až po poslední změně", async () => {
    const { qc, edit, now } = setup();
    const read = defer();
    void qc.fetchQuery({ queryKey: KEY, queryFn: async () => { await read.p; return { a: 1, b: 1 }; } }).catch(() => undefined);
    const inv = vi.spyOn(qc, "invalidateQueries");
    const d1 = defer();
    const e1 = edit<Obj>(KEY, (x) => ({ ...x, a: 2 }), () => d1.p);
    await tick();
    read.ok();
    await tick();
    expect(now()).toEqual({ a: 2, b: 1 });
    const e2 = edit<Obj>(KEY, (x) => ({ ...x, b: 3 }), () => Promise.resolve());
    await tick();
    d1.ok();
    await Promise.all([e1, e2]);
    expect(inv).toHaveBeenCalledTimes(1);
  });
});
