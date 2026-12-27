"""
TICKET-027 v prohlížeči: číslo rozepsané v čipu úseku (Model › Identifikace) přežije obnovení dat ze serveru, které
dorazí během psaní; Tab přejde na druhé pole; neuložená změna se vrátí. Čtení ze serveru je o 1,5 s zpožděné.
Potřebuje sestavené UI (cd frontend && npm run build).
"""
import pytest

pytest.importorskip("playwright.sync_api")
import test_frontend as _tf  # noqa: E402
from test_frontend_modelchart import B, M, _call, _drag, _reload, _until, chart  # noqa: E402, F401

server, page = _tf.server, _tf.page                      # fixtury serveru a prohlížeče
DELAY = 1500
# zdržení je před dotazem, takže odpověď obsahuje stav serveru až po zpoždění; `fail` = začátek cesty, jejíž zápis selže
SLOW = """(o) => { if (!window.__f) window.__f = window.fetch;
  window.fetch = async (u, i) => { const m = i?.method ?? 'GET';
    if (m === 'GET' && String(u).includes('/api/v1/')) await new Promise((s) => setTimeout(s, o.delay));
    if (o.fail && m === 'PUT' && String(u).endsWith(o.fail)) return new Response('{"detail": "nejde"}', { status: 422 });
    return window.__f(u, i); }; }"""
HANDLE = f'{M} [data-testid="mw-track"][data-owner="common"] [data-testid="mw-handle"][data-k="1"]'
CHIP = f'{M} [data-testid="mw-chips"][data-owner="common"] input'


@pytest.fixture
def slow(chart, server):  # noqa: F811
    """Pomalé čtení ze serveru, po testu původní úsek."""
    rng = _call(server, chart, "GET", B)["rng"]
    chart.evaluate(SLOW, dict(delay=DELAY))
    yield chart, rng, chart.evaluate("/\\bmin\\b/.test(document.querySelector('%s [data-testid=\"mw-chip\"]').innerText) ? 60 : 1" % M)
    _call(server, chart, "PUT", B + "/range", {"a": rng[0], "b": rng[1]})
    _reload(chart)


def _focused(pg):
    return pg.evaluate("() => document.activeElement.getAttribute('aria-label')")


def test_typed_number_survives_refresh(slow, server):
    pg, before, unit = slow
    _drag(pg, HANDLE, -120)
    _until(lambda: _call(server, pg, "GET", B)["rng"] != before)
    inp = pg.locator(CHIP).nth(1)
    inp.click()
    inp.fill("30")
    label = _focused(pg)
    pg.wait_for_timeout(2 * DELAY + 500)                         # mezitím dorazí odpovědi po tažení
    assert inp.input_value() == "30" and _focused(pg) == label
    pg.keyboard.press("Enter")
    _until(lambda: abs(_call(server, pg, "GET", B)["rng"][1] - 30 * unit) < 1.5)
    pg.wait_for_timeout(2 * DELAY + 500)                         # po obnovení zůstane uložené číslo, ne starší
    assert inp.input_value() == "30" and abs(_call(server, pg, "GET", B)["rng"][1] - 30 * unit) < 1.5


def test_tab_moves_to_second_number(slow, server):
    pg, _before, unit = slow
    a, b = pg.locator(CHIP).nth(0), pg.locator(CHIP).nth(1)
    a.click()
    a.fill("4")
    pg.keyboard.press("Tab")
    pg.wait_for_timeout(400)                                     # překreslení po potvrzení prvního čísla čipy nepřestaví
    assert _focused(pg) == b.get_attribute("aria-label")
    b.fill("31")
    pg.keyboard.press("Enter")
    _until(lambda: (lambda r: abs(r[0] - 4 * unit) < 1.5 and abs(r[1] - 31 * unit) < 1.5)(_call(server, pg, "GET", B)["rng"]))
    pg.wait_for_timeout(2 * DELAY + 500)
    assert (a.input_value(), b.input_value()) == ("4", "31")


def test_waiting_data_are_shown_after_leaving_the_field(slow, server):
    pg, before, unit = slow
    _drag(pg, HANDLE, -120)
    _until(lambda: _call(server, pg, "GET", B)["rng"] != before)
    inp = pg.locator(CHIP).nth(1)
    inp.click()
    shown = inp.input_value()
    _call(server, pg, "PUT", B + "/range", {"a": before[0], "b": 25.0 * unit})       # změna odjinud (jiné okno)
    pg.wait_for_timeout(2 * DELAY + 500)
    assert inp.input_value() == shown                            # v zaostřeném poli se nic nezmění
    pg.keyboard.press("Tab")
    pg.locator("h1, h2").first.click()
    pg.wait_for_function("(s) => document.querySelectorAll(s)[1].value === '25'", arg=CHIP, timeout=10000)


def test_refused_change_returns_to_server_state(slow, server):
    pg, before, _unit = slow
    pg.evaluate(SLOW, dict(delay=0, fail="/range"))
    inp = pg.locator(CHIP).nth(1)
    shown = inp.input_value()
    inp.fill("12")
    inp.press("Enter")
    pg.locator('[data-testid="toast-err"]').first.wait_for(timeout=10000)
    pg.wait_for_function("(a) => document.querySelectorAll(a[0])[1]?.value === a[1]", arg=[CHIP, shown], timeout=10000)
    assert _call(server, pg, "GET", B)["rng"] == before
