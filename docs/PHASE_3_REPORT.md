# Phase 3 — Data Annotation, Augmentation & Dataset Preparation

**Project:** Onion-Grading-System
**Responsible workstream:** Ameg
**Dataset format:** Ultralytics YOLO instance segmentation
**Classes:** Healthy, Damaged, Rotten, Sprouted

## 1. Objective

Prepare an instance-segmentation dataset for onion grading. Each annotated onion is represented by a polygon mask and assigned one of the four project classes.

## 2. Dataset organization

The repository's processed dataset is expected at `data/processed/`:

```text
data/processed/
├── data.yaml
├── images/
│   ├── train/
│   ├── val/
│   └── test/
└── labels/
    ├── train/
    ├── val/
    └── test/
```

The dataset configuration supplied for this work defines:

| Class ID | Class name |
|---:|---|
| 0 | Healthy |
| 1 | Damaged |
| 2 | Rotten |
| 3 | Sprouted |

The configuration uses `images/train`, `images/val`, and `images/test`, with four classes.

## 3. Dataset split and verified statistics

The dataset was re-audited on 2026-12-05 directly from `data/processed/` (images, labels and `data.yaml`). The results match `data/README.md`.

The actual exported split is approximately 70% train, 21% validation and 9%
test by image count (2,723 / 817 / 353). This is the 70/20/10 policy in
`DATASET_GUIDELINES.md`. The Phase 2 checklist in
`PROJECT_PHASES_AND_ALLOCATION.md` separately says 70/15/15; that planning
text conflicts with the exported dataset. No split was changed because doing
so would alter the trained model's data provenance. The team should resolve
the policy discrepancy before creating a replacement split/model.

| Split | Images | Instances |
|---|---:|---:|
| Train | 2,723 | 2,797 |
| Validation | 817 | 846 |
| Test | 353 | 370 |
| **Total** | **3,893** | **4,013** |

| Class | Instances | Share |
|---|---:|---:|
| Healthy | 1,390 | 34.64% |
| Damaged | 1,208 | 30.10% |
| Rotten | 391 | 9.74% |
| Sprouted | 1,024 | 25.52% |
| **Total** | **4,013** | **100%** |

Per-split class counts, image-size breakdowns and integrity results are in
`docs/DATASET_AUDIT.md`. The composite dataset SHA-256 is
`994f072021e7c5ca3e3e1c1578807e58d127f7a23749fd5c858b5a6a6a64c91a`
(7,787 files: `data.yaml`, 3,893 images and 3,893 labels).

## 4. Annotation format and integrity checks

Labels are YOLO segmentation polygon annotations rather than detection-only bounding-box labels. The class ID is followed by normalised polygon coordinates. Each polygon represents one annotated instance.

A read-only audit on 2026-12-05 verified the following structural properties across all 3,893 images and 4,013 polygons:

| Check | Result |
|---|---:|
| Missing label files | 0 |
| Orphan label files | 0 |
| Empty label files | 0 |
| Invalid class IDs | 0 |
| Short or malformed rows | 0 |
| Odd coordinate counts | 0 |
| Non-numeric coordinates | 0 |
| Coordinates outside `[0, 1]` | 0 |
| Polygons with fewer than 3 vertices | 0 |
| Zero-area polygons | 0 |
| Image decode errors | 0 |
| Polygons with bounding-box area below 0.5% of the image | 9 |

Polygon vertex counts range from 4 to 382, with a mean of 26.04 and a median of 24. All nine very small polygons belong to class 0 (Healthy). Structural validity does not by itself prove semantic class correctness or mask alignment; those still require visual review, which is not claimed here.

The per-split image-size breakdown is: train 2,072 images at 512×512 and 651 at 640×640; validation 631 at 512×512 and 186 at 640×640; test 260 at 512×512 and 93 at 640×640. All audited images decode as RGB JPEG with EXIF orientation 1.

## 5. Augmentation

The checkpoint's `train_args` record the online augmentation configuration
used for the run; Ultralytics applies those transforms to training batches,
while validation and test use deterministic preprocessing. No separately
augmented image set is present in `data/processed/`. The original Colab
notebook and full training log are not in this checkout, so the checkpoint
records configuration, not a per-batch transform trace. The annotation-tool
export project and raw source dataset (`data/raw/` is empty) are also absent;
the annotation/edit history cannot be reconstructed or semantic class and
mask alignment independently judged from this repository.

The completed checkpoint (`models/weights/best.pt`) embeds its Ultralytics `train_args`. The augmentation-related arguments recorded there are:

| Setting | Recorded value |
|---|---|
| `hsv_h` / `hsv_s` / `hsv_v` | 0.015 / 0.7 / 0.4 |
| `translate` | 0.1 |
| `scale` | 0.5 |
| `degrees` | 0.0 |
| `shear` | 0.0 |
| `perspective` | 0.0 |
| `flipud` | 0.0 |
| `fliplr` | 0.5 |
| `mosaic` | 1.0 |
| `mixup` | 0.0 |
| `copy_paste` | 0.0 |
| `auto_augment` | `randaugment` |
| `erasing` | 0.4 |
| `close_mosaic` | 10 |

The recorded run did not use the full Phase 2 augmentation recommendations:
rotation (`degrees=0.0`) and vertical flip (`flipud=0.0`) were disabled, and
no standalone Gaussian-blur/brightness/contrast augmentation was recorded.
This report preserves the checkpoint's actual settings rather than claiming
unverified augmentation.

**Source and scope:** these values come from the checkpoint's embedded training arguments, not from an independently supplied notebook. They describe the configured training pipeline for this checkpoint; validation and test metrics use deterministic evaluation preprocessing. The original annotation-tool history is still not available.

## 6. Phase 3 outcome

The processed dataset contains 3,893 four-class YOLO segmentation images and 4,013 polygon instances, split into train, validation and test partitions. Structural integrity checks found no missing pairs, empty labels, invalid class IDs, malformed rows, out-of-range coordinates or degenerate polygons. Class imbalance and the small number of very small masks remain known dataset characteristics.

## 7. Evidence to retain

- `data/processed/data.yaml`
- `docs/DATASET_AUDIT.json` (machine-readable audit output)
- `docs/DATASET_AUDIT.md` (human-readable audit report)
- `training/audit_dataset.py` (read-only reproduction script)
- Dataset SHA-256: `994f072021e7c5ca3e3e1c1578807e58d127f7a23749fd5c858b5a6a6a64c91a`
- Checkpoint-embedded augmentation and training arguments in `models/weights/best.pt`

## 8. Limitations

- The dataset is imbalanced: Rotten has 391 instances (9.74%) versus 1,390 Healthy instances (34.64%).
- Exact duplicate groups are present but within-split (three in train, one in validation); no exact duplicate crosses splits.
- Under a strict near-duplicate criterion (identical 256-bit dHash and 128×128 grayscale MSE < 10), 101 of 817 validation images and 38 of 353 test images have a near-identical training partner. The test split is therefore not fully independent at the image/session level, and test metrics may be optimistic.
- All cross-split near-duplicate pairs are Healthy/Damaged, with no class-set conflicts. None of the cross-split pairs has identical label text; the single identical-label pair is a Sprouted duplicate within train.
- Nine polygons have a bounding-box area below 0.5% of the image; all are Healthy.
- Background border colour differs by class (teal for Healthy/Damaged/Rotten, light for Sprouted), so a background shortcut cannot be ruled out from the data alone.
- The audit verifies structure and counts, not semantic class correctness or mask quality.
- The original annotation-tool history is not available; augmentation values in §5 are taken from checkpoint metadata.
