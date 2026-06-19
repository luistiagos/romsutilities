import csv
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import tempfile
from pathlib import Path

ARCHIVE_BASE = "https://archive.org"
API_BASE = "https://emuladores.pythonanywhere.com"
CONSOLE_ID = 83702
SOURCE_ID = 3
IDENTIFIER = "sega-dreamcast-redump-collection"

def api_get(url: str) -> dict:
    req = urllib.request.Request(url, headers={"User-Agent": "ScrapeDreamcast/1.0"})
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.loads(resp.read().decode())

def fmt_size(size_bytes: int) -> str:
    if not size_bytes:
        return ""
    mb = size_bytes / (1024 * 1024)
    return f"{mb:.0f} MB"

def scrape_archive_org(identifier: str) -> tuple[list[dict], int]:
    meta_url = f"{ARCHIVE_BASE}/metadata/{identifier}"
    print(f"Buscando metadados: {meta_url}")
    data = api_get(meta_url)

    files = data.get("files", [])
    rom_exts = {".chd", ".gdi", ".cue", ".bin", ".iso", ".cdi", ".m3u"}
    matched = [f for f in files if Path(f.get("name", "")).suffix.lower() in rom_exts]

    print(f"Total de arquivos no item: {len(files)}, ROMs: {len(matched)}")

    base_dl = f"{ARCHIVE_BASE}/download/{identifier}"
    result = []
    total_bytes = 0
    for f in matched:
        name = f["name"]
        path_name = name
        link = f"{base_dl}/{urllib.parse.quote(name, safe='/')}"
        size_bytes = int(f.get("size", 0) or 0)
        total_bytes += size_bytes
        size_str = fmt_size(size_bytes)
        result.append({"path": path_name, "name": path_name, "link": link, "size": size_str})
    return result, total_bytes

def write_csv(rows: list[dict], path: str) -> None:
    with open(path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=["path", "name", "link", "size"])
        writer.writeheader()
        writer.writerows(rows)

def api_upload_csv(csv_path: str, dry_run: bool = False) -> dict:
    endpoint = f"{API_BASE}/api/roms/import_csv"

    with open(csv_path, "rb") as f:
        csv_bytes = f.read()

    boundary = "----ScrapeDreamcastBoundary"

    def field(n, v):
        return (
            f"--{boundary}\r\n"
            f'Content-Disposition: form-data; name="{n}"\r\n\r\n'
            f"{v}\r\n"
        ).encode()

    parts = [
        field("console_id", str(CONSOLE_ID)),
        field("source_id", str(SOURCE_ID)),
        field("separator", ","),
    ]
    if dry_run:
        parts.append(field("dry_run", "true"))

    fname = Path(csv_path).name
    parts.append(
        (
            f"--{boundary}\r\n"
            f'Content-Disposition: form-data; name="file"; filename="{fname}"\r\n'
            f"Content-Type: text/csv\r\n\r\n"
        ).encode()
        + csv_bytes
        + b"\r\n"
    )
    parts.append(f"--{boundary}--\r\n".encode())
    body = b"".join(parts)

    req = urllib.request.Request(
        endpoint,
        data=body,
        headers={
            "Content-Type": f"multipart/form-data; boundary={boundary}",
            "User-Agent": "ScrapeDreamcast/1.0",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=300) as resp:
            return json.loads(resp.read().decode())
    except urllib.error.HTTPError as e:
        body_resp = e.read().decode()
        try:
            return json.loads(body_resp)
        except Exception:
            raise RuntimeError(f"HTTP {e.code}: {body_resp[:300]}") from e

def main():
    print(f"{'='*60}")
    print(f"Scraping: {ARCHIVE_BASE}/download/{IDENTIFIER}")
    print(f"Console ID: {CONSOLE_ID}, Source ID: {SOURCE_ID}")
    print(f"{'='*60}\n")

    rows, total_bytes = scrape_archive_org(IDENTIFIER)

    if not rows:
        print("Nenhum arquivo ROM encontrado.")
        sys.exit(0)

    print(f"\n{len(rows)} ROM(s) encontrada(s).")
    print(f"Total estimado: {total_bytes / (1024**3):.1f} GB\n")

    csv_path = os.path.join(tempfile.gettempdir(), f"dreamcast_source{SOURCE_ID}.csv")
    write_csv(rows, csv_path)
    print(f"CSV salvo em: {csv_path}")

    dry_run = "--dry-run" in sys.argv
    print(f"\nEnviando CSV para {API_BASE}/api/roms/import_csv"
          + (" [DRY RUN]" if dry_run else "") + "...")
    print(f"console_id={CONSOLE_ID}, source_id={SOURCE_ID}")
    print(f"Colunas: path, name, link, size")
    print()

    try:
        result = api_upload_csv(csv_path, dry_run=dry_run)
    except RuntimeError as e:
        print(f"ERRO no upload: {e}", file=sys.stderr)
        sys.exit(1)

    print("\nResultado do import:")
    print(json.dumps(result, indent=2, ensure_ascii=False))

    if not dry_run:
        print(f"\nRemovendo CSV temporário...")
        os.remove(csv_path)

    print("\nConcluído.")

if __name__ == "__main__":
    main()
