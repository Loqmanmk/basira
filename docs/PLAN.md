# Basira: design and build plan

## 1. The product

**Who it is for:** a visually impaired person walking in a city, with the phone on the chest, camera facing forward, and one open-ear headphone.

**What it does:** finds dangers in the camera image, estimates their distance, and speaks only the most urgent one.

**What makes it special:** many projects draw boxes around everything. Basira decides what matters.

### In scope

| Group | Classes | Source |
|---|---|---|
| People | person | Pretrained COCO model |
| Vehicles | bicycle, car, motorcycle, bus, truck | Pretrained COCO model |
| Signs | stop sign | Pretrained COCO model |
| Street | crosswalk, stairs, pole | Our own trained model |

French voice first. Darija later, with short phrases recorded by the author.

### Out of scope

GPS navigation, reading text, recognising faces, traffic light colour, telling the person when to cross, user accounts, cloud hosting, app stores.

### It would be a failure if

- it talks all the time;
- it stops working and the person does not know;
- it tells someone the road is safe;
- the author cannot explain how it works.

### Success targets

These are goals to measure, not promised results. Adjust them after the first baseline and write down why.

| Measure | Target |
|---|---|
| Processing speed on a laptop with GPU | 10 frames per second or more |
| Camera to alert, 95th percentile | under 500 ms |
| Distance error between 1 and 5 m | under 25% |
| Urgent dangers announced, on our annotated clips | 90% or more |
| False urgent alerts | under 1 per minute |
| Detection of a lost connection | under 2 seconds |

---

## 2. Approaches considered

| Option | Good | Bad |
|---|---|---|
| A. Recorded videos on a laptop | Easy, repeatable | Not live |
| **B. Phone films, laptop thinks, phone speaks** | **Live, uses the laptop's power** | **Needs a shared Wi-Fi or hotspot** |
| C. Everything on the phone | No network | Hard to optimise, risk of not finishing |

**Chosen: B.** Option A is built first, as the checkpoint at the end of phase 4. From there, the project can always be presented.

---

## 3. Architecture

```
PHONE (web app)                         LAPTOP (Python)
+---------------------+   JPEG frames   +-----------------------------+
| Camera              | --------------> | Secure WebSocket            |
| Session states      |      WSS        |   newest frame only         |
| Voice and vibration | <-------------- |   v                         |
+---------------------+   alerts, JSON  | Detect -> Track -> Distance |
                                        |   v                         |
                                        | Risk engine -> Announcer    |
                                        +-----------------------------+
                                                     |
                                        Demo screen: boxes and distances
```

### What happens to each frame

1. **Decode** after checking size and format.
2. **Detect** with two models joined by `CompositeDetector`.
3. **Track** so that one car keeps the same identity between frames.
4. **Measure distance** from the depth map, using the median of the lower centre of each box. Depth may run every N frames.
5. **Smooth** the distance per tracked object and estimate its closing speed.
6. **Score the risk** of each object.
7. **Announce** one message at most, or nothing.

### Key technical decisions

| Decision | Reason |
|---|---|
| **YOLO26, nano or small** | Current Ultralytics family in December 2026. Small sizes suit real time. |
| **Two detectors, not one retrained model** | Retraining on only crosswalks, stairs and poles would make the model forget cars and people. |
| **Depth Anything V2 Metric Outdoor Small** | Distance in metres from one camera. Hugging Face id: `depth-anything/Depth-Anything-V2-Metric-Outdoor-Small-hf`. |
| **Calibration per phone** | The depth model was trained on synthetic driving scenes, so its raw metres will be biased on a chest-mounted phone. |
| **WebSocket with JPEG, not WebRTC** | Much simpler, and enough on a local network. |
| **Only one frame in flight** | The phone sends the next frame after the reply. Old frames never queue up, so alerts never describe the past. |
| **Speech generated on the phone** | The server sends a message code and values. Less data, and the language can change. |
| **FastAPI, React, TypeScript, Vite** | Well known, typed, easy for a recruiter to read. |

### Licences to check in phase 0

- Ultralytics code and models are **AGPL-3.0**, including models trained with them. The simple answer is to publish this repository under AGPL-3.0.
- Check the licence on the model card of the exact depth model used.
- Check the licence of every dataset. Some allow research only.

### The risk engine

