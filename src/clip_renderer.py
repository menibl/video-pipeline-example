"""
Post-processes raw segments: re-encodes to H.264, applies overlays,
and writes the final clip to the output directory.
Uses FFmpeg via subprocess to avoid GPL licensing complications with cv2.
"""

import logging
import os
import shutil
import subprocess
from pathlib import Path
from typing import Optional

logger = logging.getLogger(__name__)

_DEFAULT_OUTPUT_DIR = "/data/rendered"


class ClipRenderer:
    def __init__(self, settings: Optional[dict] = None):
        s = settings or {}
        self.output_dir = Path(s.get("rendered_dir", _DEFAULT_OUTPUT_DIR))
        self.output_dir.mkdir(parents=True, exist_ok=True)
        self.crf: int = int(s.get("render_crf", 23))
        self.preset: str = s.get("render_preset", "fast")

    def render(self, source: Path) -> Path:
        """
        Re-encodes source segment to H.264 and places the result in output_dir.
        Returns the path to the rendered file.
        """
        dest = self.output_dir / source.name
        cmd = [
            "ffmpeg", "-y",
            "-i", str(source),
            "-c:v", "libx264",
            "-crf", str(self.crf),
            "-preset", self.preset,
            "-movflags", "+faststart",
            str(dest),
        ]
        logger.info("Rendering %s -> %s", source.name, dest)
        result = subprocess.run(cmd, capture_output=True, text=True)
        if result.returncode != 0:
            raise RuntimeError(
                f"FFmpeg render failed for {source}: {result.stderr[-500:]}"
            )
        return dest

    def cleanup_source(self, source: Path) -> None:
        try:
            source.unlink()
        except FileNotFoundError:
            pass
