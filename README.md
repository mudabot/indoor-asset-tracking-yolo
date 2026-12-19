# indoor-asset-tracking-yolo
## Module 4: Operator Dashboard & API

### Start the Server
```bash
/home/muda/.venv/bin/uvicorn api.app:app --reload --host 0.0.0.0 --port 8000
cd /home/muda/Projects/indoor-asset-tracking-yolo

cat << 'EOF' >> README.md

## Dashboard Controls (Module 4)
- **Webcam / Load Video / Stop Feed**: Switches the `/video/stream` MJPEG feed between webcam (`0`), a local video file, or idle.
- **Pause Poll**: Pauses or resumes `/assets` and `/alerts` polling.
- **Room W × L (m)**: Adjusts the floor-plan grid scale for mapped assets (`floor_xy`).
- **Filters**: Filter assets by class (`laptop`, `chair`, `person`, `book`), state (`present`, `missing`), or ID/zone search.
- **Ack / Export CSV / Reset State**: Acknowledge alerts (`POST /alerts/{id}/ack`), export a snapshot (`/export/assets.csv`), or clear in-memory state (`DELETE /reset`).
