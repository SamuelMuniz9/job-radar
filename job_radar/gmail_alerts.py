"""Lê alertas de vaga que JÁ chegaram no Gmail (LinkedIn, Indeed…) — exportados pela Central em JSON.

Nunca abre o LinkedIn nem qualquer site: só lê o texto do e-mail. Formato de entrada:
[{"from": "...", "subject": "...", "date": "ISO", "body": "texto puro"}]
"""
import base64
import binascii
import html as _html
import json
import re
from urllib.parse import parse_qs, quote, urlsplit

from .dedupe import canonical_url
from .models import Job

FONTES = {"avisovagas@catho.com.br": "catho", "linkedin.com": "linkedin", "indeed.com": "indeed",
          "glassdoor.com": "glassdoor", "gupy.io": "gupy"}
VAGA_URL = re.compile(
    r"https?://[^\s<>\"]*(?:linkedin\.com/(?:comm/)?jobs/view/\d+|indeed\.com/(?:rc/clk|viewjob|pagead/clk)"
    r"|glassdoor\.com[^\s]*/job-listing/|gupy\.io/jobs/\d+|cts\.indeed\.com/v3/)[^\s<>\"]*", re.I)
VER_VAGA = re.compile(r"^\s*(ver vaga|view job)\s*:", re.I)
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
        if fonte == "catho":
            jobs.extend(_catho(body, e.get("date", "")))
            continue
        linhas = body.splitlines()
        for i, ln in enumerate(linhas):
            m = VAGA_URL.search(ln)
            if not m:
                continue
            if "cts.indeed.com" in m.group(0).lower() and not VER_VAGA.match(ln):
                continue  # "Sim/Não/Talvez", "Editar perfil"… do e-mail de vaga compatível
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


# --- Catho (avisovagas@catho.com.br) ---------------------------------------------------------------
# O texto puro do alerta não traz link por vaga (só cartões "título / empresa | cidade / salário").
# No HTML, cada cartão é um link de rastreio cujo parâmetro `i` é JSON em base64 com o destino em `r`;
# guardamos só o destino /vagas/<slug>/<id>/ (sem query, sem o id do usuário). Nada é acessado na rede.
CATHO_A = re.compile(r'<a\b[^>]*href="([^"]*catho\.com\.br/channel-tracking/[^"]*)"[^>]*>(.*?)</a>', re.I | re.S)
CATHO_VAGA = re.compile(r"^https://www\.catho\.com\.br/vagas/[^/?#]+/\d+/")


def _destino_catho(link: str) -> str | None:
    i = parse_qs(urlsplit(_html.unescape(link)).query).get("i", [""])[0]
    try:
        r = json.loads(base64.b64decode(i + "=" * (-len(i) % 4))).get("r", "")
    except (binascii.Error, ValueError, AttributeError):
        return None
    m = CATHO_VAGA.match(r or "")
    return m.group(0) if m else None


def _job_catho(celulas: list[str], url: str, data: str) -> Job | None:
    cel = [c.strip(" |") for c in celulas if c.strip(" |")]
    if len(cel) < 2 or cel[0].lower().startswith(("salário", "salario")):
        return None
    title, resto = cel[0], cel[1:]
    salario = [c for c in resto if c.lower().startswith(("salário", "salario"))]
    info = [c for c in resto if c not in salario]
    partes = [x.strip() for x in " | ".join(info).split("|") if x.strip()]
    company, location = (partes + ["", ""])[:2]
    url = url or "https://www.catho.com.br/vagas/?q=" + quote(title)
    return Job(source="gmail:catho", title=title, company=company, location=location, url=url,
               text=" ".join(x for x in (title, company, location, *salario) if x), posted_at=data)


def _catho(body: str, data: str) -> list[Job]:
    jobs: list[Job] = []
    if "<a" in body.lower():
        for href, dentro in CATHO_A.findall(body):
            url = _destino_catho(href)
            if not url:
                continue
            texto = _html.unescape(re.sub(r"<[^>]+>", "\n", dentro))
            j = _job_catho([ln for ln in texto.splitlines()], url, data)
            if j:
                jobs.append(j)
        return jobs
    # texto puro (tabelas viram "| célula |"): cada cartão fica entre linhas "| |"
    grupo: list[str] = []
    for ln in body.splitlines() + ["| |"]:
        s = ln.strip()
        if s.startswith("|") and s.endswith("|") and s.strip("| ") and "](" not in s:
            grupo.append(s[1:-1].strip())
            continue
        if len(grupo) >= 2:
            j = _job_catho(grupo, "", data)
            if j:
                jobs.append(j)
        grupo = []
    return jobs
