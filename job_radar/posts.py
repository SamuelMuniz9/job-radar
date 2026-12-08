"""Post semanal: junta as fontes do cofre num "brief" para a Central escrever o RASCUNHO e valida o texto.

O robô nunca publica: a pessoa aprova e agenda (LinkedIn: agendador nativo · Instagram: Meta Business Suite).
"""
import re
import time
from pathlib import Path

from .forbidden import check_text

LIMITES = {"LinkedIn": 3000, "Instagram": 2200}
MAX_HASHTAGS = 5


def collect_sources(cofre, dias: int = 7) -> list[Path]:
    cofre = Path(cofre)
    corte = time.time() - dias * 86400
    estudos = sorted(p for p in (cofre / "Estudos").rglob("*.md") if p.stat().st_mtime >= corte)
    fixos = [cofre / "Carreira" / n for n in ("LINKEDIN.md", "BRAG_DOCUMENT.md")]
    return estudos + [p for p in fixos if p.exists()]


def post_brief(cofre, today: str) -> str:
    cofre = Path(cofre)
    fontes = "\n".join(f"- `{p.relative_to(cofre)}`" for p in collect_sources(cofre))
    return f"""# Rascunho de post — {today}
> Status: **rascunho** (o robô nunca publica). Você aprova e agenda.

## Regras
- Mostrar aprendizado de **projeto pessoal/estudo**; nada do empregador (nome, cliente, sistema, IP, print).
- LinkedIn ≤ {LIMITES['LinkedIn']} caracteres · Instagram ≤ {LIMITES['Instagram']} · até {MAX_HASHTAGS} hashtags.
- Antes de aprovar: `python -m job_radar checar <este arquivo> --termos <cofre>/Carreira/termos_proibidos.txt`.
- Agendar: LinkedIn no agendador nativo · Instagram no Meta Business Suite (você mesmo).

## Fontes da semana
{fontes or '- (nenhum estudo novo — usar BRAG/LINKEDIN)'}

## LinkedIn
(rascunho aqui)

## Instagram
(legenda/carrossel aqui)
"""


def _secoes(texto: str) -> dict[str, str]:
    partes = re.split(r"^##\s+(.+)$", texto, flags=re.M)
    return {partes[i].strip(): partes[i + 1].strip() for i in range(1, len(partes) - 1, 2)}


def validate_post(texto: str, termos: list[str]) -> list[str]:
    erros = [f"{h['tipo']}: …{h['trecho']}…" for h in check_text(texto, termos)]
    sec = _secoes(texto)
    for rede, limite in LIMITES.items():
        corpo = sec.get(rede)
        if corpo is None:
            erros.append(f"falta a seção ## {rede}")
            continue
        if len(corpo) > limite:
            erros.append(f"{rede}: {len(corpo)} caracteres (máx. {limite})")
        n = len(re.findall(r"(?<!\w)#\w+", corpo))
        if n > MAX_HASHTAGS:
            erros.append(f"{rede}: {n} hashtags (máx. {MAX_HASHTAGS})")
    return erros
