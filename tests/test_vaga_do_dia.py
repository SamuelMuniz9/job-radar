"""Vaga do dia (aprovada em 16/12): o robô escolhe 1 vaga e prepara o kit; quem envia é a pessoa."""
import json

from job_radar.models import Job
from job_radar.vaga_do_dia import cv_skills, escolher, idioma, kit, main_vaga_do_dia

CV = """## TECHNICAL SKILLS
- **Development:** PHP, Java 17 / Spring Boot, REST APIs, SQL / PostgreSQL, Python
- **CI/CD & automation:** GitHub Actions, Git/GitHub, Bash
- **Cloud:** AWS (EC2, S3, IAM)
- **Currently learning (hands-on labs):** Docker & Compose, Terraform, Kubernetes (k3d)
"""


def _j(url, score, text="Remote junior DevOps. We use AWS, Docker, Terraform and GitHub Actions.", title="DevOps Jr"):
    return Job(source="gmail:linkedin", title=title, url=url, text=text, company="Acme", score=score)


def test_escolhe_maior_nota_acima_do_minimo_e_nao_repete():
    a, b, c = _j("https://x.com/a", 90), _j("https://x.com/b", 80), _j("https://x.com/c", 60)
    assert escolher([c, b, a], oferecidas=set(), minimo=70) is a
    assert escolher([c, b, a], oferecidas={"https://x.com/a"}, minimo=70) is b


def test_sem_vaga_boa_nao_forca():
    assert escolher([_j("https://x.com/c", 60)], oferecidas=set(), minimo=70) is None


def test_cv_skills_separa_o_que_tem_do_que_esta_aprendendo():
    tem, aprendendo = cv_skills(CV)
    assert {"PHP", "Java", "AWS", "GitHub Actions", "SQL"} <= tem
    assert {"Docker", "Terraform", "Kubernetes"} <= aprendendo
    assert not (tem & aprendendo)


def test_idioma_igual_ao_da_vaga():
    assert idioma("We are looking for a remote engineer with the following skills") == "en"
    assert idioma("Buscamos pessoa desenvolvedora para atuar com as seguintes tecnologias") == "pt"


def test_kit_so_afirma_o_que_o_cv_tem_e_carta_curta():
    k = kit(_j("https://x.com/a", 90), CV)
    carta = k["carta"]
    assert len(carta.split()) <= 120
    assert "AWS" in carta and "GitHub Actions" in carta
    assert "learning" in carta.lower() and "Docker" in carta  # Docker aparece só como "aprendendo"
    assert "experience with Docker" not in carta
    assert len(k["respostas"]) >= 3
    assert k["idioma"] == "en"


def test_kit_em_portugues_para_vaga_em_portugues():
    j = _j("https://x.com/p", 85, text="Buscamos pessoa júnior para atuar com AWS e Linux, remoto.")
    k = kit(j, CV)
    assert k["idioma"] == "pt" and "Olá" in k["carta"]


def test_cli_grava_kit_registra_e_nao_repete(tmp_path):
    entrada = tmp_path / "vagas.json"
    vagas = [_j("https://x.com/a", 90).to_dict(), _j("https://x.com/b", 80).to_dict()]
    entrada.write_text(json.dumps({"vagas": vagas}))
    cv = tmp_path / "cv.md"
    cv.write_text(CV)
    saida = tmp_path / "kits"
    assert main_vaga_do_dia([str(entrada)], cv=str(cv), saida=str(saida), hoje="2026-12-16", minimo=70) == 0
    assert main_vaga_do_dia([str(entrada)], cv=str(cv), saida=str(saida), hoje="2026-12-17", minimo=70) == 0
    k1 = (saida / "2026-12-16_vaga-do-dia.md").read_text()
    k2 = (saida / "2026-12-17_vaga-do-dia.md").read_text()
    assert "https://x.com/a" in k1 and "https://x.com/b" in k2
    assert "Você revisa e envia" in k1  # o robô nunca envia


