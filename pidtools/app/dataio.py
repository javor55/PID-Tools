"""Načtení a příprava dat: CSV/Excel, dlouhý formát z historianu, čas, převzorkování a kontrola komprese."""
import io
import os
import re
from concurrent.futures import ThreadPoolExecutor
from functools import lru_cache

import numpy as np
import pandas as pd

from ..i18n import T


def decode_text(raw_bytes):
    """
    Text exportu: UTF-16 / UTF-8 podle BOM (WinCC, Excel „Unicode text“), jinak UTF-8 a při chybě windows-1250
    (CSV z českých Windows – „Čas“, „°C“). Neznámé znaky se nahradí, načtení nespadne.
    """
    if raw_bytes.startswith((b"\xff\xfe", b"\xfe\xff")):
        return raw_bytes.decode("utf-16", errors="replace")
    if raw_bytes.startswith(b"\xef\xbb\xbf"):
        return raw_bytes[3:].decode("utf-8", errors="replace")
    try:
        return raw_bytes.decode("utf-8")
    except UnicodeDecodeError:
        return raw_bytes.decode("cp1250", errors="replace")


def _unwrap_quoted_lines(raw):
    """
    Export, kde je celý řádek v uvozovkách a vnitřní uvozovky zdvojené (řádek začíná "Time,""A"",… – např.
    Aspen IP.21 přes Excel): sloupce by se načetly jako jediný. Vrátí rozbalený text, nebo None, když to není ten případ.
    """
    lines = [ln for ln in raw.splitlines() if ln.strip()]
    if len(lines) < 2 or not all(ln.strip().startswith('"') and ln.strip().endswith('"') for ln in lines[:20]):
        return None
    out = [ln.strip()[1:-1].replace('""', '"') for ln in lines]
    return "\n".join(out) if any(d in out[0] for d in (",", ";", "\t")) else None


def _drop_empty(df):
    """Bez prázdných řádků (pod hlavičkou exportů z Excelu) a úplně prázdných sloupců (nepoužité křivky trendu)."""
    return df.dropna(how="all").dropna(axis=1, how="all").reset_index(drop=True)


def _sniff_sep(raw):
    """Oddělovač sloupců z prvních řádků (; , tabulátor |), nebo None, když není jednoznačný."""
    import csv
    head = "\n".join(raw.splitlines()[:30])
    try:
        return csv.Sniffer().sniff(head, delimiters=";,\t|").delimiter
    except csv.Error:
        return None


# Meze proti nepřiměřeným vstupům (veřejný web): řádky, sloupce a rozbalená velikost sešitu Excel (zip bomba).
MAX_ROWS = 2_000_000
MAX_COLS = 500
MAX_XLSX_UNPACKED = 128 * 2 ** 20
MAX_XLSX_FILES = 2000


def _check_xlsx(raw_bytes):
    """Sešit .xlsx je zip: před čtením se zkontroluje počet souborů a součet rozbalených velikostí (z hlaviček)."""
    import zipfile
    try:
        with zipfile.ZipFile(io.BytesIO(raw_bytes)) as z:
            infos = z.infolist()
    except zipfile.BadZipFile:
        raise ValueError("data_bad_xlsx") from None
    if len(infos) > MAX_XLSX_FILES or sum(i.file_size for i in infos) > MAX_XLSX_UNPACKED:
        raise ValueError("data_too_big")


def _check_size(df):
    if df.shape[0] > MAX_ROWS or df.shape[1] > MAX_COLS:
        raise ValueError("data_too_big")
    return df


try:                                                      # rychlé čtení sešitů (Rust); bez balíčku výchozí openpyxl
    import python_calamine  # noqa: F401
    _EXCEL_ENGINE = "calamine"
except ImportError:                                       # pragma: no cover
    _EXCEL_ENGINE = None


_HEAD_CHARS = 200_000          # vzorek prvních znaků pro rozhodnutí o desetinné čárce
_MAX_LINE = 100_000            # nejdelší řádek hlavičky


