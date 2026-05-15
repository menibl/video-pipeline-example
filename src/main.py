"""
Entrypoint for a single pipeline worker container.
Reads camera/mission config from the DB, then runs the full pipeline
(connect → detect → chunk → render → AI) in a loop.

Environment variables (required unless DATABASE_URL is set):
  CAMERA_ID        – which camera this instance serves
  DB_HOST / DB_PORT / DB_NAME / DB_USER / DB_PASSWORD  – or DATABASE_URL
  USER_ID          – optional; scopes DB query to a specific user

Optional:
  MAX_STREAMS      – guard rail; worker exits if active-camera count exceeds this
  LOG_LEVEL        – default INFO
"""

import logging
import os
import sys
from pathlib import Path

from db_client import fetch_camera_config
from stream_connector import frame_generator
from motion_detector import MotionDetector
from stream_chunker import StreamChunker
from clip_renderer import ClipRenderer
from ai_processor import AiProcessor

logging.basicConfig(
    level=os.environ.get("LOG_LEVEL", "INFO").upper(),
    format="%(asctime)s %(name)s %(levelname)s %(message)s",
)
logger = logging.getLogger("main")


def main() -> None:
    camera_id = os.environ.get("CAMERA_ID")
    if not camera_id:
        logger.error("CAMERA_ID env var is required")
        sys.exit(1)

    user_id = os.environ.get("USER_ID")

    logger.info("Fetching config for camera_id=%s user_id=%s", camera_id, user_id)
    config = fetch_camera_config(camera_id, user_id)

    stream_url: str = config["stream_url"]
    stream_type: str = config.get("stream_type", "rtsp")
    mission: dict = config.get("mission_settings") or {}

    logger.info("Pipeline starting  url=%s  type=%s", stream_url, stream_type)

    detector = MotionDetector(mission)
    renderer = ClipRenderer(mission)
    ai_proc = AiProcessor(mission)

    def on_segment(path: Path) -> None:
        try:
            rendered = renderer.render(path)
            renderer.cleanup_source(path)
            ai_proc.process_clip(rendered)
        except Exception as exc:
            logger.error("Post-processing failed for %s: %s", path, exc)

    chunker: StreamChunker | None = None

    for ok, frame in frame_generator(stream_url, stream_type, reconnect=True):
        if not ok:
            continue

        if chunker is None:
            import cv2
            h, w = frame.shape[:2]
            fps_hint = float(mission.get("fps", 25))
            chunker = StreamChunker(
                camera_id=camera_id,
                fps=fps_hint,
                frame_size=(w, h),
                settings=mission,
                on_segment_ready=on_segment,
            )

        if detector.detect(frame):
            chunker.push(frame)

    if chunker:
        chunker.close()


if __name__ == "__main__":
    main()
