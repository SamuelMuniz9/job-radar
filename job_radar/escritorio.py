"""Envio direto das vagas ao app Escritório (Supabase), sem chave secreta.

- `login`: e-mail e senha digitados pela pessoa no terminal → token GoTrue. Guarda SÓ url, publishable key,
  refresh_token e user_id em ~/.config/job-radar/supabase.json (chmod 600). Senha e access token nunca são gravados.
- `push`: refresh do token (salva o novo, o Supabase rotaciona), lê as tarefas que já existem e envia:
  vaga nova entra inteira; vaga que já existe (inclusive a importada antes por JSON, `mx-vaga-…`) recebe SÓ
  os campos do robô (link, desc, note). Feito, título e edições da pessoa nunca são tocados.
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

CONFIG = Path(os.environ.get("JOB_RADAR_CONFIG") or "~/.config/job-radar/supabase.json").expanduser()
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


def renovar(path=CONFIG, http=urllib_http) -> tuple[dict, str]:
    """Lê a credencial, troca o refresh token (o Supabase rotaciona) e salva o novo — tudo sob trava de arquivo,
    para o timer do aplicador (2 em 2 min) e a coleta diária nunca usarem o mesmo token ao mesmo tempo
    (reuso de refresh token pode derrubar a sessão inteira)."""
    import fcntl
    path = Path(path)
    if not path.exists():
        raise EscritorioError("sem credencial: rode `python -m job_radar login` uma vez no terminal")
    with open(path.with_suffix(".lock"), "w") as trava:
        fcntl.flock(trava, fcntl.LOCK_EX)
        cfg = json.loads(path.read_text())
        d = _token(cfg["url"], cfg["key"], "refresh_token", {"refresh_token": cfg["refresh_token"]}, http)
        cfg["refresh_token"] = d["refresh_token"]
        cfg["user_id"] = d.get("user", {}).get("id") or cfg.get("user_id")
        _salvar(path, cfg)
    return cfg, d["access_token"]


ROBO = ("link", "desc", "note")  # únicos campos que o robô atualiza numa tarefa que já existe


def _desc(j: Job) -> str:
    porque = [re.sub(r"\s*\(\+\d+\)$", "", r) for r in j.reasons
              if "não informado" not in r and "não avaliad" not in r and "(+0)" not in r]
    partes = [f"Nota {j.score}"] + porque[:2] + ([j.location] if j.location else [])
    return " · ".join(partes)[:160]


def _hash(j: Job) -> str:
    return hashlib.sha1(canonical_url(j.url).encode()).hexdigest()[:12]


def task_rows(jobs: list[Job], minimo: int, today: str, user_id: str) -> list[dict]:
    rows = []
    for j in sorted(jobs, key=lambda x: -(x.score or 0)):
        if (j.score or 0) < minimo:
            continue
        tid = "jr-" + _hash(j)
        nome = " · ".join(x for x in (j.title.replace("[Hiring]", "").strip(), j.company) if x)
        nota = f"Vaga ({j.source}): {j.url}\n" + "; ".join(j.reasons) + "\nVocê aplica — o robô nunca aplica."
        data = {"id": tid, "title": f"🎯 {j.score} · {nome}", "due": today, "area": "carreira", "done": False,
                "doneAt": None, "top3Date": None, "createdAt": today, "note": nota,
                "link": canonical_url(j.url), "desc": _desc(j)}
        rows.append({"user_id": user_id, "kind": "task", "id": tid, "data": data, "deleted": False})
    return rows


def _mesclar_existentes(cfg: dict, access: str, rows: list[dict], http) -> list[dict]:
    """Tarefa que já existe (jr-… ou mx-vaga-… do import por JSON) recebe só os campos do robô."""
    ids = []
    for r in rows:
        ids += [r["id"], "mx-vaga-" + r["id"].removeprefix("jr-")]
    filtro = ",".join(f'"{i}"' for i in ids)
    status, _, raw = http("GET", f"{cfg['url']}/rest/v1/items?select=id,data,deleted&kind=eq.task"
                                 f"&id=in.({filtro})", _headers(cfg["key"], access))
    if status != 200:
        raise EscritorioError(f"leitura das tarefas recusada: HTTP {status}")
    lidos = json.loads(raw or b"[]")
    apagados = {e["id"] for e in lidos if e.get("deleted")}
    existe = {e["id"]: e["data"] for e in lidos if not e.get("deleted")}
    out = []
    for r in rows:
        mx = "mx-vaga-" + r["id"].removeprefix("jr-")
        if r["id"] in existe:
            alvo = r["id"]
        elif r["id"] in apagados:
            continue  # a pessoa apagou: o robô não ressuscita
        elif mx in existe:
            alvo = mx
        elif mx in apagados:
            continue
        else:
            out.append(r)
            continue
        data = dict(existe[alvo]) | {k: r["data"][k] for k in ROBO}
        out.append({**r, "id": alvo, "data": data})
    return out


def push(jobs: list[Job], minimo: int, today: str, path=CONFIG, http=urllib_http) -> int:
    path = Path(path)
    if not path.exists():
        raise EscritorioError("sem credencial: rode `python -m job_radar login` uma vez no terminal")
    rows = task_rows(jobs, minimo, today, json.loads(path.read_text()).get("user_id"))
    if not rows:
        return 0
    cfg, access = renovar(path, http)
    d = {"access_token": access}
    for r in rows:
        r["user_id"] = cfg["user_id"]
    rows = _mesclar_existentes(cfg, d["access_token"], rows, http)
    if not rows:
        return 0
    h = _headers(cfg["key"], d["access_token"]) | {"Prefer": "resolution=merge-duplicates,return=minimal"}
    status, _, raw = http("POST", f"{cfg['url']}/rest/v1/items?on_conflict=user_id,kind,id", h,
                          json.dumps(rows).encode())
    if status not in (200, 201, 204):
        raise EscritorioError(f"envio recusado: HTTP {status} {raw[:200]!r}")
    return len(rows)


def push_aviso(titulo: str, today: str, path=CONFIG, http=urllib_http) -> None:
    """Tarefa de aviso (ex.: fonte sem vaga nova) na área Carreira; 1 por dia (id fixo do dia)."""
    cfg, access = renovar(path, http)
    d = {"access_token": access}
    tid = f"jr-aviso-{today}"
    data = {"id": tid, "title": titulo, "due": today, "area": "carreira", "done": False, "doneAt": None,
            "top3Date": None, "createdAt": today,
            "desc": "Confira as fontes do job-radar e o alerta do LinkedIn (passo a passo no cofre)."}
    row = {"user_id": cfg["user_id"], "kind": "task", "id": tid, "data": data, "deleted": False}
    h = _headers(cfg["key"], d["access_token"]) | {"Prefer": "resolution=ignore-duplicates,return=minimal"}
    url = f"{cfg['url']}/rest/v1/items?on_conflict=user_id,kind,id"
    status, _, raw = http("POST", url, h, json.dumps([row]).encode())
    if status not in (200, 201, 204):
        raise EscritorioError(f"aviso recusado: HTTP {status}")
