# Colab T4 Evaluation Runbook

This runbook reproduces the Phase 4 test evaluation without retraining. Run it
on a fresh Google Colab GPU runtime (T4 or better). The repository dataset is
tracked in git, but `models/weights/best.pt` is ignored by `.gitignore` and must
be uploaded separately.

## 1. Get the repository and checkpoint

```bash
# In Colab
!git clone <your-repository-url> onion-grading-system
%cd onion-grading-system

# Upload best.pt from local storage, or mount Google Drive and copy it.
from google.colab import files
uploaded = files.upload()  # select best.pt
!mkdir -p models/weights
!mv best.pt models/weights/best.pt
```

If the repository is private, upload a zip of the working tree instead of
cloning, then unzip it and `%cd` into it.

## 2. Verify the checkpoint

```bash
!sha256sum models/weights/best.pt
```

Expected:

```text
912be6c1451becedf2447a157aab8552376594ec266b772c589e5f382f783ac4  models/weights/best.pt
```

Do not continue if the checksum differs.

## 3. Install the pinned evaluation environment

```bash
!python -m pip install -q -r training/requirements-eval.txt
```

## 4. Run the test evaluation

```bash
!python training/evaluate.py \
  --split test \
  --device 0 \
  --batch 4 \
  --imgsz 640 \
  --output runs/evaluation \
  --name yolo11n_seg_test
```

The script writes `metrics.json`, `metrics.md` and Ultralytics plots under
`runs/evaluation/yolo11n_seg_test/`.

## 5. Optional: reproduce the validation table

```bash
!python training/evaluate.py \
  --split val \
  --device 0 \
  --batch 4 \
  --imgsz 640 \
  --output runs/evaluation \
  --name yolo11n_seg_val
```

This is useful for checking the per-class validation table in
`docs/PHASE_4_REPORT.md`. It is separate from the test result.

## 6. Save the evidence

Download at least:

```text
runs/evaluation/yolo11n_seg_test/metrics.json
runs/evaluation/yolo11n_seg_test/metrics.md
runs/evaluation/yolo11n_seg_test/confusion_matrix.png
runs/evaluation/yolo11n_seg_test/confusion_matrix_normalized.png
runs/evaluation/yolo11n_seg_test/MaskPR_curve.png
runs/evaluation/yolo11n_seg_test/MaskF1_curve.png
runs/evaluation/yolo11n_seg_test/BoxPR_curve.png
runs/evaluation/yolo11n_seg_test/BoxF1_curve.png
```

Also save the full notebook/console log and the output of:

```bash
!nvidia-smi
!python -c "import ultralytics, torch; print(ultralytics.__version__, torch.__version__)"
```

## 7. Rules

- Do not tune confidence, IoU, augmentations or hyperparameters against the
  test split and then report the same run as an untouched test result.
- Keep validation and test metrics separate.
- Keep the checkpoint SHA-256 with the evaluation artifacts.
- If the reproduced test metrics differ from the previously supplied values,
  report both and investigate the protocol/environment difference rather than
  silently replacing either value.