def test_cli_trava_de_privacidade_barra_o_kit(tmp_path):
    entrada = tmp_path / "vagas.json"
    entrada.write_text(json.dumps({"vagas": [_j("https://x.com/a", 90).to_dict()]}))
    cv = tmp_path / "cv.md"
    cv.write_text(CV + "\nWorked at SegredoCorp\n")
    termos = tmp_path / "termos.txt"
    termos.write_text("AWS\n")  # termo proibido aparece na carta → bloqueia
    saida = tmp_path / "kits"
    rc = main_vaga_do_dia([str(entrada)], cv=str(cv), saida=str(saida), hoje="2026-12-16", minimo=70,
                          termos=str(termos))
    assert rc == 1
    assert not (saida / "2026-12-16_vaga-do-dia.md").exists()


def test_cli_subcomando(tmp_path):
    from job_radar.cli import main
    entrada = tmp_path / "vagas.json"
    entrada.write_text(json.dumps({"vagas": [_j("https://x.com/a", 95).to_dict()]}))
    cv = tmp_path / "cv.md"
    cv.write_text(CV)
    rc = main(["vaga-do-dia", str(entrada), "--cv", str(cv), "--saida", str(tmp_path / "k"), "--hoje", "2026-12-16"])
    assert rc == 0 and (tmp_path / "k" / "2026-12-16_vaga-do-dia.md").exists()


def test_arquivo_no_formato_do_escritorio_e_ignorado_com_aviso(tmp_path, capsys):
    tarefas = tmp_path / "vagas_IA.json"
    tarefas.write_text(json.dumps({"tarefas": [{"id": "vaga-1", "t": "🎯 90 · X"}]}))
    vagas = tmp_path / "vagas.json"
    vagas.write_text(json.dumps({"vagas": [_j("https://x.com/a", 90).to_dict()]}))
    cv = tmp_path / "cv.md"
    cv.write_text(CV)
    rc = main_vaga_do_dia([str(tarefas), str(vagas)], cv=str(cv), saida=str(tmp_path / "k"), hoje="2026-12-17",
                          minimo=70)
    assert rc == 0 and (tmp_path / "k" / "2026-12-17_vaga-do-dia.md").exists()
    assert "sem lista de vagas" in capsys.readouterr().err


def test_cli_usa_caminhos_do_ambiente_e_dados_padrao(tmp_path, monkeypatch):
    from job_radar import cli
    dados = tmp_path / "dados"
    dados.mkdir()
    (dados / "vagas_gmail.json").write_text(json.dumps({"vagas": [_j("https://x.com/a", 90).to_dict()]}))
    cv = tmp_path / "cv.md"
    cv.write_text(CV)
    monkeypatch.setenv("JOB_RADAR_DADOS", str(dados))
    monkeypatch.setenv("JOB_RADAR_CV", str(cv))
    monkeypatch.setenv("JOB_RADAR_KITS", str(tmp_path / "kits"))
    assert cli.main(["vaga-do-dia", "--hoje", "2026-12-17"]) == 0
    assert (tmp_path / "kits" / "2026-12-17_vaga-do-dia.md").exists()


def test_cli_sem_configuracao_pula_sem_erro(monkeypatch, capsys):
    from job_radar import cli
    monkeypatch.delenv("JOB_RADAR_CV", raising=False)
    monkeypatch.delenv("JOB_RADAR_KITS", raising=False)
    assert cli.main(["vaga-do-dia"]) == 0
    assert "JOB_RADAR_CV" in capsys.readouterr().err


def test_uma_vaga_por_dia_mesmo_rodando_de_novo(tmp_path):
    entrada = tmp_path / "vagas.json"
    vagas = [_j("https://x.com/a", 90).to_dict(), _j("https://x.com/b", 80).to_dict()]
    entrada.write_text(json.dumps({"vagas": vagas}))
    cv = tmp_path / "cv.md"
    cv.write_text(CV)
    saida = tmp_path / "k"
    for _ in range(3):
        assert main_vaga_do_dia([str(entrada)], cv=str(cv), saida=str(saida), hoje="2026-12-17", minimo=70) == 0
    assert "https://x.com/a" in (saida / "2026-12-17_vaga-do-dia.md").read_text()
    assert json.loads((saida / "oferecidas.json").read_text()) == ["https://x.com/a"]


def test_empate_na_nota_prefere_a_mais_recente():
    velha = Job(source="t", title="A", url="https://x.com/velha", score=80, posted_at="2026-12-07")
    nova = Job(source="t", title="B", url="https://x.com/nova", score=80, posted_at="2026-12-20")
    assert escolher([velha, nova], set(), 70) is nova
