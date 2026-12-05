"""Read-only audit of the processed YOLO segmentation dataset.

Run from the repository root:

    python training/audit_dataset.py --near-duplicates

The script never writes to ``data/processed``. It reports structural checks,
class/split counts, duplicate and near-duplicate imagery, background colour
statistics and a composite dataset fingerprint.

Near-duplicate criterion (optional, ``--near-duplicates``):
    identical 256-bit dHash AND 128x128 grayscale MSE < ``--near-dup-mse``.
This is intentionally strict; a loose perceptual-hash threshold produces many
false collisions on plain backgrounds.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import random
import statistics
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import numpy as np
import yaml
from PIL import Image

IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp", ".bmp", ".tif", ".tiff"}
CLASS_NAMES = {0: "Healthy", 1: "Damaged", 2: "Rotten", 3: "Sprouted"}
SPLITS = ("train", "val", "test")
SPLIT_ORDER = {name: index for index, name in enumerate(SPLITS)}
REPO_ROOT = Path(__file__).resolve().parents[1]


def sha256_file(path: Path) -> str:
    """Return the SHA-256 of a file without loading it all into memory."""
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def display_path(path: Path) -> str:
    """Return a repository-relative path when possible, else the absolute path."""
    try:
        return path.resolve().relative_to(REPO_ROOT).as_posix()
    except ValueError:
        return str(path)


def load_dataset_yaml(data_yaml: Path) -> dict[str, Any]:
    """Load and validate the minimal fields needed by this audit."""
    if not data_yaml.is_file():
        raise FileNotFoundError(f"Dataset YAML not found: {data_yaml}")
    config = yaml.safe_load(data_yaml.read_text(encoding="utf-8"))
    if not isinstance(config, dict):
        raise ValueError(f"Dataset YAML must contain a mapping: {data_yaml}")
    return config


def resolve_split_dirs(data_yaml: Path, split: str) -> tuple[Path, Path]:
    """Resolve image and label directories for a split."""
    config = load_dataset_yaml(data_yaml)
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


def dhash_256(image: Image.Image, size: int = 16) -> tuple[int, int, int, int]:
    """Return a 256-bit difference hash as four Python integers."""
    gray = image.convert("L").resize((size + 1, size), Image.Resampling.LANCZOS)
    pixels = np.asarray(gray, dtype=np.int16)
    bits = (pixels[:, 1:] > pixels[:, :-1]).flatten()
    words: list[int] = []
    for start in range(0, len(bits), 64):
        value = 0
        for bit in bits[start : start + 64]:
            value = (value << 1) | int(bit)
        words.append(value)
    return tuple(words)  # type: ignore[return-value]


def gray_128(image: Image.Image) -> np.ndarray:
    """Return a deterministic 128x128 grayscale array for MSE comparison."""
    return np.asarray(
        image.convert("L").resize((128, 128), Image.Resampling.LANCZOS),
        dtype=np.float32,
    )


def parse_label_file(label_path: Path) -> dict[str, Any]:
    """Parse one YOLO segmentation label file and return row-level findings."""
    text = label_path.read_text(encoding="utf-8")
    rows: list[dict[str, Any]] = []
    errors: list[dict[str, Any]] = []
    class_ids: set[int] = set()
    vertex_counts: list[int] = []
    tiny_polygons: list[dict[str, Any]] = []
    zero_area = 0

    raw_lines = text.splitlines()
    non_empty = [(line_no, line.strip()) for line_no, line in enumerate(raw_lines, 1) if line.strip()]

    for line_no, line in non_empty:
        parts = line.split()
        if len(parts) < 7:
            errors.append({"type": "short_row", "line": line_no, "detail": line[:120]})
            continue

        try:
            class_id = int(parts[0])
        except ValueError:
            errors.append({"type": "bad_class_id", "line": line_no, "detail": parts[0][:40]})
            continue
        if class_id not in CLASS_NAMES:
            errors.append({"type": "bad_class_id", "line": line_no, "detail": str(class_id)})
            continue

        coordinate_tokens = parts[1:]
        if len(coordinate_tokens) % 2:
            errors.append({"type": "odd_coordinate_count", "line": line_no, "detail": str(len(coordinate_tokens))})
            continue

        try:
            coordinates = [float(token) for token in coordinate_tokens]
        except ValueError:
            errors.append({"type": "non_numeric_coordinate", "line": line_no, "detail": line[:120]})
            continue

        if any(not np.isfinite(value) or value < 0.0 or value > 1.0 for value in coordinates):
            errors.append({"type": "coordinate_out_of_range", "line": line_no, "detail": line[:120]})
            continue

        vertex_count = len(coordinates) // 2
        if vertex_count < 3:
            errors.append({"type": "too_few_vertices", "line": line_no, "detail": str(vertex_count)})
            continue

        xs = coordinates[0::2]
        ys = coordinates[1::2]
        area = 0.0
        for index in range(vertex_count):
            next_index = (index + 1) % vertex_count
            area += xs[index] * ys[next_index] - xs[next_index] * ys[index]
        area = abs(area) / 2.0
        if area <= 0.0:
            zero_area += 1
            errors.append({"type": "zero_area_polygon", "line": line_no, "detail": "0"})

        bbox_area = (max(xs) - min(xs)) * (max(ys) - min(ys))
        class_ids.add(class_id)
        vertex_counts.append(vertex_count)
        rows.append({"class_id": class_id, "vertices": vertex_count, "area": area, "bbox_area": bbox_area})
        if bbox_area < 0.005:
            tiny_polygons.append(
                {
                    "file": label_path.name,
                    "line": line_no,
                    "class_id": class_id,
                    "bbox_area": round(bbox_area, 6),
                    "vertices": vertex_count,
                }
            )

    return {
        "text": text,
        "rows": rows,
        "errors": errors,
        "class_ids": tuple(sorted(class_ids)),
        "vertex_counts": tuple(vertex_counts),
        "tiny_polygons": tiny_polygons,
        "zero_area": zero_area,
        "empty": len(non_empty) == 0,
    }


def summarize_groups(groups: dict[str, list[tuple[str, str]]]) -> dict[str, Any]:
    """Summarize duplicate groups by split span."""
    duplicate_groups = [members for members in groups.values() if len(members) > 1]
    cross_split = [
        members
        for members in duplicate_groups
        if len({split for split, _name in members}) > 1
    ]
    return {
        "group_count": len(duplicate_groups),
        "cross_split_group_count": len(cross_split),
        "groups": [
            {
                "count": len(members),
                "splits": sorted({split for split, _name in members}),
                "members": [f"{split}/{name}" for split, name in sorted(members)],
            }
            for members in sorted(duplicate_groups, key=len, reverse=True)
        ],
    }


def direction_label(split_a: str, split_b: str) -> str:
    """Return a stable query->reference label, e.g. val->train."""
    if split_a == split_b:
        return f"{split_a}->{split_b}"
    if SPLIT_ORDER[split_a] > SPLIT_ORDER[split_b]:
        return f"{split_a}->{split_b}"
    return f"{split_b}->{split_a}"


def audit(data_root: Path, near_duplicates: bool, near_dup_mse: float, background_sample: int, seed: int) -> dict[str, Any]:
    """Run the full audit and return a JSON-serialisable payload."""
    data_yaml = data_root / "data.yaml"
    if not data_yaml.is_file():
        raise FileNotFoundError(f"Dataset YAML not found: {data_yaml}")

    split_infos: dict[str, Any] = {}
    label_records: dict[str, dict[str, dict[str, Any]]] = {}
    image_paths: dict[str, dict[str, Path]] = {}
    label_paths: dict[str, dict[str, Path]] = {}
    byte_groups: dict[str, list[tuple[str, str]]] = defaultdict(list)
    pixel_groups: dict[str, list[tuple[str, str]]] = defaultdict(list)
    dhash_groups: dict[tuple[int, int, int, int], list[tuple[str, str]]] = defaultdict(list)
    all_image_files: list[Path] = []
    all_label_files: list[Path] = []
    class_instances_total: Counter[int] = Counter()
    total_images = 0
    total_instances = 0
    all_vertex_counts: list[int] = []
    all_tiny: list[dict[str, Any]] = []
    integrity = Counter()

    for split in SPLITS:
        image_dir, label_dir = resolve_split_dirs(data_yaml, split)
        image_files = sorted(
            path
            for path in image_dir.iterdir()
            if path.is_file() and path.suffix.lower() in IMAGE_EXTENSIONS
        ) if image_dir.is_dir() else []
        label_files = sorted(label_dir.glob("*.txt")) if label_dir.is_dir() else []
        image_stems = {path.stem for path in image_files}
        label_stems = {path.stem for path in label_files}

        missing_labels = sorted(image_stems - label_stems)
        orphan_labels = sorted(label_stems - image_stems)

        records: dict[str, dict[str, Any]] = {}
        class_instances: Counter[int] = Counter()
        class_images: Counter[int] = Counter()
        split_instances = 0
        split_empty = 0
        split_errors: list[dict[str, Any]] = []
        split_tiny: list[dict[str, Any]] = []
        split_vertex_counts: list[int] = []
        multi_class_images = 0

        for label_path in label_files:
            record = parse_label_file(label_path)
            records[label_path.stem] = record
            split_errors.extend({"file": label_path.name, **error} for error in record["errors"])
            split_tiny.extend(record["tiny_polygons"])
            split_instances += len(record["rows"])
            split_vertex_counts.extend(record["vertex_counts"])
            if record["empty"]:
                split_empty += 1
            for row in record["rows"]:
                class_instances[row["class_id"]] += 1
            for class_id in record["class_ids"]:
                class_images[class_id] += 1
            if len(record["class_ids"]) > 1:
                multi_class_images += 1

        image_sizes: Counter[str] = Counter()
        image_modes: Counter[str] = Counter()
        exif_orientations: Counter[str] = Counter()
        split_image_errors: list[dict[str, Any]] = []
        split_byte_hashes: dict[str, str] = {}
        split_pixel_hashes: dict[str, str] = {}

        for image_path in image_files:
            try:
                with Image.open(image_path) as image:
                    width, height = image.size
                    mode = image.mode
                    orientation = image.getexif().get(274, 1)
                    image.load()
                    rgb = image.convert("RGB")
                    pixel_hash = hashlib.sha256(rgb.tobytes()).hexdigest()
                    if near_duplicates:
                        dhash_groups[dhash_256(image)].append((split, image_path.name))
            except Exception as exc:  # noqa: BLE001 - audit should report, not crash
                split_image_errors.append({"file": image_path.name, "error": str(exc)})
                continue

            image_sizes[f"{width}x{height}"] += 1
            image_modes[mode] += 1
            exif_orientations[str(orientation)] += 1
            byte_hash = sha256_file(image_path)
            split_byte_hashes[image_path.name] = byte_hash
            split_pixel_hashes[image_path.name] = pixel_hash
            byte_groups[byte_hash].append((split, image_path.name))
            pixel_groups[pixel_hash].append((split, image_path.name))

        split_infos[split] = {
            "images": len(image_files),
            "labels": len(label_files),
            "instances": split_instances,
            "per_class_instances": {str(class_id): class_instances[class_id] for class_id in sorted(class_instances)},
            "per_class_images": {str(class_id): class_images[class_id] for class_id in sorted(class_images)},
            "multi_class_images": multi_class_images,
            "missing_labels": missing_labels,
            "orphan_labels": orphan_labels,
            "empty_labels": split_empty,
            "format_errors": split_errors,
            "image_sizes": dict(sorted(image_sizes.items())),
            "image_modes": dict(sorted(image_modes.items())),
            "exif_orientations": dict(sorted(exif_orientations.items())),
            "image_errors": split_image_errors,
            "tiny_polygons": split_tiny,
        }
        label_records[split] = records
        image_paths[split] = {path.name: path for path in image_files}
        label_paths[split] = {path.stem: path for path in label_files}

        all_image_files.extend(image_files)
        all_label_files.extend(label_files)
        class_instances_total.update(class_instances)
        total_images += len(image_files)
        total_instances += split_instances
        all_vertex_counts.extend(split_vertex_counts)
        all_tiny.extend(split_tiny)

        integrity["missing_label_count"] += len(missing_labels)
        integrity["orphan_label_count"] += len(orphan_labels)
        integrity["empty_label_count"] += split_empty
        integrity["image_decode_error_count"] += len(split_image_errors)
        for error in split_errors:
            integrity[f"{error['type']}_count"] += 1

    near_payload: dict[str, Any] = {"enabled": False}
    if near_duplicates:
        gray_cache: dict[tuple[str, str], np.ndarray] = {}

        def get_gray(split: str, name: str) -> np.ndarray | None:
            key = (split, name)
            if key not in gray_cache:
                path = image_paths[split].get(name)
                if path is None:
                    return None
                try:
                    with Image.open(path) as image:
                        gray_cache[key] = gray_128(image)
                except Exception:  # noqa: BLE001
                    return None
            return gray_cache[key]

        pairs: list[dict[str, Any]] = []
        for members in dhash_groups.values():
            if len(members) < 2:
                continue
            for left in range(len(members)):
                for right in range(left + 1, len(members)):
                    split_a, name_a = members[left]
                    split_b, name_b = members[right]
                    gray_a = get_gray(split_a, name_a)
                    gray_b = get_gray(split_b, name_b)
                    if gray_a is None or gray_b is None:
                        continue
                    mse = float(((gray_a - gray_b) ** 2).mean())
                    if mse >= near_dup_mse:
                        continue
                    record_a = label_records[split_a].get(Path(name_a).stem, {})
                    record_b = label_records[split_b].get(Path(name_b).stem, {})
                    pairs.append(
                        {
                            "split_a": split_a,
                            "image_a": name_a,
                            "split_b": split_b,
                            "image_b": name_b,
                            "mse": round(mse, 4),
                            "class_ids_a": list(record_a.get("class_ids", ())),
                            "class_ids_b": list(record_b.get("class_ids", ())),
                            "label_text_identical": record_a.get("text") == record_b.get("text"),
                            "vertex_counts_a": list(record_a.get("vertex_counts", ())),
                            "vertex_counts_b": list(record_b.get("vertex_counts", ())),
                        }
                    )

        by_direction: dict[str, Any] = {}
        for pair in pairs:
            direction = direction_label(pair["split_a"], pair["split_b"])
            bucket = by_direction.setdefault(
                direction,
                {
                    "pairs": 0,
                    "affected": {"train": set(), "val": set(), "test": set()},
                },
            )
            bucket["pairs"] += 1
            bucket["affected"][pair["split_a"]].add(pair["image_a"])
            bucket["affected"][pair["split_b"]].add(pair["image_b"])

        for bucket in by_direction.values():
            bucket["affected"] = {
                split: {"count": len(names), "images": sorted(names)}
                for split, names in bucket["affected"].items()
            }

        near_payload = {
            "enabled": True,
            "criterion": "identical 256-bit dHash AND 128x128 grayscale MSE < threshold",
            "mse_threshold": near_dup_mse,
            "pair_count": len(pairs),
            "cross_split_pair_count": sum(1 for pair in pairs if pair["split_a"] != pair["split_b"]),
            "cross_split_label_text_identical_pairs": sum(
                1
                for pair in pairs
                if pair["split_a"] != pair["split_b"] and pair["label_text_identical"]
            ),
            "by_direction": dict(sorted(by_direction.items())),
            "label_text_identical_pairs": sum(1 for pair in pairs if pair["label_text_identical"]),
            "same_vertex_count_pairs": sum(
                1 for pair in pairs if pair["vertex_counts_a"] == pair["vertex_counts_b"]
            ),
            "class_conflicts": [
                pair
                for pair in pairs
                if pair["class_ids_a"] != pair["class_ids_b"]
            ],
            "pairs": sorted(pairs, key=lambda item: (item["mse"], item["image_a"], item["image_b"])),
        }

    background: list[dict[str, Any]] = []
    rng = random.Random(seed)
    for class_id in sorted(CLASS_NAMES):
        candidates: list[tuple[str, str]] = []
        for split in SPLITS:
            for name in image_paths[split]:
                record = label_records[split].get(Path(name).stem)
                if record is not None and record["class_ids"] == (class_id,):
                    candidates.append((split, name))
        if not candidates:
            background.append(
                {
                    "class_id": class_id,
                    "name": CLASS_NAMES[class_id],
                    "sample_size": 0,
                    "mean_rgb": None,
                    "mean_bgr": None,
                }
            )
            continue
        chosen = rng.sample(sorted(candidates), min(background_sample, len(candidates)))
        sums = np.zeros(3, dtype=np.float64)
        count = 0
        for split, name in chosen:
            path = image_paths[split].get(name)
            if path is None:
                continue
            try:
                with Image.open(path) as image:
                    rgb = np.asarray(image.convert("RGB"), dtype=np.float32)
            except Exception:  # noqa: BLE001
                continue
            height, width = rgb.shape[:2]
            border = max(1, min(height, width) // 20)
            edge_pixels = np.concatenate(
                (
                    rgb[:border, :, :].reshape(-1, 3),
                    rgb[-border:, :, :].reshape(-1, 3),
                    rgb[:, :border, :].reshape(-1, 3),
                    rgb[:, -border:, :].reshape(-1, 3),
                ),
                axis=0,
            )
            sums += edge_pixels.mean(axis=0)
            count += 1
        if count:
            mean_rgb = [round(float(value), 2) for value in (sums / count)]
            mean_bgr = [mean_rgb[2], mean_rgb[1], mean_rgb[0]]
        else:
            mean_rgb = None
            mean_bgr = None
        background.append(
            {
                "class_id": class_id,
                "name": CLASS_NAMES[class_id],
                "sample_size": count,
                "mean_rgb": mean_rgb,
                "mean_bgr": mean_bgr,
            }
        )

    dataset_entries: list[str] = []
    for path in [data_yaml, *all_image_files, *all_label_files]:
        try:
            relative = path.resolve().relative_to(REPO_ROOT).as_posix()
        except ValueError:
            relative = path.as_posix()
        dataset_entries.append(f"{relative}:{sha256_file(path)}")
    dataset_hash = hashlib.sha256("\n".join(sorted(dataset_entries)).encode("utf-8")).hexdigest()

    class_distribution = []
    for class_id in sorted(CLASS_NAMES):
        instances = class_instances_total[class_id]
        class_distribution.append(
            {
                "class_id": class_id,
                "name": CLASS_NAMES[class_id],
                "instances": instances,
                "share_pct": round((instances / total_instances * 100.0) if total_instances else 0.0, 2),
            }
        )

    vertex_stats = {
        "count": len(all_vertex_counts),
        "min": min(all_vertex_counts) if all_vertex_counts else None,
        "max": max(all_vertex_counts) if all_vertex_counts else None,
        "mean": round(statistics.mean(all_vertex_counts), 2) if all_vertex_counts else None,
        "median": statistics.median(all_vertex_counts) if all_vertex_counts else None,
    }

    return {
        "schema_version": 1,
        "generated_at_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "data_root": display_path(data_root),
        "data_yaml": display_path(data_yaml),
        "dataset_sha256": dataset_hash,
        "files_hashed": len(dataset_entries),
        "totals": {
            "images": total_images,
            "instances": total_instances,
            "per_class_instances": {
                str(class_id): class_instances_total[class_id]
                for class_id in sorted(class_instances_total)
            },
        },
        "splits": split_infos,
        "class_distribution": class_distribution,
        "integrity": {
            "missing_label_count": integrity["missing_label_count"],
            "orphan_label_count": integrity["orphan_label_count"],
            "empty_label_count": integrity["empty_label_count"],
            "bad_class_id_count": integrity["bad_class_id_count"],
            "short_row_count": integrity["short_row_count"],
            "odd_coordinate_count": integrity["odd_coordinate_count"],
            "non_numeric_coordinate_count": integrity["non_numeric_coordinate_count"],
            "coordinate_out_of_range_count": integrity["coordinate_out_of_range_count"],
            "too_few_vertices_count": integrity["too_few_vertices_count"],
            "zero_area_polygon_count": integrity["zero_area_polygon_count"],
            "image_decode_error_count": integrity["image_decode_error_count"],
            "tiny_polygon_count": len(all_tiny),
        },
        "polygon_vertices": vertex_stats,
        "tiny_polygons": all_tiny,
        "duplicates": {
            "exact_byte": summarize_groups(byte_groups),
            "exact_decoded_pixel": summarize_groups(pixel_groups),
        },
        "near_duplicates": near_payload,
        "background": background,
        "notes": [
            "The script reads the dataset only; it does not modify data/processed.",
            "Near-duplicate detection is optional and intentionally strict.",
            "A loose perceptual-hash threshold can produce false background collisions and should not be used for leakage claims.",
        ],
    }


def _fmt(value: Any, digits: int = 2) -> str:
    if value is None:
        return "n/a"
    if isinstance(value, float):
        return f"{value:.{digits}f}"
    return str(value)


def render_markdown(payload: dict[str, Any]) -> str:
    """Render a human-readable Markdown report from the audit payload."""
    lines: list[str] = []
    lines.append("# Dataset Audit — YOLO Segmentation Dataset")
    lines.append("")
    lines.append(f"Generated: {payload['generated_at_utc']}")
    lines.append("")
    lines.append(f"Data root: `{payload['data_root']}`")
    lines.append("")
    lines.append(f"Dataset SHA-256: `{payload['dataset_sha256']}`")
    lines.append("")
    lines.append(f"Files hashed: {payload['files_hashed']}")
    lines.append("")
    lines.append("## 1. Split summary")
    lines.append("")
    lines.append("| Split | Images | Labels | Instances | Missing labels | Orphan labels | Empty labels | Format errors |")
    lines.append("|---|---:|---:|---:|---:|---:|---:|---:|")
    for split in SPLITS:
        info = payload["splits"][split]
        lines.append(
            f"| {split} | {info['images']} | {info['labels']} | {info['instances']} | "
            f"{len(info['missing_labels'])} | {len(info['orphan_labels'])} | "
            f"{info['empty_labels']} | {len(info['format_errors'])} |"
        )
    lines.append(
        f"| **Total** | **{payload['totals']['images']}** | "
        f"**{payload['totals']['images']}** | **{payload['totals']['instances']}** | "
        f"**{payload['integrity']['missing_label_count']}** | "
        f"**{payload['integrity']['orphan_label_count']}** | "
        f"**{payload['integrity']['empty_label_count']}** | "
        f"**{sum(len(payload['splits'][split]['format_errors']) for split in SPLITS)}** |"
    )
    lines.append("")
    lines.append("## 2. Class distribution")
    lines.append("")
    lines.append("| Class ID | Class | Instances | Share |")
    lines.append("|---:|---|---:|---:|")
    for item in payload["class_distribution"]:
        lines.append(
            f"| {item['class_id']} | {item['name']} | {item['instances']} | {item['share_pct']:.2f}% |"
        )
    lines.append(
        f"| **Total** | | **{payload['totals']['instances']}** | **100.00%** |"
    )
    lines.append("")
    lines.append("Per-split class instances:")
    lines.append("")
    lines.append("| Split | Healthy | Damaged | Rotten | Sprouted |")
    lines.append("|---|---:|---:|---:|---:|")
    for split in SPLITS:
        counts = payload["splits"][split]["per_class_instances"]
        lines.append(
            f"| {split} | {counts.get('0', 0)} | {counts.get('1', 0)} | "
            f"{counts.get('2', 0)} | {counts.get('3', 0)} |"
        )
    lines.append("")
    lines.append("## 3. Integrity checks")
    lines.append("")
    lines.append("| Check | Count |")
    lines.append("|---|---:|")
    integrity_labels = {
        "missing_label_count": "Missing label files",
        "orphan_label_count": "Orphan label files",
        "empty_label_count": "Empty label files",
        "bad_class_id_count": "Invalid class IDs",
        "short_row_count": "Short/malformed rows",
        "odd_coordinate_count": "Odd coordinate counts",
        "non_numeric_coordinate_count": "Non-numeric coordinates",
        "coordinate_out_of_range_count": "Coordinates outside [0, 1]",
        "too_few_vertices_count": "Polygons with fewer than 3 vertices",
        "zero_area_polygon_count": "Zero-area polygons",
        "image_decode_error_count": "Image decode errors",
        "tiny_polygon_count": "Polygons with bbox area < 0.5%",
    }
    for key, label in integrity_labels.items():
        lines.append(f"| {label} | {payload['integrity'][key]} |")
    lines.append("")
    lines.append("Image sizes:")
    lines.append("")
    lines.append("| Split | Sizes |")
    lines.append("|---|---|")
    for split in SPLITS:
        sizes = payload["splits"][split]["image_sizes"]
        lines.append(f"| {split} | {', '.join(f'{size}: {count}' for size, count in sizes.items())} |")
    lines.append("")
    lines.append("## 4. Duplicates")
    lines.append("")
    lines.append("| Type | Groups | Groups spanning splits |")
    lines.append("|---|---:|---:|")
    lines.append(
        f"| Exact byte-identical | {payload['duplicates']['exact_byte']['group_count']} | "
        f"{payload['duplicates']['exact_byte']['cross_split_group_count']} |"
    )
    lines.append(
        f"| Exact decoded-pixel | {payload['duplicates']['exact_decoded_pixel']['group_count']} | "
        f"{payload['duplicates']['exact_decoded_pixel']['cross_split_group_count']} |"
    )
    lines.append("")
    for duplicate_type, label in (
        ("exact_byte", "Exact byte-identical"),
        ("exact_decoded_pixel", "Exact decoded-pixel"),
    ):
        groups = payload["duplicates"][duplicate_type]["groups"]
        if not groups:
            continue
        lines.append(f"### {label} groups")
        lines.append("")
        for group in groups:
            lines.append(f"- {group['count']} images in splits {', '.join(group['splits'])}")
            for member in group["members"]:
                lines.append(f"  - `{member}`")
        lines.append("")
    lines.append("## 5. Near-duplicate imagery")
    lines.append("")
    near = payload["near_duplicates"]
    if not near.get("enabled"):
        lines.append("Near-duplicate scan was not enabled for this run.")
    else:
        lines.append(f"Criterion: {near['criterion']} (MSE threshold: {near['mse_threshold']}).")
        lines.append("")
        lines.append("| Direction | Pairs | Affected images |")
        lines.append("|---|---:|---|")
        for direction, bucket in near["by_direction"].items():
            affected = ", ".join(
                f"{split}: {info['count']}"
                for split, info in bucket["affected"].items()
                if info["count"]
            )
            lines.append(f"| {direction} | {bucket['pairs']} | {affected} |")
        lines.append("")
        label_equal = near["label_text_identical_pairs"]
        vertex_equal = near["same_vertex_count_pairs"]
        lines.append(
            f"- Total verified pairs: **{near['pair_count']}** "
            f"(cross-split: {near['cross_split_pair_count']}); "
            f"label text identical in {label_equal} pair{'s' if label_equal != 1 else ''} "
            f"(cross-split identical: {near['cross_split_label_text_identical_pairs']}); "
            f"same per-line vertex counts in {vertex_equal} pair{'s' if vertex_equal != 1 else ''}."
        )
        lines.append(
            f"- Class-set conflicts: **{len(near['class_conflicts'])}**."
        )
        lines.append("")
        lines.append(
            "These are near-identical images, not necessarily copied annotations. "
            "They indicate that the splits are not independent at the image/session level."
        )
    lines.append("")
    lines.append("## 6. Background border colour")
    lines.append("")
    lines.append("| Class | Sample size | Mean RGB | Mean BGR |")
    lines.append("|---|---:|---|---|")
    for item in payload["background"]:
        lines.append(
            f"| {item['name']} | {item['sample_size']} | "
            f"{item['mean_rgb']} | {item['mean_bgr']} |"
        )
    lines.append("")
    lines.append("## 7. Polygon geometry")
    lines.append("")
    stats = payload["polygon_vertices"]
    lines.append(
        f"Polygon count: {stats['count']}; vertices min {stats['min']}, max {stats['max']}, "
        f"mean {stats['mean']}, median {stats['median']}."
    )
    lines.append("")
    lines.append("## 8. Limitations")
    lines.append("")
    lines.append("- The audit verifies structure and counts, not semantic class correctness or mask quality.")
    lines.append("- Near-duplicate detection uses a strict perceptual-hash + MSE criterion; it may miss transformed copies.")
    lines.append("- Background means are sampled per class and depend on the border-sampling width.")
    lines.append("- The dataset is not leakage-free at the image/session level; test metrics may be optimistic.")
    lines.append("- Exact duplicate groups are within-split, but near-duplicates cross splits.")
    lines.append("")
    lines.append("## Reproduction")
    lines.append("")
    lines.append("```bash")
    lines.append("python training/audit_dataset.py --near-duplicates")
    lines.append("```")
    lines.append("")
    lines.append("The script is read-only with respect to `data/processed/`.")
    lines.append("")
    return "\n".join(lines)


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Read-only audit of the processed YOLO segmentation dataset.")
    parser.add_argument("--data-root", type=Path, default=REPO_ROOT / "data" / "processed")
    parser.add_argument("--json-out", type=Path, default=REPO_ROOT / "docs" / "DATASET_AUDIT.json")
    parser.add_argument("--markdown-out", type=Path, default=REPO_ROOT / "docs" / "DATASET_AUDIT.md")
    parser.add_argument("--near-duplicates", action="store_true", help="Run the slower near-duplicate scan.")
    parser.add_argument("--near-dup-mse", type=float, default=10.0)
    parser.add_argument("--background-sample", type=int, default=200)
    parser.add_argument("--seed", type=int, default=42)
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    payload = audit(
        data_root=args.data_root,
        near_duplicates=args.near_duplicates,
        near_dup_mse=args.near_dup_mse,
        background_sample=args.background_sample,
        seed=args.seed,
    )
    args.json_out.parent.mkdir(parents=True, exist_ok=True)
    args.markdown_out.parent.mkdir(parents=True, exist_ok=True)
    args.json_out.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    args.markdown_out.write_text(render_markdown(payload) + "\n", encoding="utf-8")

    totals = payload["totals"]
    integrity = payload["integrity"]
    print("Dataset audit complete")
    print(f"Images: {totals['images']}")
    print(f"Instances: {totals['instances']}")
    print(f"Class instances: {totals['per_class_instances']}")
    print(f"Missing labels: {integrity['missing_label_count']}")
    print(f"Orphan labels: {integrity['orphan_label_count']}")
    print(f"Empty labels: {integrity['empty_label_count']}")
    print(f"Format errors: {sum(integrity[key] for key in ('bad_class_id_count', 'short_row_count', 'odd_coordinate_count', 'non_numeric_coordinate_count', 'coordinate_out_of_range_count', 'too_few_vertices_count'))}")
    print(f"Tiny polygons: {integrity['tiny_polygon_count']}")
    print(f"Dataset SHA-256: {payload['dataset_sha256']}")
    if payload["near_duplicates"].get("enabled"):
        print(f"Near-duplicate pairs: {payload['near_duplicates']['pair_count']}")
        for direction, bucket in payload["near_duplicates"]["by_direction"].items():
            affected = {split: info["count"] for split, info in bucket["affected"].items() if info["count"]}
            print(f"  {direction}: pairs={bucket['pairs']} affected={affected}")
    print(f"JSON: {args.json_out}")
    print(f"Markdown: {args.markdown_out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
