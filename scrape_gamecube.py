import csv
import json
import os
import re
import sys
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

HF_API_BASE = "https://huggingface.co/api/datasets"
HF_RESOLVE_BASE = "https://huggingface.co/datasets"
API_BASE = "https://emuladores.pythonanywhere.com"
CONSOLE_ID = 82825
SOURCE_ID = 1
OWNER = "luistiagos"
REPO = "gamecube"
BRANCH = "main"

def fmt_size(size_bytes: int) -> str:
    if not size_bytes:
        return ""
    mb = size_bytes / (1024 * 1024)
    return f"{mb:.0f} MB"

def hf_list_files() -> list[dict]:
    all_files = []
    cursor = None
    page = 1
    while True:
        api_url = f"{HF_API_BASE}/{OWNER}/{REPO}/tree/{BRANCH}?limit=1000&recursive=false"
        if cursor:
            api_url += f"&cursor={urllib.parse.quote(cursor, safe='')}"
        print(f"  Pagina {page}: {api_url[:90]}...", end="", flush=True)
        req = urllib.request.Request(api_url, headers={"User-Agent": "ScrapeGamecube/1.0"})
        with urllib.request.urlopen(req, timeout=30) as resp:
            data = json.loads(resp.read().decode())
            link_header = resp.getheader("Link", "")
            next_cursor = None
            if 'rel="next"' in link_header:
                m = re.search(r'cursor=([^&>"]+)', link_header)
                if m:
                    next_cursor = urllib.parse.unquote(m.group(1))
        files = [item for item in data if item.get("type") == "file"]
        all_files.extend(files)
        print(f" {len(files)} arquivos (total: {len(all_files)})")
        if not next_cursor or not files:
            break
        cursor = next_cursor
        page += 1
        time.sleep(0.2)
    return all_files

def scrape_huggingface() -> list[dict]:
    print(f"Dataset HuggingFace: {OWNER}/{REPO} @ {BRANCH}")
    all_files = hf_list_files()

    ext = ".rvz"
    matched = [f for f in all_files if f["path"].lower().endswith(ext)]
    print(f"Total de arquivos: {len(all_files)}, com extensao '{ext}': {len(matched)}")

    result = []
    for f in matched:
        name = f["path"]
        encoded = urllib.parse.quote(name, safe="")
        link = f"{HF_RESOLVE_BASE}/{OWNER}/{REPO}/resolve/{BRANCH}/{encoded}?download=true"
        size_bytes = f.get("lfs", {}).get("size") or f.get("size") or 0
        result.append({"path": name, "name": name, "link": link, "size": fmt_size(size_bytes)})

    return result

def write_csv(rows: list[dict], path: str) -> None:
    with open(path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=["path", "name", "link", "size"])
        writer.writeheader()
        writer.writerows(rows)

def api_upload_csv(csv_path: str, dry_run: bool = False) -> dict:
    endpoint = f"{API_BASE}/api/roms/import_csv"

    with open(csv_path, "rb") as f:
        csv_bytes = f.read()

    boundary = "----ScrapeGamecubeBoundary"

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
            "User-Agent": "ScrapeGamecube/1.0",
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
    print(f"Scraping: {HF_RESOLVE_BASE}/{OWNER}/{REPO}/tree/{BRANCH}")
    print(f"Console ID: {CONSOLE_ID}, Source ID: {SOURCE_ID}")
    print(f"{'='*60}\n")

    rows = scrape_huggingface()

    if not rows:
        print("Nenhum arquivo .rvz encontrado.")
        sys.exit(0)

    print(f"\n{len(rows)} ROM(s) encontrada(s).")

    csv_path = os.path.join(tempfile.gettempdir(), f"gamecube_source{SOURCE_ID}.csv")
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
        print(f"\nRemovendo CSV temporario...")
        os.remove(csv_path)

    print("\nConcluido.")

if __name__ == "__main__":
    main()
