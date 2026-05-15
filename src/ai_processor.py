"""
AI processing module.
Runs object detection / classification on rendered clips.
Model and inference backend are configurable via mission settings.

By default uses a lightweight ONNX model bundled in the image.
Replace MODEL_PATH and the inference logic to swap in any detector.
"""

import json
import logging
import os
from pathlib import Path
from typing import Optional

logger = logging.getLogger(__name__)

_DEFAULT_MODEL_PATH = "/models/detector.onnx"
_DEFAULT_CONFIDENCE = 0.5


class AiProcessor:
    def __init__(self, settings: Optional[dict] = None):
        s = settings or {}
        self.model_path = s.get("ai_model_path", os.environ.get("AI_MODEL_PATH", _DEFAULT_MODEL_PATH))
        self.confidence: float = float(s.get("ai_confidence", _DEFAULT_CONFIDENCE))
        self._net = None  # lazy-loaded

    def _load_model(self):
        if self._net is not None:
            return
        if not Path(self.model_path).exists():
            logger.warning("Model not found at %s – AI processing disabled", self.model_path)
            return
        try:
            import cv2
            self._net = cv2.dnn.readNetFromONNX(self.model_path)
            logger.info("AI model loaded from %s", self.model_path)
        except Exception as exc:
            logger.error("Failed to load AI model: %s", exc)

    def process_clip(self, clip_path: Path) -> dict:
        """
        Runs inference on the clip and returns a result dict.
        The caller can persist this to the DB or a sidecar JSON file.
        """
        self._load_model()

        result = {
            "clip": str(clip_path),
            "detections": [],
            "model": self.model_path,
        }

        if self._net is None:
            logger.debug("AI model unavailable, skipping inference for %s", clip_path)
            return result

        try:
            import cv2
            cap = cv2.VideoCapture(str(clip_path))
            frame_index = 0
            while True:
                ok, frame = cap.read()
                if not ok:
                    break
                # Sample every 10th frame to keep throughput reasonable
                if frame_index % 10 == 0:
                    blob = cv2.dnn.blobFromImage(
                        frame, scalefactor=1 / 255.0, size=(640, 640),
                        swapRB=True, crop=False
                    )
                    self._net.setInput(blob)
                    outputs = self._net.forward()
                    detections = self._parse_outputs(outputs, frame_index)
                    result["detections"].extend(detections)
                frame_index += 1
            cap.release()
        except Exception as exc:
            logger.error("Inference error on %s: %s", clip_path, exc)

        sidecar = clip_path.with_suffix(".json")
        sidecar.write_text(json.dumps(result, indent=2))
        logger.info("AI result written to %s (%d detections)", sidecar, len(result["detections"]))
        return result

    def _parse_outputs(self, outputs, frame_index: int) -> list[dict]:
        """Minimal YOLO-style output parser. Adapt to your model's output format."""
        detections = []
        for row in outputs[0]:
            scores = row[5:]
            class_id = int(scores.argmax())
            confidence = float(scores[class_id])
            if confidence >= self.confidence:
                detections.append({
                    "frame": frame_index,
                    "class_id": class_id,
                    "confidence": round(confidence, 3),
                    "bbox": [float(v) for v in row[:4]],
                })
        return detections
