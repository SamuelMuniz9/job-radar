from pathlib import Path

import pytest

from job_radar import reddit_rss

FIX = Path(__file__).parent / "fixtures"
FEED = (FIX / "reddit_exemplo.rss").read_bytes()


class FakeHttp:
    def __init__(self, respostas):
        self.respostas = list(respostas)
        self.chamadas = []

    def __call__(self, method, url, headers, data=None):
        self.chamadas.append({"method": method, "url": url, "headers": headers})
        return self.respostas.pop(0)


def test_parse_pega_so_hiring_e_limpa_html():
    jobs = reddit_rss.parse_feed(FEED)
    assert [j.title for j in jobs] == ["[Hiring] Junior DevOps Engineer | Remote (Worldwide) | Contract"]
    j = jobs[0]
    assert j.source == "reddit"
    assert j.url == "https://www.reddit.com/r/devopsjobs/comments/a1/hiring_junior/"
    assert "Terraform" in j.text and "<" not in j.text and "SC_OFF" not in j.text
    assert j.posted_at.startswith("2026-12-07")


def test_recusa_xml_com_doctype_ou_entidade():
    with pytest.raises(reddit_rss.RssError):
        reddit_rss.parse_feed(b'<?xml version="1.0"?><!DOCTYPE x [<!ENTITY a "b">]><feed/>')


def test_um_get_sem_login_com_user_agent_descritivo():
    http = FakeHttp([(200, {}, FEED)])
    jobs = reddit_rss.fetch(["devopsjobs"], http=http, sleep=lambda s: None)
    c = http.chamadas[0]
    assert c["method"] == "GET" and c["url"] == "https://www.reddit.com/r/devopsjobs/new/.rss"
    assert "Authorization" not in c["headers"] and "Cookie" not in c["headers"]
    assert c["headers"]["User-Agent"].startswith("linux:job-radar:") and "RSS" in c["headers"]["User-Agent"]
    assert len(jobs) == 1


def test_pausa_entre_subreddits():
    http = FakeHttp([(200, {}, FEED), (200, {}, FEED)])
    dormiu = []
    reddit_rss.fetch(["a", "b"], pause=5, http=http, sleep=dormiu.append)
    assert dormiu == [5]


@pytest.mark.parametrize("status", [429, 403, 404])
def test_bloqueio_para_sem_insistir(status):
    http = FakeHttp([(status, {}, b"")])
    with pytest.raises(reddit_rss.RssError, match=str(status)):
        reddit_rss.fetch(["a", "b"], http=http, sleep=lambda s: None)
    assert len(http.chamadas) == 1


def test_feed_not_found_disfarcado_de_200_tambem_para():
    vazio = b'<?xml version="1.0"?><feed xmlns="http://www.w3.org/2005/Atom"><title>Not Found</title></feed>'
    with pytest.raises(reddit_rss.RssError, match="Not Found"):
        reddit_rss.fetch(["a"], http=FakeHttp([(200, {}, vazio)]), sleep=lambda s: None)


def test_uma_leitura_por_dia(tmp_path):
    estado = tmp_path / "ultima_leitura.txt"
    assert reddit_rss.pode_ler_hoje(estado, "2026-12-08")
    reddit_rss.marcar_leitura(estado, "2026-12-08")
    assert not reddit_rss.pode_ler_hoje(estado, "2026-12-08")
    assert reddit_rss.pode_ler_hoje(estado, "2026-12-09")
