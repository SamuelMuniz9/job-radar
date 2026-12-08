# Rotina da Central (PC pessoal)

> Roda no PC, com o conector do Gmail **só leitura**. Nada aqui aplica, publica ou envia mensagem.

## Vagas (todo dia, quando o PC liga)
1. Gmail: buscar `label:vagas newer_than:2d` (o filtro/marcador a pessoa cria no próprio Gmail).
2. Salvar os e-mails em `~/Downloads/gmail_alertas.json` no formato
   `[{"from": "...", "subject": "...", "date": "ISO", "body": "texto puro"}]`.
3. O Reddit já foi lido às 07:00 pelo timer (`~/.local/share/job-radar/vagas_reddit.json`). Se o log mostrar
   429/bloqueio (`journalctl --user -u job-radar`), seguir só com o Gmail — **não** rodar `--forcar` no mesmo dia.
4. No repo:
   ```bash
   D=~/.local/share/job-radar
   .venv/bin/python -m job_radar gmail --entrada ~/Downloads/gmail_alertas.json --out $D/vagas_gmail.json
   .venv/bin/python -m job_radar juntar $D/vagas_reddit.json $D/vagas_gmail.json \
     --escritorio ~/Downloads/vagas_IA.json --md "<cofre>/Carreira/Vagas/$(date +%F).md"
   ```
5. A pessoa abre o app Escritório → Conta → **Importar da Matriz** → `vagas_IA.json` (id estável: importar 2× não duplica).
6. Apagar `~/Downloads/gmail_alertas.json` depois de usar.

## Preparar candidatura (quando a pessoa toca "Preparar")
- Ler a vaga + CV mestre (`<cofre>/Carreira/Candidaturas/`), gerar CV e carta **PT + EN** em
  `<cofre>/Carreira/Candidaturas/AAAA-MM-DD_<empresa>/`.
- Rodar `python -m job_radar checar <arquivo> --termos <cofre>/Carreira/termos_proibidos.txt` antes de entregar.
- Quem abre o link e aplica é a pessoa.

## Post da semana (domingo 19h)
```bash
python -m job_radar post-brief --cofre "<cofre>" --out "<cofre>/Carreira/Ideias_de_Posts/$(date +%F)_rascunho.md"
```
- Escrever o rascunho nas seções `## LinkedIn` e `## Instagram`, rodar `checar`, avisar a pessoa.
- Ele aprova, agenda o LinkedIn (agendador nativo) e o Instagram (Meta Business Suite).
