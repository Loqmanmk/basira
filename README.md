# Basira

Basira ("insight" in Arabic) is a prototype walking assistant for visually impaired people. A phone films the street, a laptop runs the AI, and the phone speaks only the most important danger.

> **This is a prototype.** It does not replace a white cane, a guide dog or a sighted guide.

## Status

Phase 1: the risk engine. Given objects with a position and a distance, the code chooses one alert or silence. **No camera, AI model or voice is connected yet.** The phases are in [docs/PLAN.md](docs/PLAN.md).

The alert thresholds are in [backend/config/risk.yaml](backend/config/risk.yaml). They are starting values, not measured yet.

## Requirements

- Python 3.11 or later and [uv](https://docs.astral.sh/uv/)
- Node.js 24
- Git

## Set up

```bash
cd backend
uv sync
uv run pre-commit install

cd ../frontend
npm ci
npm run dev
```

## Run the checks

In `backend`:

```bash
uv run ruff check .
uv run ruff format --check .
uv run mypy
uv run lint-imports
uv run pytest --cov=basira.domain --cov-branch --cov-fail-under=90
```

In `frontend`:

```bash
npm run check
```

CI runs the same checks, plus dependency audits and a secret scan. It needs no GPU and downloads no model.

## Privacy

Camera frames are to stay in memory. Recording will be an explicit, visible option.

## Licence

[AGPL-3.0](LICENSE). The reasons are in [docs/decisions/0001-licences.md](docs/decisions/0001-licences.md).
