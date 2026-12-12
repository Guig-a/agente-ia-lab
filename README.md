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

## Pipeline fixo

```powershell
.\.venv\Scripts\python.exe -m squads.spec.graph eval/cases/spec/bom.json
```

O grafo é `analista`, depois `estimador`. O analista grava os requisitos no estado. O estimador lê esse estado e devolve só os módulos. Cada nó imprime um evento com chamadas, tokens e duração.

```powershell
.\.venv\Scripts\python.exe -m pytest
```

O teste do teto de chamadas não usa rede nem chave de API.
