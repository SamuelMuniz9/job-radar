"""Trava de privacidade: barra nome do empregador/clientes (lista fora do repo), IP, e-mail e segredos.

A lista mora no cofre (ex.: Carreira/termos_proibidos.txt) e é passada por --termos ou JOB_RADAR_TERMOS.
"""
import re
import unicodedata
from pathlib import Path

PADROES = {
    "ip": re.compile(r"\b(?:\d{1,3}\.){3}\d{1,3}\b"),
    "email": re.compile(r"\b[\w.+-]+@[\w-]+(?:\.[\w-]+)+\b"),
    "segredo": re.compile(r"\b(?:ghp_|github_pat_|sk-|xox[bp]-|AKIA)[A-Za-z0-9_\-]{12,}|"
                          r"\b(?:senha|password|token|secret)\s*[:=]\s*\S+", re.I),
}


def _sem_acento(s: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", s) if unicodedata.category(c) != "Mn").lower()


def load_terms(path) -> list[str]:
    p = Path(path) if path else None
    if not p or not p.exists():
        return []
    out = []
    for ln in p.read_text(encoding="utf-8").splitlines():
        s = ln.strip()
        if s and not s.startswith("#"):
            out.append(s)
    return out


def _trecho(texto: str, ini: int, fim: int) -> str:
    return texto[max(0, ini - 25):fim + 25].replace("\n", " ")


def check_text(texto: str, termos: list[str]) -> list[dict]:
    hits = []
    base = _sem_acento(texto)  # trecho mostrado sem acento (basta para achar o lugar)
    for termo in termos:
        t = _sem_acento(termo)
        for m in re.finditer(r"(?<!\w)" + re.escape(t) + r"(?!\w)", base):
            hits.append({"tipo": "termo", "valor": termo, "trecho": _trecho(base, m.start(), m.end())})
    for tipo, rx in PADROES.items():
        for m in rx.finditer(texto):
            hits.append({"tipo": tipo, "valor": "•••", "trecho": _trecho(texto, m.start(), m.end())})
    return hits
