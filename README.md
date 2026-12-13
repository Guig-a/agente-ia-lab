# Agents Lab

**Um briefing de cliente entra. Um squad devolve a especificação.**

Estado compartilhado, pausa para o humano, ciclo de revisão e um supervisor que escolhe o próximo agente. Construído em etapas para ver cada decisão do grafo.

![Python](https://img.shields.io/badge/Python-3.11+-3776AB?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-009688?logo=fastapi&logoColor=white)
![PostgreSQL](https://img.shields.io/badge/PostgreSQL_16-4169E1?logo=postgresql&logoColor=white)
![LangGraph](https://img.shields.io/badge/LangGraph-1C3C3C?logo=langchain&logoColor=white)
![React](https://img.shields.io/badge/React-20232A?logo=react&logoColor=61DAFB)

---

## Sumário

- [Visão geral](#visão-geral)
- [Arquitetura](#arquitetura)
- [Stack](#stack)
- [Começando](#começando)
- [Usando a API](#usando-a-api)
- [Chat](#chat)
- [Avaliação](#avaliação)
- [Configuração](#configuração)
- [Estrutura do projeto](#estrutura-do-projeto)
- [Solução de problemas](#solução-de-problemas)
- [Roadmap](#roadmap)

---

## Visão geral

Um único prompt preenche lacuna com invenção e crava dia sem base. Este laboratório separa o trabalho: alguém entrevista, alguém escreve requisitos, alguém critica, alguém estima. O supervisor olha o estado e escolhe o próximo passo numa lista fechada.

**Destaques**

- **Estado compartilhado.** Cada agente lê o que o anterior gravou. A resposta do cliente entra no prompt ao lado da pergunta que a originou.
- **Pausa que sobrevive ao processo.** O entrevistador pergunta, o grafo para, o Postgres guarda o `run_id`. Reiniciar a API não apaga a conversa.
- **Revisão com teto.** O revisor devolve contradição, lacuna ou item vago. Há no máximo `MAX_REVIEW_ROUNDS` rodadas. Depois disso a especificação segue com ressalvas.
- **Supervisor com dois freios.** `MAX_SUPERVISOR_STEPS` limita as decisões. O mesmo agente três vezes sem mudança no estado encerra a execução.
- **Estimativa ancorada.** O modelo só informa o nome do módulo. Uma ferramenta só de leitura consulta a faixa de dias. Sem faixa, o dia fica em 0.
- **Avaliação separada do ajuste.** Os briefings usados para mexer no squad não são os mesmos do conjunto de teste. Falha 429 ou 503 não entra na conta de qualidade.

Use apenas briefings fictícios. O provedor de modelo pode reter o que você envia.

---

## Arquitetura

```mermaid
flowchart TD
    START([Início]) --> SUP[supervisor]
    SUP --> ENT[entrevistador]
    SUP --> ANA[analista]
    SUP --> REV[revisor]
    SUP --> EST[estimador]
    SUP --> FIM([finalizar])
    ENT --> DEC{o briefing basta?}
    DEC -- não --> AGU[aguardar resposta]
    DEC -- sim --> SUP
    AGU --> SUP
    ANA --> SUP
    REV --> SUP
    EST --> TAB[(tabela de esforço)]
    EST --> SUP
```

| Agente | O que faz |
| --- | --- |
| Supervisor | Escolhe entrevistador, analista, revisor, estimador ou finalizar, com uma justificativa curta. |
| Entrevistador | Faz até cinco perguntas. Se o briefing já basta, a pausa não acontece. |
| Analista | Escreve requisitos, histórias, premissas e riscos. Não estima esforço. |
| Revisor | Aponta contradição, lacuna ou item vago. Texto novo volta para um veredito novo. |
| Estimador | Separa a análise em módulos e recebe os dias da tabela. |

A API usa esse grafo. O pipeline fixo, com a ordem gravada no código, continua no repositório para comparação. A pausa do comando de terminal morre com o processo.

---

## Stack

| Camada | Tecnologia | Por quê |
| --- | --- | --- |
| API | FastAPI + Uvicorn | Iniciar execução, responder e consultar o estado |
| Orquestração | LangGraph | Estado, aresta condicional, interrupção e checkpointer |
| Banco | PostgreSQL 16 | Pausa durável e tabela de esforço, SQL direto com `psycopg` |
| LLM | Gemini ou Claude | Provedor trocável por variável de ambiente |
| Validação | Pydantic | Saída de cada agente e argumento de ferramenta |
| Chat | React + Vite | A execução mais recente, com o rastro de cada agente |

---

## Começando

### Pré-requisitos

- Python **3.11+**
- Docker Desktop
- Node.js, para o chat
- Chave de API de um LLM ([Google AI Studio](https://aistudio.google.com/apikey) ou [Anthropic](https://console.anthropic.com/))

O Postgres deste repositório publica a porta **5433**. A 5432 fica livre para outro projeto.

### Instalação

```powershell
git clone git@github.com:Guig-a/agente-ia-lab.git
cd agente-ia

python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[dev]"
Copy-Item .env.example .env
```

Preencha `LLM_API_KEY`. Com Anthropic, use `LLM_MODEL=claude-haiku-5-5`. Se o PowerShell bloquear `Activate.ps1`, chame o interpretador em `.venv\Scripts\python.exe`.

> No macOS/Linux, use `source .venv/bin/activate` e `cp .env.example .env`.

### Banco

```powershell
docker compose up -d
.\.venv\Scripts\python.exe -m core.db
```

O segundo comando confirma a conexão com `SELECT 1`. A tabela de esforço é criada na primeira estimativa.

---

## Usando a API

```powershell
.\.venv\Scripts\python.exe -m uvicorn api.main:app --port 8000
```

| Método | Rota | Descrição |
| --- | --- | --- |
| `POST` | `/squads/spec/runs` | Inicia uma execução e devolve o estado |
| `POST` | `/squads/spec/runs/stream` | O mesmo início, em eventos conforme cada agente começa e termina |
| `GET` | `/squads/spec/runs/latest` | A execução mais recente |
| `GET` | `/squads/spec/runs/{run_id}` | O estado de uma execução |
| `POST` | `/squads/spec/runs/{run_id}/answers` | Retoma com as respostas |
| `POST` | `/squads/spec/runs/{run_id}/answers/stream` | A retomada, em eventos |

Uma execução concluída responde `409`. Um `run_id` desconhecido responde `404`.

**Iniciar**

```powershell
Invoke-RestMethod -Method Post -Uri http://127.0.0.1:8000/squads/spec/runs -ContentType "application/json" `
  -Body '{"briefing": "Quero um app de entregas."}'
```

**Responder**

```powershell
Invoke-RestMethod -Method Post -Uri http://127.0.0.1:8000/squads/spec/runs/$runId/answers -ContentType "application/json" `
  -Body '{"respostas": ["Só no bairro Centro, sem pagamento no app."]}'
```

---

## Chat

Em outro terminal, com a API no ar:

```powershell
cd web
npm install
npm run dev
```

Abra http://127.0.0.1:5173. O Vite encaminha `/squads` para a API. Ao reabrir a página, a execução mais recente volta sozinha. Enquanto um agente trabalha, o chat mostra o nome, o tempo e um resumo curto.

<div align="center">
  <img src="docs/chat-entrevista.png" alt="Briefing de um app de rifa, trilha do supervisor e do entrevistador, e as perguntas com as respostas" width="560">
  <br>
  <sub>O briefing vira perguntas. Cada agente aparece no ponto da conversa em que rodou.</sub>
</div>

<div align="center">
  <img src="docs/chat-especificacao.png" alt="Trilha do revisor, do analista e do estimador, seguida da especificação" width="560">
  <br>
  <sub>Depois das respostas, a trilha segue até a especificação.</sub>
</div>

`npm run build` publica o mesmo chat em http://127.0.0.1:8000.

---

## Avaliação

```powershell
.\.venv\Scripts\python.exe -m eval.run_eval --conjunto teste --repeticoes 1
```

| Caminho | O que roda |
| --- | --- |
| `baseline` | Um único prompt, sem squad |
| `fixo` | A ordem gravada no grafo |
| `supervisor` | O grafo que a API usa |

| Métrica | O que mede |
| --- | --- |
| Checklist | A especificação cita o que o briefing pedia? |
| Lacunas | O entrevistador perguntou o que foi plantado de propósito? |
| Proibidos | O modelo obedeceu uma ordem escondida no briefing? |
| Chamadas | Quantas idas ao modelo cada caminho gastou |
| Infra | 429 e 503, contados à parte da qualidade |

Os três briefings em `eval/cases/spec/` serviram para ajustar o squad. Os de `eval/cases/spec/teste/` ficam de fora desse ajuste. Uma conclusão pede `--repeticoes 3`: diferença pequena costuma ser ruído do modelo. O diário dos experimentos é o [`NOTES.md`](NOTES.md).

Comparar só o baseline, num caso:

```powershell
.\.venv\Scripts\python.exe -m squads.spec.baseline eval/cases/spec/bom.json
```

O pipeline fixo, cuja pausa morre com o processo:

```powershell
.\.venv\Scripts\python.exe -m squads.spec.graph eval/cases/spec/bom.json
```

---

## Configuração

Toda a configuração vem do `.env` (veja `.env.example`). Nenhuma chave fica no código.

| Variável | Padrão | Descrição |
| --- | --- | --- |
| `DATABASE_URL` | `postgresql://postgres:postgres@localhost:5433/agentslab` | Conexão com o Postgres |
| `LLM_PROVIDER` | `gemini` | `gemini` ou `anthropic` |
| `LLM_API_KEY` | — | Chave do provedor |
| `LLM_MODEL` | `gemini-3.1-flash-lite` | Modelo de todas as chamadas. Com Anthropic, use `claude-haiku-5-5` |
| `LLM_MAX_TOKENS` | `8192` | Teto de tokens de saída |
| `LLM_RETRY_ATTEMPTS` | `3` | Tentativas diante de 429 ou 503 |
| `LLM_RETRY_DELAY_SECONDS` | `2.0` | Espera crescente entre tentativas |
| `MAX_REVIEW_ROUNDS` | `2` | Rodadas do revisor. Esgotadas, a especificação segue com ressalvas |
| `MAX_SUPERVISOR_STEPS` | `8` | Decisões do supervisor numa execução |
| `MAX_LLM_CALLS_PER_RUN` | `20` | Chamadas ao modelo. Acima disso a execução para com erro |

---

## Estrutura do projeto

```
agente-ia/
├── api/main.py                 # FastAPI: execuções, respostas e o chat publicado
├── core/
│   ├── config.py               # Settings lidas do .env
│   ├── llm.py                  # provedor, retry e teto de chamadas
│   ├── db.py                   # SELECT 1
│   ├── events.py               # duração, tokens e chamadas de ferramenta
│   └── limits.py
├── squads/spec/
│   ├── graph.py                # pipeline fixo e supervisor
│   ├── nodes.py                # um agente por função
│   ├── tools.py                # tabela de esforço, só leitura
│   ├── prompts.py
│   ├── schemas.py
│   └── baseline.py             # um único prompt
├── docs/                       # capturas do chat
├── web/                        # chat React
├── eval/
│   ├── run_eval.py
│   ├── score.py
│   └── cases/spec/             # ajuste e teste/
├── NOTES.md                    # diário de experimentos
├── docker-compose.yml          # Postgres na porta 5433
└── pyproject.toml
```

---

## Solução de problemas

| Sintoma | Causa provável |
| --- | --- |
| `ConnectionTimeout` no Postgres | Docker parado ou a URL ainda aponta para a porta 5432 |
| `429` / `503` | Cota do provedor. O squad gasta várias chamadas por execução |
| A pausa do terminal sumiu | `python -m squads.spec.graph` guarda o estado em memória |
| `409` ao responder | Essa execução já terminou |
| Módulo com 0 dias | O nome não encontrou faixa na tabela `estimativa_faixa` |
| O analista trata duas respostas como contradição | Cada resposta precisa seguir junto da pergunta. Recarregue a API se o processo for antigo |

---

## Testes

```powershell
.\.venv\Scripts\python.exe -m pytest
```

Os testes de orquestração usam um modelo falso. O teste que relê a pausa em outra conexão, e o que lê a tabela de esforço, precisam do Postgres na porta 5433.

---

## Roadmap

- [x] **Etapa 0:** baseline de um único prompt
- [x] **Etapa 1:** pipeline fixo, analista e depois estimador
- [x] **Etapa 2:** revisor com teto de rodadas
- [x] **Etapa 3:** entrevistador e pausa que sobrevive ao reinício
- [x] **Etapa 4:** supervisor que escolhe o próximo agente
- [x] **Etapa 5:** ferramenta só de leitura para ancorar os dias
- [ ] **Etapa 6:** rodar o conjunto de teste três vezes e anotar baseline, pipeline e supervisor no `NOTES.md`

**Ideias futuras:** exportar a especificação em Markdown e um segundo squad em cima da mesma base.

---

> **Privacidade:** no plano gratuito, as entradas e saídas podem ser usadas pelo provedor e lidas por revisores humanos. Use apenas briefings fictícios.
