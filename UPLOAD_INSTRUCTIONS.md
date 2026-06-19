# HFSPlay CSV Upload & Import Monitor

This directory contains scripts to upload the generated `info_from_hfsplay.csv` file to the romsrepository server and monitor the async import job.

## Files

- **`upload_and_monitor_hfsplay_import.py`** - Main Python script (no dependencies beyond `requests`)
- **`upload_hfsplay_import.ps1`** - PowerShell wrapper (Windows)
- **`upload_hfsplay_import.sh`** - Bash wrapper (Linux/macOS)
- **`README.md`** - This file

## Quick Start

### Windows (PowerShell)

```powershell
# Full import (will take several hours for 8000+ items)
.\upload_hfsplay_import.ps1

# Test with first 100 items
.\upload_hfsplay_import.ps1 -DryRun -Limit 100

# Custom server
.\upload_hfsplay_import.ps1 -Server "http://localhost:5000"
```

### Linux / macOS (Bash)

```bash
# Full import
./upload_hfsplay_import.sh

# Test with first 100 items
./upload_hfsplay_import.sh --dry-run --limit 100

# Custom server
./upload_hfsplay_import.sh --server "http://localhost:5000"
```

### Direct Python

```bash
python upload_and_monitor_hfsplay_import.py info_from_hfsplay.csv

# Test mode
python upload_and_monitor_hfsplay_import.py info_from_hfsplay.csv --dry-run --limit 100

# Custom server and polling
python upload_and_monitor_hfsplay_import.py info_from_hfsplay.csv \
  --server https://emuladores.pythonanywhere.com \
  --poll-interval 10 \
  --max-wait 3600
```

## What It Does

1. **Uploads CSV** to `/api/medias/import_info_from_hfsplay_csv` endpoint
2. **Monitors job** with polling (every 5 seconds by default)
3. **Displays progress** and status changes
4. **Shows summary** when complete (total processed, updated, created, errors)

## Options

### PowerShell

```powershell
-CsvFile <path>        CSV file path (default: info_from_hfsplay.csv)
-Server <url>          Server URL (default: https://emuladores.pythonanywhere.com)
-DryRun                Don't update database (dry run mode)
-Limit <n>             Max rows to process
-PollInterval <n>      Seconds between status checks (default: 5)
-MaxWait <n>           Max seconds to wait for job (default: 28800 = 8 hours)
```

### Bash

```bash
--csv FILE              CSV file path
--server URL            Server URL
--dry-run               Don't update database
--limit N               Max rows to process
--poll-interval N       Seconds between checks
--max-wait N            Max seconds to wait
```

### Python

```bash
upload_and_monitor_hfsplay_import.py <csv_file> [OPTIONS]

positional arguments:
  csv_file              CSV file path (default: info_from_hfsplay.csv)

optional arguments:
  --server URL          Server URL
  --dry-run             Don't update database
  --limit N             Max rows to process
  --poll-interval N     Seconds between checks
  --max-wait N          Max seconds to wait
  --timeout N           Request timeout
```

## Example Output

```
[2026-04-26 15:45:23] [INFO  ] ======================================================================
[2026-04-26 15:45:23] [INFO  ] HFSPlay CSV Upload & Import Monitor
[2026-04-26 15:45:23] [INFO  ] ======================================================================
[2026-04-26 15:45:23] [INFO  ] Server    : https://emuladores.pythonanywhere.com
[2026-04-26 15:45:23] [INFO  ] CSV file  : e:\fetchimagers\info_from_hfsplay.csv
[2026-04-26 15:45:23] [INFO  ] Dry run   : False
[2026-04-26 15:45:23] [INFO  ] Limit     : All rows
[2026-04-26 15:45:23] [INFO  ] ======================================================================
[2026-04-26 15:45:23] [INFO  ] CSV file: info_from_hfsplay.csv (1182236 bytes)
[2026-04-26 15:45:23] [INFO  ] Uploading CSV to server...
[2026-04-26 15:45:25] [INFO  ] Upload response: 202
[2026-04-26 15:45:25] [INFO  ] Job submitted: 550e8400-e29b-41d4-a716-446655440000
[2026-04-26 15:45:25] [INFO  ] Status URL: https://emuladores.pythonanywhere.com/api/medias/import_info_from_hfsplay_csv/status/550e8400-e29b-41d4-a716-446655440000
[2026-04-26 15:45:25] [INFO  ] Monitoring job progress...
[2026-04-26 15:45:25] [INFO  ] Job status: queued
[2026-04-26 15:45:30] [INFO  ] Job status: running
[2026-04-26 15:45:30] [PROG  ]   Running since 2026-04-26T15:45:27Z
[2026-04-26 15:45:35] [PROG  ] Waiting 5s (timeout in 28765s)...
[2026-04-26 15:45:40] [PROG  ]   Running since 2026-04-26T15:45:27Z
...
[2026-04-26 17:45:45] [SUCCESS] ✓ Job completed successfully
[2026-04-26 17:45:45] [RESULT ] ======================================================================
[2026-04-26 17:45:45] [RESULT ] IMPORT SUMMARY
[2026-04-26 17:45:45] [RESULT ] ======================================================================
[2026-04-26 17:45:45] [RESULT ]   total_csv_items        : 8334
[2026-04-26 17:45:45] [RESULT ]   processed              : 8334
[2026-04-26 17:45:45] [RESULT ]   roms_not_found         : 0
[2026-04-26 17:45:45] [RESULT ]   info_created           : 2150
[2026-04-26 17:45:45] [RESULT ]   info_updated           : 6100
[2026-04-26 17:45:45] [RESULT ]   fields_updated         : 45000
[2026-04-26 17:45:45] [RESULT ]   no_updates_needed      : 84
[2026-04-26 17:45:45] [RESULT ]   errors                 : 0
[2026-04-26 17:45:45] [RESULT ] ======================================================================
[2026-04-26 17:45:45] [INFO  ] ======================================================================
[2026-04-26 17:45:45] [INFO  ] Upload and monitoring completed successfully!
[2026-04-26 17:45:45] [INFO  ] ======================================================================
```

