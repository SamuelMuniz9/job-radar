"""Fontes públicas de vagas, só leitura e sem login (APIs públicas oficiais).

- Remotive  : https://remotive.com/api/remote-jobs?category=<cat>   (crédito "via Remotive" + link deles)
- Remote OK : https://remoteok.com/api?tag=<tag>                    (termos: citar "Remote OK" e linkar a vaga deles)
- Lever     : https://api.lever.co/v0/postings/<empresa>?mode=json  (job board público da empresa)
- Greenhouse: https://boards-api.greenhouse.io/v1/boards/<board>/jobs?content=true
1 leitura por dia, User-Agent identificado, erro numa fonte (429, 404…) não para as outras.
"""
import html
import json
import time
from datetime import UTC, datetime
from urllib.parse import quote

from . import __version__
from .models import Job
from .reddit import urllib_http
from .reddit_rss import _texto

UA = f"linux:job-radar:v{__version__} (leitor pessoal, 1x/dia; github.com/SamuelMuniz9/job-radar)"


class FonteError(RuntimeError):
    pass


def _ms(ms) -> str:
    try:
        return datetime.fromtimestamp(int(ms) / 1000, UTC).isoformat()
    except (TypeError, ValueError):
        return ""


def parse_remotive(d: dict) -> list[Job]:
    if not isinstance(d, dict) or not isinstance(d.get("jobs"), list):
        raise FonteError("remotive: formato inesperado")
    out = []
    for j in d["jobs"]:
        extra = " ".join([j.get("job_type") or "", "remote", " ".join(j.get("tags") or [])])
        out.append(Job(source="remotive", title=j.get("title", ""), company=j.get("company_name", ""),
                       location=j.get("candidate_required_location", ""), url=j.get("url", ""),
                       text=(extra + " " + _texto(j.get("description", "")))[:4000],
                       posted_at=j.get("publication_date", "")))
    return out


def parse_remoteok(d: list) -> list[Job]:
    if not isinstance(d, list):
        raise FonteError("remoteok: formato inesperado")
    out = []
    for j in d:
        if not isinstance(j, dict) or "position" not in j:
            continue  # 1º item é o aviso legal
        extra = "remote " + " ".join(j.get("tags") or [])
        out.append(Job(source="remoteok", title=j.get("position", ""), company=j.get("company", ""),
                       location=j.get("location", ""), url=j.get("url", ""),
                       text=(extra + " " + _texto(j.get("description", "")))[:4000], posted_at=j.get("date", "")))
    return out


def parse_lever(d: list, empresa: str) -> list[Job]:
    if not isinstance(d, list):
        raise FonteError(f"lever:{empresa}: formato inesperado")
    out = []
    for j in d:
        cat = j.get("categories") or {}
        extra = " ".join([j.get("workplaceType") or "", cat.get("commitment") or ""])
        out.append(Job(source=f"lever:{empresa}", title=j.get("text", ""), company=empresa,
                       location=cat.get("location", ""), url=j.get("hostedUrl", ""),
                       text=(extra + " " + (j.get("descriptionPlain") or ""))[:4000],
                       posted_at=_ms(j.get("createdAt"))))
    return out


def parse_greenhouse(d: dict, board: str) -> list[Job]:
    if not isinstance(d, dict) or not isinstance(d.get("jobs"), list):
        raise FonteError(f"greenhouse:{board}: formato inesperado")
    return [Job(source=f"greenhouse:{board}", title=j.get("title", ""), company=board,
                location=(j.get("location") or {}).get("name", ""), url=j.get("absolute_url", ""),
                text=_texto(html.unescape(j.get("content") or ""))[:4000], posted_at=j.get("updated_at", ""))
            for j in d["jobs"]]


def _get(url, http):
    status, _, raw = http("GET", url, {"User-Agent": UA, "Accept": "application/json"})
    if status != 200:
        raise FonteError(f"HTTP {status}")
    try:
        return json.loads(raw)
    except (json.JSONDecodeError, UnicodeDecodeError) as e:
        raise FonteError("resposta não é JSON") from e


def coletar(cfg: dict, http=urllib_http, sleep=time.sleep) -> tuple[list[Job], list[str]]:
    f = cfg.get("fontes", {})
    pausa = f.get("pausa_segundos", 3)
    pedidos = []
    for cat in f.get("remotive", []):
        pedidos.append((f"remotive:{cat}", f"https://remotive.com/api/remote-jobs?category={quote(cat)}",
                        parse_remotive))
    for tag in f.get("remoteok", []):
        pedidos.append((f"remoteok:{tag}", f"https://remoteok.com/api?tag={quote(tag)}", parse_remoteok))
    for emp in f.get("lever", []):
        pedidos.append((f"lever:{emp}", f"https://api.lever.co/v0/postings/{quote(emp)}?mode=json",
                        lambda d, e=emp: parse_lever(d, e)))
    for b in f.get("greenhouse", []):
        pedidos.append((f"greenhouse:{b}", f"https://boards-api.greenhouse.io/v1/boards/{quote(b)}/jobs?content=true",
                        lambda d, b=b: parse_greenhouse(d, b)))
    jobs, erros = [], []
    for i, (nome, url, parse) in enumerate(pedidos):
        if i:
            sleep(pausa)
        try:
            jobs += parse(_get(url, http))
        except FonteError as e:
            erros.append(f"{nome}: {e}")
    return jobs, erros
