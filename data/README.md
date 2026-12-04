# OnionGrade AI — Dataset Directory Guide

This folder contains all datasets for **Phase 3 (Data Preparation)** and **Phase 4 (YOLO Instance Segmentation Training)**.

---

## 1. Ready-to-Train Dataset (`data/processed/`)

**Use this folder directly for Phase 4 (`YOLOv8-Seg` / `YOLOv11-Seg` training).**

```text
data/processed/
├── data.yaml                  # YOLO dataset config (nc=4, relative paths)
├── images/
│   ├── train/                 # 2,723 images (70%)
│   ├── val/                   # 817 images (20%)
│   └── test/                  # 353 images (10%)
└── labels/
    ├── train/                 # 2,723 YOLOv8-Seg polygon .txt files
    ├── val/                   # 817 YOLOv8-Seg polygon .txt files
    └── test/                  # 353 YOLOv8-Seg polygon .txt files
```

### Class Mapping (`data/processed/data.yaml`)

| Class ID | Class Name | Total Polygon Instances | Train | Val | Test |
| :---: | :--- | :---: | :---: | :---: | :---: |
| `0` | **Healthy** | `1,390` | `972` | `296` | `122` |
| `1` | **Damaged** | `1,208` | `841` | `264` | `103` |
| `2` | **Rotten** | `391` | `274` | `80` | `37` |
| `3` | **Sprouted** | `1,024` | `710` | `206` | `108` |
| **Total** | | **`4,013`** *(across `3,893` images)* | **`2,723` imgs** | **`817` imgs** | **`353` imgs** |

### Quick Train Command (Phase 4)
```bash
yolo segment train data=data/processed/data.yaml model=yolov8s-seg.pt imgsz=640 epochs=80 batch=16
```
Save the resulting best checkpoint to `models/weights/best.pt`.

---

## 2. Raw Source Datasets (`data/raw/`)

* **Used to build `data/processed/`:**
  * `Onion Grading.v7i.yolov8/` — Source for `Healthy` (`Class 1` + `Extra Class`), `Damaged` (`Class 2`), and `Rotten` (`Reject`).
  * `cepametric_sprouted_seg/` — Polygon-segmented `Sprouted` images generated from `cepametric_kaggle/*/sprouted/`.
* **Additional unused raw backups:**
  * `cepametric_kaggle/`, `mendeley_bulbs/`, `bad onion.v2i.yolov8/`, `onion disease.v1i.yolov8/`, `onion.v1i.yolov8/`, `CepaMetric-Onion-Quality-Assessment-main/`.

---

## 3. Sample Inputs (`data/sample_inputs/`)
Place sample test images (with `40 mm` ArUco marker or `₹5/₹10` coin) here for Phase 5/6 calibration and viva demos.

---

## 4. Known Dataset Biases & Phase 4 Training Recommendations

Before training in Phase 4, keep these verified dataset biases in `data/processed/` in mind:

1. **Background Shortcut Bias (`Sprouted` vs Other 3 Classes):**
   * `0: Healthy`, `1: Damaged`, and `2: Rotten` come from `Onion Grading.v7i.yolov8` (teal-green box background, mean border BGR `[140, 135, 66]`).
   * `3: Sprouted` comes from `cepametric_kaggle` (light/white table background, mean border BGR `[159, 159, 159]`).
   * *Risk:* Without augmentation or extra light-background samples for `Healthy`/`Damaged`/`Rotten`, the model may associate white backgrounds with `Sprouted`.
2. **Class Imbalance (`Rotten` Underrepresented):**
   * `Rotten` has **`391`** instances (`9.7%`), compared to `Healthy` (`1,390`), `Damaged` (`1,208`), and `Sprouted` (`1,024`).
3. **Resolution, Variety & Minor Polygon Notes:**
   * `Healthy`/`Damaged`/`Rotten` images are `512×512`, while `Sprouted` images are `640×640`.
   * Bulbs are predominantly red onions (very few white onions), and `9` tiny polygons (`< 0.5%` bbox area) exist in class `0`.
4. **Recommended Mitigations During Training (or Dataset Expansion):**
   * Enable Ultralytics `mosaic`, `copy_paste`, and `hsv_*` augmentations during training (keep `shear=0.0` so circularity for Phase 6 size estimation is preserved).
   * Optionally supplement `Rotten` and white-table `Healthy`/`Damaged` samples from `data/raw/cepametric_kaggle/` and `data/raw/mendeley_bulbs/`, and drop the `9` `< 0.5%` sliver polygons.
