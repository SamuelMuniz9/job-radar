"""Aplicador ASSISTIDO: o celular pede, o PC (Claude CLI já logado) prepara, a pessoa aplica. NUNCA envia candidatura.

Fila no Supabase do Escritório (tabela `items`, RLS por usuário), duas linhas por pedido para ninguém sobrescrever
ninguém:
  - kind `vaga_pedido`   → escrita SÓ pelo app (link / texto colado / print, rev, status_usuario)
  - kind `vaga_resultado`→ escrita SÓ por este worker (mesmo id; status processando → pronto | erro | precisa_texto)
Contrato completo: CONTRATO_FILA_VAGAS.md (cofre / pasta de notas).

Travas:
  - não abre LinkedIn/Indeed/Glassdoor (termos proíbem robô): pede o texto colado;
  - aderência e ATS são calculados AQUI (determinístico), não pela IA;
  - palavra da vaga que aparece no CV adaptado mas não existe nos CVs mestre, ou número novo → alerta "possível invenção";
  - nada é enviado a site nenhum; o resultado só volta para a conta dele.
"""
import base64
import html as _html
import json
import os
import re
import subprocess
import tempfile
import time
import unicodedata
import urllib.parse
from datetime import UTC, datetime
from pathlib import Path

from . import escritorio
from .reddit import urllib_http

NAO_ABRIR = ("linkedin.com", "indeed.com", "glassdoor.com", "glassdoor.com.br")
MIN_TEXTO = 300  # menos que isso não é descrição de vaga
MODELO = os.environ.get("JOB_RADAR_MODELO", "sonnet")


def norm(s: str) -> str:
    s = unicodedata.normalize("NFD", str(s or "").lower())
    return "".join(c for c in s if unicodedata.category(c) != "Mn")


def presente(termo: str, texto: str) -> bool:
    t = norm(termo).strip()
    if not t:
        return False
    return re.search(r"(?<![a-z0-9])" + re.escape(t) + r"(?![a-z0-9])", norm(texto)) is not None


ESTUDO = re.compile(r"learning|aprend|estud|not used yet|ainda sem uso|ainda n[aã]o", re.I)


def _linhas_estudo(cv: str) -> tuple[str, str]:
    linhas = cv.splitlines()
    estudo = [ln for ln in linhas if ESTUDO.search(ln)]
    return "\n".join(estudo), "\n".join(ln for ln in linhas if ln not in estudo)


def _variantes(kw) -> tuple[str, list[str]]:
    """Requisito pode vir como 'AWS' ou {'termo': 'Networking', 'variantes': ['redes', 'TCP/IP']}."""
    if isinstance(kw, dict):
        termo = str(kw.get("termo") or "")
        return termo, [termo, *[str(v) for v in kw.get("variantes") or []]]
    return str(kw), [str(kw)]


def _tem(kw, texto: str) -> bool:
    return any(presente(v, texto) for v in _variantes(kw)[1])


def aderencia(req: dict, cv: str) -> dict:
    """% ponderada (obrigatório 2, desejável 1). Termo só na linha de estudo vale metade e vai para 'aprendendo'."""
    estudo, resto = _linhas_estudo(cv)
    bate, aprendendo, falta = [], [], []
    pts = tot = 0.0
    for peso, chave in ((2, "obrigatorios"), (1, "desejaveis")):
        for item in req.get(chave) or []:
            kw = _variantes(item)[0]
            tot += peso
            if _tem(item, resto):
                pts += peso
                bate.append(kw)
            elif _tem(item, estudo):
                pts += peso / 2
                aprendendo.append(kw)
            else:
                falta.append(kw)
    return {"pct": round(100 * pts / tot) if tot else 0, "bate": bate, "aprendendo": aprendendo, "falta": falta}


def alertas_invencao(cv_adaptado: str, mestres: list[str], req: dict) -> list[str]:
    base = "\n".join(mestres)
    out = []
    estudo_base, resto_base = _linhas_estudo(base)
    estudo_ad, resto_ad = _linhas_estudo(cv_adaptado)
    for item in (req.get("obrigatorios") or []) + (req.get("desejaveis") or []):
        kw = _variantes(item)[0]
        if _tem(item, cv_adaptado) and not _tem(item, base):
            out.append(f"'{kw}' entrou no CV adaptado mas não existe no CV mestre: confira ou remova")
        elif _tem(item, resto_ad) and not _tem(item, resto_base) and _tem(item, estudo_base):
            out.append(f"'{kw}' está como experiência no CV adaptado, mas no mestre é só estudo: corrija")
    nums_base = set(re.findall(r"\d+(?:[.,]\d+)?\+?", base))
    for n in sorted(set(re.findall(r"\d+(?:[.,]\d+)?\+?", cv_adaptado)) - nums_base):
        out.append(f"número '{n}' não está no CV mestre: confira")
    return out


