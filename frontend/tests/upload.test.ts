// Nahrávání souboru: XMLHttpRequest s průběhem (stejné chyby a hlavičky jako u ostatních požadavků), stav v `useUploads`
// a sdílení souběžných shodných čtení (bez zastaralé odpovědi po změně dat).
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

type Client = typeof import("../src/api/client");

/** Náhrada XMLHttpRequest: zapíše požadavek a umožní „doručit“ průběh i odpověď. */
class FakeXhr {
  static last: FakeXhr | null = null;
  method = ""; url = ""; sent: unknown = null; responseType = "";
  headers: Record<string, string> = {};
  status = 0; statusText = ""; responseText = "";
  upload: { onprogress: ((e: { lengthComputable: boolean; loaded: number; total: number }) => void) | null } = { onprogress: null };
  onload: (() => void) | null = null; onerror: (() => void) | null = null; onabort: (() => void) | null = null;
  constructor() { FakeXhr.last = this; }
  open(m: string, u: string) { this.method = m; this.url = u; }
  setRequestHeader(k: string, v: string) { this.headers[k] = v; }
  send(b: unknown) { this.sent = b; }
  abort() { this.onabort?.(); }
  progress(loaded: number, total: number) { this.upload.onprogress?.({ lengthComputable: true, loaded, total }); }
  reply(status: number, body: string, statusText = "") { this.status = status; this.statusText = statusText; this.responseText = body; this.onload?.(); }
}

const cfg = () => new Response(JSON.stringify({ mode: "desktop" }), { status: 200, headers: { "content-type": "application/json" } });
const json = (o: unknown, status = 200) => new Response(JSON.stringify(o), { status, headers: { "content-type": "application/json" } });

let fetchMock: ReturnType<typeof vi.fn>;

async function setup(handler: (url: string, init?: RequestInit) => Response | Promise<Response> = () => json({})): Promise<Client> {
  vi.resetModules();
  fetchMock = vi.fn(async (url: string, init?: RequestInit) => (url.endsWith("/config") ? cfg() : handler(url, init)));
  vi.stubGlobal("fetch", fetchMock);
  vi.stubGlobal("XMLHttpRequest", FakeXhr);
  FakeXhr.last = null;
  return import("../src/api/client");
}

beforeEach(() => { vi.restoreAllMocks(); });
afterEach(() => { vi.unstubAllGlobals(); });

describe("uploadRequest", () => {
  it("sends the file itself as the body with the usual headers and reports progress", async () => {
    const c = await setup();
    c.setLang("cs");
    c.setToken("tok");
    const file = new File(["a;b\n1;2\n"], "x.csv");
    const seen: number[][] = [];
    const p = c.uploadRequest<{ id: string }>("POST", "/workspaces/w/sources?name=x.csv", file, { onProgress: (s, t) => seen.push([s, t]) });
    await vi.waitFor(() => expect(FakeXhr.last?.sent).toBe(file));          // soubor přímo, ne jeho kopie
    const x = FakeXhr.last!;
    expect(x.method).toBe("POST");
    expect(x.url).toBe("/api/v1/workspaces/w/sources?name=x.csv");
    expect(x.headers).toMatchObject({ Authorization: "Bearer tok", "Accept-Language": "cs", "Content-Type": "application/octet-stream" });
    x.progress(5, 10);
    x.progress(10, 10);
    x.reply(200, '{"id":"s1"}');
    expect(await p).toEqual({ id: "s1" });
    expect(seen).toEqual([[5, 10], [10, 10]]);
  });

  it("an error status becomes ApiError with the server detail (or statusText)", async () => {
    const c = await setup();
    const file = new File(["x"], "x.csv");
    const p1 = c.uploadRequest("POST", "/x", file).catch((e: unknown) => e);
    await vi.waitFor(() => expect(FakeXhr.last?.sent).toBe(file));
    FakeXhr.last!.reply(422, '{"detail":"bad file"}', "Unprocessable");
    const e1 = await p1 as InstanceType<Client["ApiError"]>;
    expect(e1).toBeInstanceOf(c.ApiError);
    expect([e1.status, e1.message]).toEqual([422, "bad file"]);
    FakeXhr.last = null;
    const p2 = c.uploadRequest("POST", "/x", file).catch((e: unknown) => e);
    await vi.waitFor(() => expect(FakeXhr.last).not.toBeNull());
    FakeXhr.last!.reply(502, "<html>oops</html>", "Bad Gateway");
    expect((await p2 as Error).message).toBe("Bad Gateway");
  });

  it("a network error and an abort reject", async () => {
    const c = await setup();
    const file = new File(["x"], "x.csv");
    const p = c.uploadRequest("POST", "/x", file).catch((e: unknown) => e);
    await vi.waitFor(() => expect(FakeXhr.last?.sent).toBe(file));
    FakeXhr.last!.onerror?.();
    expect(await p).toBeInstanceOf(TypeError);
    FakeXhr.last = null;
    const ctl = new AbortController();
    const q = c.uploadRequest("POST", "/x", file, { signal: ctl.signal }).catch((e: unknown) => e);
    await vi.waitFor(() => expect(FakeXhr.last?.sent).toBe(file));
    ctl.abort();
    expect((await q as Error).name).toBe("AbortError");
  });
});

