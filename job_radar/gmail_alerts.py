"""Lê alertas de vaga que JÁ chegaram no Gmail (LinkedIn, Indeed…) — exportados pela Central em JSON.

Nunca abre o LinkedIn nem qualquer site: só lê o texto do e-mail. Formato de entrada:
[{"from": "...", "subject": "...", "date": "ISO", "body": "texto puro"}]
"""
import re

from .dedupe import canonical_url
from .models import Job

FONTES = {"linkedin.com": "linkedin", "indeed.com": "indeed", "glassdoor.com": "glassdoor", "gupy.io": "gupy"}
VAGA_URL = re.compile(
    r"https?://[^\s<>\"]*(?:linkedin\.com/(?:comm/)?jobs/view/\d+|indeed\.com/(?:rc/clk|viewjob|pagead/clk)"
    r"|glassdoor\.com[^\s]*/job-listing/|gupy\.io/jobs/\d+)[^\s<>\"]*", re.I)
URL = re.compile(r"https?://\S+")
LIXO = re.compile(
    r"^(-{3,}|view job:?|ver vaga:?|visualizar vaga:?|apply|candidatar|see all jobs|ver todas.*"
    r"|esta empresa est[aá] contratando|candidate-se com curr[ií]culo e perfil|candidatura simplificada"
    r"|this company is (actively )?hiring|easy apply|promovida|promoted|seja um dos primeiros.*|be an early applicant"
    r"|seu alerta de vaga em:.*|your job alert for:.*)$", re.I)


def _fonte(remetente: str) -> str | None:
    r = (remetente or "").lower()
    return next((nome for dom, nome in FONTES.items() if dom in r), None)


def _linhas_antes(linhas: list[str], i: int, n: int = 3) -> list[str]:
    out = []
    for ln in reversed(linhas[:i]):
        s = ln.strip()
        if not s:
            if out:
                break
            continue
        if URL.search(s) or LIXO.match(s):
            if out:
                break
            continue
        out.insert(0, s)
        if len(out) == n:
            break
    return out


def parse_alerts(emails: list[dict]) -> list[Job]:
    jobs: list[Job] = []
    for e in emails or []:
        fonte = _fonte(e.get("from", ""))
        body = e.get("body") or ""
        if not fonte or not body:
            continue
        linhas = body.splitlines()
        for i, ln in enumerate(linhas):
            m = VAGA_URL.search(ln)
            if not m:
                continue
            bloco = _linhas_antes(linhas, i, 3 if fonte == "linkedin" else 4)
            if not bloco:
                continue
            title, company, location, extra = (bloco + ["", "", "", ""])[:4]
            if fonte != "linkedin" and location and not extra:
                # Indeed: título / "empresa - local" / descrição curta
                extra, location = location, ""
            if " - " in company and not location:
                company, location = (x.strip() for x in company.split(" - ", 1))
            jobs.append(Job(source=f"gmail:{fonte}", title=title, company=company, location=location,
                            url=canonical_url(m.group(0)) if fonte == "linkedin" else m.group(0),
                            text=" ".join(x for x in (title, company, location, extra) if x),
                            posted_at=e.get("date", "")))
    return jobs
