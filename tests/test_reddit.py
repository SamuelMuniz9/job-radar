import json
from pathlib import Path

import pytest

from job_radar import reddit

FIX = Path(__file__).parent / "fixtures"


class FakeHttp:
    """Grava as chamadas; devolve respostas pré-programadas. Nenhuma rede de verdade nos testes."""

    def __init__(self, respostas):
        self.respostas = list(respostas)
        self.chamadas = []

    def __call__(self, method, url, headers, data=None):
        self.chamadas.append({"method": method, "url": url, "headers": headers, "data": data})
        return self.respostas.pop(0)


def ok(body, headers=None):
    return 200, headers or {}, json.dumps(body).encode()


def test_user_agent_no_formato_pedido_pelo_reddit():
    ua = reddit.user_agent("conta_radar")
    assert ua.startswith("linux:job-radar:")
    assert ua.endswith("(by /u/conta_radar)")


def test_user_agent_sem_usuario_falha():
    with pytest.raises(reddit.RedditError):
        reddit.user_agent("")


def test_parse_so_pega_hiring_e_ignora_for_hire():
    jobs = reddit.parse_listing(json.loads((FIX / "reddit_new.json").read_text()))
    titulos = [j.title for j in jobs]
    assert len(jobs) == 2
    assert all("[For Hire]" not in t for t in titulos)
    assert jobs[0].url == "https://www.reddit.com/r/devopsjobs/comments/a1/hiring_junior/"
    assert jobs[0].source == "reddit"
    assert "Terraform" in jobs[0].text
    assert jobs[0].posted_at.startswith("2025-12-06")


def test_token_e_somente_leitura_sem_senha_da_conta():
    http = FakeHttp([ok({"access_token": "falso_token", "token_type": "bearer", "expires_in": 3600, "scope": "*"})])
    tok = reddit.get_token("falso_id", "falso_segredo", "ua", http=http)
    assert tok == "falso_token"
    c = http.chamadas[0]
    assert c["method"] == "POST" and c["url"] == "https://www.reddit.com/api/v1/access_token"
    assert c["data"] == b"grant_type=client_credentials"  # sem usuário/senha da conta
    assert c["headers"]["User-Agent"] == "ua"
    assert c["headers"]["Authorization"].startswith("Basic ")


def test_busca_usa_oauth_e_um_get_por_subreddit():
    listing = json.loads((FIX / "reddit_new.json").read_text())
    http = FakeHttp([ok(listing), ok(listing)])
    dormiu = []
    jobs = reddit.fetch_new(["devopsjobs", "outro"], "falso_token", "ua", limit=50, pause=2,
                            http=http, sleep=dormiu.append)
    assert [c["method"] for c in http.chamadas] == ["GET", "GET"]
    assert http.chamadas[0]["url"] == "https://oauth.reddit.com/r/devopsjobs/new?limit=50&raw_json=1"
    assert http.chamadas[0]["headers"]["Authorization"] == "bearer falso_token"
    assert dormiu == [2]  # pausa entre chamadas
    assert len(jobs) == 4


def test_respeita_limite_informado_pela_api():
    listing = json.loads((FIX / "reddit_new.json").read_text())
    http = FakeHttp([ok(listing, {"x-ratelimit-remaining": "1", "x-ratelimit-reset": "42"}), ok(listing)])
    dormiu = []
    reddit.fetch_new(["a", "b"], "t", "ua", pause=2, http=http, sleep=dormiu.append)
    assert dormiu == [42]


def test_429_para_sem_insistir():
    http = FakeHttp([(429, {}, b"{}")])
    with pytest.raises(reddit.RedditError, match="429"):
        reddit.fetch_new(["a", "b"], "t", "ua", http=http, sleep=lambda s: None)
    assert len(http.chamadas) == 1
