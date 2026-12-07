"""Synthetic tests for ellipse-based bulb diameter estimation.

Masks are drawn in memory. A passing test shows that the axis formula and the
failure checks behave as specified. It is not a claim about real onion or
camera accuracy.
"""

from __future__ import annotations

import math

import numpy as np
import pytest

cv2 = pytest.importorskip("cv2")

from src.calibration.size_estimator import SizeEstimator


def _ellipse_mask(
    center: tuple[int, int] = (150, 150),
    axes: tuple[int, int] = (80, 40),
    angle: float = 20.0,
    canvas_size: tuple[int, int] = (300, 300),
) -> np.ndarray:
    """Draw one filled ellipse. OpenCV ``axes`` are half-lengths."""
    mask = np.zeros(canvas_size, dtype=np.uint8)
    cv2.ellipse(mask, center, axes, angle, 0, 360, color=255, thickness=-1)
    return mask


def test_ellipse_mask_reports_mean_axis_diameter() -> None:
    """Mean of the fitted axes, divided by the supplied scale, is the diameter.

    Drawn half-axes are 80 px and 40 px, so the full axes are 160 px and 80 px
    and the mean diameter is 120 px before rasterization. The scale is an
    input to this test, not a measured camera calibration.
    """
    mask = _ellipse_mask()
    pixels_per_mm = 4.0
    result = SizeEstimator().estimate(mask, pixels_per_mm)

    assert result.success is True
    assert result.error_message is None
    assert result.major_axis_px == pytest.approx(160.0, abs=3.0)
    assert result.minor_axis_px == pytest.approx(80.0, abs=3.0)
    assert result.diameter_pixels == pytest.approx(
        (result.major_axis_px + result.minor_axis_px) / 2.0
    )
    assert result.diameter_mm == pytest.approx(result.diameter_pixels / pixels_per_mm)
    assert result.contour_area is not None
    assert result.contour_area > 0.0


def test_largest_valid_contour_is_measured() -> None:
    """A four-point square is ignored when a larger valid ellipse is present."""
    mask = np.zeros((320, 320), dtype=np.uint8)
    cv2.rectangle(mask, (10, 10), (40, 40), color=255, thickness=-1)
    cv2.ellipse(mask, (180, 180), (70, 35), 0, 0, 360, color=255, thickness=-1)

    result = SizeEstimator().estimate(mask, pixels_per_mm=2.0)

    assert result.success is True
    assert result.major_axis_px == pytest.approx(140.0, abs=4.0)
    assert result.minor_axis_px == pytest.approx(70.0, abs=4.0)
    assert result.diameter_mm == pytest.approx(result.diameter_pixels / 2.0)


def test_empty_mask_fails() -> None:
    """An all-zero mask produces no diameter."""
    result = SizeEstimator().estimate(np.zeros((80, 80), dtype=np.uint8), 4.0)

    assert result.success is False
    assert result.diameter_mm is None
    assert result.diameter_pixels is None
    assert result.major_axis_px is None
    assert result.contour_area is None
    assert result.error_message is not None
    assert "no foreground" in result.error_message


def test_contour_with_fewer_than_five_points_fails() -> None:
    """A filled square simplifies to four points and cannot be ellipse-fitted."""
    mask = np.zeros((60, 60), dtype=np.uint8)
    cv2.rectangle(mask, (10, 10), (40, 40), color=255, thickness=-1)
    result = SizeEstimator().estimate(mask, 3.0)

    assert result.success is False
    assert result.diameter_mm is None
    assert result.error_message is not None
    assert "at least 5 points" in result.error_message


def test_invalid_masks_fail() -> None:
    """None, a non-array, a 3D array, and an empty array are rejected."""
    estimator = SizeEstimator()
    invalid_masks = [
        None,
        [[0, 1], [1, 0]],
        np.zeros((20, 20, 3), dtype=np.uint8),
        np.array([], dtype=np.uint8),
        np.array([[0.0, math.nan], [1.0, 0.0]], dtype=np.float64),
    ]

    for mask in invalid_masks:
        result = estimator.estimate(mask, 4.0)
        assert result.success is False
        assert result.diameter_mm is None
        assert result.error_message is not None
        assert result.error_message.startswith("Invalid mask:")


def test_invalid_scale_fails() -> None:
    """Zero, negative, non-finite, and non-numeric scales produce no diameter."""
    mask = _ellipse_mask()
    estimator = SizeEstimator()

    for scale in (0, -1.0, math.nan, math.inf, "4.0", True):
        result = estimator.estimate(mask, scale)
        assert result.success is False
        assert result.diameter_mm is None
        assert result.diameter_pixels is None
        assert result.error_message is not None
        assert "pixels_per_mm" in result.error_message


def test_degenerate_ellipse_fails() -> None:
    """A contour that fits to a zero axis does not return a diameter."""
    mask = np.zeros((40, 100), dtype=np.uint8)
    polygon = np.array(
        [[10, 20], [30, 20], [50, 21], [70, 20], [90, 20], [70, 21], [50, 20], [30, 21]],
        dtype=np.int32,
    )
    cv2.fillPoly(mask, [polygon], 255)

    result = SizeEstimator().estimate(mask, 4.0)

    assert result.success is False
    assert result.diameter_mm is None
    assert result.error_message is not None
    assert "non-positive" in result.error_message or "Ellipse fitting failed" in result.error_message
