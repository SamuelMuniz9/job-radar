from pathlib import Path

import pytest

from job_radar.config import load_config

RAIZ = Path(__file__).resolve().parent.parent


@pytest.fixture
def cfg():
    return load_config(RAIZ / "config.toml")


class RedeBloqueada(AssertionError):
    pass


@pytest.fixture(autouse=True)
def _sem_supabase_real(tmp_path, monkeypatch):
    """Nenhum teste lê a credencial real (~/.config/job-radar) nem abre conexão de rede."""
    import socket

    from job_radar import cli, escritorio
    monkeypatch.setattr(cli, "_tem_rede", lambda host="": True)  # o teste de DNS real é bloqueado abaixo

    falso = tmp_path / "sem_credencial.json"
    monkeypatch.setenv("JOB_RADAR_CONFIG", str(falso))
    monkeypatch.setattr(escritorio, "CONFIG", falso)

    def bloqueado(*a, **k):
        raise RedeBloqueada("teste tentou acessar a rede de verdade")

    monkeypatch.setattr(socket.socket, "connect", bloqueado)
    monkeypatch.setattr(socket.socket, "connect_ex", bloqueado)
    monkeypatch.setattr(socket, "create_connection", bloqueado)
    monkeypatch.setattr(socket, "getaddrinfo", bloqueado)
