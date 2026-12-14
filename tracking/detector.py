from __future__ import annotations

from typing import Any

import numpy as np
from ultralytics import YOLO


class AssetDetector:
    """Wrapper around Ultralytics YOLO for detecting classroom/indoor assets."""

    def __init__(
        self,
        model_path: str = "yolo11s.pt",
        conf_threshold: float = 0.35,
        target_classes: list[str] | None = None,
    ) -> None:
        self.model = YOLO(model_path)
        self.conf_threshold = conf_threshold
        self.allowed_classes = set(target_classes) if target_classes else None

    def detect(self, frame: np.ndarray) -> list[dict[str, Any]]:
        """Run detection on a single BGR/RGB frame and return filtered detections."""
        results = self.model.predict(
            source=frame,
            conf=self.conf_threshold,
            verbose=False,
        )
        res = results[0]
        detections: list[dict[str, Any]] = []

        if res.boxes is None or len(res.boxes) == 0:
            return detections

        boxes = res.boxes.xyxy.cpu().numpy()
        confs = res.boxes.conf.cpu().numpy()
        cls_ids = res.boxes.cls.cpu().numpy().astype(int)

        for box, conf, cls_id in zip(boxes, confs, cls_ids):
            class_name = self.model.names.get(cls_id, str(cls_id))
            if self.allowed_classes and class_name not in self.allowed_classes:
                continue

            x1, y1, x2, y2 = [round(float(v), 2) for v in box]
            detections.append(
                {
                    "class_name": class_name,
                    "confidence": round(float(conf), 3),
                    "bbox": {"x1": x1, "y1": y1, "x2": x2, "y2": y2},
                }
            )

        return detections
