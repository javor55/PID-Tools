"""
Zkouška běžícího webu ve veřejném režimu (Dockerfile.web + deploy/compose.yml): stránka, relace, ukázková data, identifikace.
Jen standardní knihovna, protože běží uvnitř kontejneru:  docker compose exec -T app python - 3 < tools/smoke_web.py
Nepovinný argument = očekávaný výchozí počet souběžných úloh (podle limitu CPU kontejneru).
"""
import json
import os
import re
import sys
import time
import urllib.request

BASE = f"http://127.0.0.1:{os.environ.get('PORT', '8080')}"
HEADERS = {"Content-Type": "application/json", "CF-Connecting-IP": "203.0.113.5"}      # jako za tunelem (adresa z rozsahu pro příklady)


def call(method, path, body=None):
    req = urllib.request.Request(BASE + path, method=method, headers=HEADERS,
                                 data=None if body is None else json.dumps(body).encode())
    with urllib.request.urlopen(req, timeout=60) as r:
        sid = re.match(r"pidtools_sid=[^;]+", r.headers.get("Set-Cookie") or "")
        if sid:
            HEADERS["Cookie"] = sid.group(0)
        raw = r.read()
        return json.loads(raw) if "json" in r.headers.get("Content-Type", "") else raw.decode()


def main():
    print("health", call("GET", "/health"))
    page = call("GET", "/")
    assets = re.findall(r'(?:src|href)="(/assets/[^"]+)"', page)
    assert assets, "stránka neodkazuje na sestavené rozhraní"
    for a in assets:
        assert call("GET", a), a
    assert call("GET", "/api/v1/config")["mode"] == "public"
    ws = f"/api/v1/workspaces/{call('POST', '/api/v1/workspaces')['id']}"
    assert call("POST", f"{ws}/data/demo")["has_data"]
    call("PATCH", f"{ws}/settings", {"chosen": ["I1D"]})
    job = call("POST", f"{ws}/identify", {})["id"]
    end = time.time() + 120
    while (state := call("GET", f"/api/v1/jobs/{job}")["state"]) in ("queued", "running"):
        assert time.time() < end, "identifikace nedoběhla do 2 minut"
        time.sleep(0.5)
    fit = next(r["fit"] for r in call("GET", f"{ws}/model")["results"] if r["code"] == "I1D")
    print("identifikace", state, f"fit {fit:.1f} %")
    assert state == "done" and fit > 90
    if len(sys.argv) > 1:
        from pidtools.api.deploy import DeployConfig
        jobs = DeployConfig.from_env().max_jobs
        print("souběžných úloh", jobs)
        assert jobs == int(sys.argv[1]), f"čekáno {sys.argv[1]}"


main()