For each tracked object:

- **Zone:** left, centre or right, from its horizontal position.
- **Distance band:** near (under 2 m), medium (2 to 5 m), far (over 5 m).
- **Closing speed:** how fast the smoothed distance falls.
- **Time to contact:** distance divided by closing speed, only when it is approaching.

| Level | Example | Phone behaviour |
|---|---|---|
| Urgent | Vehicle approaching faster than 2 m/s with under 3.5 s to contact, a vehicle under 5 m that crosses the path, or an obstacle or person in the centre under 1.5 m | Interrupts speech, strong vibration |
| Warning | Stairs ahead, pole at 3 m in the centre, person in the centre under 5 m, person or two-wheeler under 4.5 m that comes closer on any side | Speaks when the current phrase ends |
| Information | Crosswalk ahead, stop sign, person or vehicle on a side under 2 m | Speaks only if nothing else is waiting |
| Ignore | Parked car or person on a side further than 2 m, people ahead further than 5 m | Silent, but said if the person touches the screen |

**Changed after the first test with the real phone (December 2026):** the first version was too silent to feel helpful.

- **Said once.** A calm phrase is repeated only when the object is at 60% of the distance or less. An urgent one is repeated every 5 s while the danger stays.
- **Silence between calm phrases:** 2.5 s, so the person hears the street and each phrase ends.
- **One touch answers "what is around me?":** up to 3 objects under 8 m, the nearest first. With nothing to say: "Assistance active. Rien de détecté.", never that the way is free.
- **Meters only after a check.** `basira setup-distance` compares the camera with a tape at 1, 2, 3 and 5 m, then checks at 1.5, 2.5 and 4 m. If the mean error is 25% or more, the phone says "proche" under 2 m, and no number.

**Changed after the first blind test (28 December 2026):**

- **What comes closer must grow.** An approaching vehicle counts only if its box also grows by 20% per second. A depth that trembles gave most false "Stop" alerts.
- **A person has a maximum distance,** the one of a person of 1.9 m with the same size in the image.
- **A crossing vehicle is urgent** under 5 m, if it moves towards the path by 30% of the image width per second, without the movement of the camera.

- **Somebody who comes closer** is a warning on any side under 4.5 m, if they grow by 20% per second.
- **The goal is 90% for each function,** for the dangers caught and for the true alerts, on at least 20 dangers. A function under the goal is shown as such in `docs/evaluation.md`.

**Two cases decided in phase 1:**

- **Walking towards a parked car** also reduces the distance. The time to contact therefore counts only when the distance closes faster than walking speed (2 m/s).
- **Missing distance:** a vehicle, stairs or a pole in the centre gives a warning without a number. It is never urgent. Other objects stay silent.

**Rules against noise:**

- An object must be seen in 3 frames before it is announced, or 2 frames if it is urgent.
- The same object is not repeated before a cooldown, unless its level rises. An object that becomes urgent again is always repeated. One that only becomes a warning again waits for the cooldown.
- Enter and exit thresholds differ, so a value near the limit does not flicker.
- An alert older than 700 ms is dropped.

All these numbers are starting values in the config. Tune them on recorded clips.

### Session states on the phone

```
idle -> requesting camera -> connecting -> active
                                 ^           |
                                 |           v
                              reconnecting (spoken)
any state -> error (spoken, with one clear action)
```

---

## 4. Repository structure

