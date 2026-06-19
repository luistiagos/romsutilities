#!/bin/bash
#
# Upload HFSPlay CSV to romsrepository and monitor import progress
#
# Usage:
#   ./upload_hfsplay_import.sh [--csv FILE] [--server URL] [--dry-run] [--limit N]
#
# Examples:
#   ./upload_hfsplay_import.sh
#   # Uploads info_from_hfsplay.csv and monitors
#
#   ./upload_hfsplay_import.sh --dry-run --limit 100
#   # Test import with first 100 rows
#
#   ./upload_hfsplay_import.sh --poll-interval 10 --max-wait 3600
#   # Custom polling: check every 10 seconds, timeout after 1 hour

set -e

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
CSV_FILE="${1:-info_from_hfsplay.csv}"
SERVER="https://emuladores.pythonanywhere.com"
DRY_RUN=""
LIMIT=""
POLL_INTERVAL="5"
MAX_WAIT="28800"

# Parse arguments
while [[ $# -gt 0 ]]; do
    case "$1" in
        --csv)
            CSV_FILE="$2"
            shift 2
            ;;
        --server)
            SERVER="$2"
            shift 2
            ;;
        --dry-run)
            DRY_RUN="--dry-run"
            shift
            ;;
        --limit)
            LIMIT="--limit $2"
            shift 2
            ;;
        --poll-interval)
            POLL_INTERVAL="$2"
            shift 2
            ;;
        --max-wait)
            MAX_WAIT="$2"
            shift 2
            ;;
        *)
            echo "Unknown option: $1"
            exit 1
            ;;
    esac
done

# Check if venv exists
VENV_PATH="$SCRIPT_DIR/.venv"
if [ ! -f "$VENV_PATH/bin/activate" ]; then
    echo "[ERROR] Virtual environment not found at $VENV_PATH"
    echo "Please ensure .venv is set up in $SCRIPT_DIR"
    exit 1
fi

echo "[INFO] Activating virtual environment..."
source "$VENV_PATH/bin/activate"

echo "[INFO] Running upload and monitor script..."
echo ""

SCRIPT_PATH="$SCRIPT_DIR/upload_and_monitor_hfsplay_import.py"
python "$SCRIPT_PATH" "$CSV_FILE" \
    --server "$SERVER" \
    --poll-interval "$POLL_INTERVAL" \
    --max-wait "$MAX_WAIT" \
    $DRY_RUN $LIMIT

exit $?
