# 0001. Licences

Date: 2026-12-16. Status: accepted.

## Decision

This repository is published under **AGPL-3.0**.

## Why

Ultralytics publishes its code and models under AGPL-3.0, or sells a commercial licence. Publishing our code under the same licence is the simple and free answer.

## What we checked

| Item | Licence | Source |
|---|---|---|
| Ultralytics 8.4.241 | AGPL-3.0 | [PyPI](https://pypi.org/project/ultralytics/) |
| Depth Anything V2 Small, original metric outdoor weights | Apache-2.0 | [Model card](https://huggingface.co/depth-anything/Depth-Anything-V2-Metric-VKITTI-Small), [authors' repository](https://github.com/DepthAnything/Depth-Anything-V2#license) |
| `Depth-Anything-V2-Metric-Outdoor-Small-hf`, the version in the plan | **Not stated** on its model card | [Model card](https://huggingface.co/depth-anything/Depth-Anything-V2-Metric-Outdoor-Small-hf) |

Only the **Small** depth models are Apache-2.0. The authors publish Base and Large under CC-BY-NC-4.0, so do not switch to them without a new decision.

## Still open

- The `-hf` model card states no licence. We take it to be Apache-2.0, like the original Small weights by the same authors. `backend/config/models.yaml` pins revision `fd2c22027eaf20374204f14099b8341e1925ad39` and the SHA-256 of each file.
- The depth model was trained on Virtual KITTI 2. The authors of Virtual KITTI 1 limit it to non-commercial use. Read the terms of version 2 before any commercial use of Basira.
- The datasets of phase 5 are not chosen yet. Check the licence of each one before using it.

This page is an engineering note, not legal advice.
