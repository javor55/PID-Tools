"""Sdílené typy API: stav úlohy."""
from typing import cast

from pydantic import BaseModel, Field

from ..app.messages import job_error
from ..core import MODELS


def model_params(code: str) -> list[str]:
    """Názvy parametrů modelu (hodnoty slovníku MODELS jsou smíšené, mypy je vidí jako object)."""
    return list(cast(list[str], MODELS[code]["params"]))


class JobPart(BaseModel):
    """Hotová část úlohy (u identifikace model a jeho FIT [%]; None = nepodařilo se)."""
    name: str
    value: float | None = None


class JobInfo(BaseModel):
    id: str
    state: str
    progress: float
    text: str
    error: str | None = None
    cached: bool = False
    created: float
    started: float | None = None
    finished: float | None = None
    parts: list[JobPart] = Field(default_factory=list)

    @classmethod
    def of(cls, status):
        """Stav úlohy pro uživatele: chyba jako věta v jazyce požadavku."""
        return cls(**{**status, "error": job_error(status["error"])})


def job_info(jobs, jid):
    return JobInfo.of(jobs.status(jid))
