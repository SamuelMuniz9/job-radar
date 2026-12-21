"""Quantas vagas novas chegaram e há quantos dias nada novo entra (para avisar fonte morta)."""
import json
from datetime import date
from pathlib import Path

from .dedupe import canonical_url
from .models import Job


def registrar(jobs: list[Job], path, hoje: str) -> int:
    path = Path(path)
    vistas = json.loads(path.read_text()) if path.exists() else {}
    novas = 0
    for j in jobs:
        u = canonical_url(j.url)
        if u and u not in vistas:
            vistas[u] = hoje
            novas += 1
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(vistas, ensure_ascii=False, indent=0))
    return novas


def dias_sem_novidade(path, hoje: str) -> int | None:
    path = Path(path)
    if not path.exists():
        return None
    datas = list(json.loads(path.read_text()).values())
    if not datas:
        return None
    return (date.fromisoformat(hoje) - date.fromisoformat(max(datas))).days