```
basira/
├── CLAUDE.md
├── README.md
├── LICENSE
├── SECURITY.md
├── .env.example
├── .gitignore
├── .pre-commit-config.yaml
├── .github/
│   ├── dependabot.yml
│   └── workflows/ci.yml
├── docs/
│   ├── PLAN.md
│   ├── architecture.md
│   ├── threat-model.md
│   ├── ux.md
│   ├── evaluation.md
│   └── decisions/              # one short page per big choice
├── backend/
│   ├── pyproject.toml
│   ├── uv.lock
│   ├── config/                 # gpu.yaml, cpu.yaml, risk.yaml
│   ├── src/basira/
│   │   ├── domain/             # pure rules, no libraries
│   │   │   ├── geometry.py
│   │   │   ├── detection.py
│   │   │   ├── hazard.py
│   │   │   ├── alert.py
│   │   │   └── risk/
│   │   │       ├── engine.py
│   │   │       └── rules.py
│   │   ├── application/
│   │   │   ├── ports.py        # ObjectDetector, DepthEstimator, ...
│   │   │   ├── process_frame.py
│   │   │   ├── distance.py
│   │   │   └── announcer.py
│   │   ├── infrastructure/
│   │   │   ├── vision/         # yolo, composite, depth, tracker
│   │   │   ├── video/          # file reader, annotated writer
│   │   │   ├── web/            # app, websocket, schemas, auth
│   │   │   └── settings.py
│   │   ├── bootstrap.py        # the only place that connects objects
│   │   └── cli.py
│   └── tests/
│       ├── unit/
│       ├── contract/
│       └── integration/
├── frontend/
│   ├── package.json
│   ├── package-lock.json
│   ├── src/
│   │   ├── features/
│   │   │   ├── session/        # state machine
│   │   │   ├── camera/
│   │   │   ├── alerts/         # voice, vibration, queue
│   │   │   ├── onboarding/
│   │   │   └── demo/           # screen used for the video
│   │   ├── services/           # socket client, message validation
│   │   ├── design/             # tokens and base components
│   │   └── i18n/               # fr, en, ary
│   └── tests/
├── training/
│   ├── README.md
│   ├── data.yaml
│   ├── train.py
│   └── evaluate.py
└── scripts/
    ├── download_models.py      # checks SHA-256
    └── benchmark.py
```

Never committed: `.env`, certificates, videos, datasets, weights, training runs.

---

## 5. Experience design

### Principles

1. **Ears first.** The screen is secondary for the main user.
2. **One action.** The main screen is one giant button: start or stop.
3. **Calm.** Short sentences, one at a time.
4. **Honest.** The person always knows if the assistant is working.

### Main journey

1. Open the app by scanning the QR code shown on the laptop. A sighted helper can do this step.
2. A voice explains the app in under 20 seconds, including that it does not replace a cane.
3. The camera permission is explained before the phone asks for it.
4. A position check says "Inclinez le téléphone vers le haut" if the angle is wrong.
5. Tap anywhere on the button. The phone says "Assistance active".
6. Walk. Alerts arrive by voice and vibration.
7. Tap again to stop. The phone says "Assistance arrêtée".

### What the phone says

| Moment | Phrase |
|---|---|
| Vehicle approaching | "Voiture à gauche, 4 mètres" |
| Obstacle, urgent | "Stop. Poteau devant" |
| Stairs | "Escalier devant, 3 mètres" |
| Crosswalk | "Passage piéton devant" |
| Connection lost | "Connexion perdue. Assistance en pause" |
| Connection back | "Assistance active" |
| Camera blocked | "Caméra masquée" |
| Too dark | "Trop sombre. Détection limitée" |

### Accessibility requirements

- WCAG 2.2 AA as the minimum, with text contrast of at least 7:1 on the main screen.
- Full support for TalkBack and VoiceOver, with no double speech from the app and the screen reader.
- Large touch targets, visible focus, 200% text size without broken layout.
- Respect the reduced motion setting. Colour is never the only signal.
- Settings kept few: language, voice speed, vibration, detail level.

### Phone limits to design around

- The browser gives camera access only on a **secure page (HTTPS)**, even on the local network.
- Speech must be unlocked by a tap, so the start button also starts the voice.
- iPhone Safari does not support web vibration, so sound must be enough by itself.
- Use a wake lock, because the camera stops when the screen turns off.

### Demo screen

A second page on the laptop shows the live video, boxes, distances, the risk level and the spoken phrase as a subtitle. It exists for the demo video. It is off by default and available only on the laptop itself.

---

## 6. Security and privacy

| Threat | Protection |
|---|---|
| A stranger on the Wi-Fi connects | Random pairing token for each server start, shown as a QR code, compared in constant time |
| Token leaks in logs | Sent in the URL fragment, then in the first WebSocket message, never in the query string |
| Someone reads the video on the network | HTTPS and WSS with a local certificate (`basira certificate`) |
| Another website opens the socket | Strict check of the `Origin` header |
| Huge or malicious image | Limits on bytes and pixels, checked before full decoding |
| Server flooded | Limits on sessions, message rate and idle time |
| Private video saved by accident | Frames in memory only, with a test that proves nothing is written |
| Infected model file | Official source and SHA-256 check |
| Vulnerable dependency | Lock files, Dependabot, `pip-audit`, `npm audit` |
| Secret pushed to GitHub | `gitleaks` before each commit and in CI |

