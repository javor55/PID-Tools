"""TICKET-031: výchozí počet souběžných úloh veřejného webu podle limitu CPU kontejneru, ne podle CPU stroje."""
import pytest

pytest.importorskip("fastapi")
from pidtools.api import deploy as dep  # noqa: E402


def _cgroup(tmp_path, files):
    for name, text in files.items():
        p = tmp_path / name
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text)
    return str(tmp_path)


@pytest.mark.parametrize("files,want", [
    ({}, 4),                                                                              # mimo kontejner / jiný systém
    ({"cpu.max": "max 100000\n"}, 4),                                                     # bez limitu
    ({"cpu.max": "300000 100000\n"}, 3),                                                  # compose: cpus 3
    ({"cpu.max": "150000 100000\n"}, 1),                                                  # zlomek dolů
    ({"cpu.max": "50000 100000\n"}, 1),                                                   # nejméně 1
    ({"cpu.max": "800000 100000\n"}, 4),                                                  # limit nad počtem CPU stroje
    ({"cpu.max": "nesmysl"}, 4),
    ({"cpu/cpu.cfs_quota_us": "200000\n", "cpu/cpu.cfs_period_us": "100000\n"}, 2),       # cgroup v1
    ({"cpu/cpu.cfs_quota_us": "-1\n", "cpu/cpu.cfs_period_us": "100000\n"}, 4),
])
def test_cpu_limit(tmp_path, monkeypatch, files, want):
    monkeypatch.setattr(dep.os, "cpu_count", lambda: 4)
    assert dep.cpu_limit(_cgroup(tmp_path, files)) == want


def test_public_default_and_override(monkeypatch):
    monkeypatch.setattr(dep, "cpu_limit", lambda: 3)
    assert dep.DeployConfig.from_env({"PIDTOOLS_AUTH": "public"}).max_jobs == 3
    assert dep.DeployConfig.from_env({"PIDTOOLS_AUTH": "public", "PIDTOOLS_MAX_JOBS": "1"}).max_jobs == 1       # ruční hodnota má přednost
