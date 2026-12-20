from __future__ import annotations

from typing import Any

import numpy as np
from ultralytics import YOLO

from tracking.detector import resolve_class_ids


class AssetTracker:
    """Multi-object tracker (ByteTrack / BoT-SORT) via Ultralytics model.track()."""

    def __init__(
        self,
        model_path: str = "yolo11s.pt",
        tracker_cfg: str = "bytetrack.yaml",
        conf_threshold: float = 0.35,
        target_classes: list[str | int] | None = None,
        device: str | None = None,
        imgsz: int | None = None,
    ) -> None:
        self.model = YOLO(model_path)
        self.tracker_cfg = tracker_cfg
        self.conf_threshold = conf_threshold
        self.device = device
        self.imgsz = imgsz
        self.class_ids: list[int] | None = resolve_class_ids(self.model.names, target_classes)

    def reset(self) -> None:
        """Reset internal ByteTrack/BoT-SORT state when switching or looping videos."""
        predictor = getattr(self.model, "predictor", None)
        if predictor is None:
            return
        trackers = getattr(predictor, "trackers", None)
        if trackers:
            for trk in trackers:
                if hasattr(trk, "reset"):
                    trk.reset()
        predictor.trackers = []

    def track_frame(self, frame: np.ndarray) -> tuple[list[dict[str, Any]], Any]:
        """Detect and track assets across frames, returning persistent track IDs and result."""
        kwargs: dict[str, Any] = {
            "source": frame,
            "tracker": self.tracker_cfg,
            "conf": self.conf_threshold,
            "classes": self.class_ids,
            "persist": True,
            "verbose": False,
        }
        if self.device is not None:
            kwargs["device"] = self.device
        if self.imgsz is not None:
            kwargs["imgsz"] = self.imgsz

        results = self.model.track(**kwargs)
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

            class_name = self.model.names.get(int(cls_id), str(cls_id))
            x1, y1, x2, y2 = [round(float(v), 2) for v in box]
            tracked_assets.append(
                {
                    "track_id": int(track_id),
                    "class_name": class_name,
                    "confidence": round(float(conf), 3),
                    "bbox": {"x1": x1, "y1": y1, "x2": x2, "y2": y2},
                    "anchor_xy": {"x": round((x1 + x2) / 2.0, 2), "y": y2},
                }
            )

        return tracked_assets, res
