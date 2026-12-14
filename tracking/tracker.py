from __future__ import annotations

from typing import Any

import numpy as np
from ultralytics import YOLO


class AssetTracker:
    """Multi-object tracker (ByteTrack / BoT-SORT) via Ultralytics model.track()."""

    def __init__(
        self,
        model_path: str = "yolo11s.pt",
        tracker_cfg: str = "bytetrack.yaml",
        conf_threshold: float = 0.35,
        target_classes: list[str] | None = None,
    ) -> None:
        self.model = YOLO(model_path)
        self.tracker_cfg = tracker_cfg
        self.conf_threshold = conf_threshold
        self.allowed_classes = set(target_classes) if target_classes else None

    def track_frame(self, frame: np.ndarray) -> tuple[list[dict[str, Any]], Any]:
        """Detect and track assets across frames, returning persistent track IDs and result."""
        results = self.model.track(
            source=frame,
            tracker=self.tracker_cfg,
            conf=self.conf_threshold,
            persist=True,
            verbose=False,
        )
        res = results[0]
        tracked_assets: list[dict[str, Any]] = []

        if res.boxes is None or len(res.boxes) == 0:
            return tracked_assets, res

        boxes = res.boxes.xyxy.cpu().numpy()
        confs = res.boxes.conf.cpu().numpy()
        cls_ids = res.boxes.cls.cpu().numpy().astype(int)
        track_ids = (
            res.boxes.id.cpu().numpy().astype(int)
            if res.boxes.id is not None
            else [None] * len(boxes)
        )

        for box, conf, cls_id, track_id in zip(boxes, confs, cls_ids, track_ids):
            if track_id is None:
                continue

            class_name = self.model.names.get(cls_id, str(cls_id))
            if self.allowed_classes and class_name not in self.allowed_classes:
                continue

            x1, y1, x2, y2 = [round(float(v), 2) for v in box]
            tracked_assets.append(
                {
                    "track_id": int(track_id),
                    "class_name": class_name,
                    "confidence": round(float(conf), 3),
                    "bbox": {"x1": x1, "y1": y1, "x2": x2, "y2": y2},
                }
            )

        return tracked_assets, res
