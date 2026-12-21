# VIALIS (`indoor-asset-tracking-yolo`)

**Vision-Based Indoor Asset Localization & Intelligent System**

Indoor/classroom asset tracking system combining Ultralytics YOLO + ByteTrack (Module 1) with a FastAPI backend and operator dashboard (Module 4).

## Status
- **Module 1 (`tracking/`):** YOLO detection + ByteTrack/BoT-SORT multi-object tracking.
- **Module 4 (`api/`, `ui/`):** FastAPI API (13 endpoints, SQLite persistence, live tracking hook) and split HTML/CSS/JS operator dashboard.
- **Planned:** Module 2 (`localization/` — floor-plan homography), Module 3 (`prediction/` — trajectory & dwell-time forecasting).

## Prerequisites
- **Python 3.10+** (on Windows, check **Add Python to PATH** during install)
- **Git**
- Optional: a webcam, or a sample `.mp4` video placed inside `data/raw_videos/`

## Quick Start (Recommended)

First, clone the repository:

```bash
git clone https://github.com/mudabot/indoor-asset-tracking-yolo.git
cd indoor-asset-tracking-yolo
```

### Linux / macOS
```bash
./scripts/start.sh
```
For a fast UI-only demo without downloading YOLO weights:
```bash
./scripts/start.sh --no-yolo
```

### Windows
Double-click `scripts\start.bat`, or run in Command Prompt / PowerShell:
```bat
scripts\start.bat
```
For a fast UI-only demo without downloading YOLO weights:
```bat
scripts\start.bat --no-yolo
```

Both launchers automatically create `.venv`, install `requirements.txt` on first run (cached via SHA-256), start FastAPI on `http://127.0.0.1:8000`, and open your default browser.

## Manual Setup

### Linux / macOS
```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
uvicorn api.app:app --reload --host 0.0.0.0 --port 8000
```

### Windows (PowerShell)
```powershell
py -3 -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
uvicorn api.app:app --reload --host 0.0.0.0 --port 8000
```

Then open `http://127.0.0.1:8000` in your browser.

## Try With Sample Data (No Camera Needed)

With the server running, open a **second terminal** inside the repo folder:

- **Linux / macOS:**
```bash
.venv/bin/python scripts/replay_frames.py --input data/outputs/sample_tracks.jsonl
```
- **Windows:**
```bat
.venv\Scripts\python.exe scripts\replay_frames.py --input data\outputs\sample_tracks.jsonl
```

Sample detections (`laptop`, `book`, `chair`) will appear on the dashboard and trigger missing-asset alerts after 5 seconds without new frames.

## Dashboard Controls (`ui/`)
- **Live Video Feed:** MJPEG stream from `/video/stream` showing YOLO detections and bounding boxes.
- **Webcam / Load Video / Stop Feed:** Start webcam index `0`, load a video from `data/raw_videos/` (e.g. `data/raw_videos/classroom_test.mp4`), or stop the feed.
- **Pause Poll / Refresh:** Pause, resume, or manually refresh `/assets` and `/alerts`.
- **Room W × L (m):** Adjust the floor-plan grid scale for mapped assets (`floor_xy`).
- **Filters:** Filter tracked assets by class, state (`present` / `missing`), or ID/zone search.
- **Ack / Export CSV / Reset State:** Acknowledge alerts, download a CSV snapshot (`/export/assets.csv`), or clear saved state (`/reset`).

## Environment Variables

| Variable | Default | Description |
| --- | --- | --- |
| `PORT` | `8000` | Server port |
| `ENABLE_LIVE_TRACKING` | `1` | Run Module 1 `AssetTracker` on `/video/stream` (`0` disables YOLO) |
| `YOLO_MODEL_PATH` | `yolo11s.pt` | YOLO weights file (auto-downloaded on first run) |
| `TRACKER_CFG` | `bytetrack.yaml` | Tracker config (`bytetrack.yaml` or `botsort.yaml`) |
| `YOLO_CONF_THRESHOLD` | `0.35` | Detection confidence threshold |
| `TARGET_CLASSES` | `laptop,chair,person,book` | Comma-separated class filter (empty string = all classes) |
| `WEBCAM_INDEX` | `0` | Default webcam index |
| `ALLOWED_VIDEO_DIR` | `data/raw_videos` | Allowed directory for `mode="video"` files |
| `ASSET_DB_PATH` | `data/outputs/tracking_state.db` | SQLite persistence path (empty string = in-memory only) |
| `ASSET_MISSING_TIMEOUT_SEC` | `5.0` | Seconds before an unseen asset becomes `missing` |
| `ASSET_EVICT_TIMEOUT_SEC` | `300.0` | Seconds before a stale missing asset is evicted |
| `MAX_RECENT_ALERTS` | `200` | Maximum alerts retained |

## Run Tests

- **Linux / macOS:** `.venv/bin/python -m pytest tests/`
- **Windows:** `.venv\Scripts\python.exe -m pytest tests/`
