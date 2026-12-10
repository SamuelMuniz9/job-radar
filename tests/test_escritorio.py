import json
import stat

import pytest

from job_radar import escritorio as esc
from job_radar.models import Job

URL = "https://abcdefghijklmnop.supabase.co"
KEY = "sb_publishable_falso_123"


class FakeHttp:
    def __init__(self, respostas):
        self.respostas = list(respostas)
        self.chamadas = []

    def __call__(self, method, url, headers, data=None):
        self.chamadas.append({"method": method, "url": url, "headers": headers,
                              "data": json.loads(data) if data else None})
        return self.respostas.pop(0)


def tok(refresh="falso_refresh_2", uid="11111111-2222-3333-4444-555555555555"):
    return 200, {}, json.dumps({"access_token": "falso_access", "refresh_token": refresh,
                                "user": {"id": uid}}).encode()


def vaga(score=85, url="https://www.linkedin.com/jobs/view/123/"):
    return Job(source="gmail:linkedin", title="DevOps - Remote Work", company="Acme", url=url, score=score,
               reasons=["remoto: ok (+30)"])


def test_login_guarda_so_refresh_token_com_permissao_600(tmp_path):
    cfg = tmp_path / "cfg" / "supabase.json"
    http = FakeHttp([tok(refresh="falso_refresh_1")])
    esc.login(URL, KEY, "eu@exemplo.com", "falso_senha", path=cfg, http=http)
    c = http.chamadas[0]
    assert c["url"] == f"{URL}/auth/v1/token?grant_type=password"
    assert c["headers"]["apikey"] == KEY
    salvo = json.loads(cfg.read_text())
    assert salvo == {"url": URL, "key": KEY, "refresh_token": "falso_refresh_1",
                     "user_id": "11111111-2222-3333-4444-555555555555"}
    assert "falso_senha" not in cfg.read_text() and "falso_access" not in cfg.read_text()
    assert stat.S_IMODE(cfg.stat().st_mode) == 0o600


def test_login_recusa_chave_secreta_e_url_estranha(tmp_path):
    with pytest.raises(esc.EscritorioError, match="secret"):
        esc.login(URL, "sb_secret_falso", "e", "s", path=tmp_path / "c.json", http=FakeHttp([]))
    with pytest.raises(esc.EscritorioError, match="URL"):
        esc.login("http://evil.example.com", KEY, "e", "s", path=tmp_path / "c.json", http=FakeHttp([]))


def test_login_com_senha_errada_nao_grava_nada(tmp_path):
    cfg = tmp_path / "c.json"
    http = FakeHttp([(400, {}, b'{"error_description":"Invalid login credentials"}')])
    with pytest.raises(esc.EscritorioError, match="Invalid login"):
        esc.login(URL, KEY, "e", "s", path=cfg, http=http)
    assert not cfg.exists()


def test_linhas_de_tarefa_no_formato_do_app():
    rows = esc.task_rows([vaga(85), vaga(40, url="https://x.com/2")], minimo=70, today="2026-12-09",
                         user_id="u1")
    assert len(rows) == 1
    r = rows[0]
    assert r["kind"] == "task" and r["user_id"] == "u1" and r["id"].startswith("jr-") and r["deleted"] is False
    d = r["data"]
    assert d["id"] == r["id"]
    assert d["title"] == "🎯 85 · DevOps - Remote Work · Acme"
    assert d["due"] == "2026-12-09" and d["area"] == "carreira" and d["done"] is False
    assert d["createdAt"] == "2026-12-09" and d["doneAt"] is None and d["top3Date"] is None
    assert "https://www.linkedin.com/jobs/view/123/" in d["note"]


def test_id_estavel_entre_dias():
    a = esc.task_rows([vaga()], 70, "2026-12-09", "u1")[0]["id"]
    b = esc.task_rows([vaga()], 70, "2026-12-10", "u1")[0]["id"]
    assert a == b


def test_push_faz_refresh_salva_token_novo_e_insere_sem_sobrescrever(tmp_path):
    cfg = tmp_path / "c.json"
    cfg.write_text(json.dumps({"url": URL, "key": KEY, "refresh_token": "falso_refresh_1", "user_id": "u1"}))
    http = FakeHttp([tok(refresh="falso_refresh_2", uid="u1"), (201, {}, b"")])
    n = esc.push([vaga()], minimo=70, today="2026-12-09", path=cfg, http=http)
    assert n == 1
    ref, ins = http.chamadas
    assert ref["url"] == f"{URL}/auth/v1/token?grant_type=refresh_token"
    assert ref["data"] == {"refresh_token": "falso_refresh_1"}
    assert json.loads(cfg.read_text())["refresh_token"] == "falso_refresh_2"  # rotação guardada
    assert ins["url"] == f"{URL}/rest/v1/items?on_conflict=user_id,kind,id"
    assert "ignore-duplicates" in ins["headers"]["Prefer"]  # tarefa já existente (feita/editada) não é tocada
    assert ins["headers"]["Authorization"] == "Bearer falso_access"
    assert ins["data"][0]["kind"] == "task"


def test_push_sem_vagas_na_fila_nao_chama_rede(tmp_path):
    cfg = tmp_path / "c.json"
    cfg.write_text(json.dumps({"url": URL, "key": KEY, "refresh_token": "r", "user_id": "u1"}))
    http = FakeHttp([])
    assert esc.push([vaga(10)], 70, "2026-12-09", path=cfg, http=http) == 0
    assert http.chamadas == []


def test_push_sem_credencial_ou_com_erro_avisa(tmp_path):
    with pytest.raises(esc.EscritorioError, match="login"):
        esc.push([vaga()], 70, "2026-12-09", path=tmp_path / "nao.json", http=FakeHttp([]))
    cfg = tmp_path / "c.json"
    cfg.write_text(json.dumps({"url": URL, "key": KEY, "refresh_token": "r", "user_id": "u1"}))
    with pytest.raises(esc.EscritorioError, match="401"):
        esc.push([vaga()], 70, "2026-12-09", path=cfg, http=FakeHttp([tok(), (401, {}, b"{}")]))
