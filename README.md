# Drop

Solte suas planilhas. O Drop mascara os dados pessoais no navegador, cruza as tabelas e entrega um relatório com os achados que importam, cada um com o gráfico certo, em PDF ou link.

Monorepo: API Django (`apps/api`) + web Next.js (`apps/web`).

## Pré-requisitos

- Acesso ao projeto `drop` no Neon, ou Docker para um Postgres local
- [uv](https://docs.astral.sh/uv/) e Python 3.12
- Node 20+ e [pnpm](https://pnpm.io/)
- [make](https://www.gnu.org/software/make/) (Git Bash, scoop ou chocolatey). Sem make: `.\scripts\dev-up.ps1`

## Subir local

```powershell
copy .env.example .env
# OPENAI_API_KEY / GEMINI_API_KEY — necessários para o texto do relatório e a conversa

make dev
```

Isso roda migrate e seed no banco do `DATABASE_URL`. Em **dois terminais**:

```text
make api
make web
```

- Web: http://localhost:3000
- API: http://localhost:8000/health/
- OpenAPI: http://localhost:8000/api/schema/swagger-ui/

`DROP_ENV=local` (default): fila inline, email só no console, arquivos em `var/uploads/`. 
### Bancos

| Ambiente | Banco | Onde fica o endereço |
|---|---|---|
| Local | Neon, branch `develop` | `DATABASE_URL` no `.env` |
| Release (`drop.caldasdev.com.br`) | Neon, branch `homolog` | secret `drop-env` |
| Testes | SQLite em memória | – |

Para trabalhar sem internet, deixe o `DATABASE_URL` vazio e rode `make db` antes (Postgres no Docker). Não use **Reset from parent** na `homolog`: ele troca os dados dela pelos da `develop`.

API+DB no Docker: `make up`. Inclui a web (imagem de produção): `make up-full`.

## Como testar

### Automático

```text
make test
```

Ruff + pytest da API (CI mocka o LLM; não chama OpenAI/Gemini/Resend).

Web (em `apps/web`): `pnpm test`, `pnpm lint`, `pnpm typecheck`, `pnpm build`.

### Manual (fluxo feliz)

1. Abra http://localhost:3000 e escolha **Testar com um exemplo → Loja de luminárias Vaga-lume**.
2. Veja a proteção, e em menos de um minuto o relatório. Mova um bloco, desfaça, compartilhe e salve em PDF. Com as keys de LLM no `.env`, a IA escreve; sem elas, o texto é automático.
3. Abra **Perguntar aos dados** e tente "Qual o total do Sul em março?" e "Foque o relatório na região Sul". Sem conta, são 10 perguntas por relatório.
4. Em `/login`, peça o magic link. O email **não** sai: o atalho `dev_verify_url` aparece na tela e o link também no log da API. O relatório feito sem conta passa a ser seu quando você o abre de novo, e a conversa continua.

Para parar o Postgres: `make down`.

## Produção

Cloud Run (`drop-web` e `drop-api`), Neon, Cloud Tasks (IA) e Cloud Scheduler (limpeza e créditos).

- **Publicar:** envie uma branch `release/x.y.z`. O Cloud Build testa a configuração, migra o banco e publica.
- **Secrets:** um só, `drop-env`, com o conteúdo de um `.env`. A API não sobe se faltar algum valor obrigatório. Para trocar um valor, baixe, edite, envie e apague o arquivo local:

  ```bash
  gcloud secrets versions access latest --secret=drop-env --out-file=.env.production
  gcloud secrets versions add drop-env --data-file=.env.production
  ```

  O valor novo vale para as instâncias que subirem depois; publique de novo para trocar todas. Depois destrua a versão antiga, porque toda versão ativa é cobrada. Use aspas simples nos valores: `NOME='valor'`.
- **Infra e alertas:** `infra/gcp/setup.sh` cria ou atualiza o acesso ao bucket, a fila, os gatilhos, as verificações de disponibilidade, os alertas por e-mail e o painel. Pode rodar de novo sem duplicar nada.

  ```bash
  ALERT_EMAIL=voce@exemplo.com WEB_BASE_URL=https://seu-site bash infra/gcp/setup.sh
  ```

- **Logs:** a API escreve uma linha JSON por evento. No Logs Explorer, filtre por `severity>=ERROR` ou por `jsonPayload.event` (`job.succeeded`, `job.retry`, `job.failed`, `job.abandoned`, `llm.complete`).
- **Verificações:** `/health/live/` não usa o banco, para o Neon poder dormir. `/health/` testa o banco.

### Envio protegido

`apps/web/lib/protection` lê e mascara os arquivos no navegador, e só o resultado vai para `POST /api/uploads/`. A API confere de novo e recusa o envio se ainda achar CPF, CNPJ ou e-mail. As regras dos dois lados precisam mudar juntas (`patterns.ts` e `core/services/personal_data.py`).

As tabelas são apagadas pela limpeza do Cloud Scheduler: depois de 24 horas para quem não tem conta e de `PROTECTED_UPLOAD_TTL_DAYS` dias (padrão 7) para quem tem.

## Como nasce um relatório

1. O navegador lê e mascara os arquivos (`apps/web/lib/protection`) e guarda os nomes reais nele mesmo (`lib/originals.ts`).
2. `POST /api/uploads/` recebe só as tabelas mascaradas e já cria o relatório.
3. O motor cruza as colunas e descarta coincidências (`core/services/findings`).
4. A IA escolhe de 3 a 5 achados e escreve (`core/services/report/compose.py`). Ela nunca digita um número: usa uma marca, e o código põe o valor. Texto com número digitado, marca desconhecida ou frase no sentido errado volta para ela corrigir (`check.py`). Se a IA não responder, sai um texto automático e os créditos voltam.
5. A página `/relatorios/<id>` mostra, edita, compartilha e imprime.

As tabelas mascaradas são apagadas no prazo; o relatório de quem tem conta fica.

### A conversa

O painel ao lado do relatório responde perguntas e muda o relatório (`core/services/report/chat.py`). É um agente com quatro ferramentas:

| Ferramenta | O que faz |
|---|---|
| `query_data` | Consulta SQL nas tabelas mascaradas, em um DuckDB só de leitura, sem acesso a arquivos ou rede (`query.py`) |
| `find_in_part` | Refaz a busca de achados só em uma parte dos dados, como uma região |
| `make_chart` | Faz um gráfico com o resultado de uma consulta |
| `edit_report` | Muda textos e blocos, com a mesma conferência do primeiro texto |

Quando uma consulta compara anos ou meses e um deles está incompleto, o código refaz a mesma conta só com os dias que todos têm, e a resposta precisa avisar (`periods.py`). Sem isso, seis meses de 2025 contra 2026 inteiro parecem um grande crescimento.

Cada número da resposta é comparado com o que as ferramentas devolveram (`numbers.py`). Se nada o explica, a resposta volta para a IA; se ela insistir, a tela avisa. "Ver a conta" mostra a consulta. Um nome digitado na pergunta vira código no navegador antes de sair (`apps/web/lib/real-names.ts`).

### Sem conta

Ninguém paga pela IA de quem não tem conta, então há três limites (`core/services/limits.py`):

| Limite | Padrão | Variável |
|---|---|---|
| Perguntas por relatório | 10 | `ANONYMOUS_QUESTIONS_PER_REPORT` |
| Perguntas por visitante, por hora | 30 | `RATE_LIMIT_ANON_CHAT_PER_HOUR` |
| Relatórios e perguntas por dia, de todos os visitantes juntos | 300 | `ANONYMOUS_AI_JOBS_PER_DAY` |

O último segura o custo. Depois dele, o relatório sem conta ainda sai, com texto automático.

O visitante é reconhecido pelo IP, que o site repassa à API. Quem chama a API direto pode inventar um IP, e por isso só o limite do dia protege o custo. Os IPs são apagados depois de um dia.

## Resultados dos testes

A página `/resultados` mostra o que o Drop acha, inventa e erra em duas empresas fictícias com respostas conhecidas. Um programa mede tudo e grava os números dela em `apps/web/app/resultados/results.json`:

```powershell
uv run --directory apps/api python ../../examples/measure.py
```

Com a IA de verdade, custa cerca de US$ 0,20 e leva uns 10 minutos. Para medir só uma parte, escreva o nome dela (`patterns`, `errors`, `chance`, `protection`, `reports`, `questions` ou `changes`). Para testar uma pergunta sem gravar nada, use `--ask "parte da pergunta"`.

As perguntas ficam em `examples/questions.py`. As do grupo `new` nunca ajudaram a ajustar a IA. Se uma delas levar a uma mudança nas instruções, passe-a para o grupo `tuned` e escreva outras.

## Makefile

| Target | Ação |
|--------|------|
| `make dev` | migrate + seed |
| `make db` | Postgres local no Docker (opcional) |
| `make api` / `make web` | API e Next no host |
| `make test` | ruff + pytest |
| `make up` / `make up-full` | stack Docker |
| `make down` / `make logs` | para / logs |

## Estrutura

```
apps/api         Django + DRF (uv)
apps/web         Next.js + shadcn
packages/ai      LLM OpenAI / Gemini
infra/cloudbuild
contracts        Formatos trocados entre navegador, API e relatório
examples         Empresa fictícia, o gabarito dela e o programa que mede o Drop
```

## Docs

- [Documento base](docs/BASE_DO_PROJETO.md)
- [Desenvolvimento local](docs/architecture/local-dev.md) (env, `DROP_ENV`, LLM)
- [Deploy](docs/runbooks/deploy.md)
- [AGENTS.md](AGENTS.md)