## Common Use Cases

### 1. Full Production Import

```powershell
# Recommended: async mode monitors itself
.\upload_hfsplay_import.ps1
```

This will:
- Upload the entire CSV file
- Automatically poll the server every 5 seconds
- Display progress and completion status
- Take 3-4 hours for ~8000 items

### 2. Test Before Production

```powershell
# Test with first 10 items (no database changes)
.\upload_hfsplay_import.ps1 -DryRun -Limit 10

# Test with 100 items on local server
.\upload_hfsplay_import.ps1 -Limit 100 -Server "http://localhost:5000"
```

### 3. Faster Polling (Unstable Network)

```powershell
# Poll every 30 seconds instead of 5
.\upload_hfsplay_import.ps1 -PollInterval 30

# Give up after 2 hours instead of 8
.\upload_hfsplay_import.ps1 -MaxWait 7200
```

### 4. Multiple Batch Imports

```powershell
# Split into 2000-row chunks to avoid timeouts
for ($i=1; $i -le 4; $i++) {
    $offset = (($i - 1) * 2000) + 1
    .\upload_hfsplay_import.ps1 -Limit 2000
    Start-Sleep -Seconds 120  # Wait 2 minutes between batches
}
```

## Requirements

- **Python 3.7+** (for requests module)
- **requests** library (install via `pip install requests`)
- **Network access** to romsrepository server
- **CSV file** from `build_info_csv_from_missing_media_hfsplay.py`

## Troubleshooting

### "CSV file not found"
```
Make sure info_from_hfsplay.csv exists in the fetchimagers directory
Check path: e:\fetchimagers\info_from_hfsplay.csv
```

### "Virtual environment not found"
```powershell
# Create venv if needed
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install requests
```

### "Server error 429" (Too Many Jobs)
```
Another import job is already running on the server
Wait for it to complete, then try again
Check: GET /api/medias/import_info_from_hfsplay_csv/status
```

### "Job timeout"
```
Increase --max-wait if import taking longer than 8 hours
Check server logs at https://emuladores.pythonanywhere.com/admin
Verify network connection is stable
```

### Connection Errors

```
If polling fails intermittently, increase --poll-interval:
  ./upload_hfsplay_import.ps1 -PollInterval 15

For persistent network issues, use direct curl:
  curl -X POST https://emuladores.pythonanywhere.com/api/medias/import_info_from_hfsplay_csv \
    -F "file=@info_from_hfsplay.csv" \
    -F "async=true"
```

## Performance Notes

- **Upload**: 1-5 seconds (depends on network)
- **Processing**: ~0.3-0.5 seconds per ROM (includes DB lookups)
- **Total Time**: ~3-4 hours for 8000+ items
- **DB Load**: 1 concurrent job (limited by FILL_MISSING_MAX_JOBS=1)
- **Network**: 1 connection per polling cycle

## Logs

All output is timestamped and includes log level:
- `[INFO]` - Normal operation messages
- `[PROG]` - Progress updates during job
- `[SUCCESS]` - Operation succeeded
- `[WARN]` - Warning conditions
- `[ERROR]` - Error conditions
- `[RESULT]` - Final results summary

## Integration with Larger Workflows

The scripts return proper exit codes:
- `0` - Success
- `1` - Error (CSV not found, upload failed, job failed)
- `130` - Interrupted by user (Ctrl+C)

Use in shell scripts or automation:
```bash
if ./upload_hfsplay_import.sh; then
    echo "Import completed successfully"
    # Run verification queries
    curl https://emuladores.pythonanywhere.com/api/catalog/stats
else
    echo "Import failed"
    exit 1
fi
```

## Server API Reference

See `HFSPLAY_IMPORT_ENDPOINT.md` in the romsrepository for full API documentation.

**Endpoints:**
- `POST /api/medias/import_info_from_hfsplay_csv` - Submit import job
- `GET /api/medias/import_info_from_hfsplay_csv/status/<job_id>` - Get job status
- `GET /api/medias/import_info_from_hfsplay_csv/status` - List recent jobs
