# Dataset Audit — YOLO Segmentation Dataset

Generated: 2026-12-05T11:36:02+00:00

Data root: `data/processed`

Dataset SHA-256: `994f072021e7c5ca3e3e1c1578807e58d127f7a23749fd5c858b5a6a6a64c91a`

Files hashed: 7787

## 1. Split summary

| Split | Images | Labels | Instances | Missing labels | Orphan labels | Empty labels | Format errors |
|---|---:|---:|---:|---:|---:|---:|---:|
| train | 2723 | 2723 | 2797 | 0 | 0 | 0 | 0 |
| val | 817 | 817 | 846 | 0 | 0 | 0 | 0 |
| test | 353 | 353 | 370 | 0 | 0 | 0 | 0 |
| **Total** | **3893** | **3893** | **4013** | **0** | **0** | **0** | **0** |

## 2. Class distribution

| Class ID | Class | Instances | Share |
|---:|---|---:|---:|
| 0 | Healthy | 1390 | 34.64% |
| 1 | Damaged | 1208 | 30.10% |
| 2 | Rotten | 391 | 9.74% |
| 3 | Sprouted | 1024 | 25.52% |
| **Total** | | **4013** | **100.00%** |

Per-split class instances:

| Split | Healthy | Damaged | Rotten | Sprouted |
|---|---:|---:|---:|---:|
| train | 972 | 841 | 274 | 710 |
| val | 296 | 264 | 80 | 206 |
| test | 122 | 103 | 37 | 108 |

## 3. Integrity checks

| Check | Count |
|---|---:|
| Missing label files | 0 |
| Orphan label files | 0 |
| Empty label files | 0 |
| Invalid class IDs | 0 |
| Short/malformed rows | 0 |
| Odd coordinate counts | 0 |
| Non-numeric coordinates | 0 |
| Coordinates outside [0, 1] | 0 |
| Polygons with fewer than 3 vertices | 0 |
| Zero-area polygons | 0 |
| Image decode errors | 0 |
| Polygons with bbox area < 0.5% | 9 |

Image sizes:

| Split | Sizes |
|---|---|
| train | 512x512: 2072, 640x640: 651 |
| val | 512x512: 631, 640x640: 186 |
| test | 512x512: 260, 640x640: 93 |

## 4. Duplicates

| Type | Groups | Groups spanning splits |
|---|---:|---:|
| Exact byte-identical | 4 | 0 |
| Exact decoded-pixel | 4 | 0 |

### Exact byte-identical groups

- 2 images in splits train
  - `train/cepametric_sprouted_seg_000321_cepametric_kaggle_3_sprouted_datasets_001657_IMG_20250818_162007_jpg.rf.74480d392e1412bac1ca77daab1a9790(1).jpg`
  - `train/cepametric_sprouted_seg_002700_cepametric_kaggle_3_sprouted_datasets_001657_IMG_20250818_162007_jpg.rf.74480d392e1412bac1ca77daab1a9790.jpg`
- 2 images in splits train
  - `train/cepametric_sprouted_seg_001740_cepametric_kaggle_3_sprouted_datasets_001582_IMG_20250818_164735_jpg.rf.ad345e3d7574e81c373c9bdde9582500.jpg`
  - `train/cepametric_sprouted_seg_002542_cepametric_kaggle_3_sprouted_datasets_001582_IMG_20250818_164735_jpg.rf.ad345e3d7574e81c373c9bdde9582500(1).jpg`
- 2 images in splits train
  - `train/cepametric_sprouted_seg_002151_cepametric_kaggle_3_sprouted_datasets_001592_IMG_20250818_172556_jpg.rf.cbe4694cd7d4f6878affa061e14473a2.jpg`
  - `train/cepametric_sprouted_seg_002579_cepametric_kaggle_3_sprouted_datasets_001592_IMG_20250818_172556_jpg.rf.cbe4694cd7d4f6878affa061e14473a2(1).jpg`
- 2 images in splits val
  - `val/cepametric_sprouted_seg_000528_cepametric_kaggle_3_sprouted_datasets_001597_IMG_20250818_170607_jpg.rf.8be28d94133535b7daa29dcf08d0a132(1).jpg`
  - `val/cepametric_sprouted_seg_000643_cepametric_kaggle_3_sprouted_datasets_001597_IMG_20250818_170607_jpg.rf.8be28d94133535b7daa29dcf08d0a132.jpg`

