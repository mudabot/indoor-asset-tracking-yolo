from __future__ import annotations

import csv
import io
import json
import logging
import os
import sqlite3
import threading
import time
from collections import deque
from functools import lru_cache
from pathlib import Path
from typing import Any

import cv2
import numpy as np
from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

logger = logging.getLogger(__name__)

app = FastAPI(title="VIALIS — Vision-Based Indoor Asset Localization & Intelligent System")

REPO_ROOT = Path(__file__).resolve().parent.parent
UI_DIR = REPO_ROOT / "ui"
UI_PATH = UI_DIR / "index.html"
if UI_DIR.exists():
    app.mount("/static", StaticFiles(directory=UI_DIR), name="static")
ALLOWED_VIDEO_DIR = Path(os.getenv("ALLOWED_VIDEO_DIR", str(REPO_ROOT / "data" / "raw_videos"))).resolve()
ASSET_DB_PATH = os.getenv("ASSET_DB_PATH", str(REPO_ROOT / "data" / "outputs" / "tracking_state.db"))

MISSING_TIMEOUT_SEC = float(os.getenv("ASSET_MISSING_TIMEOUT_SEC", "5.0"))
MAX_RECENT_ALERTS = max(1, int(os.getenv("MAX_RECENT_ALERTS", "200")))
ASSET_EVICT_TIMEOUT_SEC = float(os.getenv("ASSET_EVICT_TIMEOUT_SEC", "300.0"))
DEFAULT_WEBCAM_INDEX = int(os.getenv("WEBCAM_INDEX", "0"))

ENABLE_LIVE_TRACKING = os.getenv("ENABLE_LIVE_TRACKING", "1").lower() not in {"0", "false", "no"}
YOLO_MODEL_PATH = os.getenv("YOLO_MODEL_PATH", "yolo11s.pt")
TRACKER_CFG = os.getenv("TRACKER_CFG", "bytetrack.yaml")
YOLO_CONF_THRESHOLD = float(os.getenv("YOLO_CONF_THRESHOLD", "0.35"))
TARGET_CLASSES = [c.strip() for c in os.getenv("TARGET_CLASSES", "laptop,chair,person,book").split(",") if c.strip()]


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
RECENT_ALERTS: deque[dict[str, Any]] = deque(maxlen=MAX_RECENT_ALERTS)
ALERTED_MISSING: set[int] = set()
ACTIVE_MISSING_ALERTS: dict[int, dict[str, Any]] = {}

_frame_lock = threading.Lock()
_latest_jpeg: bytes | None = None
_stream_state: dict[str, Any] = {
    "mode": "none",
    "source": None,
    "running": False,
    "tracking_enabled": False,
}
_worker_thread: threading.Thread | None = None
_stop_event = threading.Event()
_live_tracker: Any | None = None
_db_conn: sqlite3.Connection | None = None


def _init_db() -> sqlite3.Connection | None:
    if not ASSET_DB_PATH:
        return None
    if ASSET_DB_PATH != ":memory:":
        Path(ASSET_DB_PATH).parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(ASSET_DB_PATH, check_same_thread=False)
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS assets (
            track_id INTEGER PRIMARY KEY,
            payload_json TEXT NOT NULL
        )
        """
    )
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS alerts (
            id TEXT PRIMARY KEY,
            timestamp REAL NOT NULL,
            payload_json TEXT NOT NULL
        )
        """
    )
    conn.commit()
    return conn


def _load_state_from_db() -> None:
    if _db_conn is None:
        return
    with _frame_lock:
        for track_id, payload_json in _db_conn.execute("SELECT track_id, payload_json FROM assets"):
            LATEST_ASSETS[int(track_id)] = json.loads(payload_json)
        rows = _db_conn.execute(
            "SELECT payload_json FROM alerts ORDER BY timestamp ASC LIMIT ?",
            (MAX_RECENT_ALERTS,),
        ).fetchall()
        for (payload_json,) in rows:
            alert = json.loads(payload_json)
            RECENT_ALERTS.append(alert)
            if alert.get("type") == "asset_missing":
                tid = int(alert["track_id"])
                if tid in LATEST_ASSETS and LATEST_ASSETS[tid].get("state") == "missing":
                    ALERTED_MISSING.add(tid)
                    ACTIVE_MISSING_ALERTS[tid] = alert


def _persist_asset_unlocked(track_id: int, asset: dict[str, Any]) -> None:
    if _db_conn is None:
        return
    _db_conn.execute(
        "INSERT OR REPLACE INTO assets (track_id, payload_json) VALUES (?, ?)",
        (int(track_id), json.dumps(asset)),
    )
    _db_conn.commit()


