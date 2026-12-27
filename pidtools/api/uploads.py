"""
Postup zpracování nahraného souboru: fáze, kterou server právě dělá (čtení souboru, čas, příprava smyček).

Velký soubor se zpracovává ve vlákně mimo smyčku událostí (server mezitím odpovídá na ostatní požadavky), ale požadavek
je jediný a vrátí se až s výsledkem. Rozhraní proto při nahrávání pošle náhodné `upload=<id>` a dotazuje se na
`GET /uploads/{id}`, která fáze právě běží. Výpočet v samostatném procesu (app.jobs) se pro nahrání nehodí: 100 MB vstupu
i výsledná tabulka by se musely kopírovat přes pickle tam a zpět a start procesu načítá pandas znovu.
"""
import threading
import time
from collections import OrderedDict
from typing import Annotated, Callable, Literal

from fastapi import Query
from pydantic import BaseModel, Field

PHASES = ("reading", "time", "loops")         # pořadí fází zpracování
ID_PATTERN = r"^[A-Za-z0-9_-]{8,64}$"

UploadId = Annotated[str | None, Query(pattern=ID_PATTERN, description="client-chosen id for polling GET /uploads/{id}")]


class UploadStatus(BaseModel):
    """Fáze zpracování nahraného souboru; `waiting` = zatím neběží (nebo id server nezná), `done` = hotovo (i s chybou)."""
    phase: Literal["waiting", "reading", "time", "loops", "done"] = Field(default="waiting")


class UploadPhases:
    """Fáze nahrávání podle id (v paměti, nejvýš `cap` záznamů, starší než `keep_s` zanikají)."""

    def __init__(self, keep_s: float = 600.0, cap: int = 256):
        self.keep_s, self.cap = float(keep_s), int(cap)
        self._d: OrderedDict[str, tuple[str, float]] = OrderedDict()
        self._lock = threading.Lock()

    def set(self, uid: str, phase: str) -> None:
        now = time.monotonic()
        with self._lock:
            self._d.pop(uid, None)
            self._d[uid] = (phase, now)
            while self._d and (len(self._d) > self.cap or now - next(iter(self._d.values()))[1] > self.keep_s):
                self._d.popitem(last=False)

    def get(self, uid: str) -> str:
        with self._lock:
            hit = self._d.get(uid)
        return hit[0] if hit else "waiting"

    def reporter(self, uid: str | None) -> Callable[[str], None]:
        """Funkce pro `progress` aplikační vrstvy: zapíše fázi pod `uid` (bez id nic nedělá)."""
        if uid is None:
            return lambda _phase: None
        return lambda phase: self.set(uid, phase)
