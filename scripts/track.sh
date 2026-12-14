#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_DIR="$(cd "$SCRIPT_DIR/.." && pwd)"

if [ -x "$PROJECT_DIR/.venv/bin/python" ]; then
    PYTHON_BIN="$PROJECT_DIR/.venv/bin/python"
elif [ -n "${VIRTUAL_ENV:-}" ] && [ -x "$VIRTUAL_ENV/bin/python" ]; then
    PYTHON_BIN="$VIRTUAL_ENV/bin/python"
else
    PYTHON_BIN="python3"
fi

usage() {
    cat <<'USAGE'
Usage:
  ./scripts/track.sh cam [extra tracker args...]
  ./scripts/track.sh vid <path-to-video> [extra tracker args...]

Examples:
  ./scripts/track.sh cam
  ./scripts/track.sh vid data/raw_videos/classroom_test.mp4
  ./scripts/track.sh vid data/raw_videos/classroom_test.mp4 --conf 0.40
USAGE
}

mode="${1:-}"
case "$mode" in
    cam)
        shift
        echo "Running tracker on webcam (source 0)"
        cd "$PROJECT_DIR"
        exec "$PYTHON_BIN" -m tracking.run_tracker --source 0 "$@"
        ;;
    vid)
        shift
        raw_video="${1:-}"
        if [ -z "$raw_video" ]; then
            echo "Error: missing video path."
            echo "Videos in $PROJECT_DIR/data/raw_videos:"
            ls -1 "$PROJECT_DIR/data/raw_videos" 2>/dev/null || echo "  (none found)"
            echo ""
            usage
            exit 1
        fi
        shift

        resolved_video="$raw_video"
        if [[ "$raw_video" != /* ]] && [ ! -f "$raw_video" ] && [ -f "$PROJECT_DIR/$raw_video" ]; then
            resolved_video="$PROJECT_DIR/$raw_video"
        fi

        if [ ! -f "$resolved_video" ]; then
            echo "File not found: $raw_video"
            exit 1
        fi

        echo "Running tracker on: $resolved_video"
        cd "$PROJECT_DIR"
        exec "$PYTHON_BIN" -m tracking.run_tracker --source "$resolved_video" "$@"
        ;;
    ""|-h|--help)
        usage
        exit 0
        ;;
    *)
        echo "Unknown subcommand: $mode"
        usage
        exit 1
        ;;
esac
