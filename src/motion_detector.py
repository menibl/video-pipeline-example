"""
Frame-differencing motion detector.
Thresholds and sensitivity are tunable via mission settings.
"""

import logging
from typing import Optional

import cv2
import numpy as np

logger = logging.getLogger(__name__)


class MotionDetector:
    def __init__(self, settings: Optional[dict] = None):
        s = settings or {}
        self.threshold: int = int(s.get("motion_threshold", 25))
        self.min_area: int = int(s.get("motion_min_area", 500))
        self.blur_size: int = int(s.get("motion_blur_size", 21))
        self._prev_gray: Optional[np.ndarray] = None

    def detect(self, frame: np.ndarray) -> bool:
        """Returns True if significant motion is detected relative to the previous frame."""
        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        gray = cv2.GaussianBlur(gray, (self.blur_size, self.blur_size), 0)

        if self._prev_gray is None:
            self._prev_gray = gray
            return False

        delta = cv2.absdiff(self._prev_gray, gray)
        self._prev_gray = gray

        _, thresh = cv2.threshold(delta, self.threshold, 255, cv2.THRESH_BINARY)
        thresh = cv2.dilate(thresh, None, iterations=2)
        contours, _ = cv2.findContours(
            thresh, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE
        )

        for c in contours:
            if cv2.contourArea(c) >= self.min_area:
                logger.debug("Motion detected (area=%d)", cv2.contourArea(c))
                return True
        return False

    def reset(self) -> None:
        self._prev_gray = None
