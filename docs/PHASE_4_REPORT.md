# Phase 4 — YOLO11-Seg Model Training

**Project:** Onion-Grading-System
**Responsible workstream:** Ameg
**Model:** YOLO11n-Seg
**Framework:** Ultralytics 8.4.227

## 1. Objective

Train an instance-segmentation model to identify onion instances and segment their masks, assigning each instance to one of four classes: Healthy, Damaged, Rotten or Sprouted.

## 2. Model and training environment

### Verified checkpoint metadata

The checkpoint was inspected directly on 2026-12-05. The following fields are embedded in `models/weights/best.pt`:

| Field | Verified value |
|---|---|
| Path | `models/weights/best.pt` |
| Size | 6,049,252 bytes |
| SHA-256 | `912be6c1451becedf2447a157aab8552376594ec266b772c589e5f382f783ac4` |
| Ultralytics version | 8.4.227 |
| Task | `segment` |
| Classes | Healthy, Damaged, Rotten, Sprouted |
| Base model | `yolo11n-seg.pt` |
| Training run name | `yolo11n_baseline` |
| Checkpoint date (UTC) | 2026-12-04T21:02:23Z |
| Epoch field | `-1` (final checkpoint) |
| Optimizer state | Stripped; not resumable |

### Training-log claims

The following values come from the supplied training log and were **not** independently reproduced in this audit:

- Runtime: Google Colab
- GPU: NVIDIA Tesla T4 (14,913 MiB reported)
- PyTorch: 2.14.1+cu130
- Epochs completed: 100
- Total training duration: 2.776 hours
- Fused model: 114 layers, 2,850,196 parameters, 9.7 GFLOPs

These are retained as training-log claims, not verified measurements.

## 3. Validation results

The checkpoint embeds the validation metrics from training. They were computed on 817 validation images containing 846 instances.

**Overall validation metrics (embedded in the checkpoint):**

| Metric | Box | Mask |
|---|---:|---:|
| Precision | 0.861 | 0.861 |
| Recall | 0.900 | 0.899 |
| mAP50 | 0.931 | 0.927 |
| mAP50–95 | 0.846 | 0.852 |

### Per-class validation metrics

The per-class table below comes from the supplied training log. It is **not** independently reproduced; a separate validation run with `training/evaluate.py --split val` would verify it.

| Class | Mask Precision | Mask Recall | Mask mAP50 | Mask mAP50–95 |
|---|---:|---:|---:|---:|
| Healthy | 0.863 | 0.939 | 0.954 | 0.912 |
| Damaged | 0.798 | 0.924 | 0.942 | 0.871 |
| Rotten | 0.875 | 0.787 | 0.864 | 0.795 |
| Sprouted | 0.906 | 0.947 | 0.949 | 0.831 |
| **Overall** | **0.861** | **0.899** | **0.927** | **0.852** |

The Rotten class had the lowest validation recall and mask mAP50–95 among the four classes. This class should be monitored during test evaluation and any subsequent error analysis.

## 4. Test evaluation (held-out split)

### Recorded test run

The completed local CPU evaluation is recorded in
`runs/evaluation/yolo11n_seg_test/metrics.json` and `metrics.md`. I inspected
both files and checked that their checkpoint SHA-256 matches
`models/weights/best.pt`, their dataset SHA-256 matches the Phase 3 audit, and
their split counts are 353 images and 370 instances. The metric values below
come from that machine-readable evaluation artifact, not estimates from
plots. The artifact was produced by the user's completed local run; this
audit workspace does not have PyTorch or Ultralytics installed, so inference
was not rerun here.

The recorded environment is Windows 11, Python 3.14.6, Ultralytics 8.4.227
and PyTorch 2.15.0+cpu; device CPU, batch 1 and image size 640. The operator
identified the processor as an Intel Core i5-1235U; this is not recorded in
`metrics.json`.

**Overall test metrics:**

| Metric | Box | Mask |
|---|---:|---:|
| Precision | 0.8273 | 0.8153 |
| Recall | 0.9142 | 0.9036 |
| mAP50 | 0.9482 | 0.9396 |
| mAP50–95 | 0.8567 | 0.8510 |

**Per-class mask metrics:**

