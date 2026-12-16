# Evaluation

Only measured results. Each one says how it was measured.

## Phase 2: detection speed

Date: 2026-12-16. Laptop described in [decision 0002](decisions/0002-gpu-profile.md), on PyTorch 2.16.0 and Ultralytics 8.4.242.

**Test clip:** 300 images of 1280x720, made by moving over one sample photo of Ultralytics (`bus.jpg`). It is **not a real street video**, so it says little about detection quality.

Time for one image, detection only, with a warm model:

| Profile | Model | Image size | Mean | 95th percentile |
|---|---|---|---|---|
| GPU, half precision | yolo26n | 640 | 25.9 and 26.9 ms | 40.4 and 40.8 ms |
| GPU, half precision | yolo26s | 640 | 26.8 and 27.2 ms | 41.1 and 42.1 ms |
| CPU | yolo26n | 480 | 48.3 ms | 71.2 ms |

The GPU models were run twice. The CPU profile was run once.

**What it means:** the small model costs about the same as nano on this GPU, so the GPU profile keeps `yolo26s`. The target is 10 images per second, or 100 ms per image for **all** steps. Depth and tracking are not measured yet.

**Failure seen:** on this clip, nano labelled a vehicle as a car in 62 detections. The small model found the bus in all 300 images and reported no car.

## Phase 2: detection quality

Not measured. It needs real street videos.

## Phase 3: depth speed

Date: 2026-12-16. Same laptop and same test clip as above, with Depth Anything V2 Metric Outdoor Small and Transformers 5.27.1. Every third image, 100 in total. Two runs on the GPU:

| Precision | Shorter side | Mean | 95th percentile | Distances compared with the first line |
|---|---|---|---|---|
| Full | 518 | 117.0 and 120.2 ms | 120.0 and 122.7 ms | reference |
| **Half** | **518** | **42.3 and 41.1 ms** | **48.1 and 44.9 ms** | **0.1% median difference** |
| Half | 420 | 41.0 and 38.5 ms | 45.6 and 44.3 ms | 6.8% farther |
| Half | 350 | 39.5 and 53.7 ms | 45.5 and 78.2 ms | 12% farther |
| Half | 308 | 39.0 and 42.5 ms | 45.8 and 55.7 ms | 17% farther |
| Half | 252 | 38.7 and 42.6 ms | 44.9 and 52.5 ms | 27% farther |

**What it means**

- The GPU profile uses half precision and 518. Smaller images save almost nothing on this GPU.
- The image size changes the distances, so a correction is valid only for the size used to make it. The code checks this.

With `basira analyze`, in two runs: detection took 35.2 and 36.5 ms, and distance 41.9 and 45.5 ms. Together this is about 80 ms per image on average, for a target of 100 ms for all steps. The slower images can exceed 100 ms: the 95th percentiles are about 50 and 57 ms. The CPU profile was not measured with depth.

## Phase 3: distance error

**Not measured.** It needs the clips filmed with a tape measure.

## Phase 3: simulated effect of noise on the closing speed

A simulation, not a measurement: an object that does not move, 10 images per second, with random errors in its distance. The table shows how often its closing speed is wrongly 2 m/s or more, the limit of the approaching vehicle rule.

| Window | Random error | At 3 m | At 5 m | At 10 m |
|---|---|---|---|---|
| 600 ms | 10% | 0.1% | 2.8% | 16.3% |
| **1000 ms** (used) | 5% | 0% | 0% | 0% |
| **1000 ms** (used) | 10% | 0% | 0% | 2.7% |
| 1500 ms | 10% | 0% | 0% | 0.1% |

The real noise is unknown. Phase 4 must measure it on real clips.
