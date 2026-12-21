import json

from job_radar import escritorio as esc
from job_radar.models import Job
from job_radar.novidades import dias_sem_novidade, registrar


def j(u):
    return Job(source="t", title="DevOps", url=u)


def test_registra_so_o_que_e_novo(tmp_path):
    p = tmp_path / "vistas.json"
    assert registrar([j("https://x.com/1"), j("https://x.com/2")], p, "2026-12-18") == 2
    assert registrar([j("https://x.com/1"), j("https://x.com/3")], p, "2026-12-21") == 1
    assert json.loads(p.read_text())["https://x.com/1"] == "2026-12-18"


def test_dias_sem_novidade(tmp_path):
    p = tmp_path / "vistas.json"
    assert dias_sem_novidade(p, "2026-12-21") is None  # nunca coletou
    registrar([j("https://x.com/1")], p, "2026-12-17")
    assert dias_sem_novidade(p, "2026-12-21") == 4
    registrar([j("https://x.com/2")], p, "2026-12-21")
    assert dias_sem_novidade(p, "2026-12-21") == 0


def test_aviso_vira_tarefa_no_escritorio(tmp_path):
    class Http:
        def __init__(self):
            self.chamadas = []

        def __call__(self, m, url, h, data=None):
            self.chamadas.append((m, url, json.loads(data) if data else None))
            if "token" in url:
                return 200, {}, json.dumps({"access_token": "a", "refresh_token": "r2", "user": {"id": "u1"}}).encode()
            return 201, {}, b""

    cfg = tmp_path / "c.json"
    cfg.write_text(json.dumps({"url": "https://abcdefghijklmnop.supabase.co", "key": "k", "refresh_token": "r",
                               "user_id": "u1"}))
    http = Http()
    esc.push_aviso("⚠️ job-radar: 4 dias sem vaga nova", "2026-12-21", path=cfg, http=http)
    m, url, rows = http.chamadas[-1]
    assert "/rest/v1/items" in url and rows[0]["id"] == "jr-aviso-2026-12-21"
    assert rows[0]["data"]["title"].startswith("⚠️") and rows[0]["data"]["area"] == "carreira"
