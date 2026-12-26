import json

import pytest

from job_radar import aplicador as ap

CV_EN = """# SAMUEL MUNIZ
## SKILLS
- CI/CD: GitHub Actions, Git, Bash, Python
- Cloud: AWS (EC2, S3, IAM), Linux
- Next learning steps (not used yet): Docker, Terraform
## HIGHLIGHTS
- 108 tests in job-radar
"""
CV_PT = CV_EN.replace("Next learning steps (not used yet)", "Aprendendo")

REQ = {"obrigatorios": ["AWS", "Linux", "Terraform", "Kubernetes"], "desejaveis": ["GitHub Actions", "Go"]}


def test_aderencia_pondera_e_separa_aprendendo():
    a = ap.aderencia(REQ, CV_EN)
    assert a["bate"] == ["AWS", "Linux", "GitHub Actions"]
    assert a["aprendendo"] == ["Terraform"]
    assert a["falta"] == ["Kubernetes", "Go"]
    assert a["pct"] == round(100 * (2 + 2 + 1 + 1) / 10)  # AWS, Linux, Terraform/2, GH Actions


def test_presente_respeita_palavra_inteira_e_acento():
    assert ap.presente("Go", "Go and Rust") and not ap.presente("Go", "Google Cloud")
    assert ap.presente("inglês", "Ingles avancado") and ap.presente("CI/CD", "ci/cd pipelines")


def test_alerta_quando_cv_adaptado_ganha_skill_ou_numero_que_nao_existe():
    adaptado = CV_EN + "- Kubernetes in production, 500 tests\n"
    al = ap.alertas_invencao(adaptado, [CV_EN, CV_PT], REQ)
    assert any("Kubernetes" in x for x in al)
    assert any("500" in x for x in al)
    assert ap.alertas_invencao(CV_EN, [CV_EN, CV_PT], REQ) == []


@pytest.mark.parametrize("url,ok", [
    ("https://www.linkedin.com/jobs/view/123/", False), ("https://br.indeed.com/viewjob?jk=1", False),
    ("http://empresa.com/vaga", False), ("https://boards.greenhouse.io/acme/jobs/1", True),
    ("https://zenera.ai/careers/devops-engineer", True), ("javascript:alert(1)", False)])
def test_pode_abrir_so_https_e_nunca_linkedin_indeed(url, ok):
    assert ap.pode_abrir(url) is ok


def test_texto_de_html_tira_script_e_tags():
    t = ap.texto_de_html("<html><script>x=1</script><h1>DevOps Jr</h1><p>AWS &amp; Linux</p></html>")
    assert t == "DevOps Jr\nAWS & Linux"


RESPOSTA = {"vaga": {"titulo": "DevOps Jr", "empresa": "Acme", "idioma": "en"},
            "requisitos": REQ, "riscos": [], "cv_markdown": CV_EN + "- GitHub Actions CI on every push\n",
            "textos": {"carta": "Hi!", "por_que_voce": "AWS + Linux",
                       "respostas": [{"pergunta": "P?", "resposta": "R"}]},
            "entrevista": [{"pergunta": "Explain CI", "porque": "base", "como_responder": "job-radar"}]}


def fake_claude(saida=RESPOSTA, chamadas=None):
    def f(prompt, imagem=None):
        if chamadas is not None:
            chamadas.append((prompt, imagem))
        return "```json\n" + json.dumps(saida) + "\n```", {"segundos": 1.0, "custo_usd": 0.05, "modelo": "fake"}
    return f


def test_processar_texto_colado_monta_resultado_pronto():
    ch = []
    r = ap.processar({"id": "p1", "texto": "DevOps Jr remote. AWS, Linux, Terraform." * 20},
                     CV_EN, CV_PT, claude=fake_claude(chamadas=ch), buscar=lambda u: pytest.fail("não devia abrir"))
    assert r["status"] == "pronto" and r["id"] == "p1" and r["rev"] == 1
    assert r["aderencia"]["antes"]["pct"] == 60 and r["aderencia"]["depois"]["pct"] == 60
    assert r["textos"]["carta"] == "Hi!" and r["entrevista"][0]["pergunta"] == "Explain CI"
    assert "=== CV MESTRE EN ===" in ch[0][0] and "Terraform" in ch[0][0]


def test_link_do_linkedin_pede_texto_sem_abrir_nem_chamar_ia():
    r = ap.processar({"id": "p2", "link": "https://www.linkedin.com/jobs/view/1/"}, CV_EN, CV_PT,
                     claude=lambda *a, **k: pytest.fail("não devia chamar a IA"),
                     buscar=lambda u: pytest.fail("não devia abrir"))
    assert r["status"] == "precisa_texto"


def test_link_publico_e_lido_e_pagina_vazia_vira_precisa_texto():
    r = ap.processar({"id": "p3", "link": "https://acme.com/vaga"}, CV_EN, CV_PT, claude=fake_claude(),
                     buscar=lambda u: "Junior DevOps " * 50)
    assert r["status"] == "pronto" and r["vaga"]["link"] == "https://acme.com/vaga"
    r = ap.processar({"id": "p4", "link": "https://acme.com/login"}, CV_EN, CV_PT, claude=fake_claude(),
                     buscar=lambda u: "Entrar")
    assert r["status"] == "precisa_texto"


def test_ia_sem_json_vira_erro_visivel():
    r = ap.processar({"id": "p5", "texto": "x" * 400}, CV_EN, CV_PT,
                     claude=lambda p, imagem=None: ("desculpe", {}))
    assert r["status"] == "erro" and "JSON" in r["erro"]


