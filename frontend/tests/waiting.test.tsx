// Ukazatel čekání (TICKET-043): uplynulý čas, zpoždění 300 ms, fronta, stav z úložiště úloh.
import { act, cleanup, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { elapsed, RunButton } from "../src/components/Waiting";
import { type UiJob, useUi } from "../src/store";

vi.mock("../src/i18n", () => ({ useT: () => (k: string) => k }));
const job = (state: string): UiJob => ({ id: "j", state, progress: 0, text: "", error: null, cached: false, created: 0, started: null, finished: null,
  parts: [], wid: useUi.getState().wid, kind: "/identify", label: "", t0: Date.now() });

beforeEach(() => { vi.useFakeTimers(); });
afterEach(() => { cleanup(); vi.useRealTimers(); useUi.setState({ jobs: {} }); });

describe("elapsed", () => {
  it("seconds, then minutes", () => {
    expect([0, 999, 7400, 59999, 65000, 3600000, -5].map(elapsed)).toEqual(["0 s", "0 s", "7 s", "59 s", "1 min 5 s", "60 min 0 s", "0 s"]);
  });
});

describe("RunButton", () => {
  it("keeps the label for 300 ms, then shows running time; disabled the whole time", () => {
    const { rerender } = render(<RunButton busy={false}>Go</RunButton>);
    const b = screen.getByRole("button") as HTMLButtonElement;
    expect([b.disabled, b.textContent]).toEqual([false, "Go"]);
    rerender(<RunButton busy>Go</RunButton>);
    expect([b.disabled, b.textContent, b.getAttribute("aria-busy")]).toEqual([true, "Go", "true"]);
    act(() => { vi.advanceTimersByTime(300); });
    expect(b.textContent).toBe("wait_calc0 s");
    act(() => { vi.advanceTimersByTime(3100); });
    expect(b.textContent).toBe("wait_calc3 s");
    rerender(<RunButton busy={false}>Go</RunButton>);
    expect([b.disabled, b.textContent]).toEqual([false, "Go"]);
  });

  it("follows the job of its kind: queue, calculation, end", () => {
    render(<RunButton kind="/identify">Go</RunButton>);
    const b = screen.getByRole("button") as HTMLButtonElement;
    act(() => { useUi.getState().putJob(job("queued")); });
    act(() => { vi.advanceTimersByTime(1200); });
    expect(b.textContent).toBe("wait_queue1 s");
    act(() => { useUi.getState().putJob({ ...useUi.getState().jobs.j, state: "running" }); });
    expect(b.textContent).toBe("wait_calc1 s");
    act(() => { useUi.setState({ wid: "other" }); });                      // jiný projekt: jeho tlačítko je volné
    expect(b.disabled).toBe(false);
    act(() => { useUi.setState({ wid: null }); });
    expect(b.disabled).toBe(true);
    act(() => { useUi.getState().dropJob("j"); });
    expect([b.disabled, b.textContent]).toEqual([false, "Go"]);
  });
});
