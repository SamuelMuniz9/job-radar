"""CV adaptado (markdown do CV mestre) → PDF A4 com Chrome headless. Sem pandoc/playwright.

Contatos entram só aqui, por variáveis de ambiente do PC (CV_EMAIL, CV_PHONE, CV_EMPLOYER em ~/.config/job-radar/env,
chmod 600). Sem elas, não gera PDF (um CV com "[e-mail]" não serve para enviar). O PDF vai para um diretório
temporário fora de qualquer repositório e volta como bytes.
"""
import html
import os
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

CHROME = shutil.which("google-chrome") or shutil.which("chromium") or "google-chrome"


def _inline(s: str) -> str:
    s = html.escape(s, quote=False)
    s = re.sub(r"&lt;(https?://[^&\s]+)&gt;", r'<a href="\1">\1</a>', s)
    s = re.sub(r"\[([^\]]+)\]\((https?://[^)\s]+|mailto:[^)\s]+)\)", r'<a href="\2">\1</a>', s)
    s = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", s)
    s = re.sub(r"(?<![*\w])\*(?!\s)(.+?)(?<!\s)\*(?!\w)", r"<em>\1</em>", s)
    return s.replace("\\\n", "<br>")


def md_para_html(md: str, css: str = "") -> str:
    """Subconjunto dos CVs mestre: #, ##, parágrafos, listas, **negrito**, *itálico*, links, barra = <br>."""
    out, lista, par = [], False, []

    def fecha_par():
        if par:
            out.append("<p>" + "<br>".join(_inline(x.rstrip("\\").rstrip()) for x in par) + "</p>")
            par.clear()

    for ln in md.splitlines():
        if ln.startswith(">"):  # notas do cofre não vão para o CV
            continue
        m = re.match(r"^(#{1,3})\s+(.*)", ln)
        if m or ln.startswith("- ") or not ln.strip():
            fecha_par()
        if lista and not ln.startswith("- "):
            out.append("</ul>")
            lista = False
        if m:
            n = len(m.group(1))
            out.append(f"<h{n}>{_inline(m.group(2))}</h{n}>")
        elif ln.startswith("- "):
            if not lista:
                out.append("<ul>")
                lista = True
            out.append(f"<li>{_inline(ln[2:])}</li>")
        elif ln.strip():
            par.append(ln)
    fecha_par()
    if lista:
        out.append("</ul>")
    return ('<!doctype html><html><head><meta charset="utf-8"><title>Samuel Muniz - CV</title>'
            f"<style>{css}</style></head><body>" + "\n".join(out) + "</body></html>")


def com_contatos(md: str, env=os.environ) -> str | None:
    email, fone, emp = env.get("CV_EMAIL"), env.get("CV_PHONE"), env.get("CV_EMPLOYER")
    if not (email and fone and emp):
        return None
    wa = re.sub(r"\D", "", fone)
    return (md.replace("[e-mail]", f"[{email}](mailto:{email})")
              .replace("[telefone]", f"[{fone}](https://wa.me/{wa})").replace("[empresa atual]", emp))


def gerar_pdf(md: str, css: str = "", env=os.environ, chrome: str = CHROME, rodar=subprocess.run) -> bytes | None:
    final = com_contatos(md, env)
    if final is None:
        return None
    ultimo = None
    with tempfile.TemporaryDirectory(prefix="cv_") as d:
        os.chmod(d, 0o700)
        h, pdf = Path(d) / "cv.html", Path(d) / "cv.pdf"
        for zoom in ESCALAS:  # como o build_cv.sh: diminui até caber em 1 página A4
            h.write_text(md_para_html(final, css + f"\nhtml{{zoom:{zoom}}}"))
            pdf.unlink(missing_ok=True)
            rodar([chrome, "--headless=new", "--disable-gpu", "--no-pdf-header-footer", f"--print-to-pdf={pdf}",
                   h.as_uri()], capture_output=True, timeout=120, check=False)
            if not pdf.exists():
                return None
            ultimo = pdf.read_bytes()
            if paginas(ultimo) <= 1:
                break
    return ultimo


ESCALAS = (1, 0.95, 0.9, 0.86, 0.82)


def paginas(pdf: bytes) -> int:
    return len(re.findall(rb"/Type\s*/Page[^s]", pdf))