def _utf8_valid(raw_bytes):
    """Jsou bajty platné UTF-8? ASCII rychle (bez dekódování), jinak po dílech (bez kopie celého textu)."""
    if raw_bytes.isascii():
        return True
    import codecs
    dec, step = codecs.getincrementaldecoder("utf-8")(), 4 * 2 ** 20
    try:
        for i in range(0, len(raw_bytes), step):
            dec.decode(raw_bytes[i:i + step])
        dec.decode(b"", final=True)
    except UnicodeDecodeError:
        return False
    return True


def _head_sample(raw_bytes):
    """
    Vzorek pro rozhodnutí o desetinné čárce, tentýž jako dříve nad celým textem: celý text, je-li kratší než
    `_HEAD_CHARS` znaků, jinak vše do posledního konce řádku v prvních `_HEAD_CHARS` znacích. Dekóduje se jen začátek.
    """
    cut = 4 * _HEAD_CHARS + 4                         # nejvýš 4 bajty na znak
    text = raw_bytes[:cut].decode("utf-8", errors="ignore")
    if len(raw_bytes) <= cut and len(text) < _HEAD_CHARS:
        return text
    return text[:text.rfind("\n", 0, _HEAD_CHARS) + 1]


def _first_line_chars(raw_bytes):
    """Délka prvního řádku ve znacích (UTF-8 bajty; dlouhý řádek se dekóduje, krátký se jen změří)."""
    i = raw_bytes.find(b"\n")
    n = len(raw_bytes) if i < 0 else i
    return n if n <= _MAX_LINE else len(raw_bytes[:n].decode("utf-8"))


def _sniff_sep_bytes(raw_bytes):
    """`_sniff_sep` nad bajty UTF-8: stačí začátek souboru (prvních 30 řádků), ne rozdělení celého."""
    n = 65536
    while True:
        part = raw_bytes[:n].decode("utf-8", errors="ignore")
        lines = part.splitlines()
        if len(lines) > 30 or n >= len(raw_bytes):
            return _sniff_sep("\n".join(lines[:30]))
        n *= 4


_PAR_MIN = 8 << 20       # od této velikosti (bajty) se CSV čte po částech souběžně


def _csv_frame(src, kw):
    """Jeden průchod `pd.read_csv` nad textem (`str`), nebo nad bajty UTF-8 (rychlejší: bez dekódování celého souboru)."""
    if isinstance(src, bytes):
        df = _csv_parallel(src, kw)
        return df if df is not None else pd.read_csv(io.BytesIO(src), encoding="utf-8", **kw)
    return pd.read_csv(io.StringIO(src), **kw)


