from job_radar import cv_pdf

MD = """> nota do cofre
# SAMUEL MUNIZ

**Junior DevOps**

[e-mail] · [telefone] · Brazil\\
<https://github.com/x>

## SKILLS
- **CI/CD:** GitHub Actions
- AWS *basics*

## EXPERIENCE
**Dev** — [empresa atual] · 2026
"""
ENV = {"CV_EMAIL": "a@b.dev", "CV_PHONE": "+55 11 90000-0000", "CV_EMPLOYER": "Empresa X"}


def test_md_para_html_cobre_o_formato_do_cv_mestre():
    h = cv_pdf.md_para_html(MD, "body{}")
    assert "nota do cofre" not in h
    assert "<h1>SAMUEL MUNIZ</h1>" in h and "<h2>SKILLS</h2>" in h
    assert "<li><strong>CI/CD:</strong> GitHub Actions</li>" in h and "<em>basics</em>" in h
    assert '<a href="https://github.com/x">' in h and "<style>body{}</style>" in h


def test_sem_contatos_no_env_nao_gera_pdf():
    assert cv_pdf.gerar_pdf(MD, env={}, rodar=lambda *a, **k: (_ for _ in ()).throw(AssertionError)) is None


def test_contatos_viram_links_e_marcadores_somem():
    f = cv_pdf.com_contatos(MD, ENV)
    assert "[e-mail]" not in f and "mailto:a@b.dev" in f and "https://wa.me/5511900000000" in f
    assert "Empresa X" in f


def test_gerar_pdf_chama_chrome_headless_e_devolve_bytes():
    vistos = []

    def falso(cmd, **k):
        vistos.append(cmd)
        out = next(c for c in cmd if c.startswith("--print-to-pdf=")).split("=", 1)[1]
        open(out, "wb").write(b"%PDF-1.4 fake")

    assert cv_pdf.gerar_pdf(MD, env=ENV, chrome="chrome", rodar=falso) == b"%PDF-1.4 fake"
    assert "--headless=new" in vistos[0]


def test_reduz_escala_ate_caber_em_1_pagina():
    zooms = []

    def falso(cmd, **k):
        html = open(cmd[-1].removeprefix("file://")).read()
        zooms.append(html.rsplit("zoom:", 1)[1].split("}")[0])
        out = next(c for c in cmd if c.startswith("--print-to-pdf=")).split("=", 1)[1]
        n = 2 if len(zooms) < 3 else 1
        open(out, "wb").write(b"%PDF " + b"/Type /Page " * n)

    pdf = cv_pdf.gerar_pdf(MD, env=ENV, chrome="c", rodar=falso)
    assert zooms == ["1", "0.95", "0.9"] and cv_pdf.paginas(pdf) == 1
