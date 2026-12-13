# Agents Lab

Um briefing de cliente entra. Um squad devolve uma especificação: requisitos, histórias de usuário, módulos e uma estimativa em dias.

O projeto estuda orquestração. O estado é compartilhado, o humano pode responder no meio do caminho, o revisor devolve o texto quando encontra um problema, e um supervisor escolhe o próximo agente a partir do que já foi feito.

Use apenas briefings fictícios. O provedor de modelo pode reter o que você envia.

## Squad

| Agente | Função |
| --- | --- |
| Supervisor | Escolhe o próximo destino numa lista fechada: entrevistador, analista, revisor, estimador ou finalizar. |
| Entrevistador | Faz até cinco perguntas quando o briefing não basta. Se bastar, a pausa não acontece. |
| Analista | Escreve requisitos, histórias, premissas e riscos. Não estima esforço. |
| Revisor | Aponta contradição, lacuna ou item vago. Há no máximo `MAX_REVIEW_ROUNDS` rodadas. |
| Estimador | Separa a análise em módulos. Os dias vêm de uma tabela só de leitura. Sem faixa para o módulo, a estimativa fica em 0. |

O supervisor lê uma versão da análise. Texto novo volta ao revisor. A versão que já foi julgada, e ainda tem rodada, volta ao analista. Dois tetos impedem o laço: `MAX_SUPERVISOR_STEPS` e a repetição do mesmo agente três vezes sem mudança no estado.

Cada resposta segue no prompt junto da pergunta que a originou.

## Requisitos

- Python 3.11 ou superior
- Docker, para o Postgres 16
- Node.js, para o chat

O Postgres deste repositório publica a porta **5433**. A 5432 fica livre para outro projeto.

## Configuração

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[dev]"
copy .env.example .env
```

Preencha `LLM_API_KEY`. `LLM_PROVIDER` aceita `gemini` ou `anthropic`. Com Anthropic, use `LLM_MODEL=claude-haiku-5-5`. Se o PowerShell bloquear `Activate.ps1`, chame o interpretador em `.venv\Scripts\python.exe`.

```powershell
docker compose up -d
.\.venv\Scripts\python.exe -m core.db
```

O segundo comando confirma a conexão com `SELECT 1`.

## Chat

```powershell
.\.venv\Scripts\python.exe -m uvicorn api.main:app --port 8000
```

Em outro terminal:

```powershell
cd web
npm install
npm run dev
```

Abra http://127.0.0.1:5173. O Vite encaminha `/squads` para a API. Ao reabrir a página, a execução mais recente volta sozinha. `npm run build` publica o mesmo chat em http://127.0.0.1:8000.

Enquanto um agente trabalha, o chat mostra o nome, o tempo e um resumo curto do que ele fez.

## API

| Método | Caminho | Efeito |
| --- | --- | --- |
| `POST` | `/squads/spec/runs` | Inicia uma execução e devolve o estado. |
| `POST` | `/squads/spec/runs/stream` | O mesmo início, em eventos conforme cada agente começa e termina. |
| `GET` | `/squads/spec/runs/latest` | A execução mais recente. |
| `GET` | `/squads/spec/runs/{run_id}` | O estado de uma execução. |
| `POST` | `/squads/spec/runs/{run_id}/answers` | Retoma com as respostas. |
| `POST` | `/squads/spec/runs/{run_id}/answers/stream` | A retomada, em eventos. |

O estado fica no Postgres, no `run_id`. Reiniciar a API não apaga uma pausa. Uma execução concluída responde `409` a uma nova resposta. Um `run_id` desconhecido responde `404`.

```powershell
$pedido = @{ briefing = "Quero um app de entregas." } | ConvertTo-Json
$execucao = Invoke-RestMethod -Method Post -Uri http://127.0.0.1:8000/squads/spec/runs -ContentType "application/json; charset=utf-8" -Body $pedido
```

```powershell
$resposta = @{ respostas = @("Só no bairro Centro, sem pagamento no app.") } | ConvertTo-Json
Invoke-RestMethod -Method Post -Uri "http://127.0.0.1:8000/squads/spec/runs/$($execucao.run_id)/answers" -ContentType "application/json; charset=utf-8" -Body $resposta
```

## Linha de base e pipeline fixo

A API usa o supervisor. Dois caminhos anteriores continuam no repositório para comparação.

Um único prompt, sem squad:

```powershell
.\.venv\Scripts\python.exe -m squads.spec.baseline eval/cases/spec/bom.json
```

O pipeline fixo, com a ordem gravada no grafo. A pausa deste comando morre com o processo.

```powershell
.\.venv\Scripts\python.exe -m squads.spec.graph eval/cases/spec/bom.json
```

Os briefings de exemplo estão em `eval/cases/spec/`: um completo, um vago e um contraditório. O diário dos experimentos é o `NOTES.md`.

## Limites

| Variável | Padrão | Função |
| --- | --- | --- |
| `MAX_REVIEW_ROUNDS` | 2 | Rodadas do revisor. Esgotadas, a especificação segue com ressalvas. |
| `MAX_SUPERVISOR_STEPS` | 8 | Decisões do supervisor numa execução. |
| `MAX_LLM_CALLS_PER_RUN` | 20 | Chamadas ao modelo. Acima disso a execução para com erro. |
| `LLM_RETRY_ATTEMPTS` | 3 | Tentativas diante de 429 ou 503. |

## Testes

```powershell
.\.venv\Scripts\python.exe -m pytest
```

Os testes de orquestração usam um modelo falso. O teste que relê a pausa em outra conexão precisa do Postgres na porta 5433. O teste do teto de chamadas não usa rede nem chave.
