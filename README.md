# Basira

Basira ("insight" in Arabic) is a prototype walking assistant for visually impaired people. A phone films the street, a laptop runs the AI, and the phone speaks only the most important danger.

> **This is a prototype.** It does not replace a white cane, a guide dog or a sighted guide.

## Status

Phase 8: the live prototype. A phone films, the laptop finds people, vehicles and stop signs, follows them, estimates how far they are, and the phone says only the most important danger. **It has not been checked on our own street videos yet, and the real distance error is not measured**, so the phone does not say distances until it is calibrated. Before that, the camera seems to place people too far, so alerts come late: see [docs/evaluation.md](docs/evaluation.md). The tools to train our own model of crosswalks, stairs and poles are ready, but no model is trained: see [training/README.md](training/README.md). The phases are in [docs/PLAN.md](docs/PLAN.md), and the measures in [docs/evaluation.md](docs/evaluation.md).

The alert thresholds are in [backend/config/risk.yaml](backend/config/risk.yaml). They are starting values, not measured yet.

## Requirements

- Python 3.11 or later and [uv](https://docs.astral.sh/uv/)
- Node.js 24
- Git
- An NVIDIA GPU is recommended. On Windows, the installed packages take about 4 GB.

## Set up

```bash
cd backend
uv sync
uv run pre-commit install

cd ../frontend
npm ci
npm run dev
```

## Analyse a recorded video

Download the models once, about 125 MB. Measure speed on mains power: on battery, the GPU of a laptop can be twice as slow. Each file is checked against its official SHA-256:

```bash
uv run --project backend python scripts/download_models.py
```

Then, with your own video:

```bash
uv run --project backend basira analyze recordings/street.mp4 --output recordings/street-result.mp4
```

Without an NVIDIA GPU, add `--profile cpu`. To compare models, add `--model yolo26n` or `--model yolo26s`.

The video is read at 10 images per second, the speed expected from the live app, and the result has 10 images per second too. The terminal lists every alert with its time, so you can compare it with what you see.

Without a correction for your phone, the video says `UNCALIBRATED DISTANCES` and the phrases give no distance. The next section explains how to make one, then add `--phone my-phone`.

The result is a copy of your video, so it is as private as the original. Git ignores the `recordings` folder.

## Start the live server

Build the phone app once, then start the server. The laptop serves the app itself.

```bash
npm --prefix frontend run build
uv run --project backend basira serve
```

Without `--wifi` or `--hotspot`, only this laptop can connect. `--hotspot` uses the laptop's own Wi-Fi, for a place without yours. **To connect a phone, follow [docs/phone-setup.md](docs/phone-setup.md)**, which sets up HTTPS. The phone scans a code once, then opens Basira from its icon. `--demo` opens a window on the laptop with what the AI sees and what the phone says; nothing is saved. The app's screens, voice and gestures are described in [docs/ux.md](docs/ux.md). The protections are in [docs/threat-model.md](docs/threat-model.md).

## Correct the distances for a phone

**The quick way, live, about 10 minutes.** You need a tape measure and a second person, in a quiet place away from traffic. Close the running server first, then:

```bash
uv run --project backend basira setup-distance --phone my-phone
```

Put the phone upright at chest height, and do not move it. The laptop asks for the person at 1, 2, 3 and 5 m, then at 1.5, 2.5 and 4 m to check the result. The next starts use it alone, as long as only one phone is measured.

**With recorded clips,** if you prefer to measure later:

You need a tape measure, a helper who agrees to be filmed, and a quiet place away from traffic. Film in the same mode as your walking videos, in landscape, without zoom, with the helper in the center.

1. Film 3 seconds at 1, 2, 3, 5 and 8 m. Name each clip by its distance, like `2m.mp4`, and put them in `recordings/calibration`.
2. In **another place**, film at 1, 1.5, 2.5, 4 and 5 m for `recordings/check`. Never move a clip between the two folders: the error would look too small.

```bash
uv run --project backend basira calibrate recordings/calibration --phone my-phone
uv run --project backend basira check-distance recordings/check --phone my-phone
```

The first command saves two numbers in `backend/config/phones/my-phone.yaml`. The second one shows the error before and after the correction.

## Run the checks

In `backend`:

```bash
uv run ruff check . ../scripts ../training
uv run ruff format --check . ../scripts ../training
uv run mypy
uv run lint-imports
uv run pytest --cov=basira.domain --cov-branch --cov-fail-under=90
```

In `frontend`:

```bash
npm run check
```

CI runs the same checks, plus dependency audits and a secret scan. It needs no GPU and downloads no model: it runs the detector with random weights. The tests on the real models run only where the models are downloaded.

## Privacy

Camera frames are to stay in memory. Recording will be an explicit, visible option.

## Licence

[AGPL-3.0](LICENSE). The reasons are in [docs/decisions/0001-licences.md](docs/decisions/0001-licences.md).
