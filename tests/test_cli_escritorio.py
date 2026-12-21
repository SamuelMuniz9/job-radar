from pathlib import Path

from job_radar import cli, escritorio, reddit_rss

FIX = Path(__file__).parent / "fixtures"
RAIZ = Path(__file__).resolve().parent.parent
CFG = ["--config", str(RAIZ / "config.toml")]


def test_login_pede_dados_no_terminal_e_nao_mostra_senha(monkeypatch, tmp_path, capsys):
    monkeypatch.setattr(escritorio, "CONFIG", tmp_path / "s.json")
    entradas = iter(["https://abcdefghijklmnop.supabase.co", "sb_publishable_falso", "eu@exemplo.com"])
    monkeypatch.setattr("builtins.input", lambda prompt="": next(entradas))
    senhas = []
    monkeypatch.setattr(cli.getpass, "getpass", lambda prompt="": senhas.append(prompt) or "falso_senha")
    vistos = {}

    def fake_login(url, key, email, senha, path, http=None):
        vistos.update(url=url, key=key, email=email, senha=senha, path=path)
        return {"user_id": "u1"}

    monkeypatch.setattr(escritorio, "login", fake_login)
    assert cli.main(["login"]) == 0
    assert senhas and vistos["senha"] == "falso_senha" and vistos["path"] == tmp_path / "s.json"
    assert "falso_senha" not in capsys.readouterr().out


def test_coletar_envia_direto_quando_ha_credencial(monkeypatch, tmp_path):
    monkeypatch.setattr(reddit_rss, "urllib_http", lambda *a, **k: (200, {}, (FIX / "reddit_exemplo.rss").read_bytes()))
    monkeypatch.setattr(reddit_rss.time, "sleep", lambda s: None)
    enviados = []
    monkeypatch.setattr(escritorio, "push", lambda jobs, minimo, today, **k: enviados.append(len(jobs)) or 1)
    assert cli.main(["coletar", "--fonte", "reddit-rss", "--saida", str(tmp_path), "--hoje", "2026-12-09", *CFG]) == 0
    assert enviados == [1]
    assert (tmp_path / "vagas_IA.json").exists()  # JSON continua como cópia/plano B


def test_coletar_sem_credencial_cai_no_json_e_loga(monkeypatch, tmp_path, capsys):
    monkeypatch.setattr(reddit_rss, "urllib_http", lambda *a, **k: (200, {}, (FIX / "reddit_exemplo.rss").read_bytes()))
    monkeypatch.setattr(reddit_rss.time, "sleep", lambda s: None)

    def falha(*a, **k):
        raise escritorio.EscritorioError("sem credencial: rode `python -m job_radar login`")

    monkeypatch.setattr(escritorio, "push", falha)
    assert cli.main(["coletar", "--fonte", "reddit-rss", "--saida", str(tmp_path), "--hoje", "2026-12-09", *CFG]) == 0
    assert "sem credencial" in capsys.readouterr().err
    assert (tmp_path / "vagas_IA.json").exists()


def test_importar_json_de_vagas_sobe_direto(monkeypatch, tmp_path):
    g = tmp_path / "g.json"
    cli.main(["gmail", "--entrada", str(FIX / "alertas_exemplo.json"), "--out", str(g), *CFG])
    enviados = []
    monkeypatch.setattr(escritorio, "push", lambda jobs, minimo, today, **k: enviados.append(len(jobs)) or 1)
    assert cli.main(["importar-json", str(g), "--hoje", "2026-12-09", *CFG]) == 0
    assert enviados and enviados[0] >= 1


def test_importar_json_com_erro_de_envio_devolve_1(monkeypatch, tmp_path, capsys):
    g = tmp_path / "g.json"
    cli.main(["gmail", "--entrada", str(FIX / "alertas_exemplo.json"), "--out", str(g), *CFG])

    def falha(*a, **k):
        raise escritorio.EscritorioError("envio recusado: HTTP 401")

    monkeypatch.setattr(escritorio, "push", falha)
    assert cli.main(["importar-json", str(g), *CFG]) == 1
    assert "401" in capsys.readouterr().err
