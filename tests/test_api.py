from __future__ import annotations

import os
import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

os.environ.setdefault("ASSET_DB_PATH", ":memory:")
os.environ.setdefault("ENABLE_LIVE_TRACKING", "0")

from api import app as api_module  # noqa: E402


@pytest.fixture()
def client() -> TestClient:
    with TestClient(api_module.app) as c:
        c.delete("/reset")
        yield c
        c.delete("/reset")


def test_health(client: TestClient) -> None:
    resp = client.get("/health")
    assert resp.status_code == 200
    assert resp.json() == {"status": "ok"}


def test_frame_ingest_and_assets_lifecycle(client: TestClient) -> None:
    payload = {
        "frame_id": 1,
        "timestamp": time.time(),
        "assets": [
            {
                "track_id": 42,
                "class_name": "laptop",
                "confidence": 0.91,
                "bbox": {"x1": 10, "y1": 20, "x2": 100, "y2": 120},
                "floor_xy": {"x": 2.5, "y": 3.0},
                "zone": "desk-a",
            }
        ],
    }
    resp = client.post("/frames", json=payload)
    assert resp.status_code == 200
    assert resp.json() == {"ingested": 1}

    assets = client.get("/assets").json()
    assert len(assets) == 1
    assert assets[0]["track_id"] == 42
    assert assets[0]["state"] == "present"

    single = client.get("/assets/42")
    assert single.status_code == 200
    assert single.json()["class_name"] == "laptop"

    assert client.get("/assets/999").status_code == 404


def test_missing_alert_and_ack(client: TestClient) -> None:
    client.post(
        "/frames",
        json={
            "frame_id": 2,
            "timestamp": time.time() - 10,
            "assets": [
                {
                    "track_id": 7,
                    "class_name": "chair",
                    "confidence": 0.85,
                    "bbox": {"x1": 0, "y1": 0, "x2": 50, "y2": 50},
                }
            ],
        },
    )
    with api_module._frame_lock:
        api_module.LATEST_ASSETS[7]["last_seen_wall"] = time.time() - 10.0

    alerts = client.get("/alerts?timeout_sec=1.0").json()
    assert len(alerts) == 1
    assert alerts[0]["track_id"] == 7
    assert alerts[0]["acknowledged"] is False

    ack = client.post(f"/alerts/{alerts[0]['id']}/ack")
    assert ack.status_code == 200
    assert ack.json()["acknowledged"] is True


def test_export_csv_and_reset(client: TestClient) -> None:
    client.post(
        "/frames",
        json={
            "frame_id": 3,
            "timestamp": 123.4,
            "assets": [
                {
                    "track_id": 11,
                    "class_name": "book",
                    "confidence": 0.77,
                    "bbox": {"x1": 1, "y1": 2, "x2": 30, "y2": 40},
                    "floor_xy": {"x": 1.0, "y": 2.0},
                    "zone": "shelf-1",
                }
            ],
        },
    )
    csv_resp = client.get("/export/assets.csv")
    assert csv_resp.status_code == 200
    assert "track_id,class_name,confidence,state,zone,floor_x,floor_y,frame_id,last_seen" in csv_resp.text
    assert "11,book,0.77,present,shelf-1,1.0,2.0,3,123.4" in csv_resp.text

    reset = client.delete("/reset")
    assert reset.status_code == 200
    assert reset.json()["cleared_assets"] == 1
    assert client.get("/assets").json() == []


def test_video_source_validation_and_stop(client: TestClient) -> None:
    bad_webcam = client.post("/video/source", json={"mode": "webcam", "source": "not-an-int"})
    assert bad_webcam.status_code == 400

    traversal = client.post("/video/source", json={"mode": "video", "source": str(Path("/etc/passwd"))})
    assert traversal.status_code == 400

    stopped = client.post("/video/stop")
    assert stopped.status_code == 200
    assert stopped.json()["running"] is False
    assert api_module._latest_jpeg is None
