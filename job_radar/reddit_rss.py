"""Reddit por RSS público, rodando no PC (sem app, sem login, sem cookie).

- 1 leitura por dia (arquivo de estado), 1 GET por subreddit, pausa entre eles.
- User-Agent descritivo. 429/403/404 ou feed "Not Found" → para na hora, sem insistir.
- Só lê. Nunca posta, comenta, vota nem manda mensagem.
"""
import html
import re
import time
import xml.etree.ElementTree as ET
from pathlib import Path

from . import __version__
from .models import Job
from .reddit import _is_hiring, urllib_http

BASE = "https://www.reddit.com"
UA = f"linux:job-radar:v{__version__} (leitor RSS pessoal, 1x/dia; github.com/SamuelMuniz9/job-radar)"
NS = {"a": "http://www.w3.org/2005/Atom"}


class RssError(RuntimeError):
    pass


def _texto(html_str: str) -> str:
    s = re.sub(r"<!--.*?-->", " ", html_str or "", flags=re.S)
    s = html.unescape(re.sub(r"<[^>]+>", " ", s))
    return re.sub(r"\s+", " ", s).strip()


def parse_feed(body: bytes) -> list[Job]:
    cabeca = body[:2000].upper()
    if b"<!DOCTYPE" in cabeca or b"<!ENTITY" in cabeca:
        raise RssError("feed com DOCTYPE/ENTITY recusado")
    try:
        raiz = ET.fromstring(body)
    except ET.ParseError as e:
        raise RssError(f"feed inválido: {e}") from e
    if raiz.findtext("a:title", "", NS).strip().lower() == "not found":
        raise RssError("feed 'Not Found' (bloqueio ou subreddit inexistente) — parando")
    jobs = []
    for e in raiz.findall("a:entry", NS):
        title = (e.findtext("a:title", "", NS) or "").strip()
        if not _is_hiring({"title": title}):
            continue
        link = e.find("a:link", NS)
        jobs.append(Job(source="reddit", title=title, url=link.get("href", "") if link is not None else "",
                        text=_texto(e.findtext("a:content", "", NS))[:4000],
                        posted_at=e.findtext("a:published", "", NS) or e.findtext("a:updated", "", NS)))
    return jobs


def fetch(subreddits, pause=5, http=urllib_http, sleep=time.sleep) -> list[Job]:
    headers = {"User-Agent": UA, "Accept": "application/atom+xml"}
    jobs: list[Job] = []
    for i, sub in enumerate(subreddits):
        if i:
            sleep(pause)
        status, _, body = http("GET", f"{BASE}/r/{sub}/new/.rss", headers)
        if status != 200:
            raise RssError(f"r/{sub}: HTTP {status} — parando sem insistir (tenta amanhã)")
        jobs += parse_feed(body)
    return jobs


def pode_ler_hoje(estado: Path, hoje: str) -> bool:
    estado = Path(estado)
    return not (estado.exists() and estado.read_text().strip() == hoje)


def marcar_leitura(estado: Path, hoje: str) -> None:
    estado = Path(estado)
    estado.parent.mkdir(parents=True, exist_ok=True)
    estado.write_text(hoje + "\n")
