<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="ui/assets/vialis-logo-dark.svg" />
    <source media="(prefers-color-scheme: light)" srcset="ui/assets/vialis-logo-light.svg" />
    <img src="ui/assets/vialis-logo-dark.svg" alt="VIALIS Logo" width="320" />
  </picture>
</p>

<h1 align="center">VIALIS</h1>
<p align="center"><strong>Vision-Based Indoor Asset Localization & Intelligent System</strong><br/>Indoor/classroom asset tracking with Ultralytics YOLO + ByteTrack and a FastAPI operator dashboard.</p>

## Status
- **Module 1 (`tracking/`):** YOLO detection + ByteTrack/BoT-SORT tracking with strict class resolution (`resolve_class_ids`), tracker `reset()`, bottom-center `anchor_xy` points, JSONL/API CLI streaming (`--output`, `--api-url`), `--device`/`--imgsz`/`--frame-stride` flags, and unit tests (`tests/test_tracking.py`).
- **Module 4 (`api/`, `ui/`):** FastAPI API (13 endpoints, live `AssetTracker` hook, SQLite persistence, thread-safe state, path validation) and **VIALIS** split HTML/CSS/JS dashboard with reusable vector SVG logo assets (`ui/assets/`).
- **Planned:** Module 2 (`localization/` — floor-plan homography & Calibration tab), Module 3 (`prediction/` — trajectory & dwell-time forecasting).

## Brand Assets (`ui/assets/`)
- `vialis-icon.svg` — Square app icon & browser favicon
- `vialis-logo-light.svg` — Vertical lockup for light backgrounds
- `vialis-logo-dark.svg` — Horizontal lockup for dark backgrounds

## Prerequisites
- **Python 3.10+** (on Windows, check **Add Python to PATH** during install)
- **Git**
- Optional: a webcam, or a sample `.mp4` video placed inside `data/raw_videos/`

## Quick Start (Recommended)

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

Both launchers automatically create `.venv`, install `requirements.txt` once (cached via SHA-256), start FastAPI on `http://127.0.0.1:8000`, and open your default browser.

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

## Module 1 CLI (`tracking/run_tracker.py`)

```bash
# Save tracks as valid JSONL
.venv/bin/python -m tracking.run_tracker --source data/raw_videos/classroom_test.mp4 --output data/outputs/tracks.jsonl

# Stream detections live to Module 4 API
.venv/bin/python -m tracking.run_tracker --source 0 --api-url http://127.0.0.1:8000/frames --imgsz 480 --frame-stride 2
```

## Using a Custom YOLO Model
1. Save your trained weights to `models/weights/best.pt`.
2. Set `YOLO_MODEL_PATH=models/weights/best.pt` (or `--model models/weights/best.pt`).
3. Set `TARGET_CLASSES` to match your model's exact class names (or `TARGET_CLASSES=""` for all classes).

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
