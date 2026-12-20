# indoor-asset-tracking-yolo

Indoor/classroom asset tracking system combining Ultralytics YOLO + ByteTrack (Module 1) with a FastAPI backend and operator dashboard (Module 4).

## Setup

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

## Module 4: Operator Dashboard & API

### Start the Server

```bash
uvicorn api.app:app --reload --host 0.0.0.0 --port 8000
```

Then open http://localhost:8000 in your browser.

### Optional Environment Variables

| Variable | Default | Description |
| --- | --- | --- |
| `ENABLE_LIVE_TRACKING` | `1` | Run Module 1 `AssetTracker` inside `/video/stream` when `ultralytics` is installed |
| `YOLO_MODEL_PATH` | `yolo11s.pt` | YOLO weights path |
| `TRACKER_CFG` | `bytetrack.yaml` | Tracker config (`bytetrack.yaml` or `botsort.yaml`) |
| `YOLO_CONF_THRESHOLD` | `0.35` | Detection confidence threshold |
| `TARGET_CLASSES` | `laptop,chair,person,book` | Comma-separated class filter |
| `WEBCAM_INDEX` | `0` | Default webcam index |
| `ALLOWED_VIDEO_DIR` | `data/raw_videos` | Directory allowed for `mode="video"` sources |
| `ASSET_DB_PATH` | `data/outputs/tracking_state.db` | SQLite path (set empty string to disable persistence) |
| `ASSET_MISSING_TIMEOUT_SEC` | `5.0` | Seconds before an unseen asset is marked `missing` |
| `ASSET_EVICT_TIMEOUT_SEC` | `300.0` | Seconds before a stale missing asset is evicted |
| `MAX_RECENT_ALERTS` | `200` | Maximum alerts retained in memory/DB |

### Dashboard Controls (Module 4)

- **Webcam / Load Video / Stop Feed**: Switches the `/video/stream` MJPEG feed between a webcam index, a video inside `data/raw_videos/`, or idle.
- **Pause Poll**: Pauses or resumes `/assets` and `/alerts` polling.
- **Room W × L (m)**: Adjusts the floor-plan grid scale for mapped assets (`floor_xy`).
- **Filters**: Filter assets by class (`laptop`, `chair`, `person`, `book`), state (`present`, `missing`), or ID/zone search.
- **Ack / Export CSV / Reset State**: Acknowledge alerts (`POST /alerts/{id}/ack`), export a snapshot (`/export/assets.csv`), or clear tracked state (`DELETE /reset`).

## Replay Sample Tracks

```bash
python3 scripts/replay_frames.py --write-sample
python3 scripts/replay_frames.py --input data/outputs/sample_tracks.jsonl
```

## Run Tests

```bash
pytest tests/
```
