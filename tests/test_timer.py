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
    assert "ExecStart=-/x/job-radar/.venv/bin/python -m job_radar coletar --fonte todas" in service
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


def test_timer_roda_vaga_do_dia_depois_da_coleta_mesmo_se_coleta_falhar():
    service, _ = render_units(repo=Path("/x/job-radar"), python=Path("/x/job-radar/.venv/bin/python"))
    linhas = [ln for ln in service.splitlines() if ln.startswith("ExecStart=")]
    assert linhas[0].startswith("ExecStart=-/x/job-radar/.venv/bin/python -m job_radar coletar --fonte todas")
    assert linhas[1] == "ExecStart=/x/job-radar/.venv/bin/python -m job_radar vaga-do-dia"
    assert "EnvironmentFile=-%h/.config/job-radar/env" in service  # caminhos pessoais fora do repo


def test_timer_do_aplicador_acha_o_claude_e_nunca_envia():
    from pathlib import Path

    from job_radar.timer import render_aplicador
    svc, tmr = render_aplicador(Path("/r"), Path("/r/.venv/bin/python"))
    assert "ExecStart=/r/.venv/bin/python -m job_radar aplicador" in svc
    assert "%h/.local/bin" in svc and "nunca envia" in svc
    assert "OnUnitActiveSec=2min" in tmr


def test_servicos_esperam_o_dns_antes_de_rodar():
    from pathlib import Path

    from job_radar.timer import render_aplicador, render_units
    for svc in (render_units(Path("/r"), Path("/p"))[0], render_aplicador(Path("/r"), Path("/p"))[0]):
        pre = next(ln for ln in svc.splitlines() if ln.startswith("ExecStartPre="))
        assert "getent hosts" in pre and "seq 30" in pre
        assert svc.index("ExecStartPre=") < svc.index("ExecStart=/p")
