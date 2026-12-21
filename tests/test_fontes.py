import json

import pytest

from job_radar import fontes

REMOTIVE = {"jobs": [
    {"url": "https://remotive.com/remote-jobs/devops/junior-devops-1", "title": "Junior DevOps Engineer",
     "company_name": "Acme", "job_type": "contract", "publication_date": "2026-12-20T10:00:00",
     "candidate_required_location": "Latin America (LATAM)", "description": "<p>AWS, <b>Docker</b>, Linux</p>",
     "tags": ["aws", "docker"]}]}
REMOTEOK = [
    {"last_updated": 1, "legal": "API Terms of Service: Please link back"},
    {"id": "1", "date": "2026-12-20T14:20:08+00:00", "company": "Beta", "position": "Cloud Engineer",
     "tags": ["devops", "aws"], "description": "<p>Terraform and Kubernetes</p>", "location": "Worldwide",
     "url": "https://remoteOK.com/remote-jobs/remote-cloud-engineer-beta-1"}]
LEVER = [
    {"text": "DevOps Engineer - Remote, Latin America", "categories": {"location": "Escuintla, Guatemala",
     "commitment": "Full-Time"}, "workplaceType": "remote", "descriptionPlain": "AWS, Terraform",
     "hostedUrl": "https://jobs.lever.co/acme/abc", "createdAt": 1797776408000}]
GREENHOUSE = {"jobs": [{"title": "Site Reliability Engineer", "location": {"name": "Remote - Brazil"},
                        "absolute_url": "https://job-boards.greenhouse.io/acme/jobs/1",
                        "content": "&lt;p&gt;Linux and AWS&lt;/p&gt;", "updated_at": "2026-12-19T10:00:00-05:00"}]}


def test_remotive():
    j = fontes.parse_remotive(REMOTIVE)[0]
    assert (j.source, j.title, j.company) == ("remotive", "Junior DevOps Engineer", "Acme")
    assert j.location == "Latin America (LATAM)" and "contract" in j.text and "<" not in j.text
    assert j.posted_at.startswith("2026-12-20")


def test_remoteok_pula_o_aviso_legal_e_mantem_o_link_deles():
    jobs = fontes.parse_remoteok(REMOTEOK)
    assert len(jobs) == 1 and jobs[0].source == "remoteok"
    assert jobs[0].url.startswith("https://remoteOK.com/")  # termos: link de volta para o Remote OK
    assert "Terraform" in jobs[0].text and "remote" in jobs[0].text.lower()


def test_lever_marca_remoto_pelo_workplace_type():
    j = fontes.parse_lever(LEVER, "acme")[0]
    assert j.source == "lever:acme" and j.company == "acme" and "remote" in j.text.lower()
    assert j.url == "https://jobs.lever.co/acme/abc" and j.posted_at.startswith("2026-12-20")


def test_greenhouse_desescapa_conteudo():
    j = fontes.parse_greenhouse(GREENHOUSE, "acme")[0]
    assert j.source == "greenhouse:acme" and "Linux and AWS" in j.text and "<" not in j.text
    assert j.location == "Remote - Brazil"


class FakeHttp:
    def __init__(self, mapa):
        self.mapa, self.urls = mapa, []

    def __call__(self, method, url, headers, data=None):
        self.urls.append((url, headers.get("User-Agent", "")))
        for chave, resp in self.mapa.items():
            if chave in url:
                return resp
        return 404, {}, b"{}"


def test_coleta_todas_sem_login_e_erro_de_uma_nao_para_as_outras():
    cfg = {"fontes": {"remotive": ["devops"], "remoteok": ["devops"], "lever": ["acme"], "greenhouse": ["acme"],
                      "pausa_segundos": 0}}
    http = FakeHttp({"remotive.com": (200, {}, json.dumps(REMOTIVE).encode()),
                     "remoteok.com": (429, {}, b""),
                     "api.lever.co": (200, {}, json.dumps(LEVER).encode()),
                     "greenhouse.io": (200, {}, json.dumps(GREENHOUSE).encode())})
    jobs, erros = fontes.coletar(cfg, http=http, sleep=lambda s: None)
    assert {j.source for j in jobs} == {"remotive", "lever:acme", "greenhouse:acme"}
    assert any("remoteok" in e and "429" in e for e in erros)
    assert all("job-radar" in ua for _, ua in http.urls)
    assert all("Authorization" not in str(u) for u in http.urls)


def test_fonte_desligada_nao_e_chamada():
    http = FakeHttp({})
    jobs, erros = fontes.coletar({"fontes": {"remotive": [], "pausa_segundos": 0}}, http=http, sleep=lambda s: None)
    assert jobs == [] and http.urls == []


@pytest.mark.parametrize("raw", [b"nao json", b"{\"x\": 1}"])
def test_resposta_estranha_vira_erro_da_fonte(raw):
    http = FakeHttp({"remotive.com": (200, {}, raw)})
    jobs, erros = fontes.coletar({"fontes": {"remotive": ["devops"], "pausa_segundos": 0}}, http=http,
                                 sleep=lambda s: None)
    assert jobs == [] and erros
