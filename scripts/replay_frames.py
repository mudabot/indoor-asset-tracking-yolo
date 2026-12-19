#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path


def post_frame(url: str, payload: dict, timeout: float = 5.0) -> dict:
    body = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=body,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def write_sample_jsonl(path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    sample_frames = [
        {
            "frame_id": 1,
            "timestamp": 0.0,
            "assets": [
                {
                    "track_id": 10,
                    "class_name": "laptop",
                    "confidence": 0.92,
                    "bbox": {"x1": 120, "y1": 140, "x2": 260, "y2": 250},
                    "floor_xy": {"x": 2.4, "y": 3.1},
                    "zone": "seating_area",
                },
                {
                    "track_id": 11,
                    "class_name": "book",
                    "confidence": 0.84,
                    "bbox": {"x1": 400, "y1": 300, "x2": 480, "y2": 360},
                },
            ],
        },
        {
            "frame_id": 2,
            "timestamp": 0.5,
            "assets": [
                {
                    "track_id": 10,
                    "class_name": "laptop",
                    "confidence": 0.90,
                    "bbox": {"x1": 122, "y1": 141, "x2": 262, "y2": 251},
                    "floor_xy": {"x": 2.5, "y": 3.1},
                    "zone": "seating_area",
                }
            ],
        },
        {
            "frame_id": 3,
            "timestamp": 1.0,
            "assets": [
                {
                    "track_id": 12,
                    "class_name": "chair",
                    "confidence": 0.88,
                    "bbox": {"x1": 510, "y1": 220, "x2": 640, "y2": 410},
                    "floor_xy": {"x": 6.2, "y": 1.8},
                    "zone": "front_lectern",
                }
            ],
        },
    ]
    with path.open("w", encoding="utf-8") as f:
        for frame in sample_frames:
            f.write(json.dumps(frame) + "\n")


def main() -> int:
    parser = argparse.ArgumentParser(description="Replay JSONL tracking frames to Module 4 API.")
    parser.add_argument("jsonl_path", type=Path, help="Path to JSONL file of frame payloads")
    parser.add_argument("--api-url", default="http://127.0.0.1:8000/frames")
    parser.add_argument("--speed", type=float, default=1.0, help="Playback speed multiplier (0 = no sleep)")
    parser.add_argument("--max-sleep", type=float, default=2.0, help="Cap per-frame sleep in seconds")
    parser.add_argument(
        "--write-sample",
        action="store_true",
        help="Write a sample JSONL file if jsonl_path does not exist",
    )
    args = parser.parse_args()

    if not args.jsonl_path.exists():
        if args.write_sample:
            write_sample_jsonl(args.jsonl_path)
            print(f"Wrote sample JSONL to {args.jsonl_path}")
        else:
            print(f"JSONL not found: {args.jsonl_path}", file=sys.stderr)
            return 1

    prev_ts: float | None = None
    sent = 0

    with args.jsonl_path.open("r", encoding="utf-8") as f:
        for line_no, raw in enumerate(f, start=1):
            line = raw.strip()
            if not line:
                continue
            frame = json.loads(line)
            ts = float(frame.get("timestamp", 0.0))

            if prev_ts is not None and args.speed > 0:
                dt = max(0.0, (ts - prev_ts) / args.speed)
                time.sleep(min(dt, args.max_sleep))
            prev_ts = ts

            try:
                res = post_frame(args.api_url, frame)
            except urllib.error.URLError as exc:
                print(f"[line {line_no}] POST failed: {exc}", file=sys.stderr)
                return 1

            sent += 1
            print(f"[line {line_no}] frame_id={frame.get('frame_id')} -> {res}")

    print(f"Done. Replayed {sent} frames.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
