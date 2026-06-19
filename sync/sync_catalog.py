#!/usr/bin/env python3
"""
sync_catalog.py - Synchronizes catalog_manifest.txt with the roms server.

Usage:
    python sync_catalog.py [--dry-run]

Steps:
    1. Read catalog_manifest.txt and extract all mnemonics
    2. Map local mnemonics -> server mnemonics via mnemonico_map.json
    3. Fetch all ROMs from server (source_id=1) in batches
    4. Save server response to romsserver.csv
    5. Compare keys (mnemonico/filename):
       - In server but not catalog  -> add to catalog_manifest_sync.txt
       - In catalog but not server  -> remove (omit from catalog_manifest_sync.txt)
       - In both                    -> keep original line
       - Unmapped mnemonic          -> keep unchanged (can't compare)
    6. Write catalog_manifest_sync.txt (original catalog_manifest.txt untouched)

Summary printed at end: +N added / -N removed / =N unchanged
"""

import argparse
import csv
import json
import os
import sys
from pathlib import Path
from typing import Dict, List, Set, Tuple

import requests
from dotenv import load_dotenv

# ---------------------------------------------------------------------------
# Paths
# ---------------------------------------------------------------------------
SCRIPT_DIR = Path(__file__).parent
FETCHIMAGERS_DIR = SCRIPT_DIR.parent

CATALOG_MANIFEST = SCRIPT_DIR / "catalog_manifest.txt"
MNEMONICO_MAP    = SCRIPT_DIR / "mnemonico_map.json"
OUTPUT_CSV       = SCRIPT_DIR / "romsserver.csv"
OUTPUT_MANIFEST  = SCRIPT_DIR / "catalog_manifest_sync.txt"
ENV_FILE         = FETCHIMAGERS_DIR / ".env"

SOURCE_ID       = 1
BATCH_SIZE      = 5
REQUEST_TIMEOUT = 300


# ---------------------------------------------------------------------------
# Config / map loading
# ---------------------------------------------------------------------------

def load_server_url() -> str:
    load_dotenv(ENV_FILE, override=True)
    return os.getenv("ROMS_SERVER_URL", "https://emuladores.pythonanywhere.com")


def load_maps() -> Tuple[Dict[str, str], Dict[str, str]]:
    """Returns (local_to_server, server_to_local)."""
    with open(MNEMONICO_MAP, "r", encoding="utf-8") as f:
        local_to_server: Dict[str, str] = json.load(f)
    server_to_local = {v: k for k, v in local_to_server.items()}
    return local_to_server, server_to_local


# ---------------------------------------------------------------------------
# Catalog parsing
# ---------------------------------------------------------------------------

def parse_catalog(path: Path) -> Tuple[Dict[str, str], Set[str]]:
    """
    Parse catalog_manifest.txt lines (format: mnemonico/filename|title|url|flag).
    Returns:
        entries : {key -> original_line}  where key = "mnemonico/filename"
        keys    : set of all keys
    """
    entries: Dict[str, str] = {}
    duplicates: List[str] = []

    with open(path, "r", encoding="utf-8", errors="ignore") as f:
        for raw in f:
            line = raw.rstrip("\n")
            if not line.strip():
                continue
            key = line.split("|")[0]
            if key in entries:
                duplicates.append(key)
            entries[key] = line

    if duplicates:
        print(f"  Warning: {len(duplicates)} duplicate keys in catalog (last line kept)")

    return entries, set(entries.keys())


# ---------------------------------------------------------------------------
# Server fetch
# ---------------------------------------------------------------------------

def fetch_server_data(server_url: str, server_mnemonics: List[str]) -> Dict[str, List]:
    """POST to /api/roms/fetch_roms_data in batches. Returns merged dict."""
    endpoint = f"{server_url}/api/roms/fetch_roms_data"
    all_data: Dict[str, List] = {}

    total_batches = (len(server_mnemonics) + BATCH_SIZE - 1) // BATCH_SIZE

    for i in range(0, len(server_mnemonics), BATCH_SIZE):
        batch = server_mnemonics[i : i + BATCH_SIZE]
        batch_num = i // BATCH_SIZE + 1
        print(f"  Batch {batch_num}/{total_batches}: {batch}")

        payload = {
            "mnemonicos": [
                {"name": m, "source_id": SOURCE_ID, "infos": ["name", "image_url"]}
                for m in batch
            ],
            "check_links": False,
        }

        resp = requests.post(endpoint, json=payload, timeout=REQUEST_TIMEOUT)
        resp.raise_for_status()
        data: Dict = resp.json()

        for m in batch:
            count = len(data.get(m, []))
            print(f"    {m}: {count} ROMs")

        all_data.update(data)

    return all_data


# ---------------------------------------------------------------------------
# CSV export
# ---------------------------------------------------------------------------

def save_csv(
    server_data: Dict[str, List],
    server_to_local: Dict[str, str],
    output_path: Path,
) -> None:
    fieldnames = [
        "mnemonic_local", "mnemonic_server",
        "path", "link", "size", "format", "name", "image_url",
    ]
    rows = []

    for server_mnemonic, roms in server_data.items():
        local_mnemonic = server_to_local.get(server_mnemonic, server_mnemonic)
        for rom in roms:
            rows.append({
                "mnemonic_local":  local_mnemonic,
                "mnemonic_server": server_mnemonic,
                "path":      rom.get("path", ""),
                "link":      rom.get("link", ""),
                "size":      rom.get("size", ""),
                "format":    rom.get("format", ""),
                "name":      rom.get("name", ""),
                "image_url": rom.get("image_url", ""),
            })

    with open(output_path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)

    print(f"  Saved {len(rows)} rows -> {output_path}")


