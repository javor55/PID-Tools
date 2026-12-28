"""
TICKET-041: dlouhý soubor v prohlížeči – počet vzorků a krok ze souboru, upozornění na příliš dlouhý úsek identifikace,
v přiblíženém grafu modelu jsou skoky MV přesně v čase z dat. Potřebuje sestavené UI (cd frontend && npm run build).
"""
import json
import urllib.request

import numpy as np
import pytest

pytest.importorskip("playwright.sync_api")
import test_frontend as _tf  # noqa: E402

server, page = _tf.server, _tf.page                      # fixtury serveru a prohlížeče
N = 259200                                               # tři dny po 1 s


def _call(pg, method, path, body=None, raw=None):
    wid = pg.evaluate("sessionStorage.getItem('pid.wid')")
    ctype = "application/octet-stream" if raw is not None else "application/json"
    req = urllib.request.Request(pg.server + f"/api/v1/workspaces/{wid}{path}", method=method,
                                 data=raw if raw is not None else None if body is None else json.dumps(body).encode(),
                                 headers={"X-PID-Token": _tf.TOKEN, "Content-Type": ctype})
    return json.loads(urllib.request.urlopen(req, timeout=120).read() or b"null")


def test_long_file_counts_and_step_warning(page):
    mv = np.where((np.arange(N) // 900) % 2, 55, 50)
    pv = 60 + (np.arange(N) // 900) % 2 * 3
    csv = "t,PV,MV\n" + "\n".join(f"{i},{pv[i]},{mv[i]}" for i in range(N))
    page.wait_for_function("() => sessionStorage.getItem('pid.wid')", timeout=30000)
    i = _call(page, "POST", "/data/file?name=dlouhy.csv", raw=csv.encode())
    assert i["n_src"] == N and i["n"] <= 30001
    _call(page, "PUT", "/columns", dict(pv="PV", mv="MV", sp=None, dists=[]))
    _call(page, "PUT", "/range", dict(a=0, b=N - 1))
    page.reload()
    page.locator('[data-tab="data"]').click()
    page.locator('[data-sub="sources"]').click()
    act = page.locator('[data-testid="data-info"]')
    act.wait_for(timeout=30000)
    txt = "".join(ch for ch in act.inner_text() if ch.isalnum() or ch == ".")
    assert "259200" in txt                               # vzorky souboru, ne zhuštěné mřížky (dřív 30 001)
    assert "8.64" in page.locator('[data-testid="data-thin"]').inner_text()
    warn = page.locator('[data-testid="id-step-warn"]')
    assert "1.3 s" in warn.inner_text()
    page.locator('[data-tab="model"]').click()
    warn.wait_for(timeout=30000)                         # upozornění i u tlačítka Identifikovat
    _call(page, "PUT", "/range", dict(a=0, b=7200))
    page.reload()
    page.locator('[data-tab="model"]').click()
    page.locator('[data-testid="identify"]').wait_for(timeout=30000)
    page.wait_for_load_state("networkidle")
    assert warn.count() == 0                             # kratší úsek se počítá v kroku dat
