# Agents Lab

Laboratório de orquestração de agentes. A Etapa 0 entrega um baseline: um único prompt que transforma um briefing fictício em uma especificação. Esse resultado é a linha contra a qual o squad será comparado.

## Ambiente

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[dev]"
copy .env.example .env
```

Preencha `LLM_API_KEY` no `.env`. `LLM_PROVIDER` aceita `gemini` ou `anthropic`. Para a chave da Anthropic, use `LLM_MODEL=claude-haiku-5-5`. O Postgres deste projeto usa a porta **5433**, porque o `rag-voz` já ocupa a 5432. Se o PowerShell bloquear `Activate.ps1`, chame o interpretador do `.venv` direto.

```powershell
docker compose up -d
.\.venv\Scripts\python.exe -m core.db
```

## Baseline

```powershell
.\.venv\Scripts\python.exe -m squads.spec.baseline eval/cases/spec/bom.json
```

Um único prompt devolve a `Especificacao` inteira. O resultado fica anotado no `NOTES.md`.

## Pipeline no terminal

```powershell
.\.venv\Scripts\python.exe -m squads.spec.graph eval/cases/spec/bom.json
```

O grafo começa no entrevistador. Se o briefing já bastar, segue para o analista, o revisor e o estimador. O revisor devolve a análise no máximo `MAX_REVIEW_ROUNDS` vezes; depois disso a especificação sai com ressalvas. Se faltarem dados, o terminal só imprime as perguntas. Essa pausa acaba quando o processo acaba.

## Pausa que sobrevive ao reinício

A API grava o estado no Postgres, ligado ao `run_id`. Sem esse checkpointer, reiniciar o processo apaga a pausa. O front em React abre a execução mais recente sozinho. O `run_id` não aparece.

```powershell
.\.venv\Scripts\python.exe -m uvicorn api.main:app --port 8000
```

Em outro terminal, o chat:

```powershell
cd web
npm run dev
```

Abra `http://127.0.0.1:5173`. O Vite encaminha `/squads` para a API. `npm run build` em `web` publica essa mesma página em `http://127.0.0.1:8000`.

```powershell
$pedido = @{ briefing = "Quero um app de entregas." } | ConvertTo-Json
$execucao = Invoke-RestMethod -Method Post -Uri http://127.0.0.1:8000/squads/spec/runs -ContentType "application/json; charset=utf-8" -Body $pedido
$execucao.run_id
$execucao.perguntas
```

Pare o processo do uvicorn e suba de novo. A execução continua no banco. Responda com o mesmo `run_id`:

```powershell
$resposta = @{ respostas = @("Só no bairro Centro, sem pagamento no app.") } | ConvertTo-Json
Invoke-RestMethod -Method Post -Uri "http://127.0.0.1:8000/squads/spec/runs/$($execucao.run_id)/answers" -ContentType "application/json; charset=utf-8" -Body $resposta
```

`GET /squads/spec/runs/{run_id}` devolve o estado atual. Sem o checkpointer no Postgres, a pausa sumiria ao reiniciar o processo.

```powershell
.\.venv\Scripts\python.exe -m pytest
```

O teste do teto de chamadas não usa rede nem chave de API.
