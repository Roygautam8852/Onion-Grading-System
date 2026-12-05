# Model Evaluation — YOLO11n-Seg

## Status

A completed local CPU test evaluation is recorded in
`runs/evaluation/yolo11n_seg_test/metrics.json` and `metrics.md`. The values
below come from those artifacts; their checkpoint hash, dataset hash and test
counts were cross-checked against the available checkpoint and Phase 3 audit.
This audit environment lacks PyTorch and Ultralytics, so it did not rerun the
model. Validation results remain separate and are identified as
checkpoint-embedded or training-log values.

## Evaluation protocol

| Item | Value |
|---|---|
| Checkpoint | `models/weights/best.pt` |
| Checkpoint SHA-256 | `912be6c1451becedf2447a157aab8552376594ec266b772c589e5f382f783ac4` |
| Checkpoint size | 6,049,252 bytes |
| Model family / task | YOLO11n-Seg / `segment` |
| Framework version | Ultralytics 8.4.227 |
| Dataset | `data/processed/`, 3,893 images / 4,013 instances |
| Dataset SHA-256 | `994f072021e7c5ca3e3e1c1578807e58d127f7a23749fd5c858b5a6a6a64c91a` |
| Validation split | 817 images / 846 instances |
| Test split | 353 images / 370 instances |
| Input size | 640 |
| Evaluation split | test (validation reported separately) |
| Test environment | Windows 11, Python 3.14.6, Ultralytics 8.4.227, PyTorch 2.15.0+cpu |
| Device / batch / workers | CPU / 1 / 0 |

Do not use test results to tune model hyperparameters and then continue reporting the same test set as an untouched final test. Keep validation and test metrics separate.

## Validation reference (embedded in the checkpoint)

| Metric | Box | Mask |
|---|---:|---:|
| Precision | 0.861 | 0.861 |
| Recall | 0.900 | 0.899 |
| mAP50 | 0.931 | 0.927 |
| mAP50–95 | 0.846 | 0.852 |

The per-class validation table in `docs/PHASE_4_REPORT.md` comes from the supplied training log and is not independently reproduced.

## Recorded test results

### Overall metrics

| Metric | Box | Mask |
|---|---:|---:|
| Precision | 0.8273 | 0.8153 |
| Recall | 0.9142 | 0.9036 |
| mAP50 | 0.9482 | 0.9396 |
| mAP50–95 | 0.8567 | 0.8510 |

### Per-class mask metrics

| Class | Instances | Precision | Recall | AP50 | AP50–95 |
|---|---:|---:|---:|---:|---:|
| Healthy | 122 | 0.8436 | 0.9284 | 0.9672 | 0.9337 |
| Damaged | 103 | 0.7309 | 0.9320 | 0.9362 | 0.8650 |
| Rotten | 37 | 0.8871 | 0.8649 | 0.9315 | 0.8598 |
| Sprouted | 108 | 0.7996 | 0.8889 | 0.9236 | 0.7455 |

These are values from the recorded test run, not validation metrics. The
generated `metrics.md` also records all per-class box metrics.

## Confusion matrix

The recorded normalized diagonal is 0.885246 for Healthy, 0.893204 for
Damaged, 0.702703 for Rotten and 0.990741 for Sprouted. Rotten recall
therefore warrants particular review.

The normalisation semantics were verified against the pinned Ultralytics 8.4.227 source:

- `ConfusionMatrix.matrix` is indexed `[predicted, true]`.
- The normalised confusion matrix divides each true-class column by its sum.
- Therefore a normalised diagonal cell is the per-class recall at the validator's matching settings — not precision and not mAP.
- This interpretation only holds if the matrix was produced by that same version and code path.

`training/evaluate.py` extracted the raw and true-class-normalised matrix into
the recorded `metrics.json`.

## Leakage caveat

The audit found that 38 of 353 test images have a near-identical training partner under a strict criterion (identical 256-bit dHash and 128×128 grayscale MSE < 10). The test split is therefore not fully independent at the image/session level, and test metrics may be optimistic. Validation is affected more strongly: 101 of 817 validation images have such a training partner. See `docs/DATASET_AUDIT.md`.

The machine-readable artifact records overall and per-class box/mask metrics,
test counts, and confusion-matrix values. It does not record per-image
inference speed or a console log. The operator's Intel Core i5-1235U
identification was supplied separately and is not present in the artifact.

## Evidence

The local evaluation directory contains `metrics.json`, `metrics.md`,
confusion matrices, Mask/Box PR and F1 curves, and three prediction/label
visualization pairs. These outputs are currently untracked and intentionally
not included in the approved staging list. The checkpoint hash accompanies
the metrics. The dataset audit found 38 test images with near-identical
training partners, so the test split is not fully independent at the
image/session level and metrics may be optimistic.

Training can be rerun with `python training/train.py`; inference is exposed by
`src/ai/yolo_detector.py`. The original Google Colab notebook and training
console log for the supplied checkpoint were not present in this checkout.