# ---------------------------------------------------------------------------
# Server set building
# ---------------------------------------------------------------------------

def build_server_entries(
    server_data: Dict[str, List],
    server_to_local: Dict[str, str],
) -> Dict[str, Dict]:
    """Returns {local_mnemonic/path: {name, image_url}} for all server ROMs."""
    entries: Dict[str, Dict] = {}

    for server_mnemonic, roms in server_data.items():
        local_mnemonic = server_to_local.get(server_mnemonic)
        if not local_mnemonic:
            print(f"  Warning: server mnemonic '{server_mnemonic}' has no local mapping, skipped")
            continue
        for rom in roms:
            path = rom.get("path", "").strip()
            if not path:
                continue
            key = f"{local_mnemonic}/{path}"
            entries[key] = {
                "name":      rom.get("name", "") or "",
                "image_url": rom.get("image_url", "") or "",
            }

    return entries


# ---------------------------------------------------------------------------
# Sync logic
# ---------------------------------------------------------------------------

def sync(
    catalog_entries:   Dict[str, str],
    catalog_keys:      Set[str],
    server_entries:    Dict[str, Dict],
    mapped_mnemonics:  Set[str],
    dry_run:           bool,
    output_path:       Path,
) -> None:
    server_keys = set(server_entries.keys())

    # Split catalog into mapped (comparable) vs unmapped (keep as-is)
    catalog_mapped   = {k for k in catalog_keys if k.split("/")[0] in mapped_mnemonics}
    catalog_unmapped = catalog_keys - catalog_mapped

    to_add    = server_keys - catalog_mapped
    to_remove = catalog_mapped - server_keys
    to_keep   = catalog_mapped & server_keys

    print(f"\n{'[DRY RUN] ' if dry_run else ''}Sync results:")
    print(f"  Catalog mapped entries  : {len(catalog_mapped)}")
    print(f"  Catalog unmapped (kept) : {len(catalog_unmapped)}")
    print(f"  Server entries          : {len(server_keys)}")
    print(f"  + Add    : {len(to_add)}")
    print(f"  - Remove : {len(to_remove)}")
    print(f"  = Keep   : {len(to_keep)}")

    if dry_run:
        if to_add:
            sample_add = sorted(to_add)[:10]
            print(f"\n  Sample additions ({len(to_add)} total, showing first {len(sample_add)}):")
            for k in sample_add:
                print(f"    + {k}")
        if to_remove:
            sample_rm = sorted(to_remove)[:10]
            print(f"\n  Sample removals ({len(to_remove)} total, showing first {len(sample_rm)}):")
            for k in sample_rm:
                print(f"    - {k}")
        print("\n[DRY RUN] No files written.")
        return

    # Build output lines
    output_lines: List[str] = []

    # Kept mapped entries (preserve exact original line)
    for key in to_keep:
        output_lines.append(catalog_entries[key])

    # Unmapped entries (preserve exact original line)
    for key in catalog_unmapped:
        output_lines.append(catalog_entries[key])

    # New entries from server
    for key in to_add:
        info = server_entries[key]
        name      = info.get("name", "")
        image_url = info.get("image_url", "")
        output_lines.append(f"{key}|{name}|{image_url}|0")

    # Sort alphabetically by key (consistent, deterministic output)
    output_lines.sort()

    with open(output_path, "w", encoding="utf-8", newline="\n") as f:
        for line in output_lines:
            f.write(line + "\n")

    print(f"\n  Written {len(output_lines)} entries -> {output_path}")


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main() -> None:
    parser = argparse.ArgumentParser(
        description="Sync catalog_manifest.txt with the roms server"
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Show what would change without writing any files",
    )
    args = parser.parse_args()

    print("=" * 50)
    print("Catalog Sync")
    print("=" * 50)

    # 1. Config
    server_url = load_server_url()
    print(f"\nServer  : {server_url}")
    print(f"Catalog : {CATALOG_MANIFEST}")

    # 2. Maps
    local_to_server, server_to_local = load_maps()
    print(f"Map     : {len(local_to_server)} mnemonics loaded")

    # 3. Parse catalog
    print("\n[1/4] Parsing catalog...")
    catalog_entries, catalog_keys = parse_catalog(CATALOG_MANIFEST)
    print(f"  {len(catalog_keys)} entries found")

    # 4. Determine mnemonics to fetch
    catalog_mnemonics = {k.split("/")[0] for k in catalog_keys}
    mapped_mnemonics  = catalog_mnemonics & set(local_to_server.keys())
    unmapped          = catalog_mnemonics - mapped_mnemonics

    if unmapped:
        print(f"  Unmapped mnemonics (kept as-is): {sorted(unmapped)}")

    server_mnemonics = sorted(local_to_server[m] for m in mapped_mnemonics)
    print(f"  Fetching {len(server_mnemonics)} mnemonics: {server_mnemonics}")

    # 5. Fetch
    print(f"\n[2/4] Fetching from server...")
    server_data = fetch_server_data(server_url, server_mnemonics)
    total_server = sum(len(v) for v in server_data.values())
    print(f"  Total ROMs received: {total_server}")

    # 6. Save CSV
    print(f"\n[3/4] Saving romsserver.csv...")
    save_csv(server_data, server_to_local, OUTPUT_CSV)

    # 7. Build server entries dict
    server_entries = build_server_entries(server_data, server_to_local)

    # 8. Sync
    print(f"\n[4/4] Syncing...")
    sync(
        catalog_entries  = catalog_entries,
        catalog_keys     = catalog_keys,
        server_entries   = server_entries,
        mapped_mnemonics = mapped_mnemonics,
        dry_run          = args.dry_run,
        output_path      = OUTPUT_MANIFEST,
    )

    print("\nDone.")


if __name__ == "__main__":
    main()
