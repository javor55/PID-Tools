"""TICKET-042: úloha běží s jedním vláknem OpenBLAS, aby si souběžné výpočty nebraly jádra; hodnota správce platí."""
import os

import pytest

from pidtools.app.jobs import JobManager
from tests import _jobs_fns as f

VAR = "OPENBLAS_NUM_THREADS"


@pytest.fixture
def jm():
    m = JobManager(max_parallel=1, poll_s=0.02)
    yield m
    m.shutdown()


def test_job_has_one_blas_thread(jm, monkeypatch):
    monkeypatch.delenv(VAR, raising=False)
    assert jm.result(jm.submit(f.blas_threads), timeout=30) == "1"
    assert VAR not in os.environ                              # prostředí serveru zůstává beze změny


def test_admin_value_wins(jm, monkeypatch):
    monkeypatch.setenv(VAR, "3")
    assert jm.result(jm.submit(f.blas_threads), timeout=30) == "3"
    assert os.environ[VAR] == "3"
