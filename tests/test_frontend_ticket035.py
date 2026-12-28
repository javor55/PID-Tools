"""
TICKET-035 v prohlížeči: během identifikace panel Model ukazuje hotové modely s FIT, návrh OPT na scénáři běží jako úloha
a dá se zrušit. Potřebuje sestavené UI (cd frontend && npm run build).
"""
import json
import urllib.request

import pytest

pytest.importorskip("playwright.sync_api")
import test_frontend as _tf  # noqa: E402

server, page = _tf.server, _tf.page                      # fixtury serveru a prohlížeče


def _call(pg, method, path, body=None):
    wid = pg.evaluate("sessionStorage.getItem('pid.wid')")
    req = urllib.request.Request(pg.server + f"/api/v1/workspaces/{wid}{path}", method=method,
                                 data=None if body is None else json.dumps(body).encode(),
                                 headers={"X-PID-Token": _tf.TOKEN, "Content-Type": "application/json"})
    return json.loads(urllib.request.urlopen(req, timeout=120).read() or b"null")


def test_finished_models_and_scenario_job(page):
    page.wait_for_function("() => sessionStorage.getItem('pid.wid')", timeout=30000)
    _call(page, "POST", "/data/demo")
    page.reload()
    page.locator('[data-tab="model"]').click()
    page.locator('[data-testid="identify"]').click()
    parts = page.locator('[data-testid="ident-parts"]')
    parts.locator("[data-done]").first.wait_for(timeout=60000)         # první hotový model dřív než celá úloha
    assert "%" in parts.locator("[data-done]").first.inner_text() and parts.locator("span").count() == 5
    parts.wait_for(state="detached", timeout=90000)                    # po dokončení je vše v tabulce modelů
    assert len(_call(page, "GET", "/model")["results"]) == 5

    _call(page, "PATCH", "/settings", {"opt_target": "scen", f"method|{_call(page, 'GET', '/model')['selected']}": "OPT"})
    page.reload()
    page.locator('[data-tab="tuning"]').click()
    calc = page.locator('[data-testid="calc"]:not([disabled])')
    calc.wait_for(timeout=30000)
    with page.expect_request(lambda r: r.url.endswith("/tuning/suggest/job"), timeout=15000):
        calc.click()
    page.locator(".job button").click()                                # zrušení ve stavovém řádku
    calc.wait_for(timeout=15000)                                       # tlačítko je zase k dispozici, bez chybového hlášení
    assert page.locator('[data-testid="tab-tuning"] .err').count() == 0
    with page.expect_response(lambda r: "/jobs/" in r.url and r.url.endswith("/result"), timeout=60000) as res:
        calc.click()
    assert res.value.json()["method"] == "OPT" and res.value.json()["Kc"] != 0
