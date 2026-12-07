"""Evaluate an existing YOLO11-Seg checkpoint on a repository dataset split.

Default behaviour (unchanged):
    python training/evaluate.py

That runs the test split on CPU with batch size 1 and writes Ultralytics output
under ``runs/evaluation/``. Optional flags allow Colab/GPU runs and additional
machine-readable output:

    python training/evaluate.py --split val --device 0 --batch 4

The script does not train or modify the checkpoint, and it does not edit
``data/processed/data.yaml``. A temporary dataset YAML with an absolute ``path``
is written under ``runs/`` so the repository's relative-path config is left
untouched.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import platform
import sys
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import numpy as np
import yaml

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_DATA_YAML = ROOT / "data" / "processed" / "data.yaml"
DEFAULT_WEIGHTS = ROOT / "models" / "weights" / "best.pt"
DEFAULT_OUTPUT = ROOT / "runs" / "evaluation"
IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp", ".bmp", ".tif", ".tiff"}
SPLITS = ("train", "val", "test")


def sha256_file(path: Path) -> str:
    """Return the SHA-256 of a file."""
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def resolve_split_dirs(data_yaml: Path, split: str) -> tuple[Path, Path]:
    """Resolve image and label directories for a split without editing the YAML."""
    config = yaml.safe_load(data_yaml.read_text(encoding="utf-8"))
    if not isinstance(config, dict):
        raise ValueError(f"Dataset YAML must contain a mapping: {data_yaml}")
    root = Path(config.get("path", "."))
    if not root.is_absolute():
        root = (data_yaml.parent / root).resolve()

    split_value = config.get(split)
    if split_value is None:
        raise KeyError(f"Split '{split}' not found in {data_yaml}")
    if isinstance(split_value, list):
        if not split_value:
            raise ValueError(f"Split '{split}' is an empty list in {data_yaml}")
        split_value = split_value[0]

    image_dir = Path(split_value)
    if not image_dir.is_absolute():
        image_dir = (root / image_dir).resolve()
    label_dir = image_dir.parent.parent / "labels" / image_dir.name
    return image_dir, label_dir


def count_split(data_yaml: Path, split: str) -> dict[str, Any]:
    """Count images, labels and instances for a split."""
    image_dir, label_dir = resolve_split_dirs(data_yaml, split)
    image_files = sorted(
        path
        for path in image_dir.iterdir()
        if path.is_file() and path.suffix.lower() in IMAGE_EXTENSIONS
    ) if image_dir.is_dir() else []
    label_files = sorted(label_dir.glob("*.txt")) if label_dir.is_dir() else []
    image_stems = {path.stem for path in image_files}
    label_stems = {path.stem for path in label_files}

    per_class_instances: Counter[int] = Counter()
    per_class_images: Counter[int] = Counter()
    instances = 0

    for label_path in label_files:
        class_ids: set[int] = set()
        for line in label_path.read_text(encoding="utf-8").splitlines():
            parts = line.split()
            if not parts:
                continue
            instances += 1
            try:
                class_id = int(parts[0])
            except ValueError:
                continue
            per_class_instances[class_id] += 1
            class_ids.add(class_id)
        for class_id in class_ids:
            per_class_images[class_id] += 1

    return {
        "images": len(image_files),
        "labels": len(label_files),
        "instances": instances,
        "per_class_instances": dict(sorted(per_class_instances.items())),
        "per_class_images": dict(sorted(per_class_images.items())),
        "missing_labels": sorted(image_stems - label_stems),
        "orphan_labels": sorted(label_stems - image_stems),
        "image_dir": str(image_dir),
        "label_dir": str(label_dir),
    }


def dataset_fingerprint(data_yaml: Path) -> tuple[str, int]:
    """Recompute the composite dataset hash used by training/audit_dataset.py."""
    entries: list[str] = []
    files: list[Path] = [data_yaml]
    for split in SPLITS:
        try:
            image_dir, label_dir = resolve_split_dirs(data_yaml, split)
        except (KeyError, FileNotFoundError):
            continue
        if image_dir.is_dir():
            files.extend(
                sorted(
                    path
                    for path in image_dir.iterdir()
                    if path.is_file() and path.suffix.lower() in IMAGE_EXTENSIONS
                )
            )
        if label_dir.is_dir():
            files.extend(sorted(label_dir.glob("*.txt")))

    for path in files:
        try:
            relative = path.resolve().relative_to(ROOT).as_posix()
        except ValueError:
            relative = path.as_posix()
        entries.append(f"{relative}:{sha256_file(path)}")
    digest = hashlib.sha256("\n".join(sorted(entries)).encode("utf-8")).hexdigest()
    return digest, len(entries)


def class_name(names: Any, class_id: int) -> str:
    """Resolve a class name from a dict/list and tolerate string keys."""
    if isinstance(names, dict):
        if class_id in names:
            return str(names[class_id])
        if str(class_id) in names:
            return str(names[str(class_id)])
        return f"class_{class_id}"
    if isinstance(names, (list, tuple)) and 0 <= class_id < len(names):
        return str(names[class_id])
    return f"class_{class_id}"


def metric_overall(metric: Any) -> dict[str, float]:
    """Return overall P/R/mAP50/mAP50-95 for a Metric object."""
    return {
        "precision": float(metric.mp),
        "recall": float(metric.mr),
        "map50": float(metric.map50),
        "map50_95": float(metric.map),
    }


def metric_per_class(metric: Any, names: Any) -> dict[int, dict[str, Any]]:
    """Return per-class P/R/AP50/AP50-95 aligned by ap_class_index."""
    result: dict[int, dict[str, Any]] = {}
    for position, raw_class_id in enumerate(getattr(metric, "ap_class_index", [])):
        class_id = int(raw_class_id)
        result[class_id] = {
            "class_id": class_id,
            "name": class_name(names, class_id),
            "precision": float(metric.p[position]),
            "recall": float(metric.r[position]),
            "ap50": float(metric.ap50[position]),
            "ap50_95": float(metric.ap[position]),
        }
    return result


def all_class_ids(names: Any, *metric_maps: dict[int, dict[str, Any]]) -> list[int]:
    """Return a stable class-id list from names and per-class metric maps."""
    ids: set[int] = set()
    for metric_map in metric_maps:
        ids.update(metric_map)
    if isinstance(names, dict):
        for key in names:
            try:
                ids.add(int(key))
            except (TypeError, ValueError):
                continue
    elif isinstance(names, (list, tuple)):
        ids.update(range(len(names)))
    return sorted(ids)


def confusion_matrix_payload(validator: Any, names: Any) -> dict[str, Any] | None:
    """Return raw and true-class-normalised confusion-matrix values.

    Ultralytics stores the matrix as ``[predicted, true]`` and normalises by
    ``matrix.sum(0)`` (each true-class column). Therefore a normalised diagonal
    cell is the per-class recall at the validator's matching settings, not
    precision and not mAP.
    """
    confusion = getattr(validator, "confusion_matrix", None)
    matrix = getattr(confusion, "matrix", None)
    if matrix is None:
        return None
    raw = np.asarray(matrix, dtype=float)
    if raw.ndim != 2 or raw.shape[0] != raw.shape[1]:
        return None

    column_totals = raw.sum(axis=0)
    normalized = np.divide(
        raw,
        column_totals.reshape(1, -1),
        out=np.zeros_like(raw),
        where=column_totals.reshape(1, -1) != 0,
    )

    size = raw.shape[0]
    class_count = size - 1 if isinstance(names, dict) or isinstance(names, (list, tuple)) else size
    labels: list[str] = []
    for index in range(size):
        if index < class_count:
            labels.append(class_name(names, index))
        else:
            labels.append("background")

    args = getattr(validator, "args", None)
    return {
        "orientation": "[predicted][true]",
        "normalization": "each true-class column is divided by its sum, so the diagonal is per-class recall",
        "labels": labels,
        "raw_counts": [[int(value) for value in row] for row in raw.tolist()],
        "normalized_by_true": [
            [round(float(value), 6) for value in row]
            for row in normalized.tolist()
        ],
        "conf": getattr(args, "conf", None),
        "iou": getattr(args, "iou", None),
    }



def build_metrics_payload(
    *,
    results: Any,
    model: Any,
    args: argparse.Namespace,
    checkpoint: dict[str, Any],
    dataset: dict[str, Any],
    environment: dict[str, Any],
    confusion_matrix: dict[str, Any] | None,
    command: str,
) -> dict[str, Any]:
    """Build the JSON-serialisable metrics payload."""
    names = getattr(results, "names", None) or getattr(model, "names", {})
    box_per_class = metric_per_class(results.box, names)
    mask_per_class = metric_per_class(results.seg, names)
    class_ids = all_class_ids(names, box_per_class, mask_per_class)

    per_class = []
    for class_id in class_ids:
        per_class.append(
            {
                "class_id": class_id,
                "name": class_name(names, class_id),
                "box": box_per_class.get(class_id),
                "mask": mask_per_class.get(class_id),
            }
        )

    nt_per_class = getattr(results, "nt_per_class", None)
    if nt_per_class is not None:
        nt_per_class = [int(value) for value in nt_per_class]

    return {
        "schema_version": 1,
        "generated_at_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "command": command,
        "split": args.split,
        "checkpoint": checkpoint,
        "dataset": dataset,
        "environment": environment,
        "args": {
            "imgsz": args.imgsz,
            "batch": args.batch,
            "device": args.device,
            "workers": args.workers,
            "plots": args.plots,
            "conf": args.conf,
            "iou": args.iou,
        },
        "box": metric_overall(results.box),
        "mask": metric_overall(results.seg),
        "per_class": per_class,
        "nt_per_class": nt_per_class,
        "confusion_matrix": confusion_matrix,
        "notes": [
            "Confusion-matrix values are extracted from the validator; when absent, see the saved plots.",
            "The normalised confusion matrix is column-normalised by true class, so its diagonal is per-class recall.",
            "Test metrics must not be used to tune the model and then be reported as an untouched test result.",
        ],
    }


def _fmt(value: Any, digits: int = 4) -> str:
    if value is None:
        return "n/a"
    if isinstance(value, float):
        return f"{value:.{digits}f}"
    return str(value)


def write_reports(payload: dict[str, Any], output_dir: Path) -> tuple[Path, Path]:
    """Write metrics.json and metrics.md and return their paths."""
    output_dir.mkdir(parents=True, exist_ok=True)
    json_path = output_dir / "metrics.json"
    markdown_path = output_dir / "metrics.md"
    json_path.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    lines: list[str] = []
    lines.append(f"# YOLO Segmentation Evaluation — {payload['split']} split")
    lines.append("")
    lines.append(f"Generated: {payload['generated_at_utc']}")
    lines.append("")
    lines.append(f"Command: `{payload['command']}`")
    lines.append("")
    lines.append("## Provenance")
    lines.append("")
    lines.append(f"- Checkpoint: `{payload['checkpoint']['path']}`")
    lines.append(f"- Checkpoint SHA-256: `{payload['checkpoint']['sha256']}`")
    lines.append(f"- Dataset: `{payload['dataset']['yaml']}`")
    lines.append(f"- Dataset SHA-256: `{payload['dataset']['sha256']}`")
    lines.append(f"- Split: `{payload['split']}`")
    lines.append(f"- Images: {payload['dataset']['counts']['images']}")
    lines.append(f"- Instances: {payload['dataset']['counts']['instances']}")
    lines.append(
        f"- Environment: Python {payload['environment']['python']}, "
        f"Ultralytics {payload['environment']['ultralytics']}, "
        f"torch {payload['environment']['torch']}"
    )
    if payload["environment"].get("cuda_device"):
        lines.append(f"- CUDA device: {payload['environment']['cuda_device']}")
    lines.append("")
    lines.append("## Overall metrics")
    lines.append("")
    lines.append("| Metric | Box | Mask |")
    lines.append("|---|---:|---:|")
    for key, label in (
        ("precision", "Precision"),
        ("recall", "Recall"),
        ("map50", "mAP50"),
        ("map50_95", "mAP50-95"),
    ):
        lines.append(f"| {label} | {_fmt(payload['box'][key])} | {_fmt(payload['mask'][key])} |")
    lines.append("")
    lines.append("## Per-class metrics")
    lines.append("")
    lines.append(
        "| Class | Box P | Box R | Box AP50 | Box AP50-95 | Mask P | Mask R | Mask AP50 | Mask AP50-95 |"
    )
    lines.append("|---|---:|---:|---:|---:|---:|---:|---:|---:|")
    for row in payload["per_class"]:
        box = row["box"] or {}
        mask = row["mask"] or {}
        lines.append(
            f"| {row['name']} | {_fmt(box.get('precision'))} | {_fmt(box.get('recall'))} | "
            f"{_fmt(box.get('ap50'))} | {_fmt(box.get('ap50_95'))} | "
            f"{_fmt(mask.get('precision'))} | {_fmt(mask.get('recall'))} | "
            f"{_fmt(mask.get('ap50'))} | {_fmt(mask.get('ap50_95'))} |"
        )
    lines.append("")
    confusion = payload.get("confusion_matrix")
    if confusion:
        lines.append("## Confusion matrix")
        lines.append("")
        lines.append(
            f"Orientation `{confusion['orientation']}`; each true-class column is "
            f"normalised by its own sum, so the diagonal is per-class recall "
            f"(validator conf={confusion.get('conf')}, iou={confusion.get('iou')})."
        )
        lines.append("")
        labels = confusion["labels"]
        lines.append("| Predicted \\ True | " + " | ".join(labels) + " |")
        lines.append("|---|" + "---:|" * len(labels))
        for label, row in zip(labels, confusion["normalized_by_true"]):
            lines.append(f"| {label} | " + " | ".join(_fmt(value) for value in row) + " |")
        lines.append("")
    lines.append("## Notes")
    lines.append("")
    for note in payload["notes"]:
        lines.append(f"- {note}")
    lines.append("")
    markdown_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return json_path, markdown_path


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Evaluate an existing YOLO segmentation checkpoint without training.",
    )
    parser.add_argument("--weights", type=Path, default=DEFAULT_WEIGHTS)
    parser.add_argument("--data", type=Path, default=DEFAULT_DATA_YAML)
    parser.add_argument("--split", default="test")
    parser.add_argument("--imgsz", type=int, default=640)
    parser.add_argument("--batch", type=int, default=1)
    parser.add_argument("--device", default="cpu")
    parser.add_argument("--workers", type=int, default=0)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--name", default="yolo11n_seg_test")
    parser.add_argument("--conf", type=float, default=None)
    parser.add_argument("--iou", type=float, default=None)
    parser.add_argument("--plots", action=argparse.BooleanOptionalAction, default=True)
    parser.add_argument("--exist-ok", action="store_true")
    return parser.parse_args(argv)


def run_evaluation(args: argparse.Namespace) -> int:
    data_yaml = args.data.expanduser().resolve()
    weights = args.weights.expanduser().resolve()
    output = args.output.expanduser().resolve()

    if not data_yaml.is_file():
        raise FileNotFoundError(f"Dataset YAML not found: {data_yaml}")
    if not weights.is_file():
        raise FileNotFoundError(f"Model checkpoint not found: {weights}")

    try:
        import torch
        import ultralytics
        from ultralytics import YOLO
        from ultralytics.cfg import get_save_dir
    except ImportError as exc:
        raise SystemExit(
            "Ultralytics is required for evaluation. Install the pinned evaluation "
            "environment with: pip install -r training/requirements-eval.txt"
        ) from exc

    save_dir = get_save_dir(
        SimpleNamespace(
            project=str(output),
            name=args.name,
            task="segment",
            mode="val",
            exist_ok=args.exist_ok,
        )
    )

    # Resolve the dataset path without editing the repository's data.yaml.
    config = yaml.safe_load(data_yaml.read_text(encoding="utf-8"))
    if not isinstance(config, dict):
        raise ValueError(f"Dataset YAML must contain a mapping: {data_yaml}")
    config["path"] = str(data_yaml.parent.resolve())
    eval_yaml = save_dir / "data_eval.yaml"
    eval_yaml.parent.mkdir(parents=True, exist_ok=True)
    eval_yaml.write_text(yaml.safe_dump(config, sort_keys=False), encoding="utf-8")

    dataset_counts = count_split(data_yaml, args.split)
    dataset_hash, dataset_files = dataset_fingerprint(data_yaml)
    dataset = {
        "yaml": str(data_yaml),
        "root": str(data_yaml.parent.resolve()),
        "split": args.split,
        "sha256": dataset_hash,
        "files_hashed": dataset_files,
        "counts": {
            "images": dataset_counts["images"],
            "labels": dataset_counts["labels"],
            "instances": dataset_counts["instances"],
            "per_class_instances": dataset_counts["per_class_instances"],
            "per_class_images": dataset_counts["per_class_images"],
            "missing_labels": len(dataset_counts["missing_labels"]),
            "orphan_labels": len(dataset_counts["orphan_labels"]),
        },
    }

    environment = {
        "python": platform.python_version(),
        "platform": platform.platform(),
        "ultralytics": str(getattr(ultralytics, "__version__", "unknown")),
        "torch": str(getattr(torch, "__version__", "unknown")),
        "device": args.device,
        "cuda_available": bool(torch.cuda.is_available()),
    }
    if torch.cuda.is_available() and args.device != "cpu":
        try:
            environment["cuda_device"] = torch.cuda.get_device_name(0)
        except Exception:  # noqa: BLE001 - provenance should not fail the run
            environment["cuda_device"] = None

    model = YOLO(str(weights))
    captured: dict[str, Any] = {}

    def _capture_validator(validator: Any) -> None:
        captured["validator"] = validator

    # model.val() does not return the validator, so capture it on the last hook.
    model.add_callback("on_val_end", _capture_validator)

    val_kwargs: dict[str, Any] = {
        "data": str(eval_yaml),
        "split": args.split,
        "imgsz": args.imgsz,
        "batch": args.batch,
        "device": args.device,
        "workers": args.workers,
        "plots": args.plots,
        "project": str(save_dir.parent),
        "name": save_dir.name,
        "exist_ok": True,
    }
    if args.conf is not None:
        val_kwargs["conf"] = args.conf
    if args.iou is not None:
        val_kwargs["iou"] = args.iou

    results = model.val(**val_kwargs)
    names = getattr(results, "names", None) or getattr(model, "names", {})
    confusion = confusion_matrix_payload(captured.get("validator"), names)
    payload = build_metrics_payload(
        results=results,
        model=model,
        args=args,
        checkpoint={
            "path": str(weights),
            "sha256": sha256_file(weights),
            "bytes": weights.stat().st_size,
        },
        dataset=dataset,
        environment=environment,
        confusion_matrix=confusion,
        command=" ".join(sys.argv),
    )
    json_path, markdown_path = write_reports(payload, save_dir)

    print(f"\n===== {args.split.upper()} METRICS =====")
    print(f"Split:           {args.split}")
    print(f"Box mAP50:       {results.box.map50:.4f}")
    print(f"Box mAP50-95:    {results.box.map:.4f}")
    print(f"Mask mAP50:      {results.seg.map50:.4f}")
    print(f"Mask mAP50-95:   {results.seg.map:.4f}")
    print("\nPer-class Mask AP50-95:")
    for row in payload["per_class"]:
        mask = row["mask"]
        if mask is not None:
            print(f"{row['name']}: {mask['ap50_95']:.4f}")
    print("\nPer-class Mask AP50:")
    for row in payload["per_class"]:
        mask = row["mask"]
        if mask is not None:
            print(f"{row['name']}: {mask['ap50']:.4f}")
    print(f"\nMetrics JSON:    {json_path}")
    print(f"Metrics Markdown:{markdown_path}")
    print(f"Run directory:   {save_dir}")
    return 0


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    return run_evaluation(args)


if __name__ == "__main__":
    raise SystemExit(main())
