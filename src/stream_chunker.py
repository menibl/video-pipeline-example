"""
Accumulates frames into fixed-duration segments and writes them to disk.
Segments are handed off to ClipRenderer and AiProcessor downstream.
"""

import logging
import os
import time
from pathlib import Path
from typing import Callable, Optional

import cv2

logger = logging.getLogger(__name__)

_DEFAULT_SEGMENT_SECONDS = 30
_DEFAULT_CLIPS_DIR = "/data/clips"


class StreamChunker:
    def __init__(
        self,
        camera_id: str,
        fps: float,
        frame_size: tuple[int, int],
        settings: Optional[dict] = None,
        on_segment_ready: Optional[Callable[[Path], None]] = None,
    ):
        s = settings or {}
        self.camera_id = camera_id
        self.fps = fps
        self.frame_size = frame_size  # (width, height)
        self.segment_seconds: int = int(
            s.get("segment_seconds", _DEFAULT_SEGMENT_SECONDS)
        )
        self.clips_dir = Path(s.get("clips_dir", _DEFAULT_CLIPS_DIR))
        self.clips_dir.mkdir(parents=True, exist_ok=True)
        self.on_segment_ready = on_segment_ready

        self._writer: Optional[cv2.VideoWriter] = None
        self._segment_start: float = 0.0
        self._current_path: Optional[Path] = None

    def push(self, frame) -> None:
        """Add a frame to the current segment, rolling over when the duration is reached."""
        now = time.monotonic()
        if self._writer is None or (now - self._segment_start) >= self.segment_seconds:
            self._roll()

        self._writer.write(frame)

    def _roll(self) -> None:
        if self._writer is not None:
            self._writer.release()
            if self._current_path and self.on_segment_ready:
                try:
                    self.on_segment_ready(self._current_path)
                except Exception as exc:
                    logger.error("on_segment_ready error: %s", exc)

        ts = int(time.time())
        self._current_path = self.clips_dir / f"{self.camera_id}_{ts}.mp4"
        fourcc = cv2.VideoWriter_fourcc(*"mp4v")
        self._writer = cv2.VideoWriter(
            str(self._current_path), fourcc, self.fps, self.frame_size
        )
        self._segment_start = time.monotonic()
        logger.info("New segment: %s", self._current_path)

    def close(self) -> None:
        if self._writer is not None:
            self._writer.release()
            self._writer = None
