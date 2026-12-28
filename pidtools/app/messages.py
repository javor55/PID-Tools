"""
Věty pro uživatele k chybám: krátký anglický popis nebo klíč textu (`err_…`, `pub_…`) → věta v aktuálním jazyce.
API ji posílá v `message` vedle stálého kódu `detail` (api/errors.py), úlohy v `error`.

Popis, který v tabulkách chybí, odhalí `tests/test_ticket045.py`; text z výjimky (už přeložený nebo z cizí knihovny) se
předá beze změny.
"""
import re

from .. import i18n

EXACT = {
    "no data": "ui_no_data", "no model": "need_model", "loop has no model": "need_model", "no inner model": "api_no_inner",
    "file too large": "api_file_large", "project too large": "api_file_large", "settings too large": "api_file_large",
    "empty file": "api_file_empty", "quality failed": "api_quality",
    "loop not found": "api_loop_gone", "loop not found or without model": "api_loop_gone",
    "workspace not found": "api_ws_gone", "job not found": "job_lost", "batch not found": "api_gone",
    "model not found": "api_gone", "controller not found": "api_gone", "disturbance not found": "api_gone",
    "model or disturbance not found": "api_gone", "source not found": "api_gone", "set not found": "api_gone",
    "MV segment not found": "api_gone", "structure not in comparison": "api_gone", "tab not found": "api_gone",
    "language not found": "api_gone", "recent project not found": "api_recent_gone", "no recovery file": "api_no_recovery",
    "no logo": "api_gone",
    "range outside the record": "api_range", "range": "api_range", "segment too short": "err_short", "short": "err_short",
    "integrating process": "api_integ", "needs SP": "need_sp", "no sp": "need_sp", "no fit": "api_no_fit",
    "needs a fit from per-input segments": "api_need_wins", "points not identified": "api_no_points",
    "optimization not run": "api_no_opt", "no cross coupling": "api_no_cross", "simulation unstable": "api_unstable",
    "project has only one loop": "api_one_loop", "last loop": "api_last_loop", "no loops selected": "api_pick_loop",
    "no loops": "api_pick_loop", "no nodes": "api_no_nodes", "nothing to change": "api_nothing", "note required": "api_note",
    "asyncua not installed": "opc_missing", "preset is read-only": "api_preset_ro", "library is read-only": "api_lib_ro",
    "not available": "api_off", "no session": "api_no_session", "invalid token": "api_no_session",
    "Kc and Ti, or values, required": "api_need_gain", "logo must be png or jpg": "api_logo",
    "logo is empty or larger than 1 MB": "api_logo", "not a PID Tools settings file": "api_settings_file",
    "unsupported settings version": "api_settings_new", "inconsistent simulation grids": "api_internal",
    "internal error": "api_internal", "no data in the inner PV signal": "api_no_ipv", "fit failed": "err_fit_failed",
}
PATTERNS = [(re.compile(p, re.S), key) for p, key in (       # popis s podrobností (název, důvod): skupiny = argumenty textu
    (r"unknown signal: (?P<x>.+)", "api_signal"), (r"loop not found: .+", "api_loop_gone"),
    (r"OPC UA: (?P<e>.*)", "opc_failed"), (r"invalid project: (?P<x>.*)", "api_project_file"),
    (r"invalid settings: .*", "api_settings_file"), (r"inconsistent simulation grids: .+", "api_internal"),
    (r"invalid A/B segments: .*", "api_range"), (r"timeout (?P<s>[\d.]+) s", "job_timeout"), (r"process exited \(.*\)", "job_died"),
    # profil regulátoru (pidtools/controllers, core/controller.py)
    (r"not a controller profile .*", "ctl_p_format"), (r"the controller profile has no valid version", "ctl_p_version"),
    (r"profile version (?P<v>\S+) is newer .*", "ctl_p_newer"), (r"the controller profile has no item '(?P<x>\w+)'", "ctl_p_item"),
    (r"profile parameter roles must be unique", "ctl_p_roles"), (r"a program profile has no source text .*", "ctl_p_source"),
    (r"id must be lowercase letters.*", "ctl_p_id"), (r"the profile has no name", "ctl_p_name"),
    (r"(?P<x>structure|params) must be an? \w+", "ctl_p_type"), (r"verification status must be .*", "ctl_p_verif"),
    (r"a parameter needs text items .*", "ctl_p_param"), (r"range must be \[min, max\].*", "ctl_p_range"),
    (r"role '(?P<x>\w+)' has no selectable units", "ctl_p_nounit"), (r"parameter keys must be unique", "ctl_p_keys"),
    (r"unknown variant '(?P<x>[^']*)' .*\(known: (?P<k>.*)\)", "ctl_p_unknown"),
    (r"[^:]+: unknown item '(?P<x>[^']*)' \(known: (?P<k>.*)\)", "ctl_p_unknown"),
    (r"the program has no (?:reverse )?mapping .*", "ctl_m_prog_nomap"), (r"program: .*", "ctl_p_program"),
    (r"[^:]+: '(?P<x>[^']*)' is planned and not implemented yet", "ctl_p_planned"),
)]
MISUSE = (                                    # chybné volání API: uživatel dostane obecnou větu s kódem pro hlášení chyby
    "vchar:", "names must be", "loops: comma-separated", "from_id and profile", "air and air_loop", "a and b together",
    "profile has no id", "unknown section:", "unknown export format:", "unknown source kind:", "unknown setting:",
    "unknown scenario:", "unknown input:", "too many disturbances:", "method not available:", "job ", "Not Found",
    "Method Not Allowed", "missing ", "not JSON", "unknown form", "conversion ")