def _csv_parallel(src, kw):
    """
    Velké CSV po částech ve vláknech (parser C uvolňuje GIL: 100 MB za ~polovinu času). Každá část dostane řádek hlavičky.
    Jen bez uvozovek (pole přes víc řádků by se rozdělila) a se známým oddělovačem; liší-li se v částech sloupce nebo typy
    (např. text jen v jedné části), vrátí None a soubor se přečte jedním průchodem – výsledek je vždy stejný jako při něm.
    """
    k = min(4, os.cpu_count() or 1)
    if k < 2 or len(src) < _PAR_MIN or kw.get("engine") == "python" or b'"' in src or b"\r" in src[:65536].replace(b"\r\n", b""):
        return None
    nl = src.find(b"\n") + 1
    if nl <= 0:
        return None
    head, body, parts, s = src[:nl], src[nl:], [], 0
    for i in range(1, k):
        e = body.find(b"\n", len(body) * i // k) + 1
        if e <= s:
            return None
        parts.append(body[s:e])
        s = e
    parts.append(body[s:])
    with ThreadPoolExecutor(k) as ex:
        dfs = list(ex.map(lambda b: pd.read_csv(io.BytesIO(head + b), encoding="utf-8", **kw), parts))
    ref = dfs[0]
    if any(list(d.columns) != list(ref.columns) or list(d.dtypes) != list(ref.dtypes) for d in dfs[1:]):
        return None
    return pd.concat(dfs, ignore_index=True)


def read_table(name, raw_bytes):
    if name.lower().endswith(".xlsx"):
        _check_xlsx(raw_bytes)
    if name.lower().endswith((".xlsx", ".xls")):
        try:
            df = pd.read_excel(io.BytesIO(raw_bytes), engine=_EXCEL_ENGINE)
        except ValueError:
            raise
        except Exception:                                  # noqa: BLE001 – poškozený sešit: bez podrobností (cesty, trasování)
            raise ValueError("data_bad_xlsx") from None
        return _drop_empty(_check_size(df))
    if not isinstance(raw_bytes, bytes):
        raw_bytes = bytes(raw_bytes)
    if raw_bytes.startswith(b"\xef\xbb\xbf") and _utf8_valid(raw_bytes[3:]):
        raw_bytes = raw_bytes[3:]
        fast = True
    else:
        fast = not raw_bytes.startswith((b"\xff\xfe", b"\xfe\xff", b"\xef\xbb\xbf")) and _utf8_valid(raw_bytes)
    if fast:
        # platné UTF-8: čte se přímo z bajtů (dekódování 100 MB na text stojí desetiny sekundy navíc)
        raw = src = raw_bytes
        first_chars, n_lines = _first_line_chars(raw_bytes), raw_bytes.count(b"\n")
        sep, head = _sniff_sep_bytes(raw_bytes), _head_sample(raw_bytes)
    else:
        raw = src = decode_text(raw_bytes)
        if raw.startswith("\ufeff"):
            raw = src = raw[1:]
        first_chars, n_lines = len(raw.split("\n", 1)[0]), raw.count("\n")
        sep = _sniff_sep(raw)
        head = raw if len(raw) < _HEAD_CHARS else raw[:raw.rfind("\n", 0, _HEAD_CHARS) + 1]
    if n_lines > MAX_ROWS + 5 or first_chars > _MAX_LINE:
        raise ValueError("data_too_big")

    def n_num(d):
        return sum(pd.api.types.is_numeric_dtype(d[c]) for c in d.columns)
    kw = dict(sep=sep) if sep else dict(sep=None, engine="python")   # známý oddělovač → rychlý parser C
    # desetinná čárka, nebo tečka: rozhodne vzorek prvních řádků (velký soubor se pak čte jen jednou)
    try:
        h1 = pd.read_csv(io.StringIO(head), **kw)
    except Exception:
        kw = dict(sep=None, engine="python")
        h1 = pd.read_csv(io.StringIO(head), **kw)
    if "," not in head and sep != ",":
        comma = False                                  # bez čárky ve vzorku desetinná čárka nic nezmění (druhé čtení se ušetří)
    else:
        try:
            comma = n_num(pd.read_csv(io.StringIO(head), decimal=",", **kw)) > n_num(h1)
        except Exception:
            comma = False
    df = _csv_frame(src, dict(kw, decimal=",") if comma else kw)
    _check_size(df)
    if df.shape[1] == 1:
        inner = _unwrap_quoted_lines(raw if isinstance(raw, str) else raw.decode("utf-8"))
        if inner is not None:
            return read_table(name, inner.encode("utf-8"))
    return _drop_empty(df)


# ---- čas: číslo, nebo datum/čas v různých národních formátech
_DATE_FMTS = {"iso": ["%Y-%m-%d", "%Y/%m/%d"], "cz": ["%d.%m.%Y", "%d.%m.%y"], "us": ["%m/%d/%Y", "%m/%d/%y"],
              "eu": ["%d/%m/%Y", "%d/%m/%y", "%d-%m-%Y"],
              "mon": ["%b-%d-%y", "%b-%d-%Y", "%d-%b-%y", "%d-%b-%Y", "%b %d %Y", "%d %b %Y", "%b/%d/%Y", "%d/%b/%Y"]}
_TIME_FMTS = ["%H:%M:%S.%f", "%H:%M:%S", "%H:%M", "%I:%M:%S %p", "%I:%M:%S.%f %p", "%I:%M %p"]
TIME_FORMATS = ["auto", "num", "iso", "cz", "us", "eu", "mon", "clock"]
ROWS = "#row"          # „sloupec času“: bez času – co řádek, to vzorek s periodou zadanou uživatelem


def _clean_time_text(col):
    """
    Sjednocení zápisu: „1. 2. 2024“ → „1.2.2024“, desetinná čárka ve vteřinách, ISO „T“ a zóna „Z“.
    Náhrada se provede, jen když se její vzor v sloupci vůbec vyskytuje (levná kontrola nadmnožiny vzoru bez
    regulárního výrazu s předhledem; výsledek je stejný jako při všech čtyřech náhradách, ale bez zbytečných průchodů).
    """
    s = col.astype(str).str.strip()
    if s.str.contains(r"\.\s", regex=True).any():
        s = s.str.replace(r"(\d)\.\s+(?=\d)", r"\1.", regex=True)
    if s.str.contains(",", regex=False).any():
        s = s.str.replace(r"(\d{1,2}:\d{2}:\d{2}),(\d+)", r"\1.\2", regex=True)
    if s.str.contains("T", regex=False).any():
        s = s.str.replace(r"^(\d{4}-\d{2}-\d{2})T", r"\1 ", regex=True)
    if s.str.contains("Z", regex=False).any():
        s = s.str.replace(r"Z$", "", regex=True)
    return s


@lru_cache(maxsize=None)
def _formats(kind):
    """Kandidátní formáty strftime pro druh zápisu (datum + volitelně čas; „clock“ = jen čas)."""
    if kind == "clock":
        return tuple(_TIME_FMTS)
    out = []
    for d in _DATE_FMTS[kind]:
        out += [f"{d} {t}" for t in _TIME_FMTS] + [d]
    return tuple(out)


def _score(ts):
    """
    Kvalita parsování: podíl převedených hodnot, podíl rostoucích kroků a pravidelnost kroku.
    Pořadí den/měsíc u nejednoznačných dat (01/02/2024) rozhodne, která varianta dá rostoucí a pravidelný čas.
    """
    ok = round(float(ts.notna().mean()), 2)
    d = np.diff(ts.dropna().to_numpy().astype("datetime64[ns]").astype(np.int64)).astype(float)
    if not len(d):
        return ok, 0.0, 0.0
    mono = round(float(np.mean(d >= 0)), 2)
    pos = d[d > 0]
    reg = -float(np.std(pos) / np.median(pos)) if len(pos) > 1 else 0.0
    return ok, mono, reg


PERFECT = (1.0, 1.0, 0.0)      # nejlepší možné skóre `_score`: nic pozdějšího ho nepřekoná (porovnává se přísně „>“)


def _sample_of(txt):
    """Vzorek sloupce pro rozpoznání formátu: nejvýš 300 hodnot rovnoměrně po celém sloupci."""
    return txt.iloc[:: max(1, len(txt) // 300)][:300]


def detect_time_format(col):
    """
    Rozpozná zápis času ve sloupci → (druh, formát strftime nebo None).
    Druh: "num" (číslo), "dt" (už datum z Excelu), "iso", "cz", "us", "eu", "clock" (jen hodiny), None (není čas).
    Rychlé cesty (výsledek je vždy stejný jako při úplném průchodu všemi formáty): číselný sloupec se nezkouší;
    text, kde méně než 80 % hodnot obsahuje číslici, nemůže být čas; průchod končí na prvním formátu s nejlepším
    možným skóre (vše převedeno, rostoucí a pravidelné).
    """
    if pd.api.types.is_datetime64_any_dtype(col):
        return "dt", None
    if pd.api.types.is_numeric_dtype(col):
        return "num", None
    s = col.dropna()
    if not len(s):
        return None, None
    sample = _clean_time_text(_sample_of(s))                                  # rozpozná se na vzorku (rychle)
    if pd.to_numeric(sample.str.replace(",", ".", regex=False), errors="coerce").notna().mean() > 0.9:
        return "num", None
    if sample.str.contains(r"\d", regex=True).mean() <= 0.8:                  # žádný formát nepřevede víc než 80 %
        return None, None
    best = ((0.0, 0.0, 0.0), None, None)
    for kind in ("iso", "cz", "us", "eu", "mon", "clock"):
        for f in _formats(kind):
            sc = _score(pd.to_datetime(sample, format=f, errors="coerce"))
            if sc > best[0]:
                best = (sc, kind, f)
                if sc == PERFECT:
                    return kind, f
    return (best[1], best[2]) if best[0][0] > 0.8 else (None, None)


_FIXED_WIDTH = {"%Y": 4, "%m": 2, "%d": 2, "%H": 2, "%M": 2, "%S": 2}


def _fixed_template(f):
    """Formát jen z %Y %m %d %H %M %S a ASCII znaků → (délka, {pole: pozice začátku}, {pozice: znak}); jinak None."""
    pos, fields, lits = 0, {}, {}
    for tok in re.findall(r"%[A-Za-z]|[^%]", f):
        if tok in _FIXED_WIDTH:
            fields[tok[1]] = pos
            pos += _FIXED_WIDTH[tok]
        elif tok.startswith("%") or not tok.isascii():
            return None
        else:
            lits[pos] = ord(tok)
            pos += 1
    return (pos, fields, lits) if {"Y", "m", "d"} <= set(fields) else None


def _fast_datetime(txt, f):
    """
    `pd.to_datetime(txt, format=f, errors="coerce")` pro sloupec, kde mají všechny hodnoty přesně stejný tvar
    (např. „02.03.2026 00:00:01“): číslice se čtou vektorově z bajtů, desetinásobně rychleji než strptime po hodnotách.
    Vrátí None (a volající použije pandas), když se hodnota tvaru liší nebo je mimo rozsah (neplatné datum, 24:00, vteřina 60).
    """
    tpl = _fixed_template(f)
    if tpl is None:
        return None
    n_chars, fields, lits = tpl
    ok = txt.notna().to_numpy()
    try:
        raw = np.array(txt[ok].tolist(), dtype=f"S{n_chars + 1}")           # delší text se oříznutím prozradí nenulovým koncem
    except (UnicodeEncodeError, ValueError):
        return None
    if not len(raw):
        return None
    a = raw.view(np.uint8).reshape(len(raw), n_chars + 1)
    if a[:, n_chars].any():
        return None
    for i, ch in lits.items():
        if not (a[:, i] == ch).all():
            return None
    num = {}
    for k, i in fields.items():
        w = _FIXED_WIDTH["%" + k]
        d = a[:, i:i + w].astype(np.int64) - 48
        if ((d < 0) | (d > 9)).any():
            return None
        num[k] = d @ (10 ** np.arange(w - 1, -1, -1))
    y, m, d_ = num["Y"], num["m"], num["d"]
    h, mi, sec = num.get("H", 0 * y), num.get("M", 0 * y), num.get("S", 0 * y)
    month = ((y - 1970) * 12 + (m - 1)).astype("datetime64[M]")
    dim = (month + np.timedelta64(1, "M")).astype("datetime64[D]") - month.astype("datetime64[D]")
    if ((y < 1900) | (y > 2200) | (m < 1) | (m > 12) | (d_ < 1) | (d_ > dim.astype(np.int64)) | (h > 23) | (mi > 59)
            | (sec > 59)).any():
        return None
    day = month.astype("datetime64[D]") + (d_ - 1).astype("timedelta64[D]")
    t = day.astype("datetime64[s]") + (h * 3600 + mi * 60 + sec).astype("timedelta64[s]")
    out = np.full(len(txt), np.datetime64("NaT", "us"), dtype="datetime64[us]")
    out[ok] = t.astype("datetime64[us]")
    return pd.Series(out, index=txt.index)


def _to_datetime(txt, f):
    """Text → čas podle formátu `f` (neplatné hodnoty NaT); rychlá cesta pro pevný tvar, jinak pandas."""
    if len(txt) > 2000:                         # u malých sloupců se vektorová cesta nevyplatí
        ts = _fast_datetime(txt, f)
        if ts is not None:
            return ts
    return pd.to_datetime(txt, format=f, errors="coerce")


def parse_time(col, unit_mult=1.0, fmt="auto", detected=None):
    """
    Sloupec času → (sekundy jako pole float, počátek: pd.Timestamp nebo None).
    Sekundy jsou absolutní (u data od epochy), aby šly sloučit časy různých sloupců; čísla se násobí unit_mult.
    fmt: "auto" nebo vynucený druh zápisu z TIME_FORMATS. detected: už rozpoznané (druh, formát) téhož sloupce
    (viz `detect_column`), aby se rozpoznání neopakovalo.
    """
    if fmt == "auto":
        kind, f = detected if detected is not None else detect_time_format(col)
    elif fmt == "num" or pd.api.types.is_datetime64_any_dtype(col):
        kind, f = ("num" if fmt == "num" else "dt"), None
    else:
        kind = fmt
        txt = _clean_time_text(col)
        sample = txt.iloc[:: max(1, len(txt) // 300)][:300]
        f = max(_formats(fmt), key=lambda f_: _score(pd.to_datetime(sample, format=f_, errors="coerce")))
    filled = col.notna().to_numpy()  # kratší sloupce (export „čas, hodnota…“) mají na konci prázdné řádky
    if not filled.any():
        raise ValueError(T("err_time"))
    if fmt == "num" or kind == "num":
        v = to_num(col) * unit_mult
        if np.isfinite(v[filled]).mean() < 0.5:
            raise ValueError(T("err_time"))
        if np.nanmax(v) <= np.nanmin(v):
            raise ValueError(T("err_time_const"))
        return v, None
    if kind == "dt":
        ts = pd.to_datetime(col, errors="coerce")
    elif kind is None:
        raise ValueError(T("err_time"))
    else:
        ts = _to_datetime(_clean_time_text(col).where(filled), f)
    if ts[filled].isna().mean() > 0.5:
        raise ValueError(T("err_time"))
    if ts.nunique() < 2:                 # čas se nemění (export s jedním časem pro všechny řádky) → nepoužitelný
        raise ValueError(T("err_time_const"))
    if getattr(ts.dt, "tz", None) is not None:
        ts = ts.dt.tz_localize(None)
    sec = (ts - pd.Timestamp("1970-01-01")).dt.total_seconds().to_numpy(float)
    if kind == "clock":  # jen hodiny: přechod přes půlnoc → další den
        d = np.diff(np.nan_to_num(sec, nan=0.0))
        sec = sec + 86400.0 * np.r_[0, np.cumsum(d < -43200)]
        return sec, None
    return sec, pd.Timestamp("1970-01-01")


def row_time(n, scan=1.0, unit_mult=1.0):
    """Čas „co řádek, to vzorek“: 0, scan, 2·scan … [s] (scan v jednotkách unit_mult)."""
    return np.arange(n, dtype=float) * float(scan) * unit_mult


def to_seconds(col, unit_mult=1.0, fmt="auto"):
    """Čas od začátku záznamu [s]."""
    v, _ = parse_time(col, unit_mult, fmt)
    return v - np.nanmin(v)


_TIME_WORDS = ("time", "čas", "cas", "date", "datum", "timestamp", "zeit", "uhrzeit", "ts", "t", "sec", "seconds")


def time_columns(df):
    """Sloupce, které obsahují čas: podle názvu (a čitelného obsahu), nebo datum/čas v textu."""
    key = (tuple(map(str, df.columns)), df.shape)          # tatáž tabulka se prochází opakovaně (rozvržení, signály)
    hit = df.attrs.get("_pid_time_columns")
    if hit and hit[0] == key:
        return list(hit[1])
    out = _time_columns(df)
    df.attrs["_pid_time_columns"] = (key, tuple(out))
    return out


def detect_column(df, c):
    """
    `detect_time_format(df[c])` s pamětí v tabulce: rozpoznání zápisu času stojí desetiny sekundy a rozvržení, signály
    i časové sloupce se ptají na tytéž sloupce opakovaně. Paměť platí pro tutéž tabulku (stejné sloupce a rozměr).
    """
    key = (tuple(map(str, df.columns)), df.shape)
    memo = df.attrs.get("_pid_time_fmt")
    if not memo or memo[0] != key:
        memo = df.attrs["_pid_time_fmt"] = (key, {})
    if c not in memo[1]:
        memo[1][c] = detect_time_format(df[c])
    return memo[1][c]


def _time_columns(df):
    out = []
    for c in df.columns:
        toks = _tokens(c)
        named = any(w in toks for w in _TIME_WORDS) or any(str(c).lower().startswith(w) for w in _TIME_WORDS[:6])
        kind, _ = detect_column(df, c)
        if kind in ("dt", "iso", "cz", "us", "eu", "mon", "clock"):
            out.append(c)
        elif named and kind == "num":  # číselný čas jen s „časovým“ názvem a (skoro) rostoucí
            v = to_num(df[c])
            v = v[np.isfinite(v)]
            if len(v) > 2 and np.mean(np.diff(v) >= 0) > 0.95:
                out.append(c)
    return out


def pair_time_columns(df, tcols):
    """Ke každé veličině čas: nejbližší sloupec času vlevo (u exportů „čas, hodnota, čas, hodnota…“), jinak vpravo."""
    cols = list(df.columns)
    pos = [cols.index(c) for c in tcols]
    pairs = {}
    for i, c in enumerate(cols):
        if c in tcols:
            continue
        left = [p for p in pos if p < i]
        pairs[c] = cols[max(left)] if left else cols[min(pos, key=lambda p: abs(p - i))]
    return pairs


def pairs_to_wide(df, pairs, unit_mult=1.0, fmt="auto"):
    """Veličiny s vlastními časy → jedna tabulka: sjednocené časy (sloupec „t“, absolutní s) a hodnoty (NaN mezi)."""
    parsed = {tc: parse_time(df[tc], unit_mult, fmt, detect_column(df, tc) if fmt == "auto" else None)
              for tc in set(pairs.values())}
    names = {c: pair_name(c, tc) for c, tc in pairs.items()}
    parts = [pd.DataFrame({"t": parsed[tc][0], "tag": names[c], "v": to_num(df[c])}) for c, tc in pairs.items()]
    long = pd.concat(parts, ignore_index=True).dropna(subset=["t", "v"])
    wide = long.pivot_table(index="t", columns="tag", values="v", aggfunc="mean").reset_index()
    wide.columns.name = None
    origin = next((o for _, o in parsed.values() if o is not None), None)
    cols = [n for n in dict.fromkeys(names.values()) if n in wide.columns]   # veličiny bez jediné hodnoty vypadnou
    return wide[["t"] + cols], origin


def pair_name(value_col, time_col):
    """
    Název veličiny ze dvojice sloupců exportu trendu: „PV_Out ValueY“ + „PV_Out Time“ → „PV_Out“ (WinCC, Excel);
    jinak název sloupce hodnot beze změny.
    """
    v, t = str(value_col), str(time_col)
    m_v = re.match(r"^(.*?)[\s_.-]*(valuey|value|val|wert|hodnota)$", v, flags=re.IGNORECASE)
    m_t = re.match(r"^(.*?)[\s_.-]*(time|zeit|čas|cas|timestamp|date)$", t, flags=re.IGNORECASE)
    if m_v and m_t and m_v.group(1) and m_v.group(1) == m_t.group(1):
        return m_v.group(1)
    return v


def _tokens(name):
    return [t for t in re.split(r"[^0-9a-zA-Zá-žÁ-Ž]+", str(name).lower()) if t]


def to_num(col):
    if pd.api.types.is_numeric_dtype(col):
        return col.to_numpy(float)
    return pd.to_numeric(col.astype(str).str.replace(",", ".", regex=False).str.strip(),
                         errors="coerce").to_numpy(float)


MAX_GRID = 30_000           # nejvyšší počet kroků přehledové mřížky celého záznamu (grafy, diagnostika, přehledy)
MAX_PART = 200_000          # nejvyšší počet vzorků, se kterými se počítá v úseku (identifikace, ověření) – TICKET-041


def clean_series(t, c):
    """Řada bez neplatných vzorků, seřazená podle času, bez opakovaných časů (seřazená data se znovu neřadí)."""
    m = np.isfinite(t) & np.isfinite(c)
    tv, cv = t[m], c[m]
    if len(tv) < 2 or np.all(tv[1:] > tv[:-1]):
        return tv, cv
    o = np.argsort(tv, kind="stable")
    tv, cv = tv[o], cv[o]
    tv, idx = np.unique(tv, return_index=True)
    return tv, cv[idx]


def _at(tg, tv, cv, hold):
    """Hodnoty řady v časech tg: podržení poslední hodnoty (MV), nebo lineární interpolace."""
    if hold:
        return cv[np.clip(np.searchsorted(tv, tg, side="right") - 1, 0, len(tv) - 1)]
    return np.interp(tg, tv, cv)


def resample(t, cols, zoh, Ts_user=None, ref=0):
    """Společná mřížka sloupců přes celý záznam: (čas od začátku, krok, hodnoty, začátek) – viz `resample_grid`."""
    return resample_grid(t, cols, zoh, Ts_user, ref)[:4]


def resample_grid(t, cols, zoh, Ts_user=None, ref=0):
    """
    Společná mřížka sloupců přes celý záznam, nejvýš MAX_GRID kroků (delší záznam se zhustí). Vrací (čas od začátku,
    krok, hodnoty, začátek, krok před zhuštěním = ruční, jinak medián kroku sloupce `ref`).
    """
    valid = [clean_series(t, c) for c in cols]
    if any(len(v[0]) < 5 for v in valid):
        raise ValueError(T("err_few"))
    t0 = max(v[0][0] for v in valid)
    t1 = (min(v[0][-1] for i, v in enumerate(valid) if i not in zoh) if len(zoh) < len(valid)
          else max(v[0][-1] for v in valid))
    Ts = Ts0 = float(Ts_user) if Ts_user else float(np.median(np.diff(valid[ref][0])))
    n = int(np.floor((t1 - t0) / Ts + 1e-6)) + 1     # tolerance: uložená mřížka nesmí při načtení ztratit konec
    if n > MAX_GRID:
        Ts = (t1 - t0) / MAX_GRID
        n = MAX_GRID + 1
    tg = t0 + np.arange(n) * Ts
    return tg - t0, Ts, [_at(tg, tv, cv, i in zoh) for i, (tv, cv) in enumerate(valid)], t0, Ts0


def resample_spans(t, cols, zoh, t0, Ts, spans):
    """
    Sloupce jen v úsecích `spans` [(od, do) s od t0] na mřížce s krokem Ts, která prochází začátkem záznamu t0.
    Vrací (čas od t0, hodnoty); uvnitř úseku je krok stálý, mezi úseky čas přeskočí.
    """
    k = np.concatenate([np.arange(int(np.ceil(a / Ts - 1e-6)), int(np.floor(b / Ts + 1e-6)) + 1) for a, b in spans])
    tg = t0 + k * Ts
    return k * Ts, [_at(tg, *clean_series(t, c), i in zoh) for i, c in enumerate(cols)]


def compression_warnings(t, v, name):
    m = np.isfinite(t) & np.isfinite(v)
    t, v = t[m], v[m]
    o = np.argsort(t)
    t, v = t[o], v[o]
    w = []
    dt = np.diff(t)
    dt = dt[dt > 0]
    if len(dt) > 10 and np.std(dt) / np.median(dt) > 1.0:
        w.append(T("warn_irregular", name=name))
    if len(v) > 20 and np.mean(np.diff(v) == 0) > 0.5:
        w.append(T("warn_repeated", name=name))
    return w
