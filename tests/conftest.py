from pathlib import Path

import pytest

from job_radar.config import load_config

RAIZ = Path(__file__).resolve().parent.parent


@pytest.fixture
def cfg():
    return load_config(RAIZ / "config.toml")


@pytest.fixture(autouse=True)
def _sem_supabase_real(tmp_path, monkeypatch):
    """Nenhum teste pode usar a credencial real (~/.config/job-radar) nem a rede."""
    from job_radar import escritorio
    monkeypatch.setattr(escritorio, "CONFIG", tmp_path / "sem_credencial.json")

    def bloqueado(*a, **k):
        raise AssertionError("teste tentou acessar a rede de verdade")

    monkeypatch.setattr(escritorio, "urllib_http", bloqueado)