def pode_abrir(url: str) -> bool:
    try:
        u = urllib.parse.urlsplit(url)
    except ValueError:
        return False
    host = (u.hostname or "").lower()
    return u.scheme == "https" and bool(host) and not any(host == d or host.endswith("." + d) for d in NAO_ABRIR)


def texto_de_html(raw: str) -> str:
    s = re.sub(r"(?is)<(script|style|noscript|svg)[^>]*>.*?</\1>", " ", raw)
    s = re.sub(r"(?i)<br\s*/?>|</(p|li|h\d|div|tr)>", "\n", s)
    s = _html.unescape(re.sub(r"<[^>]+>", " ", s))
    linhas = [re.sub(r"[ \t]+", " ", ln).strip() for ln in s.splitlines()]
    return "\n".join(ln for ln in linhas if ln)[:20000]


def buscar_pagina(url: str, http=urllib_http) -> str:
    status, _, raw = http("GET", url, {"User-Agent": "Mozilla/5.0 (job-radar; leitura unica pedida pelo usuario)"})
    if status != 200:
        return ""
    return texto_de_html(raw.decode("utf-8", "replace"))


PROMPT = """Você prepara UMA candidatura para o Samuel (DevOps/Cloud Jr, 100% remoto, PJ). Ele revisa e envia; você NUNCA envia.
REGRAS DURAS:
- Use SÓ fatos dos CVs mestre abaixo. Nunca invente experiência, número, empresa, certificação ou skill.
- O que está em "learning"/"aprendendo" continua como aprendendo.
- Mantenha os marcadores [e-mail], [telefone] e [empresa atual] exatamente assim.
- CV adaptado: mesma estrutura do mestre no idioma da vaga (PT ou EN), 1 página, reordene e reescreva o resumo,
  os destaques e as skills para a vaga, usando as palavras da vaga SÓ quando o mestre já tem o fato.
- Requisitos: termos curtos (1–3 palavras) que um ATS procuraria, cada um com variantes/sinônimos EXATOS em PT e EN
  (só equivalentes de verdade, nunca uma skill vizinha), ex.: {"termo":"Redes","variantes":["networking","TCP/IP","redes"]}.
- Responda SÓ com um JSON válido, sem texto antes ou depois, neste formato:
{"vaga":{"titulo":"","empresa":"","idioma":"pt|en","local":"","remoto":"sim|nao|hibrido|?","contrato":"PJ|CLT|contractor|?","nivel":"","link":"","resumo":"2 linhas"},
 "requisitos":{"obrigatorios":[{"termo":"","variantes":[]}],"desejaveis":[{"termo":"","variantes":[]}]},
 "riscos":["golpe? exige morar em X? sênior disfarçado? inglês fluente?"],
 "lacunas":[{"texto":"requisito que ele NÃO tem (ou só estuda)","dica":"como cobrir em ≤ 1 frase, ex.: lab k3d de 2 h; ou como falar disso na entrevista"}],
 "cv_markdown":"CV completo em markdown começando por '# SAMUEL MUNIZ'",
 "textos":{"carta":"≤ 150 palavras, idioma da vaga","por_que_voce":"≤ 60 palavras","respostas":[{"pergunta":"","resposta":""}]},
 "entrevista":[{"pergunta":"","porque":"o que avaliam","como_responder":"com um fato real do CV (STAR curto)"}]}
Respostas: as 5 perguntas de formulário mais prováveis (pretensão: deixe "___ (você decide)").
Entrevista: 6 perguntas prováveis desta vaga (técnicas e comportamentais).

=== CV MESTRE EN ===
{cv_en}

=== CV MESTRE PT ===
{cv_pt}

=== VAGA ({origem}) ===
{vaga}
"""

