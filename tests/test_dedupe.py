from job_radar.dedupe import canonical_url, dedupe
from job_radar.models import Job


def test_url_canonica_tira_rastreio():
    assert canonical_url("https://www.linkedin.com/comm/jobs/view/4012345678/?trackingId=abc&refId=x") == \
        "https://www.linkedin.com/jobs/view/4012345678/"
    assert canonical_url("https://br.linkedin.com/jobs/view/4012345678") == "https://www.linkedin.com/jobs/view/4012345678/"
    assert canonical_url("https://Exemplo.com/vaga/1?utm_source=x#top") == "https://exemplo.com/vaga/1"


def test_mesma_vaga_em_duas_fontes_fica_uma_so():
    a = Job(source="gmail:linkedin", title="DevOps Jr", company="Acme",
            url="https://www.linkedin.com/comm/jobs/view/111/?trk=a")
    b = Job(source="gmail:linkedin", title="DevOps Jr", company="Acme", url="https://www.linkedin.com/jobs/view/111")
    c = Job(source="reddit", title="[Hiring] DevOps Jr", company="Beta", url="https://reddit.com/r/devopsjobs/1")
    out = dedupe([a, b, c])
    assert len(out) == 2


def test_sem_url_igual_usa_titulo_e_empresa():
    a = Job(source="gmail:indeed", title="Junior DevOps Engineer", company="ACME Inc", url="https://a.com/1")
    b = Job(source="gmail:linkedin", title="junior devops engineer", company="acme inc", url="https://b.com/2")
    out = dedupe([a, b])
    assert len(out) == 1
    assert "gmail:indeed" in out[0].source and "gmail:linkedin" in out[0].source


def test_ordem_preservada_e_texto_mais_longo_vence():
    a = Job(source="x", title="T", url="https://a.com/1", text="curto")
    b = Job(source="y", title="T", url="https://a.com/1", text="texto bem mais longo")
    out = dedupe([a, b])
    assert out[0].text == "texto bem mais longo"


def test_tag_hiring_no_titulo_nao_impede_juntar():
    a = Job(source="gmail:linkedin", title="DevOps Jr", company="Acme", url="https://a.com/1")
    b = Job(source="reddit", title="[Hiring] DevOps Jr", company="Acme", url="https://reddit.com/x")
    assert len(dedupe([a, b])) == 1
