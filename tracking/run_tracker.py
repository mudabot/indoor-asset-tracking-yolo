from __future__ import annotations

import argparse
import json
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

import cv2

from tracking.tracker import AssetTracker

DEFAULT_CLASSES: list[str] = ["laptop", "chair", "person", "book"]


def parse_source(raw: str) -> str | int:
    return int(raw) if raw.isdigit() else raw


def _post_frame(api_url: str, payload: dict[str, Any], timeout: float = 2.0) -> None:
    body = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(
        api_url,
        data=body,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout):
            pass
    except urllib.error.URLError as exc:
        print(f"[warn] Failed to POST frame {payload['frame_id']} to {api_url}: {exc}")


def main(
    source: str | int = "data/raw_videos/classroom_test.mp4",
    model_path: str = "yolo11s.pt",
    tracker_cfg: str = "bytetrack.yaml",
    conf_threshold: float = 0.35,
    target_classes: list[str] | None = None,
    show_preview: bool = True,
    output_jsonl: str | None = None,
    api_url: str | None = None,
    device: str | None = None,
    imgsz: int | None = None,
    frame_stride: int = 1,
) -> None:
    if frame_stride < 1:
        raise ValueError("frame_stride must be >= 1")

    classes_to_use = DEFAULT_CLASSES if target_classes is None else target_classes
    tracker = AssetTracker(
        model_path=model_path,
        tracker_cfg=tracker_cfg,
        conf_threshold=conf_threshold,
        target_classes=classes_to_use,
        device=device,
        imgsz=imgsz,
    )

    cap = cv2.VideoCapture(source)
    if not cap.isOpened():
        raise RuntimeError(f"Could not open video source: {source}")

    out_fh = None
    if output_jsonl:
        out_path = Path(output_jsonl)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_fh = out_path.open("w", encoding="utf-8")

    frame_id = 0
    try:
        while True:
            ok, frame = cap.read()
            if not ok:
                break

            frame_id += 1
            if (frame_id - 1) % frame_stride != 0:
                continue

            tracked_assets, res = tracker.track_frame(frame)
            payload = {
                "frame_id": frame_id,
                "timestamp": round(time.time(), 3),
                "assets": tracked_assets,
            }

            if tracked_assets:
                line = json.dumps(payload)
                print(line)
                if out_fh is not None:
                    out_fh.write(line + "\n")
                    out_fh.flush()
                if api_url:
                    _post_frame(api_url, payload)

            if show_preview:
                annotated = res.plot()
                cv2.imshow("Module 1 — Asset Tracking", annotated)
                if cv2.waitKey(1) & 0xFF == ord("q"):
                    break
    finally:
        cap.release()
        if out_fh is not None:
            out_fh.close()
        if show_preview:
            cv2.destroyAllWindows()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Run Module 1 YOLO + ByteTrack tracker.")
    parser.add_argument("--source", default="data/raw_videos/classroom_test.mp4", help="Video path or camera index (e.g. 0)")
    parser.add_argument("--model", default="yolo11s.pt", help="YOLO weights path")
    parser.add_argument("--tracker", default="bytetrack.yaml", help="Tracker config YAML")
    parser.add_argument("--conf", type=float, default=0.35, help="Confidence threshold")
    parser.add_argument("--classes", nargs="*", default=DEFAULT_CLASSES, help="Target class names (empty = all)")
    parser.add_argument("--no-preview", action="store_true", help="Disable OpenCV preview window")
    parser.add_argument("--output", default=None, help="Optional path to write JSONL tracks")
    parser.add_argument("--api-url", default=None, help="Optional Module 4 endpoint (e.g. http://127.0.0.1:8000/frames)")
    parser.add_argument("--device", default=None, help="Inference device (e.g. cpu, cuda, mps)")
    parser.add_argument("--imgsz", type=int, default=None, help="Inference image size (e.g. 480, 640)")
    parser.add_argument("--frame-stride", type=int, default=1, help="Process every Nth frame")
    args = parser.parse_args()

    main(
        source=parse_source(args.source),
        model_path=args.model,
        tracker_cfg=args.tracker,
        conf_threshold=args.conf,
        target_classes=args.classes,
        show_preview=not args.no_preview,
        output_jsonl=args.output,
        api_url=args.api_url,
        device=args.device,
        imgsz=args.imgsz,
        frame_stride=args.frame_stride,
    )
