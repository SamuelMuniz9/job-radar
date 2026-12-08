# job-radar 🎯

Radar **semiautomático** de vagas DevOps/Cloud Júnior 100% remotas + rascunho semanal de post.
O robô **busca, dá nota e prepara**. Quem decide, aplica e publica é a pessoa — sempre.

[![CI](../../actions/workflows/ci.yml/badge.svg)](../../actions/workflows/ci.yml)

## O que faz
| Etapa | Onde roda | Saída |
|---|---|---|
| Lê r/devopsjobs **[Hiring]** (API oficial, só leitura) | GitHub Actions, cron 07:00 BRT | artifact `vagas-reddit` (7 dias) |
| Lê alertas de vaga que **já chegaram no Gmail** (LinkedIn, Indeed…) | PC, assistente com conector só leitura | `vagas_gmail.json` |
| Junta, tira repetidas, barra golpe, dá **nota 0–100** com motivos | PC | JSON que o app pessoal importa + nota `.md` |
| Junta os estudos da semana num **rascunho de post** e checa privacidade | PC | `.md` para aprovar |

```mermaid
flowchart LR
  A[Actions cron] -->|API oficial, GET| R[(r/devopsjobs)]
  A --> J[vagas_reddit.json]
  G[(Gmail: marcador vagas)] -->|conector só leitura| C[PC / Central]
  J -->|gh run download| C
  C -->|nota ≥ 70| E[App pessoal: fila do dia]
  E --> P{{Pessoa decide e aplica}}
```

### Nota (config.toml)
remoto Brasil/LATAM/worldwide **30** · júnior **20** · stack (AWS, Docker, Linux, CI/CD, Terraform…) **30** ·
PJ/contractor **10** · inglês ok **10**. Mínimo para a fila: **70**. Remoto só EUA/UE/UK sem “worldwide”: teto **40**.
Golpe (taxa, Telegram/WhatsApp, cripto): **0**. Ajuste local em `config.local.toml` (ignorado pelo git).

## Riscos de ban e por que são baixos
- **LinkedIn — zero contato.** Nada de login, scraping, extensão ou auto-apply (os termos proíbem e dão ban).
  O projeto só lê **e-mails de alerta que o próprio LinkedIn mandou**; os links são só exibidos. Quem clica é a pessoa.
- **Reddit — só leitura pela API oficial.** OAuth *application-only* (app “script”, sem senha da conta),
  **1 GET por subreddit por dia**, pausa entre chamadas, respeita `x-ratelimit-*`, para no 1º 429 (não insiste) e
  usa User-Agent no formato exigido (`linux:job-radar:vX (by /u/usuario)`). Nunca posta, comenta, vota ou manda DM.
  Conta separada, só para o app.
- **Gmail — fora da nuvem.** O token do Gmail **não** vai para o GitHub; a leitura acontece no PC, só no marcador `vagas`.
- **Instagram/LinkedIn (posts) — agendamento manual** nas ferramentas oficiais (Meta Business Suite e agendador nativo).
- **Volume humano:** sem candidatura em massa; CV/carta só quando a pessoa pede.

## Privacidade (repo público)
- Nenhum dado pessoal aqui: CV, perfil, contatos e nomes de empregador ficam **fora do repo** (cofre pessoal).
- `.gitignore` bloqueia `vagas_*.json`, `gmail_alertas*.json`, `cv*`, `perfil*`, `termos_proibidos*`, `*.local.toml`.
- **gitleaks** varre o histórico inteiro no CI; testes só usam valores `falso_*`.
- `checar` barra nome do empregador/clientes (lista fora do repo), IP, e-mail e segredos em post e carta.

## Configurar (uma vez)
1. Reddit (conta separada): <https://www.reddit.com/prefs/apps> → *create app* → tipo **script** →
   redirect `http://localhost:8080`. Anote o *client id* (abaixo do nome) e o *secret*.
2. GitHub → repo → *Settings → Secrets and variables → Actions*: `REDDIT_CLIENT_ID`, `REDDIT_CLIENT_SECRET`,
   `REDDIT_USERNAME`. **Nunca** no código, no chat ou em arquivo.
3. Gmail: criar filtro para os alertas (ex.: `from:(jobalerts-noreply@linkedin.com OR alert@indeed.com)`) →
   aplicar marcador **vagas**.
4. Rodar uma vez: *Actions → Radar de vagas → Run workflow*.

## Uso local
```bash
python -m venv .venv && .venv/bin/pip install -e ".[dev]"
.venv/bin/pytest -q
python -m job_radar gmail --entrada ~/Downloads/gmail_alertas.json --out out/vagas_gmail.json
python -m job_radar juntar out/*.json --escritorio ~/Downloads/vagas_IA.json --md out/hoje.md
python -m job_radar post-brief --cofre ~/cofre --out out/rascunho.md
python -m job_radar checar out/rascunho.md --termos ~/cofre/Carreira/termos_proibidos.txt
```
Rotina completa do assistente: [docs/CENTRAL.md](docs/CENTRAL.md).

## Decisões (e o que isso mostra de DevOps)
- **Cron no GitHub Actions** com segredos no GitHub Secrets, `permissions: contents: read`, `timeout-minutes` e `concurrency`.
- **CI**: ruff + pytest + gitleaks no histórico completo. Stdlib only (zero dependência em runtime).
- **Menor privilégio**: o segredo mais sensível (Gmail) nunca sai do PC; o Reddit usa token só leitura.
- **Falha segura**: erro/429 para o job (o GitHub avisa por e-mail) e nada parcial chega na fila.
- **Por que não scraping**: risco de ban e termos de uso > ganho. Fontes oficiais ou e-mail.
- Fase 2: `[For Hire]` como rascunho manual, mais fontes por RSS/API oficial, métricas semanais.
