# 0002. GPU profile

Date: 2026-12-16. Status: accepted, to be confirmed by a measurement in phase 2.

## Decision

Develop with the **GPU profile**. `gpu.yaml` is created in phase 2, when there is code to read it.

## The machine

| Item | Value |
|---|---|
| GPU | NVIDIA Quadro RTX 4000, 8 GB, 60 W limit, driver 596.72 |
| CPU | Intel Core i7-9750H, 6 cores, 12 threads |
| Memory | 64 GB |
| System | Windows 11 Pro |
| Python, uv | 3.12.6, 0.13.7 |
| Node, npm | 24.12.0, 11.6.2 |

## Why

The plan expects small models (YOLO26 nano or small, and the Small depth model), and 8 GB of GPU memory should be enough for them.

## Not proven yet

PyTorch has not run on this GPU. Phase 2 must check that it sees the card and measure the real speed.