def _delete_asset_unlocked(track_id: int) -> None:
    if _db_conn is None:
        return
    _db_conn.execute("DELETE FROM assets WHERE track_id = ?", (int(track_id),))
    _db_conn.commit()


def _persist_alert_unlocked(alert: dict[str, Any]) -> None:
    if _db_conn is None:
        return
    _db_conn.execute(
        "INSERT OR REPLACE INTO alerts (id, timestamp, payload_json) VALUES (?, ?, ?)",
        (str(alert["id"]), float(alert["timestamp"]), json.dumps(alert)),
    )
    _db_conn.execute(
        """
        DELETE FROM alerts WHERE id NOT IN (
            SELECT id FROM alerts ORDER BY timestamp DESC LIMIT ?
        )
        """,
        (MAX_RECENT_ALERTS,),
    )
    _db_conn.commit()


def _clear_db_unlocked() -> None:
    if _db_conn is None:
        return
    _db_conn.execute("DELETE FROM assets")
    _db_conn.execute("DELETE FROM alerts")
    _db_conn.commit()


_db_conn = _init_db()
_load_state_from_db()


def _get_live_tracker() -> Any | None:
    global _live_tracker
    if not ENABLE_LIVE_TRACKING:
        return None
    if _live_tracker is not None:
        return _live_tracker
    try:
        from tracking.tracker import AssetTracker

        _live_tracker = AssetTracker(
            model_path=YOLO_MODEL_PATH,
            tracker_cfg=TRACKER_CFG,
            conf_threshold=YOLO_CONF_THRESHOLD,
            target_classes=TARGET_CLASSES or None,
        )
        logger.info("Live tracking enabled with model=%s tracker=%s", YOLO_MODEL_PATH, TRACKER_CFG)
    except Exception as exc:
        logger.warning("Live tracking disabled (could not initialize AssetTracker): %s", exc)
        _live_tracker = None
    return _live_tracker


@lru_cache(maxsize=8)
def _placeholder_jpeg(label: str = "No video feed active — start webcam, video, or replay") -> bytes:
    canvas = np.full((450, 800, 3), (42, 23, 15), dtype=np.uint8)
    cv2.putText(canvas, "VIALIS", (230, 195), cv2.FONT_HERSHEY_SIMPLEX, 1.0, (248, 189, 56), 2)
    cv2.putText(canvas, label, (135, 240), cv2.FONT_HERSHEY_SIMPLEX, 0.65, (184, 163, 148), 2)
    ok, buf = cv2.imencode(".jpg", canvas, [int(cv2.IMWRITE_JPEG_QUALITY), 80])
    if ok:
        return buf.tobytes()
    fallback_ok, fallback_buf = cv2.imencode(".jpg", np.zeros((450, 800, 3), dtype=np.uint8))
    return fallback_buf.tobytes() if fallback_ok else b""


def _resolve_webcam_source(source: str | None) -> int:
    if source is None or str(source).strip() == "":
        return DEFAULT_WEBCAM_INDEX
    raw = str(source).strip()
    if not raw.isdigit():
        raise HTTPException(status_code=400, detail=f"Invalid webcam index: {raw!r}")
    return int(raw)


def _resolve_video_path(source: str | None) -> Path:
    if not source or not str(source).strip():
        raise HTTPException(status_code=400, detail="Video path is required for mode='video'")
    candidate = Path(source)
    if not candidate.is_absolute():
        candidate = REPO_ROOT / candidate
    resolved = candidate.resolve()
    try:
        resolved.relative_to(ALLOWED_VIDEO_DIR)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=f"Video path must be inside {ALLOWED_VIDEO_DIR}") from exc
    if not resolved.is_file():
        raise HTTPException(status_code=400, detail=f"Video not found: {source}")
    return resolved


