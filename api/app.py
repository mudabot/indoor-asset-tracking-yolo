from __future__ import annotations

import csv
import io
import os
import threading
import time
from pathlib import Path
from typing import Any

import cv2
from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import FileResponse, StreamingResponse
from pydantic import BaseModel, Field

app = FastAPI(title="Indoor Asset Tracking — Module 4 API")

UI_PATH = Path(__file__).resolve().parent.parent / "ui" / "index.html"
MISSING_TIMEOUT_SEC = float(os.getenv("ASSET_MISSING_TIMEOUT_SEC", "5.0"))


class BBox(BaseModel):
    x1: float
    y1: float
    x2: float
    y2: float


class TrackedAsset(BaseModel):
    track_id: int
    class_name: str
    confidence: float
    bbox: BBox
    floor_xy: dict[str, float] | None = None
    zone: str | None = None
    state: str = "present"


class FramePayload(BaseModel):
    frame_id: int
    timestamp: float
    assets: list[TrackedAsset] = Field(default_factory=list)


class VideoSourceRequest(BaseModel):
    mode: str = Field(pattern="^(webcam|video|none)$")
    source: str | None = None


LATEST_ASSETS: dict[int, dict[str, Any]] = {}
RECENT_ALERTS: list[dict[str, Any]] = []
ALERTED_MISSING: set[int] = set()

_frame_lock = threading.Lock()
_latest_jpeg: bytes | None = None
_stream_state: dict[str, Any] = {"mode": "none", "source": None, "running": False}
_worker_thread: threading.Thread | None = None
_stop_event = threading.Event()


def _placeholder_jpeg(label: str = "No video feed active — start webcam, video, or replay") -> bytes:
    img = (
        cv2.imencode(
            ".jpg",
            __import__("numpy").zeros((450, 800, 3), dtype=__import__("numpy").uint8),
        )[1]
    )
    frame = img.copy()
    canvas = __import__("numpy").zeros((450, 800, 3), dtype=__import__("numpy").uint8)
    canvas[:] = (15, 23, 42)
    cv2.putText(canvas, "INDOOR ASSET TRACKING", (230, 195), cv2.FONT_HERSHEY_SIMPLEX, 1.0, (56, 189, 248), 2)
    cv2.putText(canvas, label, (135, 240), cv2.FONT_HERSHEY_SIMPLEX, 0.65, (148, 163, 184), 2)
    ok, buf = cv2.imencode(".jpg", canvas, [int(cv2.IMWRITE_JPEG_QUALITY), 80])
    return buf.tobytes() if ok else frame.tobytes()


def _capture_loop(mode: str, source: str | None) -> None:
    global _latest_jpeg
    cap_src: int | str = 0 if mode == "webcam" else (source or "")
    cap = cv2.VideoCapture(cap_src)
    if not cap.isOpened():
        with _frame_lock:
            _latest_jpeg = _placeholder_jpeg(f"Failed to open source: {cap_src}")
            _stream_state["running"] = False
        return

    frame_id = 0
    try:
        while not _stop_event.is_set():
            ok, frame = cap.read()
            if not ok:
                if mode == "video":
                    cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
                    continue
                break
            frame_id += 1
            # Overlay active tracked boxes if recent
            with _frame_lock:
                assets_snapshot = list(LATEST_ASSETS.values())
            for a in assets_snapshot:
                if a.get("state") == "missing":
                    continue
                b = a.get("bbox") or {}
                x1, y1, x2, y2 = int(b.get("x1", 0)), int(b.get("y1", 0)), int(b.get("x2", 0)), int(b.get("y2", 0))
                if x2 > x1 and y2 > y1:
                    cv2.rectangle(frame, (x1, y1), (x2, y2), (56, 189, 248), 2)
                    cv2.putText(
                        frame,
                        f"#{a['track_id']} {a['class_name']} {a['confidence']:.2f}",
                        (x1, max(20, y1 - 8)),
                        cv2.FONT_HERSHEY_SIMPLEX,
                        0.55,
                        (56, 189, 248),
                        2,
                    )
            ok_jpg, buf = cv2.imencode(".jpg", frame, [int(cv2.IMWRITE_JPEG_QUALITY), 75])
            if ok_jpg:
                with _frame_lock:
                    _latest_jpeg = buf.tobytes()
            time.sleep(0.03 if mode == "video" else 0.01)
    finally:
        cap.release()
        with _frame_lock:
            _stream_state["running"] = False


def _stop_worker() -> None:
    global _worker_thread
    _stop_event.set()
    if _worker_thread and _worker_thread.is_alive():
        _worker_thread.join(timeout=2.0)
    _worker_thread = None
    _stop_event.clear()


def _evaluate_missing_assets(timeout_sec: float = MISSING_TIMEOUT_SEC) -> None:
    now = time.time()
    for track_id, asset in LATEST_ASSETS.items():
        last_seen_wall = asset.get("last_seen_wall", asset.get("last_seen", now))
        elapsed = now - float(last_seen_wall)
        if elapsed > timeout_sec:
            if asset.get("state") != "missing":
                asset["state"] = "missing"
            if track_id not in ALERTED_MISSING:
                ALERTED_MISSING.add(track_id)
                RECENT_ALERTS.append(
                    {
                        "id": f"missing-{track_id}-{int(now * 1000)}",
                        "type": "asset_missing",
                        "severity": "warning",
                        "track_id": track_id,
                        "class_name": asset["class_name"],
                        "zone": asset.get("zone"),
                        "elapsed_sec": round(elapsed, 2),
                        "timestamp": now,
                        "acknowledged": False,
                        "message": f"{asset['class_name']} (track #{track_id}) missing for {elapsed:.1f}s",
                    }
                )


