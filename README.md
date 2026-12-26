# job-radar 🎯

Radar **semiautomático** de vagas DevOps/Cloud Júnior 100% remotas + rascunho semanal de post.
O robô **busca, dá nota e prepara**. Quem decide, aplica e publica é a pessoa — sempre.

[![CI](../../actions/workflows/ci.yml/badge.svg)](../../actions/workflows/ci.yml)

## Fontes (21/12/2026)
Todas por **API pública**, só leitura, sem login, 1 leitura por dia, com User-Agent identificado:
[Remotive](https://remotive.com) (categoria devops) · [Remote OK](https://remoteok.com) (tag devops; vagas linkam
de volta ao Remote OK, como pedem os termos deles) · job boards públicos no **Lever** e no **Greenhouse** (lista em
`config.toml`) · alertas que já chegam no Gmail. **Reddit desligado** (o RSS de r/devopsjobs dá 404). Gupy fica de fora:
não tem API pública oficial para candidatos. Sem vaga nova por mais de 3 dias → aviso no Escritório.

## O que faz
| Etapa | Onde roda | Saída |
|---|---|---|
| Lê r/devopsjobs **[Hiring]** pelo **RSS público** (sem app, sem login) | PC, `systemd --user` timer 07:00, 1×/dia | `~/.local/share/job-radar/` |
| Lê alertas de vaga que **já chegaram no Gmail** (LinkedIn, Indeed, Catho…) | PC, assistente com conector só leitura | `vagas_gmail.json` |
| Junta, tira repetidas, barra golpe, dá **nota 0–100** com motivos | PC | `vagas_IA.json` (app pessoal importa) + nota `.md` |
| Junta os estudos da semana num **rascunho de post** e checa privacidade | PC | `.md` para aprovar |
| **CI**: lint + testes + gitleaks | GitHub Actions | badge verde |

```mermaid
flowchart LR
  T[systemd --user timer 07:00] --> C[job_radar coletar]
  C -->|1 GET/dia, RSS público| R[(r/devopsjobs)]
  G[(Gmail: marcador vagas)] -->|conector só leitura| J[job_radar juntar]
  C --> J
  J -->|nota ≥ 70| E[App pessoal: fila do dia]
  E --> P{{Pessoa decide e aplica}}
```

### Nota (config.toml)
remoto Brasil/LATAM/worldwide **30** · júnior **20** · stack (AWS, Docker, Linux, CI/CD, Terraform…) **30** ·
PJ/contractor **10** · inglês ok **10**. Mínimo para a fila: **70**. Remoto só EUA/UE/UK sem “worldwide”: teto **40**.
Golpe (taxa, Telegram/WhatsApp, cripto): **0**. Ajuste local em `config.local.toml` (ignorado pelo git).

## Riscos de ban e por que são baixos
- **LinkedIn — zero contato.** Nada de login, scraping, extensão ou auto-apply (os termos proíbem e dão ban).
  O projeto só lê **e-mails de alerta que o próprio LinkedIn mandou**; os links são só exibidos. Quem clica é a pessoa.
- **Reddit — nenhuma conta envolvida.** Lê o **feed RSS público**, que o Reddit oferece para leitores de feed:
  sem app, sem login, sem cookie, então **não há conta para ser banida**. 1 GET por subreddit por dia (arquivo de
  estado), pausa entre chamadas e User-Agent descritivo. Se vier **429/403/404**, para na hora e só tenta no dia seguinte.
  Roda no PC porque IP de nuvem costuma ser bloqueado. Pior caso: o feed falha naquele dia.
  *(Há um coletor pela API oficial (`job_radar reddit`), desligado: o Reddit não libera app para conta nova.)*
- **Gmail — fora da nuvem.** O token do Gmail **não** vai para o GitHub; a leitura acontece no PC, só no marcador `vagas`.
- **Instagram/LinkedIn (posts) — agendamento manual** nas ferramentas oficiais (Meta Business Suite e agendador nativo).
- **Volume humano:** sem candidatura em massa; CV/carta só quando a pessoa pede.

## Privacidade (repo público)
- Nenhum dado pessoal aqui: CV, perfil, contatos e nomes de empregador ficam **fora do repo** (cofre pessoal).
- `coletar` **recusa** gravar dentro do repo; `.gitignore` bloqueia `vagas_*.json`, `gmail_alertas*.json`, `cv*`,
  `perfil*`, `termos_proibidos*`, `*.local.toml`.
- **gitleaks** varre o histórico inteiro no CI; testes só usam valores falsos.
- `checar` barra nome do empregador/clientes (lista fora do repo), IP, e-mail e segredos em post e carta.

