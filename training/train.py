"""Reproducible YOLO11n-Seg training entry point for Phase 4.

Run from the repository root, for example:

    python training/train.py --device 0 --batch 4 --epochs 100

The script trains on the train split, validates on the validation split, and
never evaluates on the test split. It leaves the resulting best.pt under the
Ultralytics run directory. Optional exports refuse to overwrite an existing
checkpoint.
"""

from __future__ import annotations

import argparse
import hashlib
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_DATA = ROOT / "data" / "processed" / "data.yaml"
DEFAULT_RUNS = ROOT / "runs" / "train"
DEFAULT_BASE_MODEL = "yolo11n-seg.pt"


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=DEFAULT_DATA)
    parser.add_argument("--model", default=DEFAULT_BASE_MODEL)
    parser.add_argument("--epochs", type=int, default=100)
    parser.add_argument("--imgsz", type=int, default=640)
    parser.add_argument("--batch", type=int, default=4)
    parser.add_argument("--device", default="0", help="Ultralytics device, e.g. 0 or cpu")
    parser.add_argument("--workers", type=int, default=2)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--patience", type=int, default=20)
    parser.add_argument("--project", type=Path, default=DEFAULT_RUNS)
    parser.add_argument("--name", default="yolo11n_seg")
    parser.add_argument(
        "--export-best",
        type=Path,
        help="Optional destination for best.pt; the destination must not exist.",
    )
    return parser


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if args.epochs <= 0 or args.imgsz <= 0 or args.batch <= 0 or args.workers < 0:
        raise SystemExit("epochs, imgsz and batch must be positive; workers cannot be negative")
    if not args.data.is_file():
        raise SystemExit(f"Dataset YAML not found: {args.data}")
    export_destination = (
        args.export_best.expanduser().resolve() if args.export_best else None
    )
    if export_destination is not None and export_destination.exists():
        raise FileExistsError(
            f"Refusing to overwrite existing checkpoint: {export_destination}"
        )

    try:
        from ultralytics import YOLO
    except ImportError as exc:
        raise SystemExit(
            "Ultralytics is required. Install requirements.txt or "
            "training/requirements-eval.txt in the training environment."
        ) from exc

    model = YOLO(args.model, task="segment")
    model.train(
        data=str(args.data.resolve()),
        epochs=args.epochs,
        imgsz=args.imgsz,
        batch=args.batch,
        optimizer="AdamW",
        lr0=0.001,
        lrf=0.01,
        momentum=0.937,
        weight_decay=0.0005,
        warmup_epochs=3.0,
        patience=args.patience,
        seed=args.seed,
        deterministic=True,
        amp=True,
        workers=args.workers,
        device=args.device,
        project=str(args.project.resolve()),
        name=args.name,
        exist_ok=False,
        plots=True,
        save=True,
        val=True,
        # Dataset/model pipeline augmentation values from the supplied checkpoint.
        hsv_h=0.015,
        hsv_s=0.7,
        hsv_v=0.4,
        translate=0.1,
        scale=0.5,
        degrees=0.0,
        shear=0.0,
        perspective=0.0,
        flipud=0.0,
        fliplr=0.5,
        mosaic=1.0,
        mixup=0.0,
        copy_paste=0.0,
        auto_augment="randaugment",
        erasing=0.4,
        close_mosaic=10,
    )
    save_dir = Path(model.trainer.save_dir)
    best = save_dir / "weights" / "best.pt"
    if not best.is_file():
        raise FileNotFoundError(f"Training completed but best checkpoint is missing: {best}")
    print(f"Best checkpoint: {best}")
    if export_destination is not None:
        export_destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(best, export_destination)
        digest = sha256_file(export_destination)
        checksum_path = export_destination.with_suffix(export_destination.suffix + ".sha256")
        checksum_path.write_text(
            f"{digest}  {export_destination.name}\n", encoding="utf-8"
        )
        print(f"Exported checkpoint: {export_destination}")
        print(f"Checkpoint SHA-256: {digest}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
