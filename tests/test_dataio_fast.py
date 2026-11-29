"""Rychlé cesty čtení dat (dataio): výsledek je stejný jako u úplného průchodu, jen se dělá méně práce."""
import io

import numpy as np
import pandas as pd
import pytest

from pidtools.app import dataio as dio
from pidtools.app import dataset as ds


def _full_detect(col):
    """Referenční rozpoznání bez zkratek: všechny formáty, vítěz podle skóre (první při shodě)."""
    sample = dio._clean_time_text(col.dropna().iloc[:: max(1, len(col.dropna()) // 300)][:300])
    best = ((0.0, 0.0, 0.0), None, None)
    for kind in ("iso", "cz", "us", "eu", "mon", "clock"):
        for f in dio._formats(kind):
            sc = dio._score(pd.to_datetime(sample, format=f, errors="coerce"))
            if sc > best[0]:
                best = (sc, kind, f)
    return (best[1], best[2]) if best[0][0] > 0.8 else (None, None)


def _counting(monkeypatch):
    calls = {"n": 0}
    real = pd.to_datetime

    def counted(*a, **kw):
        calls["n"] += 1
        return real(*a, **kw)
    monkeypatch.setattr(dio.pd, "to_datetime", counted)
    return calls


def _t(n, start="2026-03-02 00:00:00", step=1, fmt="%d.%m.%Y %H:%M:%S"):
    return pd.Series(pd.date_range(start, periods=n, freq=f"{step}s").strftime(fmt))


def test_early_exit_regular_column_tries_few_formats(monkeypatch):
    """Pravidelný sloupec: průchod končí na prvním dokonalém formátu (ne po všech ~125)."""
    col = _t(5000)
    calls = _counting(monkeypatch)
    assert dio.detect_time_format(col) == ("cz", "%d.%m.%Y %H:%M:%S")
    assert calls["n"] < 25
    assert dio.detect_time_format(col) == _full_detect(col)


@pytest.mark.parametrize("col", [
    pd.Series(["01/02/2024 10:00", "02/02/2024 10:00", "03/02/2024 10:00", "04/02/2024 10:00"]),         # den/měsíc
    pd.Series(["01/02/2024 10:00", "01/03/2024 10:00", "01/04/2024 10:00", "01/05/2024 10:00"]),         # měsíc/den
    pd.Series(["01/02/2024", "02/02/2024", "03/02/2024", "04/02/2024", "05/02/2024"]),
    pd.Series(["12/11/2024 08:00:00", "12/11/2024 08:00:01", "12/11/2024 08:00:03", "12/11/2024 08:00:04"]),
    pd.Series(["2/13/2024 1:00:00 PM", "2/13/2024 1:00:01 PM", "2/13/2024 1:00:02 PM"]),
    pd.Series(["2024-02-13T13:00:00Z", "2024-02-13T13:00:01Z", "2024-02-13T13:00:02Z"]),
    pd.Series(["23:59:58", "23:59:59", "00:00:00", "00:00:01"]),
    pd.Series(["Aug-04-07 20:47:20", "Aug-04-07 20:47:21", "Aug-04-07 20:47:22"]),
    pd.Series(["1. 2. 2024 13:00", "1. 2. 2024 13:01", "1. 2. 2024 13:02"]),
    pd.Series(["a", "b", "c", "d"]),
    pd.Series(["Run 1", "Run 2", "Run 3", "stop"]),
    pd.Series(["2024-02-13 10:00:00"]),                                                                    # jediná hodnota
])
def test_detect_same_as_full_search(col):
    """Zkratky (dokonalé skóre, text bez číslic) nikdy nezmění vítěze – ani u nejednoznačného dd/mm × mm/dd."""
    assert dio.detect_time_format(col) == _full_detect(col)


def test_ambiguous_day_month_decided_by_regular_steps():
    """01/02, 02/02, 03/02 …: den/měsíc je pravidelný denní krok, měsíc/den by byl nepravidelný."""
    col = pd.Series([f"{d:02d}/02/2024 10:00" for d in range(1, 9)])
    assert dio.detect_time_format(col)[0] == "eu"
    assert np.allclose(np.diff(dio.parse_time(col)[0]), 86400.0)
    col2 = pd.Series([f"01/{m:02d}/2024 10:00" for m in range(1, 9)] + ["01/09/2024 10:00"])
    assert dio.detect_time_format(col2) == _full_detect(col2)


def test_jittered_column_uses_full_search_and_matches():
    """Nepravidelný krok není „dokonalý“ → průchod všemi formáty, výsledek jako dřív."""
    rng = np.random.default_rng(1)
    t = pd.Timestamp("2026-03-02") + pd.to_timedelta(np.cumsum(rng.uniform(0.5, 1.5, 3000)), unit="s").round("s")
    col = pd.Series(t.strftime("%d.%m.%Y %H:%M:%S"))
    assert dio.detect_time_format(col) == _full_detect(col)


def test_text_without_digits_is_not_time_and_cheap(monkeypatch):
    col = pd.Series(["auto", "manual", "cascade"] * 500)
    calls = _counting(monkeypatch)
    assert dio.detect_time_format(col) == (None, None)
    assert calls["n"] == 0


def test_numeric_column_is_not_probed(monkeypatch):
    calls = _counting(monkeypatch)
    assert dio.detect_time_format(pd.Series(np.arange(100.0))) == ("num", None)
    assert calls["n"] == 0


def test_detection_cached_per_table(monkeypatch):
    """Rozvržení, časové sloupce i signály se ptají na tytéž sloupce: rozpoznání proběhne jednou na sloupec."""
    df = pd.DataFrame({"Čas": _t(3000), "A.PV": np.linspace(0, 1, 3000), "Režim": ["auto"] * 3000})
    seen = []
    real = dio.detect_time_format

    def spy(col):
        seen.append(col.name)
        return real(col)
    monkeypatch.setattr(dio, "detect_time_format", spy)
    ds.default_layout(df)
    ds.signals(df)
    ds.signals(df, "wide")
    dio.time_columns(df)
    assert sorted(seen) == ["A.PV", "Režim", "Čas"] or sorted(seen) == sorted(["Čas", "A.PV", "Režim"])
    assert len(seen) == 3
    # jiná tabulka (jiné sloupce) paměť nepřebírá
    seen.clear()
    ds.signals(df.rename(columns={"A.PV": "B.PV"}))
    assert len(seen) == 3


def test_clean_time_text_only_needed_replacements():
    """Čištění zápisu dává totéž co čtyři úplné náhrady (a vynechá ty, jejichž vzor se nevyskytuje)."""
    def reference(col):
        s = col.astype(str).str.strip()
        s = s.str.replace(r"(\d)\.\s+(?=\d)", r"\1.", regex=True)
        s = s.str.replace(r"(\d{1,2}:\d{2}:\d{2}),(\d+)", r"\1.\2", regex=True)
        return s.str.replace(r"^(\d{4}-\d{2}-\d{2})T", r"\1 ", regex=True).str.replace(r"Z$", "", regex=True)
    for vals in (["1. 2. 2024 13:00:00,5", " 2024-02-13T13:00:00Z "], ["02.03.2026 00:00:01"] * 3,
                 ["13:00:01,25", "ZZ", "T1"], ["2024-02-13T10:00:00", None, "x. 5"]):
        col = pd.Series(vals)
        pd.testing.assert_series_equal(dio._clean_time_text(col), reference(col), check_dtype=False)


@pytest.mark.parametrize("fmt", ["%d.%m.%Y %H:%M:%S", "%Y-%m-%d %H:%M:%S", "%m/%d/%Y %H:%M:%S", "%d.%m.%Y", "%Y/%m/%d %H:%M"])
def test_fast_datetime_equals_pandas(fmt):
    rng = np.random.default_rng(7)
    t = pd.Timestamp("1999-12-31") + pd.to_timedelta(rng.integers(0, 40 * 365 * 86400, 5000), unit="s")
    txt = pd.Series(t.strftime(fmt))
    txt.iloc[::97] = None
    fast = dio._fast_datetime(txt, fmt)
    assert fast is not None
    ref = pd.to_datetime(txt, format=fmt, errors="coerce")
    assert np.array_equal(fast.to_numpy().astype("datetime64[us]"), ref.to_numpy().astype("datetime64[us]"), equal_nan=True)
    assert fast.index.equals(txt.index)


@pytest.mark.parametrize("bad", ["02.03.2026 24:00:00", "30.02.2026 10:00:00", "02.03.2026 10:00:60", "2.3.2026 10:00:00",
                                 "02.03.2026 10:00:00.5", "02-03-2026 10:00:00", "02.03.2026 1O:00:00", "02.03.2026 10:00:00 "])
def test_fast_datetime_falls_back_on_odd_values(bad):
    """Jediná hodnota mimo pevný tvar nebo rozsah → None (rozhodne pandas, výsledek se nezmění)."""
    txt = pd.Series(["02.03.2026 10:00:00"] * 3000 + [bad])
    assert dio._fast_datetime(txt, "%d.%m.%Y %H:%M:%S") is None
    ref = pd.to_datetime(txt, format="%d.%m.%Y %H:%M:%S", errors="coerce")
    assert dio._to_datetime(txt, "%d.%m.%Y %H:%M:%S").equals(ref) or np.array_equal(
        dio._to_datetime(txt, "%d.%m.%Y %H:%M:%S").to_numpy().astype("datetime64[us]"), ref.to_numpy().astype("datetime64[us]"),
        equal_nan=True)


def test_fast_datetime_ignores_non_fixed_formats_and_non_ascii():
    assert dio._fast_datetime(pd.Series(["Aug-04-07"] * 3000), "%b-%d-%y") is None
    assert dio._fast_datetime(pd.Series(["10:00:00"] * 3000), "%H:%M:%S") is None
    assert dio._fast_datetime(pd.Series(["02.03.2026 10:00:00é"] * 3000), "%d.%m.%Y %H:%M:%S") is None


def _csv(rows, sep=";", dec=","):
    """Tabulka čas; PV; MV s desetinným znakem `dec` (u čárky v číslech i čas ve tvaru dd.mm.rrrr)."""
    lines = ["Čas" + sep + "A.PV" + sep + "A.MV"]
    for i in range(rows):
        t = f"02.03.2026 00:{i // 60:02d}:{i % 60:02d}" if dec == "," else f"2026-03-02 00:{i // 60:02d}:{i % 60:02d}"
        lines.append(sep.join([t, f"{50 + i / 7:.3f}".replace(".", dec), f"{i % 100:.1f}".replace(".", dec)]))
    return "\n".join(lines) + "\n"


def test_read_table_decimal_comma_and_dot(monkeypatch):
    """Desetinná čárka se pozná; u dat s tečkou stačí jedno čtení vzorku (druhé se ušetří)."""
    calls = []
    real = pd.read_csv

    def spy(src, *a, **kw):
        calls.append(("bytes" if isinstance(src, io.BytesIO) else "text", kw.get("decimal")))
        return real(src, *a, **kw)
    monkeypatch.setattr(dio.pd, "read_csv", spy)
    cz = dio.read_table("a.csv", _csv(400).encode("utf-8"))
    assert cz["A.PV"].dtype.kind == "f" and cz["A.PV"].iloc[7] == pytest.approx(51.0)
    assert calls == [("text", None), ("text", ","), ("bytes", ",")]            # vzorek 2×, celek z bajtů
    calls.clear()
    us = dio.read_table("a.csv", _csv(400, sep=",", dec=".").encode("utf-8"))
    assert us["A.PV"].iloc[7] == pytest.approx(51.0)
    assert calls == [("text", None), ("text", ","), ("bytes", None)]            # oddělovač čárka: vzorek se čte 2×
    calls.clear()
    dio.read_table("a.csv", _csv(400, dec=".").encode("utf-8"))                 # středníky, tečky: bez čárky ve vzorku
    assert calls == [("text", None), ("bytes", None)]
    calls.clear()
    assert dio.read_table("a.csv", _csv(400, sep=";", dec=".").replace(";", "\t").encode("utf-8")).shape == (400, 3)
    assert len(calls) == 2


def test_read_table_bytes_and_text_paths_agree():
    """UTF-8 (rychlá cesta z bajtů) i windows-1250 a UTF-16 (přes text) dají tutéž tabulku."""
    text = _csv(300)
    ref = dio.read_table("a.csv", text.encode("utf-8"))
    for raw in (b"\xef\xbb\xbf" + text.encode("utf-8"), text.encode("cp1250"), b"\xff\xfe" + text.encode("utf-16-le")):
        pd.testing.assert_frame_equal(dio.read_table("a.csv", raw), ref)


def test_read_table_invalid_utf8_still_falls_back_to_cp1250():
    raw = "Čas;Teplota °C\n0;51,5\n1;51,7\n".encode("cp1250")
    df = dio.read_table("a.csv", raw)
    assert list(df.columns) == ["Čas", "Teplota °C"]
    assert dio.read_table("a.csv", b"\xef\xbb\xbf" + b"A;B\n1;2\xff\n3;4\n").shape == (2, 2)      # BOM + vadné bajty: nahrazení


def test_read_table_head_sample_matches_whole_text_logic():
    """Vzorek pro desetinnou čárku je tentýž jako dřív (z celého textu), i s ne-ASCII znaky a dlouhým souborem."""
    for n in (10, 5000, 30000):
        raw = ("Čas;Teplota °C\n" + "".join(f"{i};{i / 3:.2f}\n".replace(".", ",") for i in range(n))).encode("utf-8")
        text = raw.decode("utf-8")
        old = text if len(text) < 200_000 else text[:text.rfind("\n", 0, 200_000) + 1]
        assert dio._head_sample(raw) == old
        assert dio._sniff_sep_bytes(raw) == dio._sniff_sep(text)


# ---- souběžné čtení velkého CSV po částech (dio._csv_parallel)
def _big_csv(rows=4000, text_at=None, quote=False):
    t0 = pd.Timestamp("2026-01-01")
    lines = ["Čas;A;B"]
    for i in range(rows):
        a = "x" if i == text_at else f"{i * 0.5:.1f}"
        b = f'"{i}"' if quote and i == rows // 2 else str(i % 7)
        lines.append(f"{(t0 + pd.Timedelta(seconds=i)).strftime('%d.%m.%Y %H:%M:%S')};{a};{b}")
    return ("\n".join(lines) + "\n").encode()


@pytest.mark.parametrize("kind", ["plain", "text_in_last_part", "quoted"])
def test_parallel_csv_same_as_single(monkeypatch, kind):
    raw = _big_csv(text_at=3900 if kind == "text_in_last_part" else None, quote=kind == "quoted")
    single = dio.read_table("x.csv", raw)
    calls = []
    real = dio._csv_parallel
    monkeypatch.setattr(dio, "_PAR_MIN", 1)
    monkeypatch.setattr(dio.os, "cpu_count", lambda: 4)
    monkeypatch.setattr(dio, "_csv_parallel", lambda src, kw: calls.append(r := real(src, kw)) or r)
    par = dio.read_table("x.csv", raw)
    assert par.equals(single)
    assert list(par.dtypes) == list(single.dtypes)
    used = bool(calls) and calls[-1] is not None
    assert used == (kind == "plain")          # text jen v jedné části / uvozovky → jeden průchod
