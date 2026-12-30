# Basira

**A phone that watches the street for someone who cannot see it, and speaks only when it matters.**

Basira ("insight" in Arabic) is a prototype walking assistant for visually impaired people. The phone films, a laptop finds the dangers with AI, and the phone says the most important one: *"Stop. Voiture devant."*

> **This is a prototype.** It does not replace a white cane, a guide dog or a sighted guide. It misses dangers, and **it has not been tested on real streets yet**.

## Results

Measured, with their limits. The full story, failures included, is in [docs/evaluation.md](docs/evaluation.md).

| What | Result | Goal |
|---|---|---|
| Dangers announced, 5 stock videos, first try | 4 of 18 | |
| The same videos, after the fixes they inspired | **13 of 18** | 90% of urgent dangers |
| False "Stop" alerts per minute, first try, then after | 7.2, then **1.1** | under 1 |
| Live speed, plugged in, simulated phone | 8.8 to 11.6 images per second | 10 |
| 15 minutes without a stop, simulated phone | no error, no growing delay | same |
| Lost connection said by the phone | after 1.5 s (automatic tests) | under 2 s |
| Distance error with a real phone | **not measured yet** | under 25% |

The second line is not proof: the rules were improved after seeing these videos. Only new videos can prove it.

## What it does

- **Finds** people, bicycles, cars, motorbikes, buses, trucks and stop signs.
- **Decides** what deserves words: a vehicle that comes closer, one that crosses close in front, somebody in the way.
- **Speaks** one short phrase in French, and vibrates for an urgent danger.
- **Answers** one touch with what is around.
- **Never fails silently:** a lost connection, a stuck AI, a stopped camera, a covered lens or the dark are all said.
- **Never says that the way is free.**

**It does not see stairs, poles, holes or crosswalks.** A ready-made model was tried for them and was not reliable enough. The tools to train our own are in [training](training/README.md).

## How it works

```mermaid
flowchart LR
    subgraph Phone
        C[Camera] --> S[Session]
        S --> V[Voice, sound, vibration]
    end
    subgraph Laptop
        D[Detect<br/>YOLO26] --> T[Track<br/>BoT-SORT]
        D --> M[Distance<br/>Depth Anything V2]
        T --> R[Risk rules]
        M --> R
        R --> A[One alert, or silence]
    end
    S -- "one image at a time, encrypted" --> D
    A -- "codes and values" --> S
```

The rules are pure Python and know nothing about the AI models, so each part can be tested, or replaced, alone. The images stay in memory and on the local network: no cloud, no recording.

More: [report](docs/report.md), [slides](docs/slides.html), [experience design](docs/ux.md), [threat model](docs/threat-model.md), [plan](docs/PLAN.md).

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
cd ..
npm --prefix frontend ci
npm --prefix frontend run build
uv run --project backend python scripts/download_models.py
```

The last command downloads the models once, about 125 MB. Each file is checked against its official SHA-256.

## Use it with a phone

```bash
uv run --project backend basira serve --wifi --demo
```

**First follow [docs/phone-setup.md](docs/phone-setup.md)**, which sets up HTTPS. The phone scans a code once, then opens Basira from its icon.

- `--wifi` uses the Wi-Fi of the house, `--hotspot` the laptop's own Wi-Fi, for outside. Without them, only this laptop can connect.
- `--demo` opens a window on the laptop with what the AI sees and what the phone says. Nothing is saved.
- Keep the laptop plugged in: on battery, the AI can be twice as slow.

## Correct the distances for a phone

Before this, the phone says no distance. You need a tape measure, a second person, about 10 minutes, and a quiet place away from traffic. Close the running server first, then:

```bash
uv run --project backend basira setup-distance --phone my-phone
```

Put the phone upright at chest height, and do not move it. The laptop asks for the person at 1, 2, 3 and 5 m, then at 1.5, 2.5 and 4 m to check the result. The next starts use it alone, as long as only one phone is measured.

<details>
<summary>With recorded clips, to measure later</summary>

Film in the same mode as your walking videos, in landscape, without zoom, with a helper who agrees to be filmed in the center.

1. Film 3 seconds at 1, 2, 3, 5 and 8 m. Name each clip by its distance, like `2m.mp4`, and put them in `recordings/calibration`.
2. In **another place**, film at 1, 1.5, 2.5, 4 and 5 m for `recordings/check`. Never move a clip between the two folders: the error would look too small.

```bash
uv run --project backend basira calibrate recordings/calibration --phone my-phone
uv run --project backend basira check-distance recordings/check --phone my-phone
```

The first command saves two numbers in `backend/config/phones/my-phone.yaml`. The second one shows the error before and after the correction.

</details>

## Analyse a recorded video

```bash
uv run --project backend basira analyze recordings/street.mp4 --output recordings/street-result.mp4
```

The result is a copy of the video with boxes and subtitles, and the terminal lists every alert. Add `--phone my-phone` for corrected distances, or `--profile cpu` without an NVIDIA GPU. The copy is as private as the original: Git ignores the `recordings` folder.

## Measure what it catches and misses

1. Film a street, and put the clip in `recordings/street`.
2. **Before running Basira on it,** write when each danger appears, like in [evaluation/stock-videos.yaml](evaluation/stock-videos.yaml).
3. Compare:

```bash
uv run --project backend basira evaluate evaluation/my-videos.yaml --videos recordings/street
```

It lists the dangers caught and missed, the false urgent alerts, and a score for each function. The goal is 90% of dangers caught and 90% of true alerts, on at least 20 dangers.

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

Camera images stay in memory, on your own laptop and phone. Nothing is recorded, sent to a cloud, or used to recognise anybody.

## Licence

[AGPL-3.0](LICENSE). The reasons are in [docs/decisions/0001-licences.md](docs/decisions/0001-licences.md).