The certificate comes from `basira certificate`, not from `mkcert` as first planned: the latest `mkcert` dates from 2022 without a published checksum, and it would also change what Windows trusts. The private key of our authority is never saved. Remove the authority from the phone at the end of the project.

---

## 7. Phases

Each phase ends with a working result, checks, the report described in `CLAUDE.md`, and Git commands for the author to run. File lists in the commands are the expected ones: Claude must adjust them to the real files.

### Phase 0. Foundation

**Build**
- Repository structure, `uv` project, Vite app, licences, `.gitignore`, `.env.example`.
- Ruff, mypy, pytest, import-linter, ESLint, Prettier, Vitest, pre-commit with gitleaks.
- GitHub Actions running all checks without a GPU and without downloading models.
- Report the machine: GPU, memory, Python and Node versions. Choose `gpu.yaml` or `cpu.yaml`.

**Done when:** all checks pass locally, and CI is green after the push.

```bash
git init
git branch -M main
git status
git add .gitignore .env.example LICENSE README.md CLAUDE.md docs
git commit -m "docs: add project vision, plan and working rules"
git add backend frontend
git commit -m "chore: set up backend and frontend projects"
git add .github .pre-commit-config.yaml
git commit -m "chore: add quality checks and CI"
git remote add origin https://github.com/YOUR_NAME/basira.git
git push -u origin main
```

Create an empty repository on GitHub first, with no README.

### Phase 1. The brain, without AI

**Build**
- Domain values: box, zone, distance, tracked object, hazard, alert.
- Risk rules and engine, time to contact, cooldown, two-threshold logic.
- Announcer that picks one message.
- The `Clock` port and its fake, so tests never sleep. The detector, depth and tracker ports arrive with their first real adapter, in phases 2, 3 and 4.

**Done when:** tests cover approaching car, parked car, two dangers at once, repeated object, missing distance and level increase. Domain coverage is 90% or more.

```bash
git status
git add backend/src/basira/domain backend/tests/unit
git commit -m "feat: add risk engine and alert rules"
git add backend/src/basira/application backend/src/basira/infrastructure/settings.py backend/src/basira/bootstrap.py backend/config
git commit -m "feat: add announcer and risk settings"
git push
```

### Phase 2. The eyes

**Build**
- YOLO adapter that returns domain objects, with class mapping and thresholds in the config.
- Safe model download script with hash check.
- Video file reader, annotated video writer, and the command `basira analyze input.mp4`.

**Done when:** a street video comes out with correct boxes, the contract tests pass, and the speed is measured.

```bash
git status
git add scripts/download_models.py backend/config/models.yaml backend/src/basira/infrastructure/vision backend/tests/contract
git commit -m "feat: add YOLO object detector"
git add backend/src/basira/infrastructure/video backend/src/basira/cli.py backend/src/basira/bootstrap.py
git commit -m "feat: analyse recorded videos from the command line"
git push
```

### Phase 3. Distance

**Build**
- Depth adapter, object distance from the depth map, smoothing.
- Calibration command: film a person for 3 seconds at 1, 2, 3, 5 and 8 m, then fit a straight-line correction for the phone. Clips, not photos, because many phones use another field of view for photos.
- Error report using clips from another place, at 1, 1.5, 2.5, 4 and 5 m.
- The correction stores the depth model and image size it was made with, because another size changes the distances.
- Smoothing is tested with simulated objects. It is connected in phase 4, with the tracker.

**Author's task:** film the clips with a tape measure. Check the correction again in phase 8, because the live web camera may have another field of view.

**Done when:** the error before and after calibration is in `docs/evaluation.md`. If the target is missed, the app speaks in bands ("proche", "devant") instead of metres.

```bash
git status
git add backend/src/basira/infrastructure/vision backend/src/basira/application/distance.py backend/tests
git commit -m "feat: estimate object distance from a single camera"
git add backend/config backend/src/basira/cli.py backend/src/basira/domain/calibration.py docs/evaluation.md
git commit -m "feat: add per-phone distance calibration"
git push
```

### Phase 4. Full pipeline on video