PROMPT_TREINO = """Você é entrevistador(a) técnico(a) da vaga abaixo e dá feedback curto e honesto em pt-BR ao candidato Jr.
Use só fatos do CV mestre para sugerir melhorias; nunca invente experiência.
Responda SÓ com JSON: {{"nota":0-10,"bom":["…"],"melhorar":["…"],"resposta_melhor":"≤ 120 palavras, no idioma da pergunta"}}

=== CV MESTRE ===
{cv}

=== VAGA ===
{vaga}

=== PERGUNTA ===
{pergunta}

=== RESPOSTA DO CANDIDATO ===
{resposta}
"""


def json_da_resposta(texto: str) -> dict:
    t = (texto or "").strip()
    t = re.sub(r"^```(?:json)?\s*|\s*```$", "", t)
    i, j = t.find("{"), t.rfind("}")
    if i < 0 or j < i:
        raise ValueError("a IA não devolveu JSON")
    return json.loads(t[i:j + 1])


def claude_cli(prompt: str, imagem: str | None = None, modelo: str = MODELO, timeout: int = 600) -> tuple[str, dict]:
    """Roda `claude -p` (login do próprio PC, sem chave de API no código). Ferramentas desligadas, exceto Read p/ print."""
    cmd = ["claude", "-p", "--model", modelo, "--output-format", "json", "--tools", "Read" if imagem else ""]
    if imagem:
        cmd += ["--allowedTools", "Read"]
        prompt = f"A vaga está no print em {imagem} (leia a imagem com a ferramenta Read).\n\n" + prompt
    t0 = time.monotonic()
    p = subprocess.run(cmd, input=prompt, capture_output=True, text=True, timeout=timeout, cwd=tempfile.gettempdir())
    seg = round(time.monotonic() - t0, 1)
    try:
        out = json.loads(p.stdout)
    except json.JSONDecodeError as e:
        raise RuntimeError(f"claude -p falhou (código {p.returncode}): {p.stderr[-300:]}") from e
    if out.get("is_error"):
        raise RuntimeError(f"claude -p: {str(out.get('result'))[:300]}")
    return out.get("result", ""), {"segundos": seg, "custo_usd": round(out.get("total_cost_usd") or 0, 4), "modelo": modelo}


def _agora() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


def _salvar_imagem(data_url: str) -> str:
    m = re.match(r"^data:image/(png|jpe?g|webp);base64,(.+)$", data_url or "", re.S)
    if not m:
        raise ValueError("print inválido (esperado data:image/png|jpeg|webp;base64,…)")
    fd, path = tempfile.mkstemp(suffix="." + m.group(1).replace("jpeg", "jpg"), prefix="vaga_")
    with os.fdopen(fd, "wb") as f:
        f.write(base64.b64decode(m.group(2)))
    os.chmod(path, 0o600)
    return path


def processar(pedido: dict, cv_en: str, cv_pt: str, claude=claude_cli, buscar=buscar_pagina) -> dict:
    """Pedido do app → resultado (dict 'data' da linha vaga_resultado). Nunca envia nada a site nenhum."""
    pid, rev = str(pedido["id"]), int(pedido.get("rev") or 1)
    base = {"id": pid, "pedidoId": pid, "rev": rev, "atualizadoEm": _agora(), "versao": 1}
    if pedido.get("tipo") == "treino":
        return base | _treino(pedido, cv_en, claude)
    link, texto, imagem = (pedido.get("link") or "").strip(), (pedido.get("texto") or "").strip(), pedido.get("imagem")
    origem, img_path = "texto colado", None
    if not texto and link:
        if not pode_abrir(link):
            return base | {"status": "precisa_texto",
                           "erro": "Esse site não deixa robô abrir (termos). Cole o texto da vaga no pedido."}
        texto, origem = buscar(link), f"página {link}"
        if len(texto) < MIN_TEXTO:
            return base | {"status": "precisa_texto",
                           "erro": "Não consegui ler a vaga nesse link (login ou página vazia). Cole o texto ou mande print."}
    if not texto and imagem:
        img_path, origem = _salvar_imagem(imagem), "print"
    if not texto and not img_path:
        return base | {"status": "precisa_texto", "erro": "Pedido sem link, texto ou print."}
    try:
        bruto, meta = claude(PROMPT.replace("{cv_en}", cv_en).replace("{cv_pt}", cv_pt).replace("{origem}", origem)
                             .replace("{vaga}", (texto or "(ver print)")[:15000]), imagem=img_path)
        r = json_da_resposta(bruto)
    except Exception as e:  # noqa: BLE001 — qualquer falha vira status 'erro' visível no app
        return base | {"status": "erro", "erro": str(e)[:300]}
    finally:
        if img_path:
            os.unlink(img_path)
    req = r.get("requisitos") or {}
    cv_md = r.get("cv_markdown") or ""
    vaga = r.get("vaga") or {}
    if link and not vaga.get("link"):
        vaga["link"] = link
    mestre_lang = cv_pt if (vaga.get("idioma") == "pt") else cv_en
    return base | {
        "status": "pronto", "vaga": vaga, "requisitos": req, "riscos": r.get("riscos") or [],
        "lacunas": r.get("lacunas") or [],
        "aderencia": {"antes": aderencia(req, mestre_lang), "depois": aderencia(req, cv_md)},
        "alertas": alertas_invencao(cv_md, [cv_en, cv_pt], req),
        "cv": {"idioma": vaga.get("idioma") or "en", "markdown": cv_md},
        "textos": r.get("textos") or {}, "entrevista": r.get("entrevista") or [], "meta": meta,
    }


