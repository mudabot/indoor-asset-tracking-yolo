from __future__ import annotations

from typing import Any

import numpy as np
from ultralytics import YOLO


def resolve_class_ids(
    model_names: dict[int, str], target_classes: list[str | int] | None
) -> list[int] | None:
    """Resolve class names/IDs case-insensitively. Raises ValueError for unknown names."""
    if not target_classes:
        return None

    name_to_id = {str(name).strip().lower(): int(cls_id) for cls_id, name in model_names.items()}
    resolved: list[int] = []
    unknown: list[str] = []

    for item in target_classes:
        if isinstance(item, int):
            if item in model_names:
                resolved.append(item)
            else:
                unknown.append(str(item))
        elif str(item).strip().isdigit():
            cid = int(str(item).strip())
            if cid in model_names:
                resolved.append(cid)
            else:
                unknown.append(str(item))
        else:
            cls_id = name_to_id.get(str(item).strip().lower())
            if cls_id is not None:
                resolved.append(cls_id)
            else:
                unknown.append(str(item))

    if unknown:
        raise ValueError(f"Unknown target class(es): {unknown}")
    return resolved


class AssetDetector:
    """Wrapper around Ultralytics YOLO for detecting classroom/indoor assets."""

    def __init__(
        self,
        model_path: str = "yolo11s.pt",
        conf_threshold: float = 0.35,
        target_classes: list[str | int] | None = None,
        device: str | None = None,
        imgsz: int | None = None,
    ) -> None:
        self.model = YOLO(model_path)
        self.conf_threshold = conf_threshold
        self.device = device
        self.imgsz = imgsz
        self.class_ids: list[int] | None = resolve_class_ids(self.model.names, target_classes)

    def detect(self, frame: np.ndarray) -> list[dict[str, Any]]:
        """Run detection on a single BGR/RGB frame and return filtered detections."""
        kwargs: dict[str, Any] = {
            "source": frame,
            "conf": self.conf_threshold,
            "classes": self.class_ids,
            "verbose": False,
        }
        if self.device is not None:
            kwargs["device"] = self.device
        if self.imgsz is not None:
            kwargs["imgsz"] = self.imgsz

        results = self.model.predict(**kwargs)
        res = results[0]
        detections: list[dict[str, Any]] = []

        if res.boxes is None or len(res.boxes) == 0:
            return detections

        boxes = res.boxes.xyxy.cpu().numpy()
        confs = res.boxes.conf.cpu().numpy()
        cls_ids = res.boxes.cls.cpu().numpy().astype(int)

        for box, conf, cls_id in zip(boxes, confs, cls_ids):
            class_name = self.model.names.get(int(cls_id), str(cls_id))
            x1, y1, x2, y2 = [round(float(v), 2) for v in box]
            detections.append(
                {
                    "class_name": class_name,
                    "confidence": round(float(conf), 3),
                    "bbox": {"x1": x1, "y1": y1, "x2": x2, "y2": y2},
                    "anchor_xy": {"x": round((x1 + x2) / 2.0, 2), "y": y2},
                }
            )

        return detections