## Instalar no PC (sem sudo)
```bash
python3 -m venv .venv && .venv/bin/pip install -e ".[dev]"
.venv/bin/python -m job_radar instalar-timer          # grava ~/.config/systemd/user/job-radar.{service,timer}
systemctl --user daemon-reload && systemctl --user enable --now job-radar.timer
systemctl --user list-timers job-radar.timer          # conferir próximo disparo
```
`Persistent=true`: se o PC estava desligado às 07:00, roda assim que ligar. Log: `journalctl --user -u job-radar`.

## Uso manual
```bash
.venv/bin/python -m job_radar coletar --fonte reddit-rss          # 1×/dia; --forcar ignora o limite
.venv/bin/python -m job_radar gmail --entrada ~/Downloads/gmail_alertas.json --out ~/.local/share/job-radar/vagas_gmail.json
.venv/bin/python -m job_radar juntar ~/.local/share/job-radar/vagas_*.json --escritorio ~/Downloads/vagas_IA.json
.venv/bin/python -m job_radar post-brief --cofre ~/cofre --out ~/cofre/rascunho.md
.venv/bin/python -m job_radar checar ~/cofre/rascunho.md --termos ~/cofre/Carreira/termos_proibidos.txt
```
Rotina completa do assistente: [docs/CENTRAL.md](docs/CENTRAL.md).

## Envio direto ao Escritório
O `coletar` (e o timer) e o `importar-json` gravam as vagas com nota ≥ mínimo **direto no app pessoal** (Supabase),
como tarefas da área Carreira: `🎯 <nota> · <cargo> · <empresa>`, prazo hoje, link e motivos na nota.
Sem credencial ou com erro, nada se perde: o JSON continua sendo gravado e o motivo vai para o log.

```bash
.venv/bin/python -m job_radar login                          # uma vez, no terminal: URL, publishable key, e-mail, senha
.venv/bin/python -m job_radar coletar --forcar               # testa: coleta e envia
.venv/bin/python -m job_radar importar-json vagas_gmail.json # sobe um JSON pronto (ex.: alertas do Gmail)
```

- **Sem chave secreta:** só a *publishable key* + login do próprio usuário; `service_role`/`sb_secret_` são recusadas.
  A RLS do banco (`auth.uid() = user_id`) limita tudo à própria conta.
- **Nada sobrescreve:** insert com `resolution=ignore-duplicates` e id estável (`jr-<hash da vaga>`).
  Vaga que você concluiu ou editou no app fica como está.
- **Risco:** o *refresh token* fica no PC, em `~/.config/job-radar/supabase.json` (chmod 600). A senha e o
  access token nunca são gravados. Quem copiar esse arquivo consegue agir como você no app até o token ser revogado.
- **Como revogar:** Supabase → Authentication → Users → seu usuário → **Sign out all sessions**
  (ou trocar a senha). Depois apague o arquivo e rode `login` de novo.

## Decisões (e o que isso mostra de DevOps)
- **Agendamento sem root**: `systemd --user` timer com `Persistent=true` e `RandomizedDelaySec`; unidades geradas e
  validadas por teste (`systemd-analyze verify`).
- **CI**: ruff + pytest + gitleaks no histórico completo. Stdlib only (zero dependência em runtime).
- **Menor privilégio**: nenhuma credencial do Reddit; o segredo mais sensível (Gmail) nunca sai do PC.
- **Falha segura**: 429/bloqueio para o coletor, conta como a leitura do dia e nada parcial chega na fila.
- **Plano B documentado**: API oficial pronta, desligada até haver app aprovado (workflow manual e condicional).
- **Por que não scraping**: risco de ban e termos de uso > ganho. Só fontes oficiais, feed público ou e-mail.
- Fase 2: `[For Hire]` como rascunho manual, mais fontes por RSS/API oficial, métricas semanais.


OBS:
Construído com apoio de IA (Claude Code), revisado e testado por mim

---
Built with AI assistance (Claude Code); designed, reviewed and tested by me.

## Aplicador assistido (o celular pede, o PC prepara, **você** envia)
- O app Escritório grava um pedido (`items`, kind `vaga_pedido`) com link, texto colado ou print.
- `python -m job_radar aplicador` (timer `instalar-timer --aplicador`, a cada 2 min) processa o pedido:
  - lê a vaga (nunca abre LinkedIn/Indeed/Glassdoor; pede o texto);
  - roda o `claude -p` **já logado no PC** (sem chave de API no código ou no celular);
  - adapta o CV mestre, gera a carta, as respostas e as perguntas de entrevista;
  - calcula a **aderência no código**: obrigatório pesa 2 e desejável pesa 1; o que é só estudo conta metade;
  - marca alerta de **possível invenção**: skill da vaga que não existe no CV mestre, número novo, estudo virando experiência;
  - gera o PDF de 1 página com o Chrome headless;
  - devolve o resultado (kind `vaga_resultado`).
- **Nada é enviado a site nenhum.** O clique final é sempre seu.
- Bancada local: `python -m job_radar aplicador --teste vaga.txt https://empresa.com/vaga --saida /tmp/kits`
