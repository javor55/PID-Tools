"""TICKET-045: texty jen ve zvoleném jazyce – chyby API a úloh, texty jazykových souborů, žádná čeština natvrdo v hlášeních."""
import ast
import json
import re
import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from pidtools import i18n
from pidtools.api import create_app
from pidtools.app.jobs import JobManager
from pidtools.app.messages import job_error, known, problems, sentence
from pidtools.app.tuning_export import export
from pidtools.controllers import load_preset, validate_profile

ROOT = Path(__file__).resolve().parent.parent
CZ = re.compile("[ěščřžýáíéúůďťňĚŠČŘŽÝÁÍÉÚŮĎŤŇ]")
V = "/api/v1"


@pytest.fixture(scope="module")
def client():
    app = create_app()
    yield TestClient(app, raise_server_exceptions=False)
    app.state.jobs.shutdown()


@pytest.fixture()
def cs():
    """Jazyk výpočtů mimo požadavek API; vrátí se i poskytovatel, kterého zaregistrovala jiná aplikace."""
    old = i18n._provider
    i18n.set_lang_provider(lambda: "cs")
    yield
    i18n.set_lang_provider(old)


def _literal(node):
    """Text výrazu; část f-stringu, která se doplní za běhu, se nahradí `x`."""
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    if isinstance(node, ast.JoinedStr):
        return "".join(p.value if isinstance(p, ast.Constant) else "x" for p in node.values)
    return None


def _calls(folder, *names):
    for p in sorted((ROOT / "pidtools" / folder).rglob("*.py")):
        for n in ast.walk(ast.parse(p.read_text(encoding="utf-8"))):
            if isinstance(n, ast.Call) and getattr(n.func, "id", getattr(n.func, "attr", "")) in names:
                yield f"{p.relative_to(ROOT)}:{n.lineno}", n


def test_every_api_error_has_a_sentence():
    """Nový `HTTPException(4xx, "popis")` musí mít větu v app/messages.py."""
    seen, bad = 0, []
    for where, n in _calls("api", "HTTPException"):
        text = _literal(n.args[1]) if len(n.args) > 1 else None
        if text is not None:
            seen += 1
            if known(text)[0] is None:
                bad.append((where, text))
    assert seen > 140 and not bad, bad


def test_no_czech_in_raised_errors():
    """Texty výjimek jsou klíče nebo angličtina – čeština v nich by se ukázala v každém jazyce."""
    bad = [(w, t) for d in ("api", "app", "core", "controllers")
           for w, n in _calls(d, "ValueError", "RuntimeError", "KeyError", "TypeError", "HTTPException", "ProfileError")
           for t in (_literal(a) for a in n.args) if t and CZ.search(t)]
    assert not bad, bad


def test_language_files_are_in_their_language():
    en, cz = i18n.RAW["en"], i18n.RAW["cs"]
    assert not [k for k, v in en.items() if CZ.search(v)]
    same = {k: v for k, v in cz.items() if v == en[k] and re.search(r"[a-z]{3,} [a-z]{3,}", v)}
    assert set(same.values()) <= {"Gain scheduling", "Split range"}, same            # názvy metod, česky se nepřekládají
    assert not [k for k, v in cz.items() if re.search(r"\bSet(u|em|y)? [12]\b", v)]    # česky „Sada 1 / 2“


def test_api_error_keeps_the_code_and_adds_a_sentence(client):
    w = f"{V}/workspaces/{client.post(V + '/workspaces').json()['id']}"
    for lang in ("en", "cs"):
        r = client.post(w + "/audit/analyse", json={"project": True}, headers={"Accept-Language": lang})
        assert r.status_code == 409 and r.json() == {"detail": "no data", "message": i18n.TEXTS[lang]["ui_no_data"]}
    r = client.patch(w + "/settings", json={"nesmysl": 1}, headers={"Accept-Language": "cs"})
    assert r.status_code == 422 and r.json()["detail"].startswith("unknown setting") and "nahlaste" in r.json()["message"]
    r = client.get(V + "/jobs/j999", headers={"Accept-Language": "cs"})
    assert r.status_code == 404 and r.json()["message"] == i18n.TEXTS["cs"]["job_lost"]


def test_validation_error_names_the_field(client):
    w = f"{V}/workspaces/{client.post(V + '/workspaces').json()['id']}"
    r = client.put(w + "/loops/active", json={"index": "abc"}, headers={"Accept-Language": "cs"})
    assert r.status_code == 422 and isinstance(r.json()["detail"], list) and r.json()["message"] == "Neplatná hodnota: index."


def test_crash_is_a_sentence_without_details(client):
    @client.app.get("/crash-045")
    def crash():
        raise ZeroDivisionError("tajný text")
    routes = client.app.router.routes
    routes.insert(0, routes.pop())                       # před rozhraním, které odpovídá na všechny ostatní adresy
    r = client.get("/crash-045", headers={"Accept-Language": "cs"})
    assert r.status_code == 500 and r.json() == {"detail": "internal error", "message": i18n.TEXTS["cs"]["api_internal"]}


def test_loops_overview_without_data_is_not_a_python_error(client):
    w = f"{V}/workspaces/{client.post(V + '/workspaces').json()['id']}"
    assert [x["health"]["err"] for x in client.get(w + "/loops/overview").json()["loops"]] == ["ui_no_data"]


def _fail(kind):
    if kind == "text":
        raise ValueError(i18n.T("gs_err_steps", i=2))
    raise {"key": ValueError("err_mv_const"), "memory": MemoryError(), "lib": IndexError("list index out of range")}[kind]


