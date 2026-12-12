# Agents Lab

Laboratório de orquestração de agentes. A Etapa 0 entrega um baseline: um único prompt que transforma um briefing fictício em uma especificação. Esse resultado é a linha contra a qual o squad será comparado.

## Ambiente

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -e ".[dev]"
copy .env.example .env
```

Preencha `LLM_API_KEY` no `.env`. `LLM_PROVIDER` aceita `gemini` ou `anthropic`. Para a chave da Anthropic, use `LLM_MODEL=claude-haiku-5-5`. O Postgres deste projeto usa a porta **5433**, porque o `rag-voz` já ocupa a 5432.

```powershell
docker compose up -d
python -m core.db
```

## Baseline

```powershell
python -m squads.spec.baseline eval/cases/spec/bom.json
python -m squads.spec.baseline eval/cases/spec/vago.json
python -m squads.spec.baseline eval/cases/spec/contraditorio.json
```

Cada execução imprime uma `Especificacao` validada. Leia os três resultados e anote no `NOTES.md` o que o baseline faz mal.

```powershell
pytest
```

O teste do teto de chamadas não usa rede nem chave de API.
