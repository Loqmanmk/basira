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
