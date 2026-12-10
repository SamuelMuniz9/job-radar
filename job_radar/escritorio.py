"""Envio direto das vagas ao app Escritório (Supabase), sem chave secreta.

- `login`: e-mail e senha digitados pela pessoa no terminal → token GoTrue. Guarda SÓ url, publishable key,
  refresh_token e user_id em ~/.config/job-radar/supabase.json (chmod 600). Senha e access token nunca são gravados.
- `push`: refresh do token (salva o novo, o Supabase rotaciona) e INSERT em public.items (kind='task').
  `resolution=ignore-duplicates`: tarefa que já existe (feita/editada no app) nunca é sobrescrita.
- A RLS do banco (auth.uid() = user_id) garante que só a própria conta é tocada. service_role é recusada.
"""
import hashlib
import json
import os
import re
from pathlib import Path

from .dedupe import canonical_url
from .models import Job
from .reddit import urllib_http

CONFIG = Path("~/.config/job-radar/supabase.json").expanduser()
URL_OK = re.compile(r"^https://[a-z0-9]{8,40}\.supabase\.co$")


class EscritorioError(RuntimeError):
    pass


def _check_key(key: str) -> None:
    k = (key or "").strip()
    if not k:
        raise EscritorioError("publishable key vazia")
    if k.startswith("sb_secret_") or "service_role" in k:
        raise EscritorioError("isso é uma chave secret/service_role — use a publishable key")
    if k.count(".") == 2:  # chave JWT antiga: confere o papel sem validar assinatura
        import base64
        try:
            meio = k.split(".")[1] + "=="
            if json.loads(base64.urlsafe_b64decode(meio)).get("role") == "service_role":
                raise EscritorioError("isso é uma chave secret/service_role — use a publishable (anon) key")
        except (ValueError, json.JSONDecodeError):
            pass


def _headers(key: str, access: str | None = None) -> dict:
    h = {"apikey": key, "Content-Type": "application/json"}
    if access:
        h["Authorization"] = f"Bearer {access}"
    return h


def _token(url, key, grant, body, http):
    status, _, raw = http("POST", f"{url}/auth/v1/token?grant_type={grant}", _headers(key),
                          json.dumps(body).encode())
    try:
        d = json.loads(raw or b"{}")
    except json.JSONDecodeError:
        d = {}
    if status != 200 or not d.get("access_token"):
        msg = d.get("error_description") or d.get("msg") or d.get("error") or f"HTTP {status}"
        raise EscritorioError(f"login/refresh recusado: {msg}")
    return d


def _salvar(path: Path, cfg: dict) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    os.chmod(path.parent, 0o700)
    tmp = path.with_suffix(".tmp")
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as f:
        json.dump(cfg, f)
    os.replace(tmp, path)
    os.chmod(path, 0o600)


def login(url: str, key: str, email: str, senha: str, path=CONFIG, http=urllib_http) -> dict:
    url = (url or "").strip().rstrip("/")
    if not URL_OK.match(url):
        raise EscritorioError("URL do projeto inválida (esperado https://<ref>.supabase.co)")
    _check_key(key)
    d = _token(url, key.strip(), "password", {"email": email, "password": senha}, http)
    cfg = {"url": url, "key": key.strip(), "refresh_token": d["refresh_token"], "user_id": d.get("user", {}).get("id")}
    _salvar(path, cfg)
    return {"user_id": cfg["user_id"]}


def task_rows(jobs: list[Job], minimo: int, today: str, user_id: str) -> list[dict]:
    rows = []
    for j in sorted(jobs, key=lambda x: -(x.score or 0)):
        if (j.score or 0) < minimo:
            continue
        tid = "jr-" + hashlib.sha1(canonical_url(j.url).encode()).hexdigest()[:12]
        nome = " · ".join(x for x in (j.title.replace("[Hiring]", "").strip(), j.company) if x)
        nota = f"Vaga ({j.source}): {j.url}\n" + "; ".join(j.reasons) + "\nVocê aplica — o robô nunca aplica."
        data = {"id": tid, "title": f"🎯 {j.score} · {nome}", "due": today, "area": "carreira", "done": False,
                "doneAt": None, "top3Date": None, "createdAt": today, "note": nota}
        rows.append({"user_id": user_id, "kind": "task", "id": tid, "data": data, "deleted": False})
    return rows


def push(jobs: list[Job], minimo: int, today: str, path=CONFIG, http=urllib_http) -> int:
    path = Path(path)
    if not path.exists():
        raise EscritorioError("sem credencial: rode `python -m job_radar login` uma vez no terminal")
    cfg = json.loads(path.read_text())
    rows = task_rows(jobs, minimo, today, cfg.get("user_id"))
    if not rows:
        return 0
    d = _token(cfg["url"], cfg["key"], "refresh_token", {"refresh_token": cfg["refresh_token"]}, http)
    cfg["refresh_token"] = d["refresh_token"]
    cfg["user_id"] = d.get("user", {}).get("id") or cfg.get("user_id")
    _salvar(path, cfg)  # o Supabase rotaciona: o token velho deixa de valer
    for r in rows:
        r["user_id"] = cfg["user_id"]
    h = _headers(cfg["key"], d["access_token"]) | {"Prefer": "resolution=ignore-duplicates,return=minimal"}
    status, _, raw = http("POST", f"{cfg['url']}/rest/v1/items?on_conflict=user_id,kind,id", h,
                          json.dumps(rows).encode())
    if status not in (200, 201, 204):
        raise EscritorioError(f"envio recusado: HTTP {status} {raw[:200]!r}")
    return len(rows)
