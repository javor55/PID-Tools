"""TICKET-046: desetinný oddělovač z nastavení na serveru (věty, úlohy, exporty) a staré soubory nastavení se zrušenými volbami."""
import json
import time

import pytest
from fastapi.testclient import TestClient

from pidtools import i18n
from pidtools.api import create_app
from pidtools.app import appsettings as aps
from pidtools.app.jobs import JobManager

V = "/api/v1"


@pytest.fixture(scope="module")
def client():
    app = create_app()
    yield TestClient(app, raise_server_exceptions=False)
    app.state.jobs.shutdown()


@pytest.fixture(scope="module")
def base(client):
    b = f"{V}/workspaces/{client.post(V + '/workspaces').json()['id']}"
    client.post(b + "/data/demo")
    client.patch(b + "/settings", json={"chosen": ["P1D"]})
    j = client.post(b + "/identify", json={}).json()
    while client.get(f"{V}/jobs/{j['id']}").json()["state"] in ("queued", "running"):
        time.sleep(0.1)
    client.put(b + "/tuning/sets/2", json={"Kc": -2.55, "Ti": 312.5, "Td": 0})
    return b


@pytest.mark.parametrize("lang,choice,sep", [("en", None, "."), ("cs", None, ","), ("en", "comma", ","), ("cs", "dot", "."),
                                             ("cs", "auto", ","), ("cs", "nesmysl", ",")])
def test_choice_beats_the_language(client, base, lang, choice, sep):
    h = {"Accept-Language": lang, **({"X-Decimal": choice} if choice else {})}
    html = client.post(base + "/report", json={"meta": {}, "charts": "none"}, headers=h).text
    assert f"-2{sep}55" in html and f"312{sep}5" in html
    assert client.get(base + "/live", headers=h).json()["decimal"] == sep


def test_choice_belongs_to_one_request(client, base):
    client.get(base + "/live", headers={"Accept-Language": "en", "X-Decimal": "comma"})
    assert client.get(base + "/live", headers={"Accept-Language": "en"}).json()["decimal"] == "."


def _sentence():
    return i18n.T("g_chk_gser_ms", m="1.85"), i18n.decimal()


def test_job_uses_the_choice_of_its_user():
    old, jm = i18n._dec_provider, JobManager(max_parallel=1, max_procs=1)
    try:
        for sep in (",", ""):
            i18n.set_decimal_provider(lambda sep=sep: sep)
            text, dec = jm.result(jm.submit(_sentence), 60)
            assert dec == i18n.decimal() and f"1{dec}85" in text
    finally:
        i18n.set_decimal_provider(old)
        jm.shutdown()


def test_old_settings_file_with_removed_choices(tmp_path):
    """Volby bez účinku zmizely; „hodiny“ na ose dělalo i „auto“, proto se na něj převedou. Zbytek nastavení zůstane."""
    old = {"charts": {"height": 300, "time_unit": "clock", "decimal": "comma", "ti_unit": "min", "gain_view": "pb"},
           "journal": {"author": "Eva"}}
    want = {"height": 300, "time_unit": "auto", "decimal": "comma"}
    text = json.dumps({"format": aps.FORMAT, "version": 1, "settings": old})
    (tmp_path / aps.FILE).write_text(text, encoding="utf-8")
    s = aps.SettingsStore(str(tmp_path)).load()
    assert s["charts"] == want and s["journal"]["author"] == "Eva"
    assert aps.parse_export(text)["charts"] == want
