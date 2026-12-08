"""Linha de comando. Nenhum comando aplica, publica ou envia nada a site algum."""
import argparse
import json
import os
import sys
from datetime import date
from pathlib import Path

from . import reddit
from .config import load_config
from .dedupe import dedupe
from .export import to_escritorio, to_markdown
from .forbidden import load_terms
from .gmail_alerts import parse_alerts
from .models import Job
from .posts import post_brief, validate_post
from .score import score


def _pontuar(jobs: list[Job], cfg: dict) -> list[Job]:
    for j in jobs:
        j.score, j.reasons = score(j, cfg)
    return jobs


def _gravar(path, obj) -> None:
    p = Path(path).expanduser()
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(obj if isinstance(obj, str) else json.dumps(obj, ensure_ascii=False, indent=2), encoding="utf-8")


def _vagas_json(jobs: list[Job]) -> dict:
    return {"vagas": [j.to_dict() for j in jobs]}


def cmd_reddit(a, cfg) -> int:
    cid, sec, user = (os.environ.get(k, "") for k in ("REDDIT_CLIENT_ID", "REDDIT_CLIENT_SECRET", "REDDIT_USERNAME"))
    if not (cid and sec and user):
        print("Faltam REDDIT_CLIENT_ID / REDDIT_CLIENT_SECRET / REDDIT_USERNAME — cadastre em "
              "GitHub Secrets (nunca no código nem no chat).", file=sys.stderr)
        return 2
    rc = cfg["reddit"]
    ua = reddit.user_agent(user)
    tok = reddit.get_token(cid, sec, ua, http=reddit.urllib_http)
    jobs = reddit.fetch_new(rc["subreddits"], tok, ua, rc["limite"], rc["pausa_segundos"],
                            http=reddit.urllib_http, sleep=reddit.time.sleep)
    jobs = _pontuar(dedupe(jobs), cfg)
    _gravar(a.out, _vagas_json(jobs))
    passou = sum(1 for j in jobs if j.score >= cfg["nota"]["minimo"])
    resumo = os.environ.get("GITHUB_STEP_SUMMARY")
    if resumo:
        with open(resumo, "a", encoding="utf-8") as f:
            f.write(f"### job-radar\n- Vagas [Hiring] lidas: **{len(jobs)}**\n"
                    f"- Nota ≥ {cfg['nota']['minimo']}: **{passou}**\n- Nada foi enviado a site nenhum.\n")
    print(f"{len(jobs)} vagas, {passou} na fila → {a.out}")
    return 0


def cmd_gmail(a, cfg) -> int:
    emails = json.loads(Path(a.entrada).expanduser().read_text(encoding="utf-8"))
    jobs = _pontuar(dedupe(parse_alerts(emails)), cfg)
    _gravar(a.out, _vagas_json(jobs))
    print(f"{len(jobs)} vagas dos alertas → {a.out}")
    return 0


def cmd_juntar(a, cfg) -> int:
    jobs: list[Job] = []
    for arq in a.entradas:
        jobs += [Job.from_dict(d) for d in json.loads(Path(arq).expanduser().read_text())["vagas"]]
    jobs = _pontuar(dedupe(jobs), cfg)
    hoje, minimo = a.hoje or date.today().isoformat(), cfg["nota"]["minimo"]
    if a.escritorio:
        _gravar(a.escritorio, to_escritorio(jobs, minimo, hoje))
    if a.md:
        _gravar(a.md, to_markdown(jobs, minimo, hoje))
    print(f"{len(jobs)} vagas únicas, {sum(j.score >= minimo for j in jobs)} na fila")
    return 0


def cmd_checar(a, cfg) -> int:
    termos = load_terms(a.termos or os.environ.get("JOB_RADAR_TERMOS"))
    erros = validate_post(Path(a.arquivo).expanduser().read_text(encoding="utf-8"), termos)
    for e in erros:
        print("✗", e)
    if not erros:
        print("✓ pode aprovar (nenhum termo proibido, limites ok)")
    return 1 if erros else 0


def cmd_post_brief(a, cfg) -> int:
    _gravar(a.out, post_brief(Path(a.cofre).expanduser(), a.hoje or date.today().isoformat()))
    print(f"rascunho → {a.out}")
    return 0


def main(argv=None) -> int:
    p = argparse.ArgumentParser(prog="job_radar", description=__doc__)
    p.add_argument("--config", default="config.toml")
    sub = p.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("reddit", help="lê r/devopsjobs [Hiring] (GitHub Actions)")
    s.add_argument("--out", required=True)
    s = sub.add_parser("gmail", help="lê alertas exportados pela Central")
    s.add_argument("--entrada", required=True)
    s.add_argument("--out", required=True)
    s = sub.add_parser("juntar", help="junta, dá nota e gera arquivo do Escritório + nota do cofre")
    s.add_argument("entradas", nargs="+")
    s.add_argument("--escritorio")
    s.add_argument("--md")
    s.add_argument("--hoje")
    s = sub.add_parser("checar", help="trava de privacidade/limites de um rascunho")
    s.add_argument("arquivo")
    s.add_argument("--termos")
    s = sub.add_parser("post-brief", help="gera o esqueleto do post da semana")
    s.add_argument("--cofre", required=True)
    s.add_argument("--out", required=True)
    s.add_argument("--hoje")
    # --config também depois do subcomando
    for sp in sub.choices.values():
        sp.add_argument("--config", default=argparse.SUPPRESS)
    a = p.parse_args(argv)
    cfg = load_config(a.config) if a.cmd in ("reddit", "gmail", "juntar") else {}
    return {"reddit": cmd_reddit, "gmail": cmd_gmail, "juntar": cmd_juntar,
            "checar": cmd_checar, "post-brief": cmd_post_brief}[a.cmd](a, cfg)
