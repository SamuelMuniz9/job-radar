import os
import time

from job_radar.posts import collect_sources, post_brief, validate_post

RASCUNHO_OK = """# Post da semana
## LinkedIn
Esta semana montei um radar de vagas com GitHub Actions: cron diário, testes e secrets.
#devops #githubactions

## Instagram
Aprendi cron no GitHub Actions 🚀 #devops #cloud
"""


def cofre(tmp_path):
    (tmp_path / "Estudos").mkdir()
    (tmp_path / "Carreira").mkdir()
    novo = tmp_path / "Estudos" / "novo.md"
    novo.write_text("estudei docker")
    velho = tmp_path / "Estudos" / "velho.md"
    velho.write_text("antigo")
    dias20 = time.time() - 20 * 86400
    os.utime(velho, (dias20, dias20))
    (tmp_path / "Carreira" / "LINKEDIN.md").write_text("posts")
    return tmp_path


def test_fontes_sao_estudos_da_semana_mais_linkedin(tmp_path):
    fontes = [p.name for p in collect_sources(cofre(tmp_path), dias=7)]
    assert "novo.md" in fontes and "LINKEDIN.md" in fontes
    assert "velho.md" not in fontes


def test_brief_tem_regras_e_fontes(tmp_path):
    b = post_brief(cofre(tmp_path), "2026-12-06")
    assert "Estudos/novo.md" in b
    assert "## LinkedIn" in b and "## Instagram" in b
    assert "empregador" in b.lower()
    assert "rascunho" in b.lower()


def test_rascunho_bom_passa():
    assert validate_post(RASCUNHO_OK, ["EmpresaX"]) == []


def test_rascunho_com_termo_proibido_e_barrado():
    erros = validate_post(RASCUNHO_OK.replace("radar de vagas", "radar na EmpresaX"), ["EmpresaX"])
    assert any("termo" in e for e in erros)


def test_limites_de_tamanho_e_hashtags():
    longo = "## LinkedIn\n" + "a" * 3001 + "\n## Instagram\nok " + " ".join(f"#t{i}" for i in range(6))
    erros = validate_post(longo, [])
    assert any("LinkedIn" in e and "3000" in e for e in erros)
    assert any("hashtags" in e for e in erros)


def test_faltando_secao_avisa():
    assert any("Instagram" in e for e in validate_post("## LinkedIn\noi", []))