**First version that can be presented.**

**Build**
- BoT-SORT tracker behind the `ObjectTracker` port, with separate state for each session. It measures the movement of the camera before comparing boxes: with ByteTrack, a moving camera gave most objects a new number at each image (see `docs/evaluation.md`). It reports a new object at its first sighting: the risk engine already waits for several sightings.
- The approaching-vehicle rule ignores vehicles cut by the left or right side of the image and speeds above 30 m/s, and a speed needs 6 measures over 500 ms. On stock videos this cut urgent alerts by 60 to 70%.
- The detector keeps scores from 0.1, so the tracker can follow an object that is partly hidden. Only a score of 0.4 or more starts a new object.
- Recorded videos are read at 10 images per second, the speed expected from the live app.
- `ProcessFrame` use case with timing for each step.
- Annotated video with risk colour, distance and the spoken phrase as a subtitle.

**Done when:** on three recorded clips, the alerts make sense, and parked cars are not repeated. Create the `v0.1.0` tag only after this check, never on simulated scenes alone.

```bash
git status
git add backend/src/basira/infrastructure/vision backend/tests
git commit -m "feat: track objects between frames"
git add backend/src/basira/application backend/src/basira/infrastructure/video backend/src/basira/bootstrap.py
git commit -m "feat: connect the full alert pipeline"
git push
git tag -a v0.1.0 -m "Video prototype"
git push origin v0.1.0
```

### Phase 5. Our own model

**Build**
- Dataset of crosswalks, stairs and poles: the author's own photos from Moroccan streets first, labelled with Label Studio on the laptop. Public data only later, one checked source at a time: Open Images has stairs but no pole or crosswalk, so its photos would need new labels.
- A pole is anything thin and vertical at body height on the pavement: bollards, sign posts, lamp posts, poles. Not tree trunks.
- Tools: photo checks, near-duplicate search across splits, a split proposal by place, training, evaluation, failure examples. The guide is `training/README.md`.
- Training and evaluation scripts. Google Colab or Kaggle can be used if there is no GPU.
- `CompositeDetector` joining the two models.

**Rules**
- Every image must have all three classes labelled. A missing label teaches the model a mistake.
- Split by place or video, not by image. Near-identical images in train and test give false scores.
- Blur faces and plates before sharing any photo.
- Use the test set once, at the end. `evaluate.py --final` refuses a second time.

**Done when:** precision, recall and mAP per class are reported on unseen places, with 10 failure examples explained.

```bash
git status
git add training docs/evaluation.md
git commit -m "feat: train crosswalk, stairs and pole detector"
git add backend/src/basira/infrastructure/vision backend/config backend/tests
git commit -m "feat: combine pretrained and custom detectors"
git push
```

### Phase 6. Secure live server

**Build**
- FastAPI app, WebSocket, typed and versioned messages.
- Pairing token, QR code, HTTPS, origin check, limits, idle timeout.
- Inference outside the event loop, with only the newest frame processed.
- Heartbeat, clean shutdown, `docs/threat-model.md`.
- Protocol version 1: a `hello` text message with the pairing code, then binary messages made of a 4-byte frame number and one JPEG image. The answers are JSON: `ready`, `result`, `heartbeat`, `error`.
- Without a certificate, the server listens only on the laptop. HTTPS is tested with a certificate made for the tests; the certificate for the phone comes in phase 8.

**Done when:** tests prove that a bad token, wrong origin, oversized image, broken image and excess session are all refused, and that no frame is written to disk.

```bash
git status
git add backend/src/basira/infrastructure/web backend/src/basira/infrastructure/settings.py backend/src/basira/bootstrap.py
git commit -m "feat: add real-time processing server"
git add backend/tests/integration docs/threat-model.md SECURITY.md .env.example
git commit -m "test: verify access control and input limits"
git push
```

### Phase 7. The phone app

**Build**
- First write `docs/ux.md` and show the screens to the author for approval.
- Design tokens, giant button, spoken onboarding, settings.
- Session state machine, camera, socket client, voice queue, vibration, wake lock.
- Watchdog: if no answer arrives for 1.5 s, say that assistance is paused.

**Done when:** the whole journey works with the eyes closed, automatic accessibility checks pass, and tests cover lost connection and refused camera.

