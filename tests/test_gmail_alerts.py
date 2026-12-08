import json
from pathlib import Path

from job_radar.gmail_alerts import parse_alerts

FIX = Path(__file__).parent / "fixtures"


def carregar():
    return json.loads((FIX / "alertas_exemplo.json").read_text())


def test_extrai_vagas_do_alerta_do_linkedin_sem_abrir_o_site():
    jobs = [j for j in parse_alerts(carregar()) if j.source == "gmail:linkedin"]
    assert [j.title for j in jobs] == ["Junior DevOps Engineer", "Site Reliability Engineer I"]
    assert jobs[0].company == "Acme Cloud"
    assert jobs[0].location == "Brasil (Remoto)"
    assert jobs[0].url == "https://www.linkedin.com/jobs/view/4012345678/"  # sem rastreio


def test_ignora_links_que_nao_sao_vaga():
    urls = [j.url for j in parse_alerts(carregar())]
    assert not any("search" in u or "unsubscribe" in u or "alerts" in u or "loja.com" in u for u in urls)


def test_alerta_do_indeed_vira_vaga_com_texto():
    jobs = [j for j in parse_alerts(carregar()) if j.source == "gmail:indeed"]
    assert len(jobs) == 1
    assert jobs[0].title == "Cloud Engineer Júnior"
    assert "Gama Sistemas" in jobs[0].company
    assert "PJ" in jobs[0].text


def test_email_que_nao_e_alerta_de_vaga_e_ignorado():
    assert all(j.source != "gmail:outro" for j in parse_alerts(carregar()))


def test_entrada_vazia_ou_estranha_nao_quebra():
    assert parse_alerts([]) == []
    assert parse_alerts([{"from": "x"}]) == []


def test_formato_real_ptbr_do_linkedin_ignora_cabecalho_e_avisos():
    body = (FIX / "alerta_linkedin_ptbr.txt").read_text()
    jobs = parse_alerts([{"from": "jobalerts-noreply@linkedin.com", "body": body, "date": "2026-12-07"}])
    assert [(j.title, j.company, j.location) for j in jobs] == [
        ("DevOps Engineer | LATAM", "Empresa Alfa", "Brasil"),
        ("Cloud Engineer Jr", "Empresa Beta", "São Paulo, SP"),
    ]
    assert jobs[1].url == "https://www.linkedin.com/jobs/view/2222222222/"
