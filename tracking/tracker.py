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
        target_classes: list[str | int] | None = None,
    ) -> None:
        self.model = YOLO(model_path)
        self.tracker_cfg = tracker_cfg
        self.conf_threshold = conf_threshold
        self.class_ids: list[int] | None = self._resolve_class_ids(target_classes)
        self.allowed_ids: set[int] | None = (
            set(self.class_ids) if self.class_ids is not None else None
        )

    def _resolve_class_ids(
        self, target_classes: list[str | int] | None
    ) -> list[int] | None:
        if not target_classes:
            return None

        name_to_id = {
            str(name).lower(): int(cls_id) for cls_id, name in self.model.names.items()
        }
        resolved: list[int] = []

        for item in target_classes:
            if isinstance(item, int):
                resolved.append(item)
            elif str(item).isdigit():
                resolved.append(int(str(item)))
            else:
                cls_id = name_to_id.get(str(item).strip().lower())
                if cls_id is not None:
                    resolved.append(cls_id)

        return resolved or None

    def track_frame(self, frame: np.ndarray) -> tuple[list[dict[str, Any]], Any]:
        """Detect and track assets across frames, returning persistent track IDs and result."""
        results = self.model.track(
            source=frame,
            tracker=self.tracker_cfg,
            conf=self.conf_threshold,
            classes=self.class_ids,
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
            if self.allowed_ids is not None and int(cls_id) not in self.allowed_ids:
                continue

            class_name = self.model.names.get(int(cls_id), str(cls_id))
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
