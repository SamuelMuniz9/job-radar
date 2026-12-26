import json
from pathlib import Path

from job_radar import cli, reddit_rss

FIX = Path(__file__).parent / "fixtures"
RAIZ = Path(__file__).resolve().parent.parent
CFG = ["--config", str(RAIZ / "config.toml")]


def fake(monkeypatch, respostas):
    chamadas = []

    def http(method, url, headers, data=None):
        chamadas.append(url)
        return respostas.pop(0)

    monkeypatch.setattr(reddit_rss, "urllib_http", http)
    monkeypatch.setattr(reddit_rss.time, "sleep", lambda s: None)
    return chamadas


def test_coletar_grava_vagas_e_arquivo_do_escritorio_fora_do_repo(monkeypatch, tmp_path):
    fake(monkeypatch, [(200, {}, (FIX / "reddit_exemplo.rss").read_bytes())])
    assert cli.main(["coletar", "--fonte", "reddit-rss", "--saida", str(tmp_path), "--hoje", "2026-12-08", *CFG]) == 0
    vagas = json.loads((tmp_path / "vagas_reddit.json").read_text())["vagas"]
    assert len(vagas) == 1 and vagas[0]["score"] >= 70
    esc = json.loads((tmp_path / "vagas_IA.json").read_text())
    assert esc["tarefas"][0]["t"].startswith("🎯 ")
    assert (tmp_path / "2026-12-08.md").exists()


def test_segunda_vez_no_mesmo_dia_nao_le_de_novo(monkeypatch, tmp_path, capsys):
    chamadas = fake(monkeypatch, [(200, {}, (FIX / "reddit_exemplo.rss").read_bytes())])
    args = ["coletar", "--fonte", "reddit-rss", "--saida", str(tmp_path), "--hoje", "2026-12-08", *CFG]
    assert cli.main(args) == 0
    assert cli.main(args) == 0
    assert len(chamadas) == 1
    assert "já" in capsys.readouterr().out.lower()


def test_429_conta_como_leitura_do_dia_e_nao_grava_nada(monkeypatch, tmp_path, capsys):
    chamadas = fake(monkeypatch, [(429, {}, b""), (200, {}, b"")])
    args = ["coletar", "--fonte", "reddit-rss", "--saida", str(tmp_path), "--hoje", "2026-12-08", *CFG]
    assert cli.main(args) == 3
    assert "429" in capsys.readouterr().err
    assert not (tmp_path / "vagas_IA.json").exists()
    assert cli.main(args) == 0  # não insiste no mesmo dia
    assert len(chamadas) == 1


def test_saida_dentro_do_repo_e_recusada(tmp_path, capsys):
    assert cli.main(["coletar", "--fonte", "reddit-rss", "--saida", str(RAIZ / "out"), *CFG]) == 2
    assert "fora do repo" in capsys.readouterr().err


def test_coletar_todas_usa_fontes_publicas_e_avisa_sem_novidade(monkeypatch, tmp_path, capsys):
    from job_radar import fontes
    from job_radar.models import Job
    vaga = Job(source="remotive", title="Junior DevOps Engineer", company="Acme", location="Latin America",
               url="https://remotive.com/remote-jobs/devops/1", text="remote contract AWS Docker Linux Terraform")
    monkeypatch.setattr(fontes, "coletar", lambda cfg, **k: ([vaga], ["remoteok:devops: HTTP 429"]))
    args = ["coletar", "--fonte", "todas", "--saida", str(tmp_path), *CFG]
    assert cli.main(args + ["--hoje", "2026-12-17"]) == 0
    vagas = json.loads((tmp_path / "vagas_fontes.json").read_text())["vagas"]
    assert vagas[0]["source"] == "remotive" and vagas[0]["score"] >= 70
    assert "429" in capsys.readouterr().err
    avisos = []
    monkeypatch.setattr(cli.escritorio, "push_aviso", lambda titulo, hoje, **k: avisos.append(titulo))
    assert cli.main(args + ["--hoje", "2026-12-21"]) == 0  # mesma vaga, nada novo há 4 dias
    assert avisos and "4 dias" in avisos[0]


def test_sem_dns_nao_gasta_a_leitura_do_dia(monkeypatch, tmp_path, capsys):
    monkeypatch.setattr(cli, "_tem_rede", lambda host="": False)
    assert cli.main(["coletar", "--saida", str(tmp_path), "--hoje", "2026-12-26", *CFG]) == 4
    assert not (tmp_path / "ultima_leitura_fontes.txt").exists()
    assert "sem rede" in capsys.readouterr().err