def test_job_errors_in_the_language_of_the_user(cs):
    """Proces úlohy mluví jazykem toho, kdo ji zadal; klíč, pád knihovny i došlá paměť jsou věty."""
    t = i18n.TEXTS["cs"]
    jm = JobManager(max_parallel=2, max_procs=4)
    try:
        ids = {k: jm.submit(_fail, k) for k in ("text", "key", "memory", "lib")}
        end = time.time() + 60
        while any(jm.status(j)["state"] in ("queued", "running") for j in ids.values()) and time.time() < end:
            time.sleep(0.05)
        got = {k: job_error(jm.status(j)["error"]) for k, j in ids.items()}
    finally:
        jm.shutdown()
    assert got == {"text": t["gs_err_steps"].format(i=2), "key": t["err_mv_const"], "memory": t["job_memory"],
                   "lib": t["job_failed"].format(x="IndexError: list index out of range")}
    assert job_error("timeout 600 s") == t["job_timeout"].format(s=600) and job_error(None) is None
    assert job_error("process exited (-9)") == t["job_died"]


def test_profile_problems_are_translated(cs):
    p = json.loads(json.dumps(load_preset("isa_ideal")))
    p.update(id="Špatné ID", name="")
    p["params"][0]["range"] = [5, 1]
    p["params"][1]["repr"] = "nic"
    bad = validate_profile(p)
    assert len(bad) >= 4 and all(known(b["message"])[0] for b in bad), bad
    assert all(a["message"] != b["message"] and a["path"] == b["path"] for a, b in zip(problems(bad), bad))
    for broken in ({}, {"format": "pidctrl"}, {"format": "pidctrl", "version": 99}, {"format": "pidctrl", "version": 1}):
        msg = validate_profile(broken)[0]["message"]
        assert sentence(msg) != msg, msg


def test_custom_copy_is_named_in_the_language(tmp_path, monkeypatch):
    monkeypatch.setenv("PIDTOOLS_CONTROLLERS_DIR", str(tmp_path))
    app = create_app()
    with TestClient(app) as c:
        got = [c.post(V + "/controllers", json={"from_id": "isa_ideal"}, headers={"Accept-Language": lang}).json()["name"]
               for lang in ("en", "cs")]
    app.state.jobs.shutdown()
    assert got == ["ISA ideal PID (custom)", "ISA ideální PID (vlastní)"]


def test_tuning_export_speaks_the_language(cs):
    ctx = dict(loop="LIC101", model="P1D", profile=dict(name="ISA ideal PID", vendor="Generic", block="ideal (non-interacting)",
               verified=False), sets=[1, 2], sel=2, rows=[dict(key="Kc", name="Kc", unit="-", values=[1.0, 2.5], sel=2.5)], metrics=[])
    assert export("csv", ctx).splitlines() == ["parametr;jednotka;sada_1;sada_2", "Kc;-;1;2,5"]
    head = export("pcs7", ctx).splitlines()
    assert head[0] == "// Obecný ideální (neinteragující) (ISA ideální PID), model P1D, sada 2"
    assert head[1].startswith("// NEOVĚŘENÝ profil") and head[2] == "Kc := 2.5; // -"


@pytest.mark.parametrize("src,out", [("12.5", "12,5"), ("-0.3 %", "-0,3 %"), ("1.5–2.5 min", "1,5–2,5 min"), ("1.2e-05", "1,2e-05"),
                                     ("-11.9 %/%", "-11,9 %/%"), ("5", "5"), ("4.0.0", "4.0.0"), ("13.2.2024", "13.2.2024"),
                                     ("10.0.0.1", "10.0.0.1"), ("LIC101.PV", "LIC101.PV"), ("2024.5 data.csv", "2024.5 data.csv")])
def test_number_as_text(src, out):
    """Stejné případy ověřuje frontend/tests/format.test.ts pro rozhraní."""
    assert i18n.num(src, ",") == out and i18n.num(src, ".") == src


def test_numbers_in_sentences(cs):
    """Číslo doplněné do věty má oddělovač jazyka věty, ať přijde jako číslo nebo jako hotový text."""
    assert "Ms = 1,85" in i18n.T("g_chk_gser_ms", m="1.85")
    i18n.set_lang_provider(lambda: "en")
    assert "Ms = 1.85" in i18n.T("g_chk_gser_ms", m="1.85")


@pytest.mark.parametrize("lng,dot,date", [("en", True, r"\b20\d\d-\d\d-\d\d \d\d:\d\d"), ("cs", False, r"\b\d\d\.\d\d\.20\d\d \d\d:\d\d")])
def test_report_numbers_and_date(client, lng, dot, date):
    h = {"Accept-Language": lng}
    wid = client.post(V + "/workspaces").json()["id"]
    base = f"{V}/workspaces/{wid}"
    client.post(base + "/data/demo")
    client.patch(base + "/settings", json={"chosen": ["P1D"]})
    job = client.post(base + "/identify", json={}, headers=h).json()
    while client.get(f"{V}/jobs/{job['id']}").json()["state"] in ("queued", "running"):
        time.sleep(0.1)
    client.put(base + "/tuning/sets/2", json={"Kc": -2.55, "Ti": 312.5, "Td": 0})
    html = client.post(base + "/report", json={"meta": {}, "charts": "none"}, headers=h).text
    text = re.sub(r"<style.*?</style>|<script.*?</script>|<[^>]+>", " ", html, flags=re.S)
    assert re.search(date, text)
    text = re.sub(date + r"|\d+\.\d+\.\d+\w*", "", text)
    assert ("-2.55" in text, "-2,55" in text) == (dot, not dot)
    assert not re.search(r"\d,\d" if dot else r"\d\.\d", text)
