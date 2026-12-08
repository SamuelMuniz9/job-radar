"""Tira vagas repetidas: mesma URL canônica ou mesmo título + empresa."""
import re
from urllib.parse import urlsplit, urlunsplit

from .models import Job

LINKEDIN = re.compile(r"linkedin\.com/(?:comm/)?jobs/view/(?:[^/?#]*-)?(\d+)")


def canonical_url(url: str) -> str:
    url = (url or "").strip()
    m = LINKEDIN.search(url)
    if m:
        return f"https://www.linkedin.com/jobs/view/{m.group(1)}/"
    p = urlsplit(url)
    return urlunsplit((p.scheme.lower(), p.netloc.lower(), p.path.rstrip("/") or "/", "", ""))


def _tc(job: Job) -> str | None:
    t = re.sub(r"\[[^\]]*\]|\W+", " ", job.title.lower()).strip()
    c = re.sub(r"\W+", " ", job.company.lower()).strip()
    return f"{t}|{c}" if t and c else None


def dedupe(jobs: list[Job]) -> list[Job]:
    out: list[Job] = []
    idx: dict[str, int] = {}
    for j in jobs:
        keys = [k for k in (canonical_url(j.url), _tc(j)) if k]
        hit = next((idx[k] for k in keys if k in idx), None)
        if hit is None:
            out.append(j)
            hit = len(out) - 1
        else:
            cur = out[hit]
            fontes = sorted(set(cur.source.split("+")) | set(j.source.split("+")))
            melhor = j if len(j.text) > len(cur.text) else cur
            melhor.source = "+".join(fontes)
            out[hit] = melhor
        for k in keys + [k for k in (canonical_url(out[hit].url), _tc(out[hit])) if k]:
            idx[k] = hit
    return out
