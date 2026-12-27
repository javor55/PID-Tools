"""Nahrání souboru: zpracování ve vlákně (server odpovídá i během něj), fáze přes /uploads/{id}, chyby zůstávají 4xx."""
import asyncio
import threading
import time

import pytest

pytest.importorskip("fastapi")
import httpx  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from pidtools.api import API_PREFIX, create_app  # noqa: E402
from pidtools.api.uploads import UploadPhases  # noqa: E402

V1 = API_PREFIX
CSV = b"Time,TIC101.PV,TIC101.OUT\n" + b"".join(f"{i},{50 + i % 7},{i % 3}\n".encode() for i in range(60))


@pytest.fixture()
def app():
    return create_app()


def _recorder(app, monkeypatch):
    """Zaznamená pořadí fází všech nahrávání (v pořadí volání)."""
    seen: list[tuple[str, str]] = []
    real = UploadPhases.set

    def spy(self, uid, phase):
        seen.append((uid, phase))
        real(self, uid, phase)
    monkeypatch.setattr(UploadPhases, "set", spy)
    return seen


def test_phases_of_add_source(app, monkeypatch):
    seen = _recorder(app, monkeypatch)
    with TestClient(app) as c:
        wid = c.post(f"{V1}/workspaces").json()["id"]
        r = c.post(f"{V1}/workspaces/{wid}/sources", params={"name": "a.csv", "upload": "abcdef123456"}, content=CSV)
        assert r.status_code == 200 and r.json()["id"] == "s1"
        assert [p for _u, p in seen] == ["reading", "time", "loops", "done"]
        assert c.get(f"{V1}/uploads/abcdef123456").json() == {"phase": "done"}


def test_phases_of_data_file_and_project(app, monkeypatch):
    seen = _recorder(app, monkeypatch)
    with TestClient(app) as c:
        wid = c.post(f"{V1}/workspaces").json()["id"]
        r = c.post(f"{V1}/workspaces/{wid}/data/file", params={"name": "a.csv", "upload": "datafile0001"}, content=CSV)
        assert r.status_code == 200 and r.json()["has_data"]
        assert [p for u, p in seen if u == "datafile0001"] == ["reading", "time", "loops", "done"]
        proj = c.get(f"{V1}/workspaces/{wid}/project").content
        w2 = c.post(f"{V1}/workspaces").json()["id"]
        r = c.put(f"{V1}/workspaces/{w2}/project", params={"upload": "project00001"}, content=proj)
        assert r.status_code == 200 and r.json()["has_data"]
        assert [p for u, p in seen if u == "project00001"][-1] == "done"


def test_unknown_and_invalid_upload_ids(app):
    with TestClient(app) as c:
        assert c.get(f"{V1}/uploads/neznamy-id-12345").json() == {"phase": "waiting"}
        assert c.get(f"{V1}/uploads/x").status_code == 422                   # kratší než 8 znaků
        wid = c.post(f"{V1}/workspaces").json()["id"]
        r = c.post(f"{V1}/workspaces/{wid}/sources", params={"name": "a.csv", "upload": "../etc"}, content=CSV)
        assert r.status_code == 422


def test_bad_file_is_4xx_and_phase_done(app, monkeypatch):
    seen = _recorder(app, monkeypatch)
    with TestClient(app) as c:
        wid = c.post(f"{V1}/workspaces").json()["id"]
        for name, raw in (("a.xlsx", b"not a zip"), ("a.csv", b"\x00\x01")):
            r = c.post(f"{V1}/workspaces/{wid}/sources", params={"name": name, "upload": "badfile00001"}, content=raw)
            assert 400 <= r.status_code < 500 and r.json()["detail"], name
        r = c.post(f"{V1}/workspaces/{wid}/data/file", params={"name": "a.csv", "upload": "badfile00002"}, content=b"  \n")
        assert r.status_code == 400
        assert [p for u, p in seen if u == "badfile00001"][-1] == "done"
        assert c.get(f"{V1}/workspaces/{wid}/sources").json()["sources"] == []          # po chybě se nic nezměnilo


def test_size_limit_still_applies():
    with TestClient(create_app(team=None)) as c:
        wid = c.post(f"{V1}/workspaces").json()["id"]
        from pidtools.api import data
        r = c.post(f"{V1}/workspaces/{wid}/sources", params={"name": "a.csv"}, content=CSV,
                   headers={"content-length": str(data.MAX_UPLOAD + 1)})
        assert r.status_code == 413


def test_event_loop_stays_free_during_processing(app, monkeypatch):
    """Pomalé zpracování souboru neblokuje server: /health i jiný prostor odpovídají hned, a to i během zpracování."""
    from pidtools.app.domain import registry as sreg
    started, release = threading.Event(), threading.Event()
    real = sreg.load

    def slow(kind, name, raw=None, frame=None):
        started.set()
        release.wait(10)                                       # zpracování trvá, dokud test nezměří odezvu (blokuje jen své vlákno)
        return real(kind, name, raw, frame)
    monkeypatch.setattr("pidtools.app.workspace.sources.sreg.load", slow)

    async def run():
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://t") as c:
            wid = (await c.post(f"{V1}/workspaces")).json()["id"]
            other = (await c.post(f"{V1}/workspaces")).json()["id"]
            up = asyncio.create_task(c.post(f"{V1}/workspaces/{wid}/sources", params={"name": "a.csv", "upload": "slowupload01"},
                                            content=CSV))
            while not started.is_set():
                await asyncio.sleep(0.01)
            lat = []
            for _ in range(8):
                t = time.perf_counter()
                assert (await c.get(f"{V1}/health")).status_code == 200
                assert (await c.get(f"{V1}/workspaces/{other}")).status_code == 200
                lat.append(time.perf_counter() - t)
                await asyncio.sleep(0.05)
            phase = (await c.get(f"{V1}/uploads/slowupload01")).json()["phase"]
            assert not up.done()                                # zpracování ještě běží, a přesto server odpovídal
            release.set()
            r = await up
            return max(lat), phase, r.status_code
    worst, phase, status = asyncio.run(run())
    assert status == 200 and phase == "reading"
    assert worst < 0.5, worst


def test_same_workspace_requests_wait_for_the_upload(app, monkeypatch):
    """Prostor se mění jen po jednom: dotaz na týž prostor počká na konec zpracování a uvidí hotový zdroj."""
    from pidtools.app.domain import registry as sreg
    started = threading.Event()
    real = sreg.load

    def slow(kind, name, raw=None, frame=None):
        started.set()
        time.sleep(0.5)
        return real(kind, name, raw, frame)
    monkeypatch.setattr("pidtools.app.workspace.sources.sreg.load", slow)

    async def run():
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://t") as c:
            wid = (await c.post(f"{V1}/workspaces")).json()["id"]
            up = asyncio.create_task(c.post(f"{V1}/workspaces/{wid}/sources", params={"name": "a.csv"}, content=CSV))
            while not started.is_set():
                await asyncio.sleep(0.01)
            got = (await c.get(f"{V1}/workspaces/{wid}/sources")).json()
            await up
            return got
    assert len(asyncio.run(run())["sources"]) == 1
