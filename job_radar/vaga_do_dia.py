"""Vaga do dia (aprovada em 16/12/2026): escolhe 1 vaga por dia e prepara o kit (carta + respostas).

O robô só prepara. Quem revisa e clica em enviar no site da vaga é a pessoa — sempre.
A carta só afirma o que está no CV; o que está em "aprendendo" aparece como aprendendo.
"""
import json
import re
import sys
from pathlib import Path

from .dedupe import canonical_url
from .forbidden import check_text, load_terms
from .models import Job

# vocabulário curto e honesto: nome exibido → padrão
HABILIDADES = {
    "PHP": r"\bphp\b", "Java": r"\bjava\b", "Spring Boot": r"spring\s*boot", "SQL": r"\bsql\b",
    "PostgreSQL": r"postgres", "REST APIs": r"\brest\b", "Python": r"\bpython\b", "Linux": r"\blinux\b",
    "AWS": r"\baws\b", "GitHub Actions": r"github\s*actions", "Bash": r"\bbash\b|shell script",
    "Docker": r"\bdocker\b", "Terraform": r"\bterraform\b", "Kubernetes": r"\bkubernetes\b|\bk8s\b",
    "CI/CD": r"ci\s*/\s*cd",
}
APRENDENDO = re.compile(r"learning|aprendendo", re.I)
EN = {"the", "and", "with", "we", "are", "you", "for", "looking", "our", "will", "skills", "experience"}
PT = {"para", "com", "de", "que", "uma", "pessoa", "buscamos", "você", "vaga", "atuar", "experiência", "as"}
REGISTRO = "oferecidas.json"


def escolher(jobs: list[Job], oferecidas: set[str], minimo: int) -> Job | None:
    vistos = {canonical_url(u) for u in oferecidas}
    candidatas = [j for j in jobs if (j.score or 0) >= minimo and canonical_url(j.url) not in vistos]
    return max(candidatas, key=lambda j: (j.score or 0, j.posted_at or ""), default=None)


def cv_skills(cv: str) -> tuple[set[str], set[str]]:
    tem, aprendendo = set(), set()
    for linha in cv.splitlines():
        alvo = aprendendo if APRENDENDO.search(linha) else tem
        for nome, pad in HABILIDADES.items():
            if re.search(pad, linha, re.I):
                alvo.add(nome)
    return tem - aprendendo, aprendendo - tem


def idioma(texto: str) -> str:
    palavras = re.findall(r"[a-zà-ú]+", texto.lower())
    en = sum(w in EN for w in palavras)
    pt = sum(w in PT for w in palavras)
    return "pt" if pt > en else "en"


def _pedidas(texto: str) -> list[str]:
    return [n for n, p in HABILIDADES.items() if re.search(p, texto, re.I)]


def kit(job: Job, cv: str) -> dict:
    tem, aprendendo = cv_skills(cv)
    pedidas = _pedidas(f"{job.title} {job.text}")
    ok = [s for s in pedidas if s in tem][:4] or sorted(tem)[:3]
    estudo = [s for s in pedidas if s in aprendendo][:3]
    lang = idioma(job.text or job.title)
    vaga = " · ".join(x for x in (job.title, job.company) if x)
    if lang == "en":
        carta = (f"Hi! I'm applying for {vaga}. I'm a developer from Brazil (UTC-3) with hands-on experience in "
                 f"{', '.join(ok)}. I ship with automated tests and CI/CD, and I also support Linux servers and "
                 "networks, so I care about how code runs in production.")
        if estudo:
            carta += f" I'm currently learning {', '.join(estudo)} in hands-on labs."
        carta += " I'm available for full-time remote work as a contractor. Thank you for your time!"
        respostas = [
            f"Why you? I already work with {', '.join(ok[:3])} and I automate with tests and CI.",
            f"Experience with the stack: {', '.join(ok)} in real projects (see GitHub).",
            "Availability: full-time remote, UTC-3, contractor (PJ).",
        ]
    else:
        carta = (f"Olá! Quero me candidatar à vaga {vaga}. Sou desenvolvedor no Brasil, com experiência prática em "
                 f"{', '.join(ok)}. Entrego com testes automatizados e CI/CD e dou suporte a servidores Linux e "
                 "redes.")
        if estudo:
            carta += f" Estou aprendendo {', '.join(estudo)} em laboratórios práticos."
        carta += " Disponível para trabalho remoto integral como PJ. Obrigado pela atenção!"
        respostas = [
            f"Por que você? Já trabalho com {', '.join(ok[:3])} e automatizo com testes e CI.",
            f"Experiência com a stack: {', '.join(ok)} em projetos reais (ver GitHub).",
            "Disponibilidade: remoto integral, fuso UTC-3, PJ.",
        ]
    return {"carta": carta, "respostas": respostas, "idioma": lang, "pedidas": pedidas, "ok": ok, "estudo": estudo}


def _markdown(job: Job, k: dict, hoje: str) -> str:
    linhas = [f"# ⭐ Vaga do dia — {hoje}", "", f"**{job.title}** · {job.company or '—'} · nota {job.score}",
              f"🔗 {canonical_url(job.url)}", "", "## Carta", k["carta"], "", "## Respostas prontas"]
    linhas += [f"- {r}" for r in k["respostas"]]
    linhas += ["", f"Pedido na vaga: {', '.join(k['pedidas']) or '—'}", "",
               "> Você revisa e envia no site da vaga. O robô nunca envia."]
    return "\n".join(linhas) + "\n"


def main_vaga_do_dia(entradas: list[str], cv: str, saida: str, hoje: str, minimo: int,
                     termos: str | None = None) -> int:
    jobs: list[Job] = []
    for arq in entradas:
        p = Path(arq).expanduser()
        if not p.exists():
            continue
        dados = json.loads(p.read_text())
        if "vagas" not in dados:  # ex.: vagas_IA.json (tarefas do Escritório) — não tem texto nem nota detalhada
            print(f"aviso: {p} sem lista de vagas (use vagas_*.json); ignorado", file=sys.stderr)
            continue
        jobs += [Job.from_dict(d) for d in dados["vagas"]]
    out = Path(saida).expanduser()
    out.mkdir(parents=True, exist_ok=True)
    if (out / f"{hoje}_vaga-do-dia.md").exists():  # 1 por dia: rodar de novo não troca a vaga
        print(f"vaga do dia de {hoje} já preparada; nada a fazer")
        return 0
    reg = out / REGISTRO
    oferecidas = set(json.loads(reg.read_text())) if reg.exists() else set()
    job = escolher(jobs, oferecidas, minimo)
    if job is None:
        print("hoje sem vaga boa (nenhuma ≥ mínimo ainda não oferecida)")
        return 0
    k = kit(job, Path(cv).expanduser().read_text(encoding="utf-8"))
    md = _markdown(job, k, hoje)
    hits = check_text(md, load_terms(termos))
    if hits:
        for h in hits:
            print("✗ trava de privacidade:", h)
        return 1
    (out / f"{hoje}_vaga-do-dia.md").write_text(md, encoding="utf-8")
    reg.write_text(json.dumps(sorted(oferecidas | {canonical_url(job.url)})), encoding="utf-8")
    print(f"⭐ {job.title} ({job.score}) → {out / f'{hoje}_vaga-do-dia.md'}")
    return 0
