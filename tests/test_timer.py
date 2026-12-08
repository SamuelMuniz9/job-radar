from pathlib import Path

from job_radar import cli
from job_radar.timer import render_units


def test_units_tem_horario_persistent_e_caminhos_reais():
    service, timer = render_units(repo=Path("/x/job-radar"), python=Path("/x/job-radar/.venv/bin/python"))
    assert "OnCalendar=*-*-* 07:00:00" in timer
    assert "Persistent=true" in timer
    assert "WantedBy=timers.target" in timer
    assert "Type=oneshot" in service
    assert "WorkingDirectory=/x/job-radar" in service
    assert "ExecStart=/x/job-radar/.venv/bin/python -m job_radar coletar --fonte reddit-rss" in service
    assert "sudo" not in service + timer
    assert "User=" not in service  # é unidade de usuário (systemctl --user)


def test_instalar_timer_escreve_em_config_systemd_user(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    assert cli.main(["instalar-timer"]) == 0
    pasta = tmp_path / ".config" / "systemd" / "user"
    assert (pasta / "job-radar.service").exists()
    assert "Persistent=true" in (pasta / "job-radar.timer").read_text()


def test_imprimir_nao_escreve_nada(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("HOME", str(tmp_path))
    assert cli.main(["instalar-timer", "--imprimir"]) == 0
    assert not (tmp_path / ".config").exists()
    assert "[Timer]" in capsys.readouterr().out
