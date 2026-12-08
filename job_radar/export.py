"""Saídas: JSON no formato que o app Escritório já importa (Importar → Matriz) e nota .md para o cofre."""
import hashlib

from .dedupe import canonical_url
from .models import Job


def _id(job: Job) -> str:
    return "vaga-" + hashlib.sha1(canonical_url(job.url).encode()).hexdigest()[:12]


def _ordenadas(jobs):
    return sorted(jobs, key=lambda j: -(j.score or 0))


def to_escritorio(jobs: list[Job], minimo: int, today: str) -> dict:
    tarefas = []
    for j in _ordenadas(jobs):
        if (j.score or 0) < minimo:
            continue
        nome = " · ".join(x for x in (j.title.replace("[Hiring]", "").strip(), j.company) if x)
        tarefas.append({"id": _id(j), "t": f"🎯 {j.score} · {nome}", "dia": today, "criada": today,
                        "feito": False, "area": "Carreira", "url": j.url})
    return {"origem": "job-radar", "gerado": today, "tarefas": tarefas}


def post_task(today: str, caminho_rascunho: str) -> dict:
    return {"id": f"post-{today}", "t": f"📝 Aprovar post da semana ({caminho_rascunho})", "dia": today,
            "criada": today, "feito": False, "area": "Carreira"}


def _linha(j: Job) -> str:
    onde = " · ".join(x for x in (j.company, j.location, j.source) if x)
    motivos = "; ".join(j.reasons)
    return f"- **{j.score}** [{j.title}]({j.url}) — {onde}" + (f"\n  - {motivos}" if motivos else "")


def to_markdown(jobs: list[Job], minimo: int, today: str) -> str:
    js = _ordenadas(jobs)
    fila = [j for j in js if (j.score or 0) >= minimo]
    talvez = [j for j in js if 0 < (j.score or 0) < minimo]
    fora = [j for j in js if not j.score]
    partes = [f"# Vagas do dia — {today}",
              "Voltar: [[00_INDICE]] · gerado pelo job-radar. **Você aplica** — o robô nunca clica em aplicar.",
              f"\n## 🎯 Fila (nota ≥ {minimo}) — {len(fila)}", *map(_linha, fila),
              f"\n## 🤔 Talvez (revejo sábado) — {len(talvez)}", *map(_linha, talvez),
              f"\n## 🗑️ Descartadas — {len(fora)}", *map(_linha, fora)]
    return "\n".join(partes) + "\n"
