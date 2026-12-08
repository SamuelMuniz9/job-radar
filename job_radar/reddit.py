"""Reddit: SÓ LEITURA pela API oficial (OAuth "application-only", sem usuário/senha da conta).

- 1 GET por subreddit por execução, pausa entre chamadas e respeito a x-ratelimit-*.
- User-Agent no formato pedido pelo Reddit: <plataforma>:<app>:<versão> (by /u/<usuário>).
- Nunca posta, comenta, vota nem manda mensagem. 429/erro → para (não insiste).
"""
import base64
import json
import time
import urllib.error
import urllib.request
from datetime import UTC, datetime

from . import __version__
from .models import Job

TOKEN_URL = "https://www.reddit.com/api/v1/access_token"
API = "https://oauth.reddit.com"


class RedditError(RuntimeError):
    pass


def user_agent(usuario: str) -> str:
    usuario = (usuario or "").strip().removeprefix("u/").removeprefix("/u/")
    if not usuario:
        raise RedditError("REDDIT_USERNAME vazio: o Reddit exige o usuário no User-Agent")
    return f"linux:job-radar:v{__version__} (by /u/{usuario})"


def urllib_http(method, url, headers, data=None):
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return r.status, {k.lower(): v for k, v in r.headers.items()}, r.read()
    except urllib.error.HTTPError as e:
        return e.code, {k.lower(): v for k, v in (e.headers or {}).items()}, e.read()


def _check(status, body, onde):
    if status != 200:
        raise RedditError(f"{onde}: HTTP {status} — parando sem insistir")
    return json.loads(body)


def get_token(client_id: str, secret: str, ua: str, http=urllib_http) -> str:
    cred = base64.b64encode(f"{client_id}:{secret}".encode()).decode()
    headers = {"User-Agent": ua, "Authorization": f"Basic {cred}",
               "Content-Type": "application/x-www-form-urlencoded"}
    status, _, body = http("POST", TOKEN_URL, headers, b"grant_type=client_credentials")
    tok = _check(status, body, "token").get("access_token")
    if not tok:
        raise RedditError("token: resposta sem access_token")
    return tok


def _is_hiring(d: dict) -> bool:
    title = (d.get("title") or "").lower()
    flair = (d.get("link_flair_text") or "").lower()
    if "[for hire]" in title or "for hire" in flair:
        return False
    return "[hiring]" in title or flair == "hiring"


def parse_listing(listing: dict) -> list[Job]:
    jobs = []
    for ch in listing.get("data", {}).get("children", []):
        d = ch.get("data", {})
        if ch.get("kind") != "t3" or not _is_hiring(d):
            continue
        quando = datetime.fromtimestamp(d.get("created_utc", 0), UTC).isoformat()
        jobs.append(Job(source="reddit", title=d.get("title", "").strip(),
                        url="https://www.reddit.com" + d.get("permalink", ""),
                        text=(d.get("selftext") or "")[:4000], posted_at=quando))
    return jobs


def fetch_new(subreddits, token, ua, limit=50, pause=2, http=urllib_http, sleep=time.sleep) -> list[Job]:
    headers = {"User-Agent": ua, "Authorization": f"bearer {token}"}
    jobs: list[Job] = []
    espera = pause
    for i, sub in enumerate(subreddits):
        if i:
            sleep(espera)
        status, h, body = http("GET", f"{API}/r/{sub}/new?limit={int(limit)}&raw_json=1", headers)
        jobs += parse_listing(_check(status, body, f"r/{sub}"))
        espera = pause
        try:
            if float(h.get("x-ratelimit-remaining", 99)) < 2:
                espera = max(pause, int(float(h.get("x-ratelimit-reset", 60))))
        except ValueError:
            pass
    return jobs
