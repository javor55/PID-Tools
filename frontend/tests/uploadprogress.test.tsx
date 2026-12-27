// UploadProgress: „Uploading x %“ s určitým ukazatelem, pak fáze zpracování ze serveru (dotaz na /uploads/{id}) s neurčitým.
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, cleanup, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { UploadProgress } from "../src/components/UploadProgress";
import { useUploads } from "../src/upload";

// texty dodává server; v testu vrací klíč s parametry
vi.mock("../src/i18n", () => ({ useT: () => (k: string, p?: Record<string, unknown>) => (p ? `${k} ${JSON.stringify(p)}` : k) }));

let phase = "reading";
let polls = 0;

beforeEach(() => {
  phase = "reading";
  polls = 0;
  vi.stubGlobal("fetch", vi.fn(async (url: string) => {
    if (String(url).endsWith("/config")) return new Response(JSON.stringify({ mode: "desktop" }), { status: 200, headers: { "content-type": "application/json" } });
    polls++;
    return new Response(JSON.stringify({ phase }), { status: 200, headers: { "content-type": "application/json" } });
  }));
});
afterEach(() => { cleanup(); useUploads.setState({ cur: null }); vi.unstubAllGlobals(); });

const wrap = () => render(<QueryClientProvider client={new QueryClient()}><UploadProgress /></QueryClientProvider>);

describe("UploadProgress", () => {
  it("renders nothing without an upload", () => {
    const { container } = wrap();
    expect(container.textContent).toBe("");
  });

  it("uploading: percent text, determinate progress bar, aria-busy, no server polling", async () => {
    wrap();
    act(() => useUploads.setState({ cur: { id: "abc", name: "a.csv", stage: "uploading", pct: 42 } }));
    const box = screen.getByTestId("upload-status");
    expect(box.getAttribute("aria-busy")).toBe("true");
    expect(box.getAttribute("role")).toBe("status");
    expect(screen.getByTestId("upload-text").textContent).toBe('src_ui_up_uploading {"name":"a.csv","pct":42}');
    const bar = screen.getByTestId("upload-bar") as HTMLProgressElement;
    expect(bar.value).toBe(42);
    expect(bar.getAttribute("aria-label")).toBe("src_ui_up_label");
    await new Promise((r) => setTimeout(r, 50));
    expect(polls).toBe(0);
  });

  it("processing: shows the phase reported by the server, indeterminate bar", async () => {
    wrap();
    act(() => useUploads.setState({ cur: { id: "abc", name: "a.csv", stage: "reading", pct: 100 } }));
    expect(screen.getByTestId("upload-text").textContent).toBe('src_ui_up_reading {"name":"a.csv"}');      // než přijde první odpověď
    expect(screen.getByTestId("upload-bar").hasAttribute("value")).toBe(false);
    phase = "time";
    await waitFor(() => expect(screen.getByTestId("upload-text").textContent).toBe('src_ui_up_time {"name":"a.csv"}'));
    expect(screen.getByTestId("upload-status").getAttribute("data-stage")).toBe("time");
    phase = "loops";
    await waitFor(() => expect(screen.getByTestId("upload-text").textContent).toBe('src_ui_up_loops {"name":"a.csv"}'), { timeout: 3000 });
  });

  it("an unknown phase (waiting / done) keeps the reading text; the status disappears with the upload", async () => {
    wrap();
    phase = "done";
    act(() => useUploads.setState({ cur: { id: "abc", name: "a.csv", stage: "reading", pct: 100 } }));
    await waitFor(() => expect(polls).toBeGreaterThan(0));
    expect(screen.getByTestId("upload-text").textContent).toBe('src_ui_up_reading {"name":"a.csv"}');
    act(() => useUploads.setState({ cur: null }));
    expect(screen.queryByTestId("upload-status")).toBeNull();
  });
});
