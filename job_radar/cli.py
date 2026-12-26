"""Linha de comando. Nenhum comando aplica, publica ou envia nada a site algum."""
import argparse
import getpass
import json
import os
import sys
from datetime import date
from pathlib import Path

from . import escritorio, fontes, reddit, reddit_rss, timer
from .config import load_config
from .dedupe import dedupe
from .export import to_escritorio, to_markdown
from .forbidden import load_terms
from .gmail_alerts import parse_alerts
from .models import Job
from .novidades import dias_sem_novidade, registrar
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


RAIZ_REPO = Path(__file__).resolve().parent.parent
SAIDA_PADRAO = "~/.local/share/job-radar"


def _tem_rede(host: str = "remotive.com") -> bool:
    """Sem DNS (PC acordando da suspensão) nenhuma fonte foi consultada: não gasta a leitura do dia."""
    import socket
    try:
        socket.getaddrinfo(host, 443)
        return True
    except OSError:
        return False


def cmd_coletar(a, cfg) -> int:
    saida = Path(a.saida).expanduser().resolve()
    if saida == RAIZ_REPO or RAIZ_REPO in saida.parents:
        print(f"--saida precisa ficar fora do repo (dados não vão para o GitHub): {saida}", file=sys.stderr)
        return 2
    hoje = a.hoje or date.today().isoformat()
    estado = saida / ("ultima_leitura_reddit.txt" if a.fonte == "reddit-rss" else "ultima_leitura_fontes.txt")
    if not a.forcar and not reddit_rss.pode_ler_hoje(estado, hoje):
        print(f"Reddit já foi lido hoje ({hoje}); próxima leitura amanhã.")
        return 0
    if not _tem_rede():
        print("sem rede (DNS não resolve): não li nada e a leitura de hoje continua livre", file=sys.stderr)
        return 4
    reddit_rss.marcar_leitura(estado, hoje)  # a tentativa conta: com 429 não insiste no mesmo dia
    if a.fonte == "todas":
        jobs, erros = fontes.coletar(cfg, http=fontes.urllib_http, sleep=fontes.time.sleep)
        for e in erros:
            print(f"fonte com erro (segue com as outras): {e}", file=sys.stderr)
        arquivo = "vagas_fontes.json"
    else:
        try:
            jobs = reddit_rss.fetch(cfg["reddit"]["subreddits"], pause=cfg["reddit"]["pausa_segundos"],
                                    http=reddit_rss.urllib_http, sleep=reddit_rss.time.sleep)
        except reddit_rss.RssError as e:
            print(f"Reddit RSS: {e}", file=sys.stderr)
            return 3
        arquivo = "vagas_reddit.json"
    jobs = _pontuar(dedupe(jobs), cfg)
    minimo = cfg["nota"]["minimo"]
    novas = registrar(jobs, saida / "vistas.json", hoje)
    print(f"{novas} vaga(s) nova(s) hoje")
    _avisar_se_parado(saida, hoje, cfg)
    _gravar(saida / arquivo, _vagas_json(jobs))
    _gravar(saida / "vagas_IA.json", to_escritorio(jobs, minimo, hoje))
    _gravar(saida / f"{hoje}.md", to_markdown(jobs, minimo, hoje))
    print(f"{len(jobs)} vagas [Hiring], {sum(j.score >= minimo for j in jobs)} na fila → {saida}/vagas_IA.json")
    _enviar(jobs, minimo, hoje)  # direto no app; sem credencial/erro → fica o JSON acima
    return 0


def _avisar_se_parado(saida: Path, hoje: str, cfg: dict) -> None:
    limite = cfg.get("fontes", {}).get("avisar_apos_dias", 3)
    dias = dias_sem_novidade(saida / "vistas.json", hoje)
    if dias is None or dias <= limite:
        return
    titulo = f"⚠️ job-radar: {dias} dias sem vaga nova — confira fontes e alerta do LinkedIn"
    print(titulo, file=sys.stderr)
    try:
        escritorio.push_aviso(titulo, hoje, path=escritorio.CONFIG)
    except escritorio.EscritorioError as e:
        print(f"aviso não foi ao Escritório ({e})", file=sys.stderr)


def _enviar(jobs: list[Job], minimo: int, hoje: str) -> bool:
    try:
        n = escritorio.push(jobs, minimo, hoje, path=escritorio.CONFIG)
    except escritorio.EscritorioError as e:
        print(f"Escritório: não enviei direto ({e}); use o JSON.", file=sys.stderr)
        return False
    print(f"Escritório: {n} vaga(s) enviada(s) direto para Carreira "
          "(as que já existiam receberam só link e descrição; feito e título intactos).")
    return True


