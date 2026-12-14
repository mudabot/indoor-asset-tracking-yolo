from __future__ import annotations

import argparse
import time

import cv2

from tracking.tracker import AssetTracker

DEFAULT_CLASSES: list[str] = ["laptop", "chair", "person", "book"]


def parse_source(raw: str) -> str | int:
    return int(raw) if raw.isdigit() else raw


def main(
    source: str | int = "data/raw_videos/classroom_test.mp4",
    model_path: str = "yolo11s.pt",
    tracker_cfg: str = "bytetrack.yaml",
    conf_threshold: float = 0.35,
    target_classes: list[str] | None = None,
    show_preview: bool = True,
) -> None:
    classes_to_use = DEFAULT_CLASSES if target_classes is None else target_classes
    tracker = AssetTracker(
        model_path=model_path,
        tracker_cfg=tracker_cfg,
        conf_threshold=conf_threshold,
        target_classes=classes_to_use,
    )

    cap = cv2.VideoCapture(source)
    if not cap.isOpened():
        raise RuntimeError(f"Could not open video source: {source}")

    frame_id = 0

    try:
        while True:
            ok, frame = cap.read()
            if not ok:
                break

            frame_id += 1
            timestamp = round(time.time(), 3)

            tracked_assets, res = tracker.track_frame(frame)
            payload = {
                "frame_id": frame_id,
                "timestamp": timestamp,
                "assets": tracked_assets,
            }

            if tracked_assets:
                print(payload)

            if show_preview:
                annotated = res.plot()
                cv2.imshow("Module 1 — Asset Tracking", annotated)
                if cv2.waitKey(1) & 0xFF == ord("q"):
                    break
    finally:
        cap.release()
        if show_preview:
            cv2.destroyAllWindows()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Run Module 1 YOLO + ByteTrack tracker.")
    parser.add_argument("--source", default="data/raw_videos/classroom_test.mp4", help="Video path or camera index (e.g. 0)")
    parser.add_argument("--model", default="yolo11s.pt", help="YOLO weights path")
    parser.add_argument("--tracker", default="bytetrack.yaml", help="Tracker config YAML")
    parser.add_argument("--conf", type=float, default=0.35, help="Confidence threshold")
    parser.add_argument("--classes", nargs="*", default=DEFAULT_CLASSES, help="Target class names")
    parser.add_argument("--no-preview", action="store_true", help="Disable OpenCV preview window")
    args = parser.parse_args()

    main(
        source=parse_source(args.source),
        model_path=args.model,
        tracker_cfg=args.tracker,
        conf_threshold=args.conf,
        target_classes=args.classes,
        show_preview=not args.no_preview,
    )
