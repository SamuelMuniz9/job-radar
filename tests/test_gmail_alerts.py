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


# --- Indeed "vaga compatível" (match.indeed.com) e Catho (avisovagas) -----------------------------
import base64  # noqa: E402

INDEED_MATCH = {
    "from": "donotreply@match.indeed.com", "date": "2026-12-20T19:58:48Z",
    "subject": "Analista DevOps Jr na empresa Exemplo Nuvem LTDA",
    "body": "Olá, FULANO.\n\nParece que o seu histórico é compatível com esta vaga.\n\n"
            "Analista DevOps Jr\nExemplo Nuvem LTDA\nRemoto\nSalário: R$ 5.000 por mês\n\n"
            "Ver vaga: https://cts.indeed.com/v3/AAAvaga/BBB\n\n"
            "Quer receber mais vagas como esta?\nNão: https://cts.indeed.com/v3/nao/x\n"
            "Talvez: https://cts.indeed.com/v3/talvez/x\nSim: https://cts.indeed.com/v3/sim/x\n\n"
            "Mantenha seu perfil do Indeed atualizado\nEditar perfil: https://cts.indeed.com/v3/perfil/x\n",
}


def test_indeed_vaga_compativel_pega_so_o_link_ver_vaga():
    jobs = parse_alerts([INDEED_MATCH])
    assert len(jobs) == 1
    j = jobs[0]
    assert (j.source, j.title, j.company, j.location) == ("gmail:indeed", "Analista DevOps Jr",
                                                          "Exemplo Nuvem LTDA", "Remoto")
    assert j.url == "https://cts.indeed.com/v3/AAAvaga/BBB"
    assert "5.000" in j.text


def _rastreio_catho(destino: str) -> str:
    carga = json.dumps({"c": "jobalerts", "u": "123", "r": destino}).encode()
    return "https://www.catho.com.br/channel-tracking/v1/email/clicked?i=" + base64.b64encode(carga).decode()


CATHO_TEXTO = {
    "from": "Vagas de Emprego na Catho <avisovagas@catho.com.br>", "date": "2026-12-20T11:35:11Z",
    "subject": "Saia na frente: 2 novas vagas",
    "body": "| |\n| [Ver todos os resultados deste aviso](https://www.catho.com.br/x) |\n\n"
            "| |\n| Analista de Infraestrutura Júnior |\n| ACME TI | São Paulo |\n"
            "| Salário: De R$ 4.001,00 a R$ 5.000,00 |\n\n| |\n\n"
            "| |\n| Analista DevOps Júnior |\n| NUVEM SA | Home Office |\n| Salário: A combinar |\n\n"
            "| |\n| [ver todas as vagas](https://www.catho.com.br/y) |\n",
}


def test_catho_texto_le_cartoes_sem_link_e_usa_busca_publica():
    jobs = parse_alerts([CATHO_TEXTO])
    assert [(j.title, j.company, j.location) for j in jobs] == [
        ("Analista de Infraestrutura Júnior", "ACME TI", "São Paulo"),
        ("Analista DevOps Júnior", "NUVEM SA", "Home Office")]
    assert all(j.source == "gmail:catho" for j in jobs)
    assert jobs[1].url.startswith("https://www.catho.com.br/vagas/?q=")
    assert "4.001" in jobs[0].text


def test_catho_html_usa_link_da_vaga_sem_rastreio_nem_id_do_usuario():
    vaga = "https://www.catho.com.br/vagas/analista-devops-junior/39727102/?imgid=1&utm_source=b2c"
    html = (f'<a href="{_rastreio_catho("https://www.catho.com.br/vagas/?q=devops")}">Ver todos</a>'
            f'<a href="{_rastreio_catho(vaga)}"><table><tr><td><span>Analista DevOps Júnior</span>'
            '<tr><td>NUVEM SA\n| Home Office<tr><td><span>Salário: A combinar</span></table></a>')
    jobs = parse_alerts([{**CATHO_TEXTO, "body": html}])
    assert len(jobs) == 1
    assert jobs[0].title == "Analista DevOps Júnior"
    assert jobs[0].company == "NUVEM SA" and jobs[0].location == "Home Office"
    assert jobs[0].url == "https://www.catho.com.br/vagas/analista-devops-junior/39727102/"


def test_catho_marketing_e_ignorado():
    promo = {**CATHO_TEXTO, "from": "Catho <marketing@catho.com.br>"}
    assert parse_alerts([promo]) == []
