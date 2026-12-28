"""
Lokalizace. Každý jazyk je soubor `<kód>.json` v této složce (`en.json`, `cs.json`, …) – jediný zdroj pro Python
(výpočty, protokol, report) i pro rozhraní v TypeScriptu. Zástupné hodnoty mají tvar Pythonu `{název}`, případně
s formátem `{název:.4g}`.

Výchozí jazyk je angličtina a je úplná; ostatní jazyky se načtou automaticky podle souborů ve složce. Nový jazyk =
nový soubor (např. `es.json`) s přeloženými klíči a položkou `_lang_name` (vlastní název jazyka, „Español“);
chybějící klíče se doplní z angličtiny, takže překlad může být i neúplný.
`T(key, **kw)` vrací text v aktuálním jazyce, chybějící klíč se vrací beze změny.

Jazyk určuje frontend: buď nastaví jazyk přímo (`set_lang`, desktop), nebo zaregistruje funkci, která ho vrací
(`set_lang_provider`, web – jazyk požadavku). Modul sám nezávisí na žádném UI frameworku.
"""
import json
import re
import string
from pathlib import Path

DIR = Path(__file__).resolve().parent
DEFAULT_LANG = "en"
NAME_KEY = "_lang_name"                       # vlastní název jazyka v jeho souboru („Čeština“)
DECIMAL_KEY = "_decimal"                      # desetinný oddělovač jazyka („,“ / „.“)
DATE_KEY = "_date"                            # zápis dne (strftime): „2026-12-28“ / „28.12.2026“


def _load(code):
    with open(DIR / f"{code}.json", encoding="utf-8") as f:
        return json.load(f)


def _discover():
    codes = sorted(p.stem for p in DIR.glob("*.json") if re.fullmatch(r"[a-z]{2,3}(-[A-Za-z0-9]{2,8})?", p.stem))
    return tuple([DEFAULT_LANG] + [c for c in codes if c != DEFAULT_LANG])


LANGS = _discover()
RAW = {code: _load(code) for code in LANGS}                         # jen to, co je v souboru (kontrola úplnosti)
TEXTS = {code: {**RAW[DEFAULT_LANG], **RAW[code]} for code in LANGS}  # doplněno z angličtiny


def languages():
    """[(kód, vlastní název, podíl přeložených klíčů 0–1)], angličtina první."""
    ref = [k for k in RAW[DEFAULT_LANG] if not k.startswith("_")]
    return [(c, RAW[c].get(NAME_KEY, c), sum(k in RAW[c] for k in ref) / max(1, len(ref))) for c in LANGS]


_lang = DEFAULT_LANG
_provider = None


def set_lang(code):
    """Pevně nastavený jazyk (pokud není zaregistrovaný poskytovatel)."""
    global _lang
    _lang = code if code in TEXTS else DEFAULT_LANG


def set_lang_provider(fn):
    """Funkce bez argumentů vracející kód jazyka (např. ze session state webové aplikace); None = zrušit."""
    global _provider
    _provider = fn


_dec = ""
_dec_provider = None


def set_decimal(sep):
    """Oddělovač zvolený uživatelem („,“ / „.“) místo oddělovače jazyka; prázdný = podle jazyka."""
    global _dec
    _dec = sep if sep in (",", ".") else ""


def set_decimal_provider(fn):
    """Funkce vracející zvolený oddělovač nebo prázdný text (web – volba z požadavku); None = zrušit."""
    global _dec_provider
    _dec_provider = fn


def chosen_decimal():
    """Oddělovač zvolený uživatelem, nebo prázdný text (podle jazyka)."""
    return _dec_provider() if _dec_provider is not None else _dec


def lang():
    if _provider is not None:
        code = _provider()
        return code if code in TEXTS else DEFAULT_LANG
    return _lang


def T(key, **kw):
    """Text klíče v aktuálním jazyce; čísla doplněná do textu mají desetinný oddělovač toho jazyka."""
    s = TEXTS[lang()].get(key, key)
    if not kw:
        return s
    dec = decimal()
    return s.format(**kw) if dec == "." else _Formatter(dec).vformat(s, (), kw)


# hotové číslo jako text: „12.5“, „-0.3 %“, „1.5–2.5 min“; ne verze, datum, adresa ani jméno. Stejný výraz: frontend/src/lib/format.ts
_NUMBER = r"[-+−±]?\d+(?:\.\d+)?(?:e[-+]?\d+)?"
_NUMBERS = re.compile(rf"{_NUMBER}(?:\s?[–/×]\s?{_NUMBER})*(?:\s?[^\s.\d]{{1,8}})?")


def num(s, dec=None):
    """Číslo zapsané textem s desetinnou tečkou → s oddělovačem jazyka; jiný text beze změny."""
    dec = dec or decimal()
    return s.replace(".", dec) if dec != "." and _NUMBERS.fullmatch(s) else s


def when(t):
    """Datum a čas (datetime) podle zvyklosti jazyka."""
    return t.strftime(TEXTS[lang()][DATE_KEY] + " %H:%M")


class _Formatter(string.Formatter):
    def __init__(self, dec):
        self.dec = dec

    def format_field(self, value, format_spec):
        s = super().format_field(value, format_spec)
        return s.replace(".", self.dec) if isinstance(value, float) else num(s, self.dec) if isinstance(value, str) else s


def err_text(ex):
    """Text výjimky pro uživatele: `ValueError` aplikace nese klíč nebo hotový text, ostatní (chyba knihovny) dostanou úvodní větu."""
    if type(ex) is ValueError and ex.args:
        return str(ex.args[0])
    return T("err_data", ex=" ".join([type(ex).__name__, *map(str, ex.args[:1])]))


def decimal(code=None):
    """Desetinný oddělovač: volba uživatele, jinak podle jazyka (výchozí aktuální jazyk)."""
    return chosen_decimal() or TEXTS.get(code or lang(), TEXTS[DEFAULT_LANG]).get(DECIMAL_KEY, ".")