def _capture_loop(cap: cv2.VideoCapture, mode: str, tracker: Any | None) -> None:
    global _latest_jpeg
    frame_id = 0
    try:
        while not _stop_event.is_set():
            ok, frame = cap.read()
            if not ok:
                if mode == "video":
                    cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
                    if tracker is not None and hasattr(tracker, "reset"):
                        tracker.reset()
                    continue
                break

            frame_id += 1
            now = time.time()

            if tracker is not None:
                try:
                    tracked_assets, _ = tracker.track_frame(frame)
                except Exception as exc:
                    logger.warning("Tracker error on frame %d: %s", frame_id, exc)
                    tracked_assets = []
                with _frame_lock:
                    for item in tracked_assets:
                        tid = int(item["track_id"])
                        existing = LATEST_ASSETS.get(tid, {})
                        data = {
                            "track_id": tid,
                            "class_name": item["class_name"],
                            "confidence": item["confidence"],
                            "bbox": item["bbox"],
                            "floor_xy": existing.get("floor_xy"),
                            "zone": existing.get("zone"),
                            "state": "present",
                            "last_seen": now,
                            "last_seen_wall": now,
                            "frame_id": frame_id,
                        }
                        LATEST_ASSETS[tid] = data
                        ALERTED_MISSING.discard(tid)
                        ACTIVE_MISSING_ALERTS.pop(tid, None)
                        _persist_asset_unlocked(tid, data)

            with _frame_lock:
                _evaluate_missing_assets_unlocked()
                assets_snapshot = [dict(a) for a in LATEST_ASSETS.values()]

            for a in assets_snapshot:
                if a.get("state") == "missing":
                    continue
                b = a.get("bbox") or {}
                x1, y1, x2, y2 = int(b.get("x1", 0)), int(b.get("y1", 0)), int(b.get("x2", 0)), int(b.get("y2", 0))
                if x2 > x1 and y2 > y1:
                    cv2.rectangle(frame, (x1, y1), (x2, y2), (248, 189, 56), 2)
                    cv2.putText(
                        frame,
                        f"#{a['track_id']} {a['class_name']} {a['confidence']:.2f}",
                        (x1, max(20, y1 - 8)),
                        cv2.FONT_HERSHEY_SIMPLEX,
                        0.55,
                        (248, 189, 56),
                        2,
                    )

            ok_jpg, buf = cv2.imencode(".jpg", frame, [int(cv2.IMWRITE_JPEG_QUALITY), 75])
            if ok_jpg:
                with _frame_lock:
                    if not _stop_event.is_set():
                        _latest_jpeg = buf.tobytes()
            time.sleep(0.03 if mode == "video" else 0.01)
    finally:
        cap.release()
        with _frame_lock:
            _stream_state["running"] = False
            _stream_state["tracking_enabled"] = False


def _stop_worker() -> None:
    global _worker_thread
    _stop_event.set()
    if _worker_thread and _worker_thread.is_alive():
        _worker_thread.join(timeout=2.0)
    _worker_thread = None
    _stop_event.clear()


