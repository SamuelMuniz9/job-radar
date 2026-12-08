import json
from pathlib import Path

from job_radar import cli, reddit

FIX = Path(__file__).parent / "fixtures"
RAIZ = Path(__file__).resolve().parent.parent


def test_reddit_sem_segredos_falha_com_mensagem_clara(monkeypatch, capsys, tmp_path):
    for k in ("REDDIT_CLIENT_ID", "REDDIT_CLIENT_SECRET", "REDDIT_USERNAME"):
        monkeypatch.delenv(k, raising=False)
    assert cli.main(["reddit", "--out", str(tmp_path / "r.json")]) == 2
    assert "GitHub Secrets" in capsys.readouterr().err


def test_reddit_grava_json_e_resumo_do_job(monkeypatch, tmp_path):
    monkeypatch.setenv("REDDIT_CLIENT_ID", "falso_id")
    monkeypatch.setenv("REDDIT_CLIENT_SECRET", "falso_segredo")
    monkeypatch.setenv("REDDIT_USERNAME", "conta_radar")
    resumo = tmp_path / "summary.md"
    monkeypatch.setenv("GITHUB_STEP_SUMMARY", str(resumo))
    listing = (FIX / "reddit_new.json").read_bytes()
    respostas = [(200, {}, b'{"access_token": "falso_token"}'), (200, {}, listing)]
    monkeypatch.setattr(reddit, "urllib_http", lambda *a, **k: respostas.pop(0))
    monkeypatch.setattr(reddit.time, "sleep", lambda s: None)
    out = tmp_path / "r.json"
    assert cli.main(["reddit", "--out", str(out), "--config", str(RAIZ / "config.toml")]) == 0
    dados = json.loads(out.read_text())
    assert len(dados["vagas"]) == 2 and all("score" in v for v in dados["vagas"])
    assert "vagas" in resumo.read_text().lower()


def test_gmail_e_juntar_geram_arquivo_do_escritorio_e_nota(tmp_path):
    g = tmp_path / "g.json"
    assert cli.main(["gmail", "--entrada", str(FIX / "alertas_exemplo.json"), "--out", str(g),
                     "--config", str(RAIZ / "config.toml")]) == 0
    esc, md = tmp_path / "vagas_IA.json", tmp_path / "2026-12-07.md"
    assert cli.main(["juntar", str(g), str(g), "--escritorio", str(esc), "--md", str(md),
                     "--hoje", "2026-12-07", "--config", str(RAIZ / "config.toml")]) == 0
    tarefas = json.loads(esc.read_text())["tarefas"]
    ids = [t["id"] for t in tarefas]
    assert len(ids) == len(set(ids))  # juntou o mesmo arquivo 2× sem duplicar
    assert "# Vagas do dia — 2026-12-07" in md.read_text()


def test_checar_devolve_1_quando_acha_termo(tmp_path, capsys):
    termos = tmp_path / "termos.txt"
    termos.write_text("EmpresaX\n")
    post = tmp_path / "post.md"
    post.write_text("## LinkedIn\nna EmpresaX\n## Instagram\nok\n")
    assert cli.main(["checar", str(post), "--termos", str(termos)]) == 1
    post.write_text("## LinkedIn\nprojeto pessoal\n## Instagram\nok\n")
    assert cli.main(["checar", str(post), "--termos", str(termos)]) == 0


def test_post_brief_grava_rascunho(tmp_path):
    (tmp_path / "Estudos").mkdir()
    (tmp_path / "Carreira").mkdir()
    (tmp_path / "Estudos" / "a.md").write_text("x")
    out = tmp_path / "rascunho.md"
    assert cli.main(["post-brief", "--cofre", str(tmp_path), "--out", str(out), "--hoje", "2026-12-06"]) == 0
    assert "Estudos/a.md" in out.read_text()


def test_juntar_pula_arquivo_que_nao_existe(tmp_path, capsys):
    g = tmp_path / "g.json"
    cli.main(["gmail", "--entrada", str(FIX / "alertas_exemplo.json"), "--out", str(g),
              "--config", str(RAIZ / "config.toml")])
    esc = tmp_path / "e.json"
    assert cli.main(["juntar", str(tmp_path / "nao_existe.json"), str(g), "--escritorio", str(esc),
                     "--config", str(RAIZ / "config.toml")]) == 0
    assert esc.exists()
    assert "não encontrado" in capsys.readouterr().err
