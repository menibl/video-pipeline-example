"""
Opens an RTSP or RTMP stream and yields raw OpenCV frames.
Reconnects automatically on failure with exponential back-off.
"""

import logging
import time
from typing import Iterator

import cv2

logger = logging.getLogger(__name__)

_MAX_RECONNECT_DELAY = 30  # seconds
_INITIAL_RECONNECT_DELAY = 2


def open_stream(url: str, stream_type: str = "rtsp") -> cv2.VideoCapture:
    """Returns an opened VideoCapture, raising on failure."""
    cap = cv2.VideoCapture(url)
    if not cap.isOpened():
        raise RuntimeError(f"Cannot open {stream_type.upper()} stream: {url!r}")
    logger.info("Stream opened: %s (%s)", url, stream_type.upper())
    return cap


def frame_generator(
    url: str,
    stream_type: str = "rtsp",
    reconnect: bool = True,
) -> Iterator[tuple[bool, object]]:
    """
    Yields (ok, frame) tuples continuously.
    ok=False frames signal a transient read error and should be skipped
    by the caller; the generator itself handles reconnection internally.
    """
    delay = _INITIAL_RECONNECT_DELAY
    cap = None

    while True:
        try:
            if cap is None or not cap.isOpened():
                cap = open_stream(url, stream_type)
                delay = _INITIAL_RECONNECT_DELAY

            ok, frame = cap.read()
            if ok:
                yield True, frame
            else:
                logger.warning("Frame read failed, will reconnect in %ds", delay)
                cap.release()
                cap = None
                if not reconnect:
                    return
                time.sleep(delay)
                delay = min(delay * 2, _MAX_RECONNECT_DELAY)
        except Exception as exc:
            logger.error("Stream error: %s", exc)
            if cap:
                cap.release()
                cap = None
            if not reconnect:
                raise
            time.sleep(delay)
            delay = min(delay * 2, _MAX_RECONNECT_DELAY)