def _evaluate_missing_assets_unlocked(timeout_sec: float = MISSING_TIMEOUT_SEC) -> None:
    now = time.time()
    to_evict: list[int] = []

    for track_id, asset in LATEST_ASSETS.items():
        last_seen_wall = asset.get("last_seen_wall", asset.get("last_seen", now))
        elapsed = now - float(last_seen_wall)
        if elapsed > ASSET_EVICT_TIMEOUT_SEC:
            to_evict.append(track_id)
            continue
        if elapsed > timeout_sec:
            if asset.get("state") != "missing":
                asset["state"] = "missing"
                _persist_asset_unlocked(track_id, asset)
            if track_id not in ALERTED_MISSING:
                ALERTED_MISSING.add(track_id)
                alert = {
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
                RECENT_ALERTS.append(alert)
                ACTIVE_MISSING_ALERTS[track_id] = alert
                _persist_alert_unlocked(alert)
            elif track_id in ACTIVE_MISSING_ALERTS:
                alert = ACTIVE_MISSING_ALERTS[track_id]
                alert["elapsed_sec"] = round(elapsed, 2)
                alert["message"] = f"{asset['class_name']} (track #{track_id}) missing for {elapsed:.1f}s"

    for track_id in to_evict:
        LATEST_ASSETS.pop(track_id, None)
        ALERTED_MISSING.discard(track_id)
        ACTIVE_MISSING_ALERTS.pop(track_id, None)
        _delete_asset_unlocked(track_id)


def _evaluate_missing_assets(timeout_sec: float = MISSING_TIMEOUT_SEC) -> None:
    with _frame_lock:
        _evaluate_missing_assets_unlocked(timeout_sec=timeout_sec)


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
            _stream_state.update({"mode": "none", "source": None, "running": False, "tracking_enabled": False})
            _latest_jpeg = None
            return dict(_stream_state)

    if req.mode == "webcam":
        cap_src: int | str = _resolve_webcam_source(req.source)
        normalized_source = str(cap_src)
    else:
        resolved_path = _resolve_video_path(req.source)
        cap_src = str(resolved_path)
        normalized_source = str(resolved_path)

    cap = cv2.VideoCapture(cap_src)
    if not cap.isOpened():
        cap.release()
        with _frame_lock:
            _latest_jpeg = _placeholder_jpeg(f"Failed to open source: {cap_src}")
            _stream_state.update({"mode": "none", "source": None, "running": False, "tracking_enabled": False})
        raise HTTPException(status_code=400, detail=f"Failed to open video source: {cap_src}")

    tracker = _get_live_tracker()
    if tracker is not None and hasattr(tracker, "reset"):
        tracker.reset()
    with _frame_lock:
        _stream_state.update(
            {
                "mode": req.mode,
                "source": normalized_source,
                "running": True,
                "tracking_enabled": tracker is not None,
            }
        )
        state_copy = dict(_stream_state)

    _worker_thread = threading.Thread(target=_capture_loop, args=(cap, req.mode, tracker), daemon=True)
    _worker_thread.start()
    return state_copy


@app.post("/video/stop")
def stop_video() -> dict[str, Any]:
    global _latest_jpeg
    _stop_worker()
    with _frame_lock:
        _stream_state.update({"mode": "none", "source": None, "running": False, "tracking_enabled": False})
        _latest_jpeg = None
        return dict(_stream_state)


@app.get("/video/stream")
def video_stream() -> StreamingResponse:
    def gen():
        while True:
            with _frame_lock:
                jpg = _latest_jpeg
            if jpg is None:
                jpg = _placeholder_jpeg()
            yield b"--frame\r\nContent-Type: image/jpeg\r\n\r\n" + jpg + b"\r\n"
            time.sleep(0.06)

    return StreamingResponse(gen(), media_type="multipart/x-mixed-replace; boundary=frame")


@app.post("/frames")
def ingest_frame(payload: FramePayload) -> dict[str, int]:
    now = time.time()
    with _frame_lock:
        for asset in payload.assets:
            data = asset.model_dump()
            data["state"] = "present"
            data["last_seen"] = payload.timestamp
            data["last_seen_wall"] = now
            data["frame_id"] = payload.frame_id
            LATEST_ASSETS[asset.track_id] = data
            ALERTED_MISSING.discard(asset.track_id)
            ACTIVE_MISSING_ALERTS.pop(asset.track_id, None)
            _persist_asset_unlocked(asset.track_id, data)
        _evaluate_missing_assets_unlocked()
    return {"ingested": len(payload.assets)}


@app.get("/assets")
def list_assets(timeout_sec: float = Query(default=MISSING_TIMEOUT_SEC, gt=0)) -> list[dict[str, Any]]:
    with _frame_lock:
        _evaluate_missing_assets_unlocked(timeout_sec=timeout_sec)
        return [dict(a) for a in LATEST_ASSETS.values()]


@app.get("/assets/{track_id}")
def get_asset(track_id: int) -> dict[str, Any]:
    with _frame_lock:
        _evaluate_missing_assets_unlocked()
        asset = LATEST_ASSETS.get(track_id)
        if asset is None:
            raise HTTPException(status_code=404, detail=f"Asset track_id {track_id} not found")
        return dict(asset)


@app.get("/export/assets.csv")
def export_assets_csv() -> StreamingResponse:
    with _frame_lock:
        _evaluate_missing_assets_unlocked()
        assets_snapshot = [dict(a) for a in LATEST_ASSETS.values()]
    buf = io.StringIO()
    writer = csv.DictWriter(
        buf,
        fieldnames=["track_id", "class_name", "confidence", "state", "zone", "floor_x", "floor_y", "frame_id", "last_seen"],
    )
    writer.writeheader()
    for a in assets_snapshot:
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
    with _frame_lock:
        cleared_assets = len(LATEST_ASSETS)
        cleared_alerts = len(RECENT_ALERTS)
        LATEST_ASSETS.clear()
        RECENT_ALERTS.clear()
        ALERTED_MISSING.clear()
        ACTIVE_MISSING_ALERTS.clear()
        _clear_db_unlocked()
        return {"cleared_assets": cleared_assets, "cleared_alerts": cleared_alerts}


@app.get("/alerts")
def list_alerts(timeout_sec: float = Query(default=MISSING_TIMEOUT_SEC, gt=0)) -> list[dict[str, Any]]:
    with _frame_lock:
        _evaluate_missing_assets_unlocked(timeout_sec=timeout_sec)
        return [dict(al) for al in RECENT_ALERTS]


@app.post("/alerts/{alert_id}/ack")
def ack_alert(alert_id: str) -> dict[str, Any]:
    with _frame_lock:
        for al in RECENT_ALERTS:
            if al["id"] == alert_id:
                al["acknowledged"] = True
                _persist_alert_unlocked(al)
                return dict(al)
    raise HTTPException(status_code=404, detail="Alert not found")