### Exact decoded-pixel groups

- 2 images in splits train
  - `train/cepametric_sprouted_seg_000321_cepametric_kaggle_3_sprouted_datasets_001657_IMG_20250818_162007_jpg.rf.74480d392e1412bac1ca77daab1a9790(1).jpg`
  - `train/cepametric_sprouted_seg_002700_cepametric_kaggle_3_sprouted_datasets_001657_IMG_20250818_162007_jpg.rf.74480d392e1412bac1ca77daab1a9790.jpg`
- 2 images in splits train
  - `train/cepametric_sprouted_seg_001740_cepametric_kaggle_3_sprouted_datasets_001582_IMG_20250818_164735_jpg.rf.ad345e3d7574e81c373c9bdde9582500.jpg`
  - `train/cepametric_sprouted_seg_002542_cepametric_kaggle_3_sprouted_datasets_001582_IMG_20250818_164735_jpg.rf.ad345e3d7574e81c373c9bdde9582500(1).jpg`
- 2 images in splits train
  - `train/cepametric_sprouted_seg_002151_cepametric_kaggle_3_sprouted_datasets_001592_IMG_20250818_172556_jpg.rf.cbe4694cd7d4f6878affa061e14473a2.jpg`
  - `train/cepametric_sprouted_seg_002579_cepametric_kaggle_3_sprouted_datasets_001592_IMG_20250818_172556_jpg.rf.cbe4694cd7d4f6878affa061e14473a2(1).jpg`
- 2 images in splits val
  - `val/cepametric_sprouted_seg_000528_cepametric_kaggle_3_sprouted_datasets_001597_IMG_20250818_170607_jpg.rf.8be28d94133535b7daa29dcf08d0a132(1).jpg`
  - `val/cepametric_sprouted_seg_000643_cepametric_kaggle_3_sprouted_datasets_001597_IMG_20250818_170607_jpg.rf.8be28d94133535b7daa29dcf08d0a132.jpg`

## 5. Near-duplicate imagery

Criterion: identical 256-bit dHash AND 128x128 grayscale MSE < threshold (MSE threshold: 10.0).

| Direction | Pairs | Affected images |
|---|---:|---|
| test->test | 6 | test: 9 |
| test->train | 142 | train: 108, test: 38 |
| test->val | 38 | val: 25, test: 24 |
| train->train | 498 | train: 320 |
| val->train | 316 | train: 189, val: 101 |
| val->val | 48 | val: 56 |

- Total verified pairs: **1048** (cross-split: 496); label text identical in 1 pair (cross-split identical: 0); same per-line vertex counts in 184 pairs.
- Class-set conflicts: **0**.

These are near-identical images, not necessarily copied annotations. They indicate that the splits are not independent at the image/session level.

## 6. Background border colour

| Class | Sample size | Mean RGB | Mean BGR |
|---|---:|---|---|
| Healthy | 200 | [70.71, 153.74, 157.45] | [157.45, 153.74, 70.71] |
| Damaged | 200 | [72.08, 157.22, 160.7] | [160.7, 157.22, 72.08] |
| Rotten | 200 | [71.47, 151.97, 156.22] | [156.22, 151.97, 71.47] |
| Sprouted | 200 | [158.05, 160.05, 162.08] | [162.08, 160.05, 158.05] |

## 7. Polygon geometry

Polygon count: 4013; vertices min 4, max 382, mean 26.04, median 24.

## 8. Limitations

- The audit verifies structure and counts, not semantic class correctness or mask quality.
- Near-duplicate detection uses a strict perceptual-hash + MSE criterion; it may miss transformed copies.
- Background means are sampled per class and depend on the border-sampling width.
- The dataset is not leakage-free at the image/session level; test metrics may be optimistic.
- Exact duplicate groups are within-split, but near-duplicates cross splits.

## Reproduction

```bash
python training/audit_dataset.py --near-duplicates
```

The script is read-only with respect to `data/processed/`.