| Class | Instances | Precision | Recall | AP50 | AP50–95 |
|---|---:|---:|---:|---:|---:|
| Healthy | 122 | 0.8436 | 0.9284 | 0.9672 | 0.9337 |
| Damaged | 103 | 0.7309 | 0.9320 | 0.9362 | 0.8650 |
| Rotten | 37 | 0.8871 | 0.8649 | 0.9315 | 0.8598 |
| Sprouted | 108 | 0.7996 | 0.8889 | 0.9236 | 0.7455 |

These test results are distinct from the validation metrics in §3. The
artifact also contains per-class box metrics and raw/normalized confusion
matrices.

### Confusion-matrix interpretation

The artifact records matrix orientation `[predicted][true]` and normalizes
each true-class column. Its diagonal is per-class recall at validator
confidence 0.001 and IoU 0.7, not precision or AP:

| Class | Normalized diagonal (recall) |
|---|---:|
| Healthy | 0.885246 |
| Damaged | 0.893204 |
| Rotten | 0.702703 |
| Sprouted | 0.990741 |

### Leakage caveat

The dataset audit found that 38 of 353 test images have a near-identical training partner under a strict criterion (identical 256-bit dHash and 128×128 grayscale MSE < 10). The test split is therefore not fully independent at the image/session level, and the test score may be optimistic. See `docs/DATASET_AUDIT.md` for the full analysis. The recorded metrics are reproducible from the local evaluation artifacts, but the near-duplicate overlap limits the strength of image-level generalization claims.

## 5. Model artifact

The trained checkpoint is `best.pt`, stored at:

```text
models/weights/best.pt
```

Its SHA-256 is recorded in `models/weights/best.pt.sha256`:

```text
912be6c1451becedf2447a157aab8552376594ec266b772c589e5f382f783ac4
```

The checkpoint is ignored by `.gitignore` (`*.pt`) and must be distributed separately. Keep the original training run outputs and evaluation archive as evidence. Do not overwrite another team member's model artifact without coordination.

## 6. Reproducibility

`training/train.py` now provides a repository training entry point configured
from the checkpoint's embedded arguments. It trains from `yolo11n-seg.pt`,
validates on the validation partition and never uses the test partition for
training or hyperparameter selection. The supplied Colab notebook and full
training log were not included in this checkout, so the historical Colab
runtime claims below cannot be independently verified from this repository.
The script writes the Ultralytics run artifacts locally; it only copies a
checkpoint into `models/weights/best.pt` when `--export-best` is supplied.

`src/ai/yolo_detector.py` is the inference adapter. It loads the local
checkpoint and formats detections as JSON-ready dictionaries with class,
confidence, pixel-coordinate box and polygon, and inference timing fields.

The evaluation script `training/evaluate.py` runs Ultralytics validation without training. It defaults to the test split on CPU, keeps the existing command-line behaviour, and now also supports `--split val`, `--device`, `--batch`, `--output` and related flags. Each run writes `metrics.json` and `metrics.md` with overall and per-class box/mask metrics, checkpoint and dataset SHA-256 values, library versions and split counts. A pinned Colab runbook is in `training/COLAB_EVALUATION.md`.

The checkpoint embeds the following training arguments:

| Argument | Recorded value |
|---|---|
| `epochs` | 100 |
| `patience` | 20 |
| `batch` | 4 |
| `imgsz` | 640 |
| `optimizer` | AdamW |
| `lr0` / `lrf` | 0.001 / 0.01 |
| `momentum` | 0.937 |
| `weight_decay` | 0.0005 |
| `warmup_epochs` | 3 |
| `seed` | 42 |
| `deterministic` | true |
| `amp` | true |
| `workers` | 2 |

These values come from the checkpoint's embedded `train_args`. The augmentation settings are listed in `docs/PHASE_3_REPORT.md` §5. They document the configured run for this checkpoint; they are not a substitute for the original notebook if one is available.

## 7. Conclusion

The YOLO11n-Seg training completed for 100 epochs on a Tesla T4 according to the training log. The checkpoint itself embeds an overall validation Mask mAP50 of 0.927 and Mask mAP50–95 of 0.852. The recorded local CPU test evaluation reports Mask mAP50 0.9396 and Mask mAP50–95 0.8510; these values come from the machine-readable test artifact and are distinct from validation results.

These results support retaining the current checkpoint for the capstone workflow, subject to the team's integration and application-level testing. Two caveats remain: the test split contains images with near-identical training partners, and model performance does not by itself establish calibrated physical sizing or final grading accuracy. Those depend on the wider system and its calibration/rules components.
