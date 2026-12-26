"""Gera o timer diário do systemd --user (sem sudo). Instalar/ativar é com o usuário."""
import sys
from pathlib import Path

DESCRICAO = "job-radar: coleta 1x/dia e prepara a vaga do dia (nunca envia)"
# No systemd --user, network-online.target não espera a rede de verdade: ao acordar da suspensão às 07:00 o DNS
# ainda não resolve (erro "Name or service not known" em 25 e 26/12). Espera até 5 min pelo DNS antes de rodar.
ESPERA_REDE = ("ExecStartPre=/bin/sh -c 'for i in $$(seq 30); do getent hosts api.github.com >/dev/null && exit 0; "
               "sleep 10; done; echo sem rede apos 5 min >&2'")


def render_units(repo: Path, python: Path, hora: str = "07:00:00") -> tuple[str, str]:
    service = f"""[Unit]
Description={DESCRICAO}
Wants=network-online.target
After=network-online.target

[Service]
Type=oneshot
WorkingDirectory={repo}
{ESPERA_REDE}
# caminhos pessoais (CV, pasta de kits, termos) ficam fora do repo:
EnvironmentFile=-%h/.config/job-radar/env
# '-' = se a coleta falhar, segue para a vaga do dia com o que já houver
ExecStart=-{python} -m job_radar coletar --fonte todas
ExecStart={python} -m job_radar vaga-do-dia
Nice=10
"""
    timer = f"""[Unit]
Description=Agenda diária do job-radar

[Timer]
OnCalendar=*-*-* {hora}
Persistent=true
RandomizedDelaySec=10min

[Install]
WantedBy=timers.target
"""
    return service, timer


def render_aplicador(repo: Path, python: Path, minutos: int = 2) -> tuple[str, str]:
    service = f"""[Unit]
Description=job-radar: aplicador assistido (fila do Escritório → Claude no PC; nunca envia candidatura)
Wants=network-online.target
After=network-online.target

[Service]
Type=oneshot
WorkingDirectory={repo}
EnvironmentFile=-%h/.config/job-radar/env
# o CLI do Claude fica em ~/.local/bin (login do próprio PC, sem chave de API)
Environment=PATH=%h/.local/bin:/usr/local/bin:/usr/bin:/bin
{ESPERA_REDE}
ExecStart={python} -m job_radar aplicador
TimeoutStartSec=30min
Nice=10
"""
    timer = f"""[Unit]
Description=Aplicador assistido: olha a fila a cada {minutos} min

[Timer]
OnBootSec=2min
OnUnitActiveSec={minutos}min
Persistent=true

[Install]
WantedBy=timers.target
"""
    return service, timer


def instalar(imprimir: bool = False, aplicador: bool = False) -> int:
    repo = Path(__file__).resolve().parent.parent
    python = Path(sys.executable)
    nome = "job-radar-aplicador" if aplicador else "job-radar"
    service, timer = (render_aplicador if aplicador else render_units)(repo, python)
    if imprimir:
        print(f"# {nome}.service\n" + service + f"\n# {nome}.timer\n" + timer)
        return 0
    pasta = Path.home() / ".config" / "systemd" / "user"
    pasta.mkdir(parents=True, exist_ok=True)
    (pasta / f"{nome}.service").write_text(service)
    (pasta / f"{nome}.timer").write_text(timer)
    print(f"Unidades gravadas em {pasta}. Agora: systemctl --user daemon-reload && "
          f"systemctl --user enable --now {nome}.timer")
    return 0
