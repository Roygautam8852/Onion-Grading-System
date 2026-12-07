"""Synthetic tests for ArUco and coin calibration.

These checks use markers and circles drawn in memory. They confirm the scale
formula and the failure paths. They are not a physical camera or vernier-caliper
accuracy study.
"""

from __future__ import annotations

import numpy as np
import pytest

cv2 = pytest.importorskip("cv2")

from src.calibration.calibrator import CameraCalibrator


def _marker_image(
    marker_id: int = 0,
    side: int = 200,
    origin: tuple[int, int] = (100, 100),
    canvas_size: tuple[int, int] = (400, 400),
) -> np.ndarray:
    """Place one generated ArUco marker on a white canvas."""
    dictionary = cv2.aruco.getPredefinedDictionary(cv2.aruco.DICT_4X4_50)
    if not hasattr(cv2.aruco, "generateImageMarker"):
        pytest.skip("This OpenCV build has no cv2.aruco.generateImageMarker.")
    marker = cv2.aruco.generateImageMarker(dictionary, marker_id, side)
    canvas = np.full(canvas_size, 255, dtype=np.uint8)
    y, x = origin
    canvas[y : y + side, x : x + side] = marker
    return canvas


def _coin_image(
    radius: int = 50,
    center: tuple[int, int] = (200, 200),
    canvas_size: tuple[int, int] = (400, 400),
) -> np.ndarray:
    """Draw one filled dark circle on a white background."""
    canvas = np.full(canvas_size, 255, dtype=np.uint8)
    cv2.circle(canvas, center, radius, color=0, thickness=-1)
    return canvas


def test_aruco_calibration_uses_mean_side_over_40_mm() -> None:
    """A single generated id-0 marker yields pixels_per_mm = mean side / 40."""
    image = _marker_image()
    result = CameraCalibrator().calibrate(image)

    assert result.is_calibrated is True
    assert result.calibration_method == "aruco"
    assert result.error_message is None
    assert result.reference_physical_size_mm == 40.0
    assert result.reference_pixel_size == pytest.approx(200.0, abs=2.0)
    assert result.pixels_per_mm == pytest.approx(result.reference_pixel_size / 40.0)


def test_aruco_calibration_accepts_bgr_image() -> None:
    """A three-channel BGR copy of the same marker is calibrated the same way."""
    gray = _marker_image()
    bgr = cv2.cvtColor(gray, cv2.COLOR_GRAY2BGR)
    result = CameraCalibrator().calibrate(bgr)

    assert result.is_calibrated is True
    assert result.calibration_method == "aruco"
    assert result.pixels_per_mm == pytest.approx(200.0 / 40.0, rel=0.02)


def test_missing_marker_does_not_invent_a_scale() -> None:
    """A blank frame fails with no pixels-per-millimetre value."""
    blank = np.full((400, 400), 255, dtype=np.uint8)
    result = CameraCalibrator().calibrate(blank)

    assert result.is_calibrated is False
    assert result.calibration_method is None
    assert result.pixels_per_mm is None
    assert result.reference_pixel_size is None
    assert result.reference_physical_size_mm is None
    assert result.error_message is not None
    assert "No scale was produced" in result.error_message


def test_invalid_images_do_not_invent_a_scale() -> None:
    """None, the wrong type, an empty array, and a non-uint8 image all fail."""
    calibrator = CameraCalibrator()
    invalid_inputs = [
        None,
        "not-an-image",
        np.array([], dtype=np.uint8),
        np.zeros((10, 10), dtype=np.float32),
        np.zeros((40, 40, 2), dtype=np.uint8),
    ]

    for image in invalid_inputs:
        result = calibrator.calibrate(image)
        assert result.is_calibrated is False
        assert result.pixels_per_mm is None
        assert result.calibration_method is None
        assert result.error_message is not None
        assert result.error_message.startswith("Invalid image:")


def test_duplicate_marker_id_is_rejected() -> None:
    """Two id-0 markers are ambiguous and do not produce a scale."""
    canvas = np.full((480, 900), 255, dtype=np.uint8)
    left = _marker_image(origin=(40, 40), canvas_size=(480, 900))
    right = _marker_image(origin=(40, 520), canvas_size=(480, 900))
    canvas[:, :450] = left[:, :450]
    canvas[:, 450:] = right[:, 450:]

    result = CameraCalibrator().calibrate(canvas)

    assert result.is_calibrated is False
    assert result.pixels_per_mm is None
    assert result.error_message is not None
    assert "Ambiguous ArUco detection" in result.error_message


def test_other_marker_id_is_not_accepted() -> None:
    """A detected marker with a different id is not converted into a scale."""
    image = _marker_image(marker_id=1)
    result = CameraCalibrator().calibrate(image)

    assert result.is_calibrated is False
    assert result.pixels_per_mm is None
    assert result.error_message is not None
    assert "id 0" in result.error_message


def test_coin_fallback_uses_configured_diameter() -> None:
    """One filled circle is measured and divided by the configured coin diameter.

    The drawn radius is 50 px, so the reference diameter is about 100 px.
    With the default 25.0 mm assumption the scale is about 4 px/mm. Passing a
    different configured diameter changes only the physical divisor. This does
    not verify a real ₹5 or ₹10 coin.
    """
    image = _coin_image(radius=50)
    default_result = CameraCalibrator().calibrate(image)
    custom_result = CameraCalibrator(coin_diameter_mm=50.0).calibrate(image)

    assert default_result.is_calibrated is True
    assert default_result.calibration_method == "coin"
    assert default_result.error_message is None
    assert default_result.reference_physical_size_mm == 25.0
    assert default_result.reference_pixel_size == pytest.approx(100.0, abs=2.0)
    assert default_result.pixels_per_mm == pytest.approx(
        default_result.reference_pixel_size / 25.0
    )

    assert custom_result.is_calibrated is True
    assert custom_result.reference_physical_size_mm == 50.0
    assert custom_result.pixels_per_mm == pytest.approx(
        custom_result.reference_pixel_size / 50.0
    )


def test_two_coins_are_ambiguous() -> None:
    """Two circular contours fail instead of picking an arbitrary coin."""
    image = _coin_image(radius=40, center=(120, 200), canvas_size=(400, 460))
    cv2.circle(image, (320, 200), 40, color=0, thickness=-1)
    result = CameraCalibrator().calibrate(image)

    assert result.is_calibrated is False
    assert result.pixels_per_mm is None
    assert result.error_message is not None
    assert "Ambiguous coin detection" in result.error_message