def cmd_login(a, cfg) -> int:
    print("Login no app Escritório (a senha não aparece e não é gravada; fica só um token de sessão).")
    url = input("URL do projeto Supabase (https://<ref>.supabase.co): ").strip()
    key = input("Publishable key (sb_publishable_…; NUNCA a secret): ").strip()
    email = input("E-mail do app: ").strip()
    senha = getpass.getpass("Senha do app: ")
    try:
        r = escritorio.login(url, key, email, senha, path=escritorio.CONFIG)
    except escritorio.EscritorioError as e:
        print(f"Falhou: {e}", file=sys.stderr)
        return 1
    print(f"Ok: sessão guardada em {escritorio.CONFIG} (chmod 600) para o usuário {r.get('user_id')}.")
    return 0


def cmd_importar_json(a, cfg) -> int:
    dados = json.loads(Path(a.arquivo).expanduser().read_text(encoding="utf-8"))
    if "vagas" in dados:
        jobs = [Job.from_dict(d) for d in dados["vagas"]]
    else:  # formato do Escritório (tarefas "🎯 nota · cargo · empresa")
        jobs = []
        for t in dados.get("tarefas", []):
            nota, _, resto = t.get("t", "").removeprefix("🎯 ").partition(" · ")
            cargo, _, empresa = resto.rpartition(" · ")
            jobs.append(Job(source="json", title=cargo or resto, company=empresa, url=t.get("url", ""),
                            score=int(nota) if nota.isdigit() else 0))
    jobs = dedupe(jobs)
    if "vagas" in dados:  # nota sempre recalculada com as regras atuais
        jobs = _pontuar(jobs, cfg)
    hoje = a.hoje or date.today().isoformat()
    return 0 if _enviar(jobs, cfg["nota"]["minimo"], hoje) else 1


def cmd_gmail(a, cfg) -> int:
    emails = json.loads(Path(a.entrada).expanduser().read_text(encoding="utf-8"))
    jobs = _pontuar(dedupe(parse_alerts(emails)), cfg)
    _gravar(a.out, _vagas_json(jobs))
    print(f"{len(jobs)} vagas dos alertas → {a.out}")
    return 0


def cmd_juntar(a, cfg) -> int:
    jobs: list[Job] = []
    for arq in a.entradas:
        p = Path(arq).expanduser()
        if not p.exists():  # ex.: Reddit bloqueou hoje → segue só com o Gmail
            print(f"aviso: {p} não encontrado, seguindo sem ele", file=sys.stderr)
            continue
        jobs += [Job.from_dict(d) for d in json.loads(p.read_text())["vagas"]]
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


def cmd_aplicador(a) -> int:
    from . import aplicador as ap
    if not a.cv_en:
        print("aplicador: defina JOB_RADAR_CV (CV mestre EN) em ~/.config/job-radar/env", file=sys.stderr)
        return 2
    en = Path(a.cv_en).expanduser()
    pt = Path(a.cv_pt).expanduser() if a.cv_pt else en.with_name(en.name.replace("_EN_", "_PT_"))
    cv_en, cv_pt = en.read_text(), (pt.read_text() if pt.exists() else en.read_text())
    saida = Path(a.saida).expanduser() if a.saida else None
    if a.teste:
        for i, x in enumerate(a.teste, 1):
            ped = {"id": f"teste-{i}", "link": x} if x.startswith("http") else {"id": f"teste-{i}",
                                                                              "texto": Path(x).read_text()}
            r = ap.processar(ped, cv_en, cv_pt)
            if r["status"] != "pronto":
                print(f"✗ {x}: {r['status']} — {r.get('erro')}")
                continue
            pasta = ap.salvar_pasta(r, saida, r["atualizadoEm"][:10]) if saida else "(sem --saida)"
            ad, m = r["aderencia"], r["meta"]
            print(f"✓ {r['vaga'].get('titulo')} · {r['vaga'].get('empresa')} · aderência {ad['antes']['pct']}%→"
                  f"{ad['depois']['pct']}% · alertas {len(r['alertas'])} · {m['segundos']} s · US$ {m['custo_usd']}"
                  f" · {pasta}")
        return 0
    try:
        feitos = ap.rodar_fila(cv_en, cv_pt, saida, limite=a.limite)
    except escritorio.EscritorioError as e:
        print(f"aplicador: {e} — rode no terminal: python -m job_radar login", file=sys.stderr)
        return 1
    print(f"aplicador: {len(feitos)} pedido(s) processado(s)" + "".join(
        f"\n  - {r['id']}: {r['status']}" for r in feitos))
    return 0


