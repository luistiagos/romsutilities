#!/usr/bin/env python3
"""
Quick validation script for HFSPlay CSV upload

Checks:
1. CSV file exists and is readable
2. CSV format is valid
3. Required columns present
4. Row count and basic statistics
"""

import sys
import csv
from pathlib import Path
from datetime import datetime


def log_msg(msg: str, level: str = "INFO"):
    """Print timestamped log message."""
    ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    print(f"[{ts}] [{level:7}] {msg}")


def validate_csv(csv_file: Path) -> dict:
    """Validate CSV file before upload."""
    result = {
        "valid": False,
        "errors": [],
        "warnings": [],
        "stats": {},
    }

    # Check file exists
    if not csv_file.exists():
        result["errors"].append(f"File not found: {csv_file}")
        return result

    file_size = csv_file.stat().st_size
    if file_size == 0:
        result["errors"].append("CSV file is empty")
        return result

    result["stats"]["file_size"] = file_size
    log_msg(f"CSV file: {csv_file.name} ({file_size:,} bytes)")

    # Try to read CSV
    try:
        with csv_file.open("r", encoding="utf-8") as f:
            # Try auto-detection of delimiter
            sample = f.read(2048)
            f.seek(0)
            
            delimiter = ","
            try:
                dialect = csv.Sniffer().sniff(sample, delimiters=",;|\t")
                delimiter = dialect.delimiter
            except Exception:
                pass
            
            f.seek(0)
            reader = csv.DictReader(f, delimiter=delimiter)

            if not reader.fieldnames:
                result["errors"].append("CSV has no headers")
                return result

            result["stats"]["delimiter"] = delimiter
            result["stats"]["columns"] = list(reader.fieldnames)

            # Check required columns
            if "mnemonico" not in reader.fieldnames:
                result["errors"].append("Missing required column: mnemonico")
            if "path" not in reader.fieldnames:
                result["errors"].append("Missing required column: path")

            # Count rows and check for issues
            row_count = 0
            empty_mnemonico = 0
            empty_path = 0
            missing_info = 0
            
            info_columns = {
                "name", "genre", "players", "publisher", "developer",
                "image_url", "video_url", "marquee_url", "thumbnail_url",
                "manual_url", "cover2d_url", "cover2d", "cover3d_url", "cover3d",
                "releasedate", "description",
            }

            for row in reader:
                row_count += 1
                
                mnemonico = (row.get("mnemonico") or "").strip()
                path = (row.get("path") or "").strip()

                if not mnemonico:
                    empty_mnemonico += 1
                if not path:
                    empty_path += 1

                # Check if row has any info data
                has_info = any(
                    (row.get(col) or "").strip() 
                    for col in info_columns 
                    if col in reader.fieldnames
                )
                if not has_info:
                    missing_info += 1

            result["stats"]["total_rows"] = row_count
            result["stats"]["empty_mnemonico"] = empty_mnemonico
            result["stats"]["empty_path"] = empty_path
            result["stats"]["rows_without_info"] = missing_info
            
            # Validation warnings
            if empty_mnemonico > 0:
                result["warnings"].append(f"{empty_mnemonico} rows with empty mnemonico")
            if empty_path > 0:
                result["warnings"].append(f"{empty_path} rows with empty path")
            if missing_info > 0:
                result["warnings"].append(f"{missing_info} rows with no info data (will not update DB)")

            # Success if no errors
            if not result["errors"]:
                result["valid"] = True

    except UnicodeDecodeError:
        result["errors"].append("CSV file encoding error (not UTF-8)")
    except Exception as e:
        result["errors"].append(f"Failed to read CSV: {e}")

    return result


def main():
    csv_file = Path("info_from_hfsplay.csv")
    
    # If not found, try parent directory
    if not csv_file.exists() and Path(__file__).parent != Path.cwd():
        csv_file = Path(__file__).parent / csv_file

    log_msg("=" * 70)
    log_msg("HFSPlay CSV Validation")
    log_msg("=" * 70)

    result = validate_csv(csv_file)

    # Display results
    log_msg("")
    log_msg("FILE STATUS")
    log_msg("-" * 70)
    
    if result["errors"]:
        for error in result["errors"]:
            log_msg(f"✗ {error}", "ERROR")
    else:
        log_msg("✓ File is valid and ready for upload", "SUCCESS")

    if result["warnings"]:
        for warning in result["warnings"]:
            log_msg(f"⚠ {warning}", "WARN")

    if result["stats"]:
        log_msg("")
        log_msg("STATISTICS")
        log_msg("-" * 70)
        for key, value in result["stats"].items():
            if key == "columns":
                cols_display = ", ".join(value[:5])
                if len(value) > 5:
                    cols_display += f", ... ({len(value)} total)"
                log_msg(f"  {key:25} : {cols_display}")
            else:
                log_msg(f"  {key:25} : {value}")

    log_msg("")
    log_msg("=" * 70)
    
    if result["valid"]:
        log_msg("✓ Ready to upload!", "SUCCESS")
        log_msg("")
        log_msg("Next steps:")
        log_msg("  1. Run: ./upload_hfsplay_import.ps1")
        log_msg("     Or:  ./upload_hfsplay_import.sh")
        log_msg("     Or:  python upload_and_monitor_hfsplay_import.py")
        log_msg("")
        log_msg("  2. Monitor the upload and import progress")
        log_msg("  3. Check database after completion")
        log_msg("=" * 70)
        return 0
    else:
        log_msg("✗ Validation failed - fix errors before uploading", "ERROR")
        log_msg("=" * 70)
        return 1


if __name__ == "__main__":
    sys.exit(main())