def test_print_vira_arquivo_temporario_apagado_depois(tmp_path):
    import base64
    import os
    img = "data:image/png;base64," + base64.b64encode(b"\x89PNG fake").decode()
    ch = []
    r = ap.processar({"id": "p6", "imagem": img}, CV_EN, CV_PT, claude=fake_claude(chamadas=ch))
    assert r["status"] == "pronto" and ch[0][1].endswith(".png") and not os.path.exists(ch[0][1])


def test_treino_devolve_feedback():
    fb = {"nota": 7, "bom": ["claro"], "melhorar": ["número"], "resposta_melhor": "..."}
    r = ap.processar({"id": "t1", "tipo": "treino", "pergunta": "Explain CI", "resposta": "I use Actions"},
                     CV_EN, CV_PT, claude=fake_claude(fb))
    assert r["status"] == "pronto" and r["feedback"]["nota"] == 7


def test_pendentes_respeita_rev_status_e_apagados():
    pedidos = [{"id": "a", "data": {"createdAt": "2"}}, {"id": "b", "data": {"rev": 2, "createdAt": "1"}},
               {"id": "c", "data": {}, "deleted": True}, {"id": "d", "data": {"status_usuario": "aplicado"}},
               {"id": "e", "data": {}}]
    resultados = [{"id": "b", "data": {"rev": 1}}, {"id": "e", "data": {"rev": 1}}]
    assert [p["id"] for p in ap.pendentes(pedidos, resultados)] == ["b", "a"]


def test_salvar_pasta_no_formato_do_nova_vaga(tmp_path):
    r = ap.processar({"id": "p7", "texto": "y" * 400, "link": ""}, CV_EN, CV_PT, claude=fake_claude())
    d = ap.salvar_pasta(r, tmp_path, "2026-12-26")
    assert d.name == "2026-12-26_acme_devops_jr"
    assert (d / "CV_EN.md").read_text().startswith("# SAMUEL MUNIZ")
    notas = (d / "NOTAS.md").read_text()
    assert "60% → 60%" in notas and "Nada foi enviado" in notas


class HttpFake:
    def __init__(self, pedidos, resultados=()):
        self.pedidos, self.resultados, self.gravados = pedidos, list(resultados), []

    def __call__(self, method, url, headers, data=None):
        if "/auth/v1/token" in url:
            return 200, {}, json.dumps({"access_token": "A", "refresh_token": "R2", "user": {"id": "u1"}}).encode()
        if method == "GET":
            return 200, {}, json.dumps(self.pedidos if "vaga_pedido" in url else self.resultados).encode()
        self.gravados.append(json.loads(data)[0])
        return 201, {}, b""


def test_rodar_fila_marca_processando_e_grava_pronto_so_em_vaga_resultado(tmp_path):
    cred = tmp_path / "cred.json"
    cred.write_text(json.dumps({"url": "https://abcdefgh12.supabase.co", "key": "sb_publishable_x",
                                "refresh_token": "R1", "user_id": "u1"}))
    http = HttpFake([{"id": "p1", "data": {"texto": "z" * 400, "createdAt": "1"}}])
    feitos = ap.rodar_fila(CV_EN, CV_PT, tmp_path / "kits", path=cred, http=http, claude=fake_claude(),
                           gerar_pdf=lambda md, css="": b"%PDF fake")
    assert [g["data"]["status"] for g in http.gravados] == ["processando", "pronto"]
    assert all(g["kind"] == "vaga_resultado" and g["user_id"] == "u1" for g in http.gravados)
    assert json.loads(cred.read_text())["refresh_token"] == "R2"
    assert feitos[0]["cv"]["pasta"].startswith(str(tmp_path / "kits"))


def test_pdf_vai_em_base64_e_sem_contatos_vira_aviso():
    import base64
    r = {"vaga": {"empresa": "Acme"}, "cv": {"markdown": "# X"}}
    ap._anexar_pdf(r, None, lambda md, css="": b"%PDF")
    assert base64.b64decode(r["cv"]["pdf_b64"]) == b"%PDF" and r["cv"]["pdf_nome"] == "CV_Samuel_Muniz_acme.pdf"
    r = {"vaga": {}, "cv": {"markdown": "# X"}}
    ap._anexar_pdf(r, None, lambda md, css="": None)
    assert "CV_EMAIL" in r["cv"]["pdf_aviso"] and "pdf_b64" not in r["cv"]


def test_variantes_pt_en_e_linha_de_estudo_em_portugues():
    cv = "## HABILIDADES\n- Redes: TCP/IP, DHCP\n- **Próximos passos de estudo (ainda sem uso):** Terraform\n"
    req = {"obrigatorios": [{"termo": "Networking", "variantes": ["redes", "networking"]}, "Terraform"]}
    a = ap.aderencia(req, cv)
    assert a["bate"] == ["Networking"] and a["aprendendo"] == ["Terraform"] and a["pct"] == 75


def test_alerta_quando_estudo_vira_experiencia_no_cv_adaptado():
    mestre = "- AWS\n- Next learning steps (not used yet): Terraform\n"
    adaptado = "- AWS, Terraform in production\n"
    al = ap.alertas_invencao(adaptado, [mestre], {"obrigatorios": ["Terraform"]})
    assert any("só estudo" in x for x in al)


def test_cli_sem_credencial_valida_da_1_linha_clara(tmp_path, capsys):
    from job_radar.cli import main
    cv = tmp_path / "CV_MESTRE_EN_x.md"
    cv.write_text(CV_EN)
    assert main(["aplicador", "--cv-en", str(cv)]) == 1
    assert "python -m job_radar login" in capsys.readouterr().err
