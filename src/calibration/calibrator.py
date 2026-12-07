"""Reference-object calibration that converts pixels into millimetres.

The primary reference is a 40.0 mm ArUco marker (``DICT_4X4_50``, id 0).
When that marker is absent, a single circular coin can be used instead.

The default coin diameter is 25.0 mm, the value specified for an Indian ₹5
or ₹10 coin in the project calibration guide. That number is a configurable
assumption. The coin actually placed in the frame must be measured (for
example with a vernier caliper) before the resulting scale is trusted for
grading. This module never substitutes a default scale when detection fails.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import cv2
import numpy as np

ARUCO_DICTIONARY_ID = cv2.aruco.DICT_4X4_50
DEFAULT_MARKER_ID = 0
DEFAULT_MARKER_SIDE_MM = 40.0
DEFAULT_COIN_DIAMETER_MM = 25.0
DEFAULT_MIN_CIRCULARITY = 0.88
_MIN_IMAGE_SIDE_PX = 32
_MIN_COIN_AREA_PX = 200.0
_SUBPIX_WINDOW = (5, 5)
_SUBPIX_CRITERIA = (
    cv2.TERM_CRITERIA_EPS + cv2.TERM_CRITERIA_MAX_ITER,
    40,
    0.01,
)


@dataclass(frozen=True, slots=True)
class CalibrationResult:
    """Structured outcome of one calibration attempt.

    ``pixels_per_mm`` is ``None`` whenever ``is_calibrated`` is false. A failed
    detection does not invent a scale.
    """

    is_calibrated: bool
    calibration_method: str | None
    pixels_per_mm: float | None
    reference_pixel_size: float | None
    reference_physical_size_mm: float | None
    error_message: str | None


def _failure(message: str) -> CalibrationResult:
    """Return an explicit unsuccessful calibration with no scale."""
    return CalibrationResult(
        is_calibrated=False,
        calibration_method=None,
        pixels_per_mm=None,
        reference_pixel_size=None,
        reference_physical_size_mm=None,
        error_message=message,
    )


def _success(
    method: str,
    reference_pixel_size: float,
    reference_physical_size_mm: float,
) -> CalibrationResult:
    """Build a successful result after the pixel and physical sizes are known."""
    if (
        not math.isfinite(reference_pixel_size)
        or reference_pixel_size <= 0.0
        or not math.isfinite(reference_physical_size_mm)
        or reference_physical_size_mm <= 0.0
    ):
        return _failure(
            "Calibration measurement was non-finite or non-positive, so no scale was produced."
        )
    pixels_per_mm = reference_pixel_size / reference_physical_size_mm
    if not math.isfinite(pixels_per_mm) or pixels_per_mm <= 0.0:
        return _failure("Computed pixels-per-millimetre scale was non-finite or non-positive.")
    return CalibrationResult(
        is_calibrated=True,
        calibration_method=method,
        pixels_per_mm=pixels_per_mm,
        reference_pixel_size=reference_pixel_size,
        reference_physical_size_mm=reference_physical_size_mm,
        error_message=None,
    )


class CameraCalibrator:
    """Detect one ArUco marker or one coin and compute pixels per millimetre.

    Parameters
    ----------
    marker_id:
        ArUco id that is accepted. Defaults to 0.
    marker_side_mm:
        Physical side length of that marker. Defaults to 40.0 mm.
    coin_diameter_mm:
        Physical diameter used only by the coin fallback. Defaults to 25.0 mm
        for a documented Indian ₹5/₹10 assumption. Verify the real coin before
        using the scale for measurements.
    min_circularity:
        Minimum ``4 * pi * area / perimeter^2`` for a contour to count as a coin.
    """

    def __init__(
        self,
        *,
        marker_id: int = DEFAULT_MARKER_ID,
        marker_side_mm: float = DEFAULT_MARKER_SIDE_MM,
        coin_diameter_mm: float = DEFAULT_COIN_DIAMETER_MM,
        min_circularity: float = DEFAULT_MIN_CIRCULARITY,
    ) -> None:
        if marker_id < 0:
            raise ValueError("marker_id must be >= 0.")
        if not math.isfinite(marker_side_mm) or marker_side_mm <= 0.0:
            raise ValueError("marker_side_mm must be a finite value greater than zero.")
        if not math.isfinite(coin_diameter_mm) or coin_diameter_mm <= 0.0:
            raise ValueError("coin_diameter_mm must be a finite value greater than zero.")
        if not math.isfinite(min_circularity) or not 0.0 < min_circularity <= 1.0:
            raise ValueError("min_circularity must be in the range (0, 1].")

        self.marker_id = int(marker_id)
        self.marker_side_mm = float(marker_side_mm)
        self.coin_diameter_mm = float(coin_diameter_mm)
        self.min_circularity = float(min_circularity)

        self._dictionary = cv2.aruco.getPredefinedDictionary(ARUCO_DICTIONARY_ID)
        parameters = cv2.aruco.DetectorParameters()
        # Refinement is applied explicitly with cv2.cornerSubPix after detection.
        parameters.cornerRefinementMethod = cv2.aruco.CORNER_REFINE_NONE
        self._detector_parameters = parameters

    def calibrate(self, image: np.ndarray | None) -> CalibrationResult:
        """Calibrate from a BGR or grayscale image.

        ArUco id ``marker_id`` is tried first. The coin fallback runs only when
        no ArUco marker of any id is detected. A wrong id, or more than one
        accepted marker, is an error and does not fall through to the coin.
        """
        prepared = _prepare_gray(image)
        if isinstance(prepared, str):
            return _failure(prepared)

        marker_result = self._calibrate_aruco(prepared)
        if marker_result is not None:
            return marker_result
        return self._calibrate_coin(prepared)

    def _detect_markers(
        self,
        gray: np.ndarray,
    ) -> tuple[tuple[np.ndarray, ...] | list[np.ndarray], np.ndarray | None]:
        """Run ArUco detection with the OpenCV 4.7+ detector API."""
        if hasattr(cv2.aruco, "ArucoDetector"):
            detector = cv2.aruco.ArucoDetector(self._dictionary, self._detector_parameters)
            corners, ids, _rejected = detector.detectMarkers(gray)
            return corners, ids
        corners, ids, _rejected = cv2.aruco.detectMarkers(
            gray,
            self._dictionary,
            parameters=self._detector_parameters,
        )
        return corners, ids

    def _calibrate_aruco(self, gray: np.ndarray) -> CalibrationResult | None:
        """Return a result when markers are present, or ``None`` to try the coin."""
        corners, ids = self._detect_markers(gray)
        if ids is None or len(ids) == 0 or corners is None or len(corners) == 0:
            return None

        id_list = np.asarray(ids).reshape(-1)
        selected = [index for index, marker_id in enumerate(id_list) if int(marker_id) == self.marker_id]
        if len(selected) == 0:
            seen = ", ".join(str(int(marker_id)) for marker_id in id_list.tolist())
            return _failure(
                "ArUco markers were detected, but none had the required "
                f"id {self.marker_id} (saw ids: {seen}). No scale was produced."
            )
        if len(selected) > 1:
            return _failure(
                f"Ambiguous ArUco detection: found {len(selected)} markers with "
                f"id {self.marker_id}. Exactly one marker is required."
            )

        marker_corners = np.asarray(corners[selected[0]], dtype=np.float32).reshape(-1, 1, 2)
        if marker_corners.shape[0] != 4:
            return _failure("ArUco detection did not return four corners, so no scale was produced.")

        try:
            refined = cv2.cornerSubPix(
                gray,
                marker_corners,
                _SUBPIX_WINDOW,
                (-1, -1),
                _SUBPIX_CRITERIA,
            )
        except cv2.error as exc:
            return _failure(
                "Subpixel corner refinement failed, so no scale was produced. "
                f"OpenCV reported: {exc}"
            )

        points = np.asarray(refined, dtype=np.float64).reshape(4, 2)
        if not np.isfinite(points).all():
            return _failure("Refined ArUco corners were non-finite, so no scale was produced.")

        side_lengths = [
            float(np.linalg.norm(points[(index + 1) % 4] - points[index]))
            for index in range(4)
        ]
        if any((not math.isfinite(length)) or length <= 0.0 for length in side_lengths):
            return _failure("One or more ArUco side lengths were invalid, so no scale was produced.")

        average_side_px = float(sum(side_lengths) / 4.0)
        return _success("aruco", average_side_px, self.marker_side_mm)

    def _calibrate_coin(self, gray: np.ndarray) -> CalibrationResult:
        """Estimate scale from one circular contour, or one Hough circle."""
        contour_circles = _circular_contours(gray, self.min_circularity)
        hough_circles = _hough_circles(gray)

        if len(contour_circles) > 1:
            return _failure(
                f"Ambiguous coin detection: found {len(contour_circles)} contours "
                f"with circularity >= {self.min_circularity:.2f}. Exactly one coin is required."
            )
        if len(contour_circles) == 1:
            _center_x, _center_y, diameter_px = contour_circles[0]
            return _success("coin", diameter_px, self.coin_diameter_mm)

        if len(hough_circles) > 1:
            return _failure(
                f"Ambiguous coin detection: HoughCircles found {len(hough_circles)} circles. "
                "Exactly one coin is required."
            )
        if len(hough_circles) == 1:
            _center_x, _center_y, diameter_px = hough_circles[0]
            return _success("coin", diameter_px, self.coin_diameter_mm)

        return _failure(
            "No ArUco marker or coin reference was detected. No scale was produced."
        )


def _prepare_gray(image: np.ndarray | None) -> np.ndarray | str:
    """Validate an image and return a contiguous grayscale uint8 array, or an error string."""
    if image is None:
        return "Invalid image: input is None."
    if not isinstance(image, np.ndarray):
        return "Invalid image: expected a NumPy array."
    if image.dtype != np.uint8:
        return "Invalid image: expected dtype uint8."
    if image.size == 0 or image.ndim not in (2, 3):
        return "Invalid image: expected a non-empty grayscale or colour image."
    if min(image.shape[0], image.shape[1]) < _MIN_IMAGE_SIDE_PX:
        return (
            "Invalid image: both sides must be at least "
            f"{_MIN_IMAGE_SIDE_PX} pixels."
        )

    if image.ndim == 2:
        gray = image
    else:
        channels = image.shape[2]
        if channels == 1:
            gray = image[:, :, 0]
        elif channels == 3:
            gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
        elif channels == 4:
            gray = cv2.cvtColor(image, cv2.COLOR_BGRA2GRAY)
        else:
            return "Invalid image: expected 1, 3, or 4 channels."

    return np.ascontiguousarray(gray)


def _circular_contours(
    gray: np.ndarray,
    min_circularity: float,
) -> list[tuple[float, float, float]]:
    """Return ``(center_x, center_y, diameter_px)`` for circular external contours."""
    blurred = cv2.GaussianBlur(gray, (5, 5), 0)
    _threshold, binary = cv2.threshold(
        blurred,
        0,
        255,
        cv2.THRESH_BINARY_INV + cv2.THRESH_OTSU,
    )
    contours, _hierarchy = cv2.findContours(
        binary,
        cv2.RETR_EXTERNAL,
        cv2.CHAIN_APPROX_SIMPLE,
    )
    found: list[tuple[float, float, float]] = []
    for contour in contours:
        area = float(cv2.contourArea(contour))
        perimeter = float(cv2.arcLength(contour, True))
        if area < _MIN_COIN_AREA_PX or perimeter <= 0.0:
            continue
        circularity = (4.0 * math.pi * area) / (perimeter * perimeter)
        if circularity < min_circularity:
            continue
        (center_x, center_y), radius = cv2.minEnclosingCircle(contour)
        diameter_px = float(radius) * 2.0
        if not math.isfinite(diameter_px) or diameter_px <= 0.0:
            continue
        found.append((float(center_x), float(center_y), diameter_px))
    return found


def _hough_circles(gray: np.ndarray) -> list[tuple[float, float, float]]:
    """Return ``(center_x, center_y, diameter_px)`` from ``cv2.HoughCircles``."""
    blurred = cv2.GaussianBlur(gray, (9, 9), 1.5)
    min_dist = max(20.0, float(min(gray.shape[:2])) / 4.0)
    max_radius = max(8, min(gray.shape[:2]) // 2)
    circles = cv2.HoughCircles(
        blurred,
        cv2.HOUGH_GRADIENT,
        dp=1.2,
        minDist=min_dist,
        param1=100,
        param2=30,
        minRadius=8,
        maxRadius=max_radius,
    )
    if circles is None:
        return []

    found: list[tuple[float, float, float]] = []
    for circle in np.asarray(circles, dtype=np.float64).reshape(-1, 3):
        center_x, center_y, radius = (float(circle[0]), float(circle[1]), float(circle[2]))
        diameter_px = radius * 2.0
        if math.isfinite(diameter_px) and diameter_px > 0.0:
            found.append((center_x, center_y, diameter_px))
    return found
