// Formát textů jako Python str.format (hodnoty ověřené v Pythonu).
import { describe, expect, it } from "vitest";
import { dur, format, formatValue, num } from "../src/lib/format";
import { dayText, intlNum, N } from "../src/lib/locale";
import { timeUnit } from "../src/lib/series";
import { useUi } from "../src/store";

describe("formatValue", () => {
  it.each([
    [1.23456, ".4g", "1.235"], [1234567, ".4g", "1.235e+06"], [0.000012345, ".3g", "1.23e-05"],
    [100, ".4g", "100"], [0.5, "g", "0.5"], [2.0, "g", "2"], [24.579757873394527, ".0f", "25"],
    [0.30000000000000004, ".2f", "0.30"], [12.5, ".1f", "12.5"], [0, ".4g", "0"], [1e-5, "g", "1e-05"],
    [123456.7, "g", "123457"], [1234567.0, "g", "1.23457e+06"],
  ])("%s:%s → %s", (x, spec, out) => expect(formatValue(x, spec)).toBe(out));
});

describe("format", () => {
  it("fills names and keeps unknown placeholders", () => {
    expect(format("Gain {g} · TI {ti:.4g} s · {x}", { g: 2, ti: 210.123456 })).toBe("Gain 2 · TI 210.1 s · {x}");
  });
  it("writes numbers with the separator of the language, names stay", () => {
    expect(format("{a:.2f} · {b} · {c} · {d}", { a: 1.5, b: 0.25, c: "-0.3 %", d: "LIC101.PV" }, ",")).toBe("1,50 · 0,25 · -0,3 % · LIC101.PV");
  });
});

// stejné případy ověřuje tests/test_ticket045.py pro Python
describe("num", () => {
  it.each([["12.5", "12,5"], ["-0.3 %", "-0,3 %"], ["1.5–2.5 min", "1,5–2,5 min"], ["1.2e-05", "1,2e-05"], ["-11.9 %/%", "-11,9 %/%"], ["5", "5"],
    ["4.0.0", "4.0.0"], ["13.2.2024", "13.2.2024"], ["10.0.0.1", "10.0.0.1"], ["LIC101.PV", "LIC101.PV"], ["2024.5 data.csv", "2024.5 data.csv"]])(
    "%s → %s", (s, out) => { expect(num(s, ",")).toBe(out); expect(num(s, ".")).toBe(s); });
});

describe("language of the interface", () => {
  it("numbers and dates", () => {
    const d = new Date(Date.UTC(2024, 9, 8, 7)), was = useUi.getState().lang;
    useUi.setState({ lang: "en" });
    expect([N(0.5), dayText(d), dayText(d, true)]).toEqual(["0.5", "8 Oct", "8 Oct 2024"]);
    useUi.setState({ lang: "cs" });
    expect([N(0.5), dayText(d), dayText(d, true)]).toEqual(["0,5", "8.10.", "8.10.2024"]);
    useUi.setState({ lang: was });
  });
});

describe("Settings › Charts and units", () => {
  it("chosen separator beats the language, thousands never use the same character", () => {
    const st = (lang: string, decimal: "auto" | "comma" | "dot") => { useUi.setState({ lang, decimal }); return [N(0.5), intlNum(1234.5, lang)]; };
    expect(st("en", "auto")).toEqual(["0.5", "1,234.5"]);
    expect(st("en", "comma")).toEqual(["0,5", "1\u00a0234,5"]);
    expect(st("cs", "auto")).toEqual(["0,5", "1\u00a0234,5"]);
    expect(st("cs", "dot")).toEqual(["0.5", "1\u00a0234.5"]);
    useUi.setState({ lang: "en", decimal: "auto" });
  });
  it("time unit: by length unless chosen", () => {
    expect([600, 7200, 90000].map((s) => timeUnit(s).u)).toEqual(["s", "min", "h"]);
    expect(timeUnit(600, "h")).toEqual({ u: "h", f: 3600 });
  });
});

describe("dur", () => {
  it.each([[45, "45 s"], [750, "12.5 min"], [7500, "2 h 05 min"], [0.000123, "0.000123 s"], [NaN, "–"]])(
    "%s → %s", (x, out) => expect(dur(x)).toBe(out));
});