def _treino(pedido: dict, cv: str, claude) -> dict:
    p = PROMPT_TREINO.format(cv=cv, vaga=(pedido.get("vagaResumo") or "")[:3000],
                             pergunta=pedido.get("pergunta") or "", resposta=pedido.get("resposta") or "")
    try:
        bruto, meta = claude(p)
        return {"status": "pronto", "tipo": "treino", "feedback": json_da_resposta(bruto), "meta": meta}
    except Exception as e:  # noqa: BLE001
        return {"status": "erro", "tipo": "treino", "erro": str(e)[:300]}


# --- pasta da candidatura no cofre (mesmo formato do nova_vaga.sh; PDF via build_cv.sh) ------------------------
def _slug(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", norm(s)).strip("_")[:40] or "vaga"


def salvar_pasta(res: dict, base_dir: Path, hoje: str) -> Path:
    v = res.get("vaga") or {}
    d = Path(base_dir) / f"{hoje}_{_slug(v.get('empresa', ''))}_{_slug(v.get('titulo', ''))}"[:120]
    d.mkdir(parents=True, exist_ok=True)
    lang = "PT" if res.get("cv", {}).get("idioma") == "pt" else "EN"
    (d / f"CV_{lang}.md").write_text(res["cv"]["markdown"].rstrip() + "\n")
    a, t = res["aderencia"], res.get("textos") or {}
    linhas = [f"# {v.get('titulo', '?')} — {v.get('empresa', '?')}", f"- 🔗 {v.get('link') or '(sem link)'}",
              f"- Aderência: **{a['antes']['pct']}% → {a['depois']['pct']}%** (CV mestre → adaptado)",
              f"- ✅ Bate: {', '.join(a['depois']['bate']) or '—'}",
              f"- 📚 Aprendendo: {', '.join(a['depois']['aprendendo']) or '—'}",
              f"- ❌ Falta: {', '.join(a['depois']['falta']) or '—'}"]
    linhas += [f"- ⚠️ {x}" for x in (res.get("riscos") or []) + (res.get("alertas") or [])]
    linhas += ["", "## ✉️ Carta", t.get("carta", ""), "", "## 💬 Por que você", t.get("por_que_voce", ""), "",
               "## 📝 Respostas"]
    linhas += [f"- **{x.get('pergunta')}** {x.get('resposta')}" for x in t.get("respostas") or []]
    linhas += ["", "## 🎤 Treino de entrevista"]
    linhas += [f"- **{x.get('pergunta')}** — {x.get('porque')}. *Como responder:* {x.get('como_responder')}"
               for x in res.get("entrevista") or []]
    m = res.get("meta") or {}
    linhas += ["", f"> Gerado pelo aplicador assistido em {res.get('atualizadoEm')} · {m.get('modelo')} · "
               f"{m.get('segundos')} s · ~US$ {m.get('custo_usd')}. Nada foi enviado."]
    (d / "NOTAS.md").write_text("\n".join(linhas) + "\n")
    return d


# --- fila no Supabase ---------------------------------------------------------------------------------------------
def pendentes(pedidos: list[dict], resultados: list[dict]) -> list[dict]:
    """Pedidos sem resultado, ou com rev maior que a já processada. Ignora apagados, aplicados e descartados."""
    feitos = {str(r["id"]): int((r.get("data") or {}).get("rev") or 0) for r in resultados if not r.get("deleted")}
    out = []
    for r in pedidos:
        d = r.get("data") or {}
        if r.get("deleted") or d.get("status_usuario") in ("aplicado", "descartado"):
            continue
        if int(d.get("rev") or 1) > feitos.get(str(r["id"]), 0):
            out.append({**d, "id": str(r["id"])})
    return sorted(out, key=lambda d: str(d.get("createdAt") or ""))


def _sessao(path, http):
    path = Path(path)
    if not path.exists():
        raise escritorio.EscritorioError("sem credencial: rode `python -m job_radar login` uma vez no terminal")
    cfg = json.loads(path.read_text())
    d = escritorio._token(cfg["url"], cfg["key"], "refresh_token", {"refresh_token": cfg["refresh_token"]}, http)
    cfg["refresh_token"] = d["refresh_token"]
    cfg["user_id"] = d.get("user", {}).get("id") or cfg.get("user_id")
    escritorio._salvar(path, cfg)
    return cfg, d["access_token"]


def _get(cfg, tok, kind, http):
    st, _, raw = http("GET", f"{cfg['url']}/rest/v1/items?kind=eq.{kind}&select=id,data,deleted",
                      escritorio._headers(cfg["key"], tok))
    if st != 200:
        raise escritorio.EscritorioError(f"leitura de {kind} falhou: HTTP {st}")
    return json.loads(raw)


def _gravar(cfg, tok, data: dict, http) -> None:
    row = {"user_id": cfg["user_id"], "kind": "vaga_resultado", "id": data["id"], "data": data, "deleted": False}
    h = escritorio._headers(cfg["key"], tok) | {"Prefer": "resolution=merge-duplicates,return=minimal"}
    st, _, raw = http("POST", f"{cfg['url']}/rest/v1/items?on_conflict=user_id,kind,id", h, json.dumps([row]).encode())
    if st not in (200, 201, 204):
        raise escritorio.EscritorioError(f"gravar resultado falhou: HTTP {st} {raw[:200]!r}")


PDF_MAX = 600_000  # bytes; acima disso não cabe bem numa linha jsonb


def _anexar_pdf(res: dict, kits: Path | None, gerar_pdf) -> None:
    css_f = Path(kits) / "cv.css" if kits else None
    css = css_f.read_text() if css_f and css_f.exists() else ""
    try:
        pdf = gerar_pdf(res["cv"]["markdown"], css)
    except Exception as e:  # noqa: BLE001
        res["cv"]["pdf_aviso"] = f"PDF falhou: {str(e)[:120]}"
        return
    if pdf is None:
        res["cv"]["pdf_aviso"] = "Sem PDF: faltam CV_EMAIL/CV_PHONE/CV_EMPLOYER em ~/.config/job-radar/env no PC."
    elif len(pdf) > PDF_MAX:
        res["cv"]["pdf_aviso"] = f"PDF grande demais ({len(pdf) // 1000} KB); está na pasta do cofre."
    else:
        res["cv"]["pdf_b64"] = base64.b64encode(pdf).decode()
        res["cv"]["pdf_nome"] = f"CV_Samuel_Muniz_{_slug((res.get('vaga') or {}).get('empresa', ''))}.pdf"


def rodar_fila(cv_en: str, cv_pt: str, kits: Path | None, path=None, http=urllib_http, claude=claude_cli,
               buscar=buscar_pagina, limite: int = 5, gerar_pdf=None) -> list[dict]:
    if gerar_pdf is None:
        from .cv_pdf import gerar_pdf
    cfg, tok = _sessao(path or escritorio.CONFIG, http)
    fila = pendentes(_get(cfg, tok, "vaga_pedido", http), _get(cfg, tok, "vaga_resultado", http))[:limite]
    feitos = []
    for p in fila:
        _gravar(cfg, tok, {"id": p["id"], "pedidoId": p["id"], "rev": 0, "status": "processando",
                           "atualizadoEm": _agora(), "versao": 1}, http)
        res = processar(p, cv_en, cv_pt, claude=claude, buscar=buscar)
        if res.get("status") == "pronto" and res.get("tipo") != "treino":
            if kits:
                res["cv"]["pasta"] = str(salvar_pasta(res, kits, res["atualizadoEm"][:10]))
            _anexar_pdf(res, kits, gerar_pdf)
        _gravar(cfg, tok, res, http)
        feitos.append(res)
    return feitos
