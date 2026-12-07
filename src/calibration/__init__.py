"""Reference-marker calibration and metric onion size estimation.

Phase 5 and Phase 6 modules live here. They are pure computer-vision helpers
and are not wired into the FastAPI inspection pipeline.
"""

from src.calibration.calibrator import CameraCalibrator, CalibrationResult
from src.calibration.size_estimator import SizeEstimateResult, SizeEstimator

__all__ = [
    "CalibrationResult",
    "CameraCalibrator",
    "SizeEstimateResult",
    "SizeEstimator",
]