@app.get("/")
def dashboard() -> FileResponse:
    if not UI_PATH.exists():
        raise HTTPException(status_code=404, detail="Dashboard UI not found")
    return FileResponse(UI_PATH)


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/video/status")
def video_status() -> dict[str, Any]:
    with _frame_lock:
        return dict(_stream_state)


@app.post("/video/source")
def set_video_source(req: VideoSourceRequest) -> dict[str, Any]:
    global _worker_thread, _latest_jpeg
    _stop_worker()
    if req.mode == "none":
        with _frame_lock:
            _stream_state.update({"mode": "none", "source": None, "running": False})
            _latest_jpeg = None
        return _stream_state

    if req.mode == "video":
        if not req.source or not Path(req.source).exists():
            raise HTTPException(status_code=400, detail=f"Video not found: {req.source}")

    with _frame_lock:
        _stream_state.update({"mode": req.mode, "source": req.source, "running": True})

    _worker_thread = threading.Thread(target=_capture_loop, args=(req.mode, req.source), daemon=True)
    _worker_thread.start()
    return _stream_state


@app.post("/video/stop")
def stop_video() -> dict[str, Any]:
    _stop_worker()
    with _frame_lock:
        _stream_state.update({"mode": "none", "source": None, "running": False})
    return _stream_state


@app.get("/video/stream")
def video_stream() -> StreamingResponse:
    def gen():
        while True:
            with _frame_lock:
                jpg = _latest_jpeg if _latest_jpeg is not None else _placeholder_jpeg()
            yield (
                b"--frame\r\n"
                b"Content-Type: image/jpeg\r\n\r\n" + jpg + b"\r\n"
            )
            time.sleep(0.06)

    return StreamingResponse(gen(), media_type="multipart/x-mixed-replace; boundary=frame")


@app.post("/frames")
def ingest_frame(payload: FramePayload) -> dict[str, int]:
    now = time.time()
    for asset in payload.assets:
        data = asset.model_dump()
        data["state"] = "present"
        data["last_seen"] = payload.timestamp
        data["last_seen_wall"] = now
        data["frame_id"] = payload.frame_id
        LATEST_ASSETS[asset.track_id] = data
        ALERTED_MISSING.discard(asset.track_id)

    _evaluate_missing_assets()
    return {"ingested": len(payload.assets)}


@app.get("/assets")
def list_assets(timeout_sec: float = Query(default=MISSING_TIMEOUT_SEC, gt=0)) -> list[dict[str, Any]]:
    _evaluate_missing_assets(timeout_sec=timeout_sec)
    return list(LATEST_ASSETS.values())


@app.get("/assets/{track_id}")
def get_asset(track_id: int) -> dict[str, Any]:
    _evaluate_missing_assets()
    asset = LATEST_ASSETS.get(track_id)
    if asset is None:
        raise HTTPException(status_code=404, detail=f"Asset track_id {track_id} not found")
    return asset


@app.get("/export/assets.csv")
def export_assets_csv() -> StreamingResponse:
    _evaluate_missing_assets()
    buf = io.StringIO()
    writer = csv.DictWriter(
        buf,
        fieldnames=["track_id", "class_name", "confidence", "state", "zone", "floor_x", "floor_y", "frame_id", "last_seen"],
    )
    writer.writeheader()
    for a in LATEST_ASSETS.values():
        xy = a.get("floor_xy") or {}
        writer.writerow(
            {
                "track_id": a["track_id"],
                "class_name": a["class_name"],
                "confidence": a["confidence"],
                "state": a["state"],
                "zone": a.get("zone"),
                "floor_x": xy.get("x"),
                "floor_y": xy.get("y"),
                "frame_id": a.get("frame_id"),
                "last_seen": a.get("last_seen"),
            }
        )
    return StreamingResponse(
        iter([buf.getvalue()]),
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=assets_snapshot.csv"},
    )


@app.delete("/reset")
def reset_state() -> dict[str, int]:
    cleared_assets = len(LATEST_ASSETS)
    cleared_alerts = len(RECENT_ALERTS)
    LATEST_ASSETS.clear()
    RECENT_ALERTS.clear()
    ALERTED_MISSING.clear()
    return {"cleared_assets": cleared_assets, "cleared_alerts": cleared_alerts}


@app.get("/alerts")
def list_alerts(timeout_sec: float = Query(default=MISSING_TIMEOUT_SEC, gt=0)) -> list[dict[str, Any]]:
    _evaluate_missing_assets(timeout_sec=timeout_sec)
    return RECENT_ALERTS


@app.post("/alerts/{alert_id}/ack")
def ack_alert(alert_id: str) -> dict[str, Any]:
    for al in RECENT_ALERTS:
        if al["id"] == alert_id:
            al["acknowledged"] = True
            return al
    raise HTTPException(status_code=404, detail="Alert not found")