def main(argv=None) -> int:
    p = argparse.ArgumentParser(prog="job_radar", description=__doc__)
    p.add_argument("--config", default=str(Path(__file__).resolve().parent.parent / "config.toml"))
    sub = p.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("reddit", help="lê r/devopsjobs [Hiring] (GitHub Actions)")
    s.add_argument("--out", required=True)
    s = sub.add_parser("coletar", help="lê o RSS público do Reddit no PC (1x/dia) e grava fora do repo")
    s.add_argument("--fonte", choices=["todas", "reddit-rss"], default="todas",
                   help="todas = APIs públicas (Remotive, Remote OK, Lever, Greenhouse); reddit-rss = legado")
    s.add_argument("--saida", default=SAIDA_PADRAO)
    s.add_argument("--hoje")
    s.add_argument("--forcar", action="store_true", help="ignora o limite de 1 leitura por dia")
    s = sub.add_parser("instalar-timer", help="grava o timer diário em ~/.config/systemd/user (sem sudo)")
    s.add_argument("--imprimir", action="store_true", help="só mostra as unidades, não grava")
    s.add_argument("--aplicador", action="store_true", help="timer do aplicador assistido (a cada 2 min)")
    sub.add_parser("login", help="login no Escritório pelo terminal (guarda só o refresh token, chmod 600)")
    s = sub.add_parser("importar-json", help="sobe direto ao Escritório um JSON de vagas (ex.: o do Gmail)")
    s.add_argument("arquivo")
    s.add_argument("--hoje")
    s = sub.add_parser("gmail", help="lê alertas exportados pela Central")
    s.add_argument("--entrada", required=True)
    s.add_argument("--out", required=True)
    s = sub.add_parser("juntar", help="junta, dá nota e gera arquivo do Escritório + nota do cofre")
    s.add_argument("entradas", nargs="+")
    s.add_argument("--escritorio")
    s.add_argument("--md")
    s.add_argument("--hoje")
    s = sub.add_parser("vaga-do-dia", help="escolhe 1 vaga e prepara o kit (você revisa e envia)")
    s.add_argument("entradas", nargs="*", help="vagas_*.json (padrão: todos em JOB_RADAR_DADOS)")
    s.add_argument("--cv", default=os.environ.get("JOB_RADAR_CV"), help="CV mestre .md (ou JOB_RADAR_CV)")
    s.add_argument("--saida", default=os.environ.get("JOB_RADAR_KITS"), help="pasta do kit (ou JOB_RADAR_KITS)")
    s.add_argument("--termos")
    s.add_argument("--hoje")
    s = sub.add_parser("aplicador", help="aplicador assistido: fila do Escritório → Claude no PC (nunca envia)")
    s.add_argument("--teste", nargs="+", metavar="ARQ_OU_LINK",
                   help="bancada local: .txt com a vaga ou link público; não toca no Escritório")
    s.add_argument("--cv-en", default=os.environ.get("JOB_RADAR_CV"))
    s.add_argument("--cv-pt", default=os.environ.get("JOB_RADAR_CV_PT"))
    s.add_argument("--saida", default=os.environ.get("JOB_RADAR_KITS"))
    s.add_argument("--limite", type=int, default=5)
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
    cfg = load_config(a.config) if a.cmd in ("reddit", "coletar", "gmail", "juntar", "importar-json") else {}
    if a.cmd == "vaga-do-dia":
        from .vaga_do_dia import main_vaga_do_dia
        if not (a.cv and a.saida):
            print("vaga-do-dia: defina JOB_RADAR_CV e JOB_RADAR_KITS (em ~/.config/job-radar/env) ou --cv/--saida;"
                  " pulando.", file=sys.stderr)
            return 0
        if not a.entradas:
            dados = Path(os.environ.get("JOB_RADAR_DADOS") or SAIDA_PADRAO).expanduser()
            a.entradas = sorted(str(p) for p in dados.glob("vagas_*.json"))
        return main_vaga_do_dia(a.entradas, a.cv, a.saida, a.hoje or date.today().isoformat(),
                                load_config(a.config)["nota"]["minimo"],
                                a.termos or os.environ.get("JOB_RADAR_TERMOS"))
    if a.cmd == "aplicador":
        return cmd_aplicador(a)
    if a.cmd == "instalar-timer":
        return timer.instalar(a.imprimir, a.aplicador)
    return {"reddit": cmd_reddit, "coletar": cmd_coletar, "login": cmd_login,
            "importar-json": cmd_importar_json, "gmail": cmd_gmail, "juntar": cmd_juntar,
            "checar": cmd_checar, "post-brief": cmd_post_brief}[a.cmd](a, cfg)
