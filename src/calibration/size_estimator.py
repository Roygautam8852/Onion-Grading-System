"""Equatorial diameter estimation from one onion segmentation mask.

The mask is an individual binary bulb mask, not a full inspection frame.
External contours are extracted, the largest contour that has a positive area
and at least five points is kept, and ``cv2.fitEllipse`` supplies the major
and minor axes. Diameter in millimetres is that mean axis length divided by
the pixels-per-millimetre scale from calibration.

OpenCV returns ellipse axes as ``(width, height)`` of the rotated rectangle,
which is not ordered. This module treats the larger value as the major axis.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import cv2
import numpy as np

_MIN_ELLIPSE_POINTS = 5


@dataclass(frozen=True, slots=True)
class SizeEstimateResult:
    """Structured outcome of one bulb measurement.

    Measurement fields are ``None`` when ``success`` is false.
    """

    success: bool
    diameter_mm: float | None
    diameter_pixels: float | None
    major_axis_px: float | None
    minor_axis_px: float | None
    contour_area: float | None
    error_message: str | None


def _failure(message: str) -> SizeEstimateResult:
    """Return an explicit unsuccessful measurement."""
    return SizeEstimateResult(
        success=False,
        diameter_mm=None,
        diameter_pixels=None,
        major_axis_px=None,
        minor_axis_px=None,
        contour_area=None,
        error_message=message,
    )


class SizeEstimator:
    """Fit an ellipse to one binary mask and convert its mean axis to millimetres."""

    def estimate(self, mask: np.ndarray | None, pixels_per_mm: float) -> SizeEstimateResult:
        """Measure equatorial diameter for a single bulb mask.

        ``pixels_per_mm`` must be the finite positive scale returned by
        calibration. This method does not look for a marker inside the mask.
        """
        scale = _positive_scale(pixels_per_mm)
        if isinstance(scale, str):
            return _failure(scale)

        binary = _binary_mask(mask)
        if isinstance(binary, str):
            return _failure(binary)
        if not np.any(binary):
            return _failure("Mask contains no foreground pixels, so no diameter was produced.")

        contours, _hierarchy = cv2.findContours(
            binary,
            cv2.RETR_EXTERNAL,
            cv2.CHAIN_APPROX_SIMPLE,
        )
        valid = [
            contour
            for contour in contours
            if contour is not None
            and len(contour) >= _MIN_ELLIPSE_POINTS
            and float(cv2.contourArea(contour)) > 0.0
        ]
        if not valid:
            point_counts = [len(contour) for contour in contours]
            return _failure(
                "No valid external contour was found. "
                f"cv2.fitEllipse requires at least {_MIN_ELLIPSE_POINTS} points "
                f"and a positive area (contour point counts: {point_counts or [0]})."
            )

        contour = max(valid, key=lambda item: float(cv2.contourArea(item)))
        contour_area = float(cv2.contourArea(contour))

        try:
            _center, axes, _angle = cv2.fitEllipse(contour)
        except cv2.error as exc:
            return _failure(f"Ellipse fitting failed, so no diameter was produced. OpenCV reported: {exc}")

        axis_a = float(axes[0])
        axis_b = float(axes[1])
        if not math.isfinite(axis_a) or not math.isfinite(axis_b) or axis_a <= 0.0 or axis_b <= 0.0:
            return _failure(
                "Ellipse fitting produced a non-positive or non-finite axis, so no diameter was produced."
            )

        major_axis_px = max(axis_a, axis_b)
        minor_axis_px = min(axis_a, axis_b)
        diameter_pixels = (major_axis_px + minor_axis_px) / 2.0
        diameter_mm = diameter_pixels / scale
        if (
            not math.isfinite(diameter_pixels)
            or not math.isfinite(diameter_mm)
            or diameter_pixels <= 0.0
            or diameter_mm <= 0.0
        ):
            return _failure("Computed diameter was non-finite or non-positive, so no measurement was produced.")

        return SizeEstimateResult(
            success=True,
            diameter_mm=diameter_mm,
            diameter_pixels=diameter_pixels,
            major_axis_px=major_axis_px,
            minor_axis_px=minor_axis_px,
            contour_area=contour_area,
            error_message=None,
        )


def _positive_scale(pixels_per_mm: float) -> float | str:
    """Return a finite scale greater than zero, or an error message."""
    if isinstance(pixels_per_mm, bool) or not isinstance(pixels_per_mm, (int, float, np.integer, np.floating)):
        return "Invalid pixels_per_mm: expected a finite number greater than zero."
    scale = float(pixels_per_mm)
    if not math.isfinite(scale) or scale <= 0.0:
        return "Invalid pixels_per_mm: expected a finite number greater than zero."
    return scale


def _binary_mask(mask: np.ndarray | None) -> np.ndarray | str:
    """Validate one bulb mask and return a uint8 image with foreground set to 255."""
    if mask is None:
        return "Invalid mask: input is None."
    if not isinstance(mask, np.ndarray):
        return "Invalid mask: expected a NumPy array."
    if mask.ndim != 2:
        return "Invalid mask: expected a single-channel 2D array."
    if mask.size == 0:
        return "Invalid mask: mask is empty."
    if mask.dtype == np.bool_:
        foreground = mask
    elif np.issubdtype(mask.dtype, np.number):
        if np.issubdtype(mask.dtype, np.floating) and not np.isfinite(mask).all():
            return "Invalid mask: mask contains non-finite values."
        foreground = mask != 0
    else:
        return "Invalid mask: expected a numeric or boolean array."

    binary = np.zeros(mask.shape, dtype=np.uint8)
    binary[foreground] = 255
    return binary