describe("uploadTracked", () => {
  it("tracks percent, switches to processing at 100 % and clears the state afterwards (also on error)", async () => {
    await setup();
    const { uploadTracked, useUploads } = await import("../src/upload");
    const file = new File(["x"], "big.csv");
    const p = uploadTracked("POST", "/workspaces/w/sources?name=big.csv", file);
    await vi.waitFor(() => expect(FakeXhr.last?.sent).toBe(file));
    const x = FakeXhr.last!;
    expect(x.url).toMatch(/\?name=big\.csv&upload=[0-9a-f]{24}$/);
    expect(useUploads.getState().cur).toMatchObject({ name: "big.csv", stage: "uploading", pct: 0 });
    x.progress(50, 100);
    expect(useUploads.getState().cur).toMatchObject({ stage: "uploading", pct: 50 });
    x.progress(100, 100);
    expect(useUploads.getState().cur).toMatchObject({ stage: "reading", pct: 100 });
    x.reply(200, "{}");
    await p;
    expect(useUploads.getState().cur).toBeNull();
    const q = uploadTracked("POST", "/x", file).catch((e: unknown) => e);
    await vi.waitFor(() => expect(useUploads.getState().cur).not.toBeNull());
    FakeXhr.last!.reply(422, '{"detail":"nope"}');
    expect((await q as Error).message).toBe("nope");
    expect(useUploads.getState().cur).toBeNull();
  });
});

describe("shared concurrent GETs", () => {
  it("identical concurrent reads share one request, each caller gets its own copy", async () => {
    let release: () => void = () => undefined;
    const gate = new Promise<void>((r) => { release = r; });
    const c = await setup(async () => { await gate; return json({ n: 1 }); });
    const a = c.request<{ n: number }>("GET", "/workspaces/w/sources");
    const b = c.request<{ n: number }>("GET", "/workspaces/w/sources");
    await vi.waitFor(() => expect(fetchMock.mock.calls.filter((x) => !String(x[0]).endsWith("/config")).length).toBeGreaterThan(0));
    release();
    expect(await a).toEqual({ n: 1 });
    expect(await b).toEqual({ n: 1 });
    expect(fetchMock.mock.calls.filter((x) => !String(x[0]).endsWith("/config")).length).toBe(1);
    await c.request("GET", "/workspaces/w/sources");                     // dokončené čtení se nesdílí (nové čtení)
    expect(fetchMock.mock.calls.filter((x) => !String(x[0]).endsWith("/config")).length).toBe(2);
  });

  it("a read started after a change never shares the response of a read started before it", async () => {
    const waiting: Array<() => void> = [];
    let n = 0;
    const c = await setup(async (_url, init) => {
      if (init?.method === "GET") { const v = ++n; await new Promise<void>((r) => waiting.push(r)); return json({ v }); }
      return json({});
    });
    const before = c.request<{ v: number }>("GET", "/workspaces/w/sources");
    await vi.waitFor(() => expect(waiting.length).toBe(1));
    await c.request("PATCH", "/workspaces/w/sources/s1", { name: "z" });          // změna dat
    const after = c.request<{ v: number }>("GET", "/workspaces/w/sources");        // nové čtení: vlastní požadavek
    await vi.waitFor(() => expect(waiting.length).toBe(2));
    waiting.forEach((r) => r());
    expect((await before).v).toBe(1);
    expect((await after).v).toBe(2);
  });

  it("reads with an AbortSignal and binary / different paths are not shared", async () => {
    const c = await setup(() => json({}));
    const ctl = new AbortController();
    await Promise.all([c.request("GET", "/a", undefined, ctl.signal), c.request("GET", "/a", undefined, ctl.signal), c.request("GET", "/b")]);
    expect(fetchMock.mock.calls.filter((x) => !String(x[0]).endsWith("/config")).length).toBe(3);
  });
});