_KEY = re.compile(r"[a-z][a-z0-9]*(_[a-z0-9]+)+")
_FIELD = re.compile(r".+: (?:expected \w+ parameters for|parameters must be finite).*")
_EXC = re.compile(r"(?:\w+\.)*(\w+): ?(.*)", re.S)


def known(detail):
    """(klíč textu, argumenty) ke kódu `detail`; (None, {}) = není to kód, ale už hotový text."""
    if detail in EXACT:
        return EXACT[detail], {}
    if _KEY.fullmatch(detail) and detail in i18n.TEXTS[i18n.DEFAULT_LANG]:
        return detail, {}
    for rx, key in PATTERNS:
        m = rx.fullmatch(detail)
        if m:
            return key, m.groupdict()
    if detail.startswith(MISUSE) or _FIELD.fullmatch(detail):
        return "api_bad", dict(x=detail)
    return None, {}


def sentence(detail):
    """Věta pro uživatele v jazyce požadavku; neznámý text (už přeložený, z cizí knihovny) beze změny."""
    key, args = known(detail)
    return i18n.T(key, **args) if key else detail


def job_error(text):
    """Chyba úlohy větou v jazyce požadavku (správce úloh ji ukládá jako „Typ: text“)."""
    if not text or known(text)[0]:
        return sentence(text) if text else text
    m = _EXC.fullmatch(text)
    kind, body = m.groups() if m else ("", text)
    if kind == "MemoryError":
        return i18n.T("job_memory")
    if known(body)[0]:
        return sentence(body)
    return body if kind == "ValueError" and body else i18n.T("job_failed", x=text)


CTL_NAMES = {                                 # obecné názvy z vestavěných profilů (stejně frontend/src/settings/ctlHelpers.ts)
    "Generic": "ctl_generic", "ISA ideal PID": "ctl_name_isa_ideal", "ISA parallel PID": "ctl_name_isa_parallel",
    "ISA series (interacting) PID": "ctl_name_isa_series", "ideal (non-interacting)": "ctl_block_ideal",
    "parallel": "ctl_block_parallel", "series": "ctl_block_series",
}


def ctl_name(name):
    """Název výrobce, bloku nebo regulátoru v aktuálním jazyce; vlastní názvy a názvy výrobců beze změny."""
    return i18n.T(CTL_NAMES[name]) if name in CTL_NAMES else name


def problems(items):
    """Problémy profilu regulátoru [{path, message, code?, args?}] s textem v jazyce požadavku."""
    return [dict(path=p["path"], message=i18n.T(f"ctl_e_{p['code']}", **p["args"]) if p.get("code") else sentence(p["message"]))
            for p in items]
