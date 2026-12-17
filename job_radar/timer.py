"""Gera o timer diário do systemd --user (sem sudo). Instalar/ativar é com o usuário."""
import sys
from pathlib import Path

DESCRICAO = "job-radar: coleta 1x/dia e prepara a vaga do dia (nunca envia)"


def render_units(repo: Path, python: Path, hora: str = "07:00:00") -> tuple[str, str]:
    service = f"""[Unit]
Description={DESCRICAO}
Wants=network-online.target
After=network-online.target

[Service]
Type=oneshot
WorkingDirectory={repo}
# caminhos pessoais (CV, pasta de kits, termos) ficam fora do repo:
EnvironmentFile=-%h/.config/job-radar/env
# '-' = se o Reddit bloquear, segue para a vaga do dia com o que já houver
ExecStart=-{python} -m job_radar coletar --fonte reddit-rss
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


def instalar(imprimir: bool = False) -> int:
    repo = Path(__file__).resolve().parent.parent
    python = Path(sys.executable)
    service, timer = render_units(repo, python)
    if imprimir:
        print("# job-radar.service\n" + service + "\n# job-radar.timer\n" + timer)
        return 0
    pasta = Path.home() / ".config" / "systemd" / "user"
    pasta.mkdir(parents=True, exist_ok=True)
    (pasta / "job-radar.service").write_text(service)
    (pasta / "job-radar.timer").write_text(timer)
    print(f"Unidades gravadas em {pasta}. Agora: systemctl --user daemon-reload && "
          "systemctl --user enable --now job-radar.timer")
    return 0
