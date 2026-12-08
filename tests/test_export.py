from job_radar.export import post_task, to_escritorio, to_markdown
from job_radar.models import Job


def vagas():
    return [
        Job(source="reddit", title="[Hiring] Junior DevOps", url="https://r.com/1", company="Acme", score=85,
            reasons=["remoto: ok (+30)"]),
        Job(source="gmail:linkedin", title="SRE I", url="https://www.linkedin.com/jobs/view/9/", score=60),
        Job(source="reddit", title="Golpe", url="https://r.com/3", score=0, reasons=["golpe: pede taxa"]),
        Job(source="reddit", title="Melhor ainda", url="https://r.com/4", score=95),
    ]


def test_escritorio_recebe_so_quem_passou_do_minimo_em_ordem():
    out = to_escritorio(vagas(), minimo=70, today="2026-12-07")
    ts = out["tarefas"]
    assert [t["t"].split(" · ")[0] for t in ts] == ["🎯 95", "🎯 85"]
    assert all(t["area"] == "Carreira" and t["dia"] == "2026-12-07" and t["feito"] is False for t in ts)
    assert not any(k in t for t in ts for k in ("q", "quem", "cal"))  # não mexe na Matriz do app


def test_id_estavel_para_importar_de_novo_sem_duplicar():
    a = to_escritorio(vagas(), 70, "2026-12-07")["tarefas"]
    b = to_escritorio(vagas(), 70, "2026-12-08")["tarefas"]
    assert [t["id"] for t in a] == [t["id"] for t in b]
    assert all(t["id"].startswith("vaga-") for t in a)


def test_markdown_separa_fila_talvez_e_descartadas_com_links():
    md = to_markdown(vagas(), minimo=70, today="2026-12-07")
    assert md.index("## 🎯 Fila") < md.index("## 🤔 Talvez") < md.index("## 🗑️ Descartadas")
    assert "[Melhor ainda](https://r.com/4)" in md
    assert "golpe: pede taxa" in md
    assert "Você aplica" in md  # lembrete: o robô nunca aplica


def test_tarefa_de_aprovar_post():
    t = post_task("2026-12-06", "Carreira/Ideias_de_Posts/2026-12-06_rascunho.md")
    assert t["id"] == "post-2026-12-06" and t["t"].startswith("📝 Aprovar post")
