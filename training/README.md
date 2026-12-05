# Training and Evaluation

This folder contains reproducibility support for Ameg's Phase 4 work.

## Train YOLO11n-Seg

`train.py` reproduces the training configuration recorded in the supplied
checkpoint. It uses the training and validation splits only; it does not tune
on the test split. From the repository root:

```bash
python training/train.py --device 0 --epochs 100 --batch 4
```

The default base model is `yolo11n-seg.pt`. Ultralytics writes the run,
training curves and `weights/best.pt` under `runs/train/yolo11n_seg/`. The
script never overwrites an existing checkpoint. Optional export must use a
new destination path:

```bash
python training/train.py --device 0 --export-best models/weights/best_candidate.pt
```

Use a fresh run name if the default run directory already exists. For a Colab
T4, install `training/requirements-eval.txt` (or the full `requirements.txt`)
and upload/clone the dataset and code before running the command. Keep the
Colab notebook and console log with the run artifacts; this repository does
not contain the original notebook used for the current checkpoint.

## Inference adapter

`src/ai/yolo_detector.py` loads the local checkpoint and returns JSON-ready
per-image records. Detection polygons and boxes use pixel coordinates in the
original image. Install the project dependencies before constructing the
detector.

## Existing trained model

The project uses YOLO11n-Seg and the completed checkpoint should be placed at:

```text
models/weights/best.pt
```

Do not commit a large model checkpoint to Git unless the team's repository policy permits it. If weights are stored externally, document the trusted download location and checksum in the project handover.

## Environment

The recorded training environment used Ultralytics 8.4.227. For a pinned evaluation environment, install:

```bash
pip install -r training/requirements-eval.txt
```

The `best.pt` checkpoint is ignored by `.gitignore` (`*.pt`). It must be placed
at `models/weights/best.pt` separately; its SHA-256 is recorded in
`models/weights/best.pt.sha256`.

## Evaluate on CPU

From the repository root:

```bash
python training/evaluate.py
```

By default, the script evaluates the test split with batch size 1 on CPU and writes results under `runs/evaluation/`. CPU evaluation can be slow.

The default invocation is unchanged, but optional flags are available:

```bash
python training/evaluate.py --split test --device cpu --batch 1 --imgsz 640
python training/evaluate.py --split val --device 0 --batch 4 --name yolo11n_seg_val
python training/evaluate.py --help
```

Each run writes `metrics.json` and `metrics.md` next to the Ultralytics plots.
The JSON records per-class box and mask precision, recall, AP50 and AP50-95,
checkpoint/dataset SHA-256 values, library versions and split counts.

## Evaluate on Google Colab T4

Use `training/COLAB_EVALUATION.md` for the full runbook. The short version:

```bash
pip install -r training/requirements-eval.txt
python training/evaluate.py --split test --device 0 --batch 4 --imgsz 640
```

Upload `best.pt` separately because it is not tracked by git.

## Evaluate on a GPU

For a GPU environment, use the same dataset YAML and checkpoint with the Ultralytics validation API, setting `device=0` and a suitable batch size (for example, 4 on a T4). Do not change the test set or tune model settings against it after reporting final test performance.

## Training provenance

The supplied training log records 100 epochs, 2.776 hours, a Tesla T4, Ultralytics 8.4.227 and a YOLO11n-Seg model. The checkpoint's embedded `train_args` provide the configured hyperparameters and augmentation settings; they are recorded in `docs/PHASE_4_REPORT.md` §6 and `docs/PHASE_3_REPORT.md` §5. The original notebook is still the preferred primary source if available.
