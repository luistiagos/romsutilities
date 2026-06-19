#!/usr/bin/env python3
"""
Upload and Monitor HFSPlay CSV Import

This script:
1. Uploads the generated info_from_hfsplay.csv to the romsrepository server
2. Triggers the async import endpoint
3. Polls job status until completion
4. Displays detailed progress and final statistics
"""

import argparse
import json
import time
import sys
from pathlib import Path
from urllib.parse import urljoin
from datetime import datetime

import requests


def log_msg(msg: str, level: str = "INFO"):
    """Print timestamped log message."""
    ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    print(f"[{ts}] [{level:7}] {msg}")


def upload_and_import(
    csv_file: Path,
    server_url: str,
    dry_run: bool = False,
    limit: int = None,
    timeout: int = 300,
    poll_interval: int = 5,
    max_wait: int = 28800,  # 8 hours
) -> dict:
    """
    Upload CSV and monitor import job.
    
    Args:
        csv_file: Path to CSV file to upload
        server_url: Base server URL (e.g., https://emuladores.pythonanywhere.com)
        dry_run: If True, don't actually update database
        limit: Max rows to process (None = all)
        timeout: Request timeout in seconds
        poll_interval: Seconds between status polls
        max_wait: Max seconds to wait for job completion
    
    Returns:
        Dictionary with final job state and results
    """
    if not csv_file.exists():
        log_msg(f"CSV file not found: {csv_file}", "ERROR")
        return {"error": f"File not found: {csv_file}"}

    file_size = csv_file.stat().st_size
    log_msg(f"CSV file: {csv_file.name} ({file_size:,} bytes)")

    # Step 1: Upload and submit job
    log_msg("Uploading CSV to server...", "INFO")
    endpoint = urljoin(server_url, "/api/medias/import_info_from_hfsplay_csv")
    
    try:
        with csv_file.open("rb") as f:
            files = {"file": f}
            data = {
                "dry_run": "true" if dry_run else "false",
                "async": "true",  # Always async for large batches
            }
            if limit:
                data["limit"] = str(limit)

            response = requests.post(
                endpoint,
                files=files,
                data=data,
                timeout=timeout,
            )
    except requests.RequestException as e:
        log_msg(f"Upload failed: {e}", "ERROR")
        return {"error": str(e)}

    log_msg(f"Upload response: {response.status_code}", "INFO")

    if response.status_code not in (200, 202):
        try:
            error_data = response.json()
            error_msg = error_data.get("error", response.text)
        except Exception:
            error_msg = response.text
        log_msg(f"Server error: {error_msg}", "ERROR")
        return {"error": error_msg, "status_code": response.status_code}

    try:
        submit_data = response.json()
    except Exception as e:
        log_msg(f"Failed to parse response: {e}", "ERROR")
        return {"error": f"Invalid response: {e}"}

    # Sync mode completed immediately
    if response.status_code == 200:
        log_msg("Import completed (sync mode)", "INFO")
        result = submit_data.get("result", submit_data)
        log_msg(json.dumps(result, indent=2), "RESULT")
        return result

    # Async mode - get job info
    job_id = submit_data.get("job_id")
    status_url_rel = submit_data.get("status_url")
    
    if not job_id:
        log_msg("No job_id in response", "ERROR")
        return {"error": "No job_id returned", "response": submit_data}

    status_url = urljoin(server_url, status_url_rel)
    log_msg(f"Job submitted: {job_id}", "INFO")
    log_msg(f"Status URL: {status_url}", "INFO")

    # Step 2: Poll job status until completion
    log_msg("Monitoring job progress...", "INFO")
    start_time = time.time()
    last_status = None
    last_result = None

    while True:
        elapsed = time.time() - start_time

        if elapsed > max_wait:
            log_msg(f"Job timeout after {max_wait}s", "ERROR")
            return {
                "error": f"Job timeout after {max_wait}s",
                "job_id": job_id,
                "last_status": last_status,
            }

        try:
            response = requests.get(status_url, timeout=timeout)
        except requests.RequestException as e:
            log_msg(f"Status check failed: {e}", "WARN")
            time.sleep(poll_interval)
            continue

        if response.status_code == 404:
            log_msg("Job not found, retrying...", "WARN")
            time.sleep(poll_interval)
            continue

        if response.status_code != 200:
            log_msg(f"Status check error: {response.status_code}", "WARN")
            time.sleep(poll_interval)
            continue

        try:
            state = response.json()
        except Exception as e:
            log_msg(f"Failed to parse status: {e}", "WARN")
            time.sleep(poll_interval)
            continue

        status = state.get("status", "").strip().lower()
        
        # Log status changes
        if status != last_status:
            log_msg(f"Job status: {status}", "INFO")
            last_status = status

        # Display progress for running jobs
        if status == "running":
            started = state.get("started_at")
            if started:
                log_msg(f"  Running since {started}", "PROG")

        # Job completed successfully
        if status == "completed":
            result = state.get("result", {})
            last_result = result
            log_msg("✓ Job completed successfully", "SUCCESS")
            
            # Display results
            if isinstance(result, dict):
                log_msg("=" * 70, "RESULT")
                log_msg("IMPORT SUMMARY", "RESULT")
                log_msg("=" * 70, "RESULT")
                for key, value in result.items():
                    if key != "dry_run":
                        log_msg(f"  {key:25} : {value}", "RESULT")
                log_msg("=" * 70, "RESULT")
            
            return result

        # Job failed
        if status == "failed":
            error = state.get("error", "Unknown error")
            log_msg(f"✗ Job failed: {error}", "ERROR")
            return {
                "error": error,
                "job_id": job_id,
                "status": status,
            }

        # Job still running - wait before next poll
        remaining = max_wait - elapsed
        log_msg(f"Waiting {poll_interval}s (timeout in {remaining:.0f}s)...", "PROG")
        time.sleep(poll_interval)