```bash
git status
git add docs/ux.md frontend/src/design frontend/src/i18n
git commit -m "feat: add accessible design system and voice phrases"
git add frontend/src/features frontend/src/services frontend/tests
git commit -m "feat: add phone assistant with voice alerts"
git push
```

### Phase 8. Live and fast

**Build**
- Connect the real phone to the laptop. Write the setup guide for the certificate and the hotspot.
- Measure each step, then improve the slowest one: image size, depth every N frames, half precision, ONNX or OpenVINO on CPU.
- Demo screen for the video.
- Added with the author's agreement: the app is installed from Chrome with its own icon, the phone keeps the pairing code, and a double-click starts the laptop. The laptop can also make its own Wi-Fi (`--hotspot`), to work outside without internet. A separate Android app (APK) is not planned: it would rebuild the camera, the voice and the connection.

**Done when:** a 15-minute session has no crash and no growing delay, and the before and after timings are recorded.

```bash
git status
git add backend scripts/benchmark.py docs/evaluation.md
git commit -m "perf: reduce live alert latency"
git add frontend/src/features/demo docs
git commit -m "feat: add live demo screen and setup guide"
git push
git tag -a v0.2.0 -m "Live prototype"
git push origin v0.2.0
```

### Phase 9. Prove it

**Build**
- Record at least 10 clips in different conditions: day, evening, crowd, empty street, camera movement.
- The author marks when each alert should happen, before seeing the system's output.
- Measure alerts caught, alerts missed, false alerts per minute, delay and distance error.
- Full review: security, accessibility, code quality. Fix what matters.

**Done so far (28 December 2026):** `basira evaluate` compares the alerts with marked dangers. A first test on five stock videos, and a review of security, accessibility and code, are in `docs/evaluation.md`. The 10 clips of the author, with corrected distances, are still needed.

**Safety during tests:** always with a sighted partner, away from traffic, never with closed eyes near a road. Do not test with a visually impaired person without the teacher's approval and proper supervision. Asking for their opinion in an interview is safe and very valuable.

**Done when:** `docs/evaluation.md` has the real numbers, the conditions and the known limits.

```bash
git status
git add docs/evaluation.md docs/threat-model.md docs/ux.md
git commit -m "docs: add evaluation results and known limits"
git add backend frontend
git commit -m "fix: address review findings"
git push
```

### Phase 10. Make recruiters say wow

**Build**
- README in this order: demo video, one-sentence pitch, results table, architecture diagram, how to run, limits.
- 60-second video:

| Time | Shot |
|---|---|
| 0 to 5 s | Black screen, only street sounds and the voice: "Voiture à gauche, 4 mètres" |
| 5 to 10 s | The image appears. Title and one sentence |
| 10 to 35 s | Live walk with boxes, distances and voice |
| 35 to 45 s | Split screen: what the AI sees, and what the person hears |
| 45 to 55 s | Architecture and three real results |
| 55 to 60 s | Name and GitHub link |

- Blur faces and plates. Keep the file outside Git: use a GitHub release or YouTube.
- Report and slides for the module, and 10 interview questions with answers in the author's own words.

**Done so far (28 December 2026):** the README, `docs/report.md`, `docs/slides.html`, `docs/demo-script.md` and `docs/interview.md`. The video is still to film.

**Done when:** someone who knows nothing about the project understands it from the README in one minute.

```bash
git status
git add README.md docs
git commit -m "docs: add demo, results and architecture overview"
git push
git tag -a v1.0.0 -m "First public release"
git push origin v1.0.0
```

---

## 8. If time is short

Build in this order and stop anywhere after the first line:

1. **Must:** phases 0 to 4, then phase 10. A complete project on recorded video.
2. **Strong:** add phases 6, 7 and 8. The live demo.
3. **Best:** add phases 5 and 9. Our own model and the proof.

## 9. Main risks

| Risk | Plan |
|---|---|
| No GPU | `cpu.yaml`: nano model, smaller image, depth less often. Train on Colab or Kaggle. |
| Distances are wrong | Calibrate, then speak in bands instead of metres |
| University Wi-Fi blocks devices from each other | Use the phone or laptop hotspot |
| Too many alerts | Tune on clips, raise thresholds, keep only urgent ones |
| Live demo fails on the day | Show the recorded video and run the phase 4 command |