def main():
    parser = argparse.ArgumentParser(
        description="Upload and monitor HFSPlay CSV import on romsrepository server"
    )
    parser.add_argument(
        "csv_file",
        nargs="?",
        default="info_from_hfsplay.csv",
        help="Path to CSV file (default: info_from_hfsplay.csv)",
    )
    parser.add_argument(
        "--server",
        default="https://emuladores.pythonanywhere.com",
        help="Server URL (default: https://emuladores.pythonanywhere.com)",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Don't actually update database",
    )
    parser.add_argument(
        "--limit",
        type=int,
        help="Max rows to process",
    )
    parser.add_argument(
        "--poll-interval",
        type=int,
        default=5,
        help="Seconds between status polls (default: 5)",
    )
    parser.add_argument(
        "--max-wait",
        type=int,
        default=28800,
        help="Max seconds to wait for completion (default: 28800 = 8 hours)",
    )
    parser.add_argument(
        "--timeout",
        type=int,
        default=300,
        help="Request timeout in seconds (default: 300)",
    )

    args = parser.parse_args()

    csv_path = Path(args.csv_file)
    
    # If relative path, try to find it in current dir first
    if not csv_path.is_absolute() and not csv_path.exists():
        alt_path = Path(__file__).parent / csv_path
        if alt_path.exists():
            csv_path = alt_path

    log_msg("=" * 70, "INFO")
    log_msg("HFSPlay CSV Upload & Import Monitor", "INFO")
    log_msg("=" * 70, "INFO")
    log_msg(f"Server    : {args.server}", "INFO")
    log_msg(f"CSV file  : {csv_path}", "INFO")
    log_msg(f"Dry run   : {args.dry_run}", "INFO")
    log_msg(f"Limit     : {args.limit or 'All rows'}", "INFO")
    log_msg("=" * 70, "INFO")

    result = upload_and_import(
        csv_path,
        args.server,
        dry_run=args.dry_run,
        limit=args.limit,
        timeout=args.timeout,
        poll_interval=args.poll_interval,
        max_wait=args.max_wait,
    )

    # Check for errors
    if "error" in result:
        log_msg(f"Failed: {result['error']}", "ERROR")
        return 1

    # Success
    log_msg("=" * 70, "INFO")
    log_msg("Upload and monitoring completed successfully!", "SUCCESS")
    log_msg("=" * 70, "INFO")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        log_msg("\nInterrupted by user", "WARN")
        sys.exit(130)
    except Exception as e:
        log_msg(f"Unexpected error: {e}", "ERROR")
        import traceback
        traceback.print_exc()
        sys.exit(1)
