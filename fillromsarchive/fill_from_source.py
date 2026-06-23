"""
Scrape archive.org or HuggingFace for ROM files and import them into romsrepository.

Usage:
    python fill_from_source.py --mnemonico megacd --sourceid 1 \\
        --url https://archive.org/download/sega-mega-sega-cd-redump-collection --tipo chd

    python fill_from_source.py --mnemonico psx --sourceid 1 \\
        --url https://huggingface.co/datasets/luistiagos/psxchd/tree/main --tipo chd --manifest

    python fill_from_source.py --mnemonico ps3 --sourceid 1 \\
        --url https://emulators.digitalstoregames.com/acesso/ps3/ps3iso.html --tipo iso

Options:
    --mnemonico   -m   Mnemonic (key or value from mnemonico_map.json)
    --sourceid    -s   Source ID (integer)
    --url         -u   archive.org, huggingface.co or digitalstoregames.com URL
    --tipo        -t   File extension to filter (chd, zip, rar, 7z, iso, ...)
    --add              Add new ROMs without removing existing ones
    --manifest         After import, fetch and print the catalog manifest
    --api-base         API base URL (default: https://emuladores.pythonanywhere.com)
    --output      -o   Save CSV to this path instead of a temp file (kept after upload)
    --no-upload        Scrape only, do not upload to the database
    --dry-run          Upload with dry_run=true (no DB writes)
"""

import argparse
import csv
import html
import io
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

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

SCRIPT_DIR = Path(__file__).parent
MNEMONICO_MAP_PATH = SCRIPT_DIR / "mnemonico_map.json"

DEFAULT_API_BASE = "https://emuladores.pythonanywhere.com"

HF_API_BASE = "https://huggingface.co/api/datasets"
HF_RESOLVE_BASE = "https://huggingface.co/datasets"


# ---------------------------------------------------------------------------
# Mnemonic resolution
# ---------------------------------------------------------------------------

def load_mnemonico_map() -> dict:
    with open(MNEMONICO_MAP_PATH, encoding="utf-8") as f:
        return json.load(f)


def normalize_mnemonico(raw: str, mmap: dict) -> str:
    """
    Accept either a key (e.g. 'sms') or a value (e.g. 'mastersystem') from the map.
    Returns the canonical DB name (the value side), or raises ValueError.
    """
    raw = raw.strip()
    # Direct key match
    if raw in mmap:
        return mmap[raw]
    # Direct value match (e.g. user passed 'mastersystem' directly)
    if raw in mmap.values():
        return raw
    valid = sorted(set(list(mmap.keys()) + list(mmap.values())))
    raise ValueError(
        f"Mnemônico '{raw}' não encontrado no mapa.\n"
        f"Valores válidos: {', '.join(valid)}"
    )


# ---------------------------------------------------------------------------
# API helpers
# ---------------------------------------------------------------------------

def api_get(url: str) -> dict:
    req = urllib.request.Request(url, headers={"User-Agent": "FillFromSource/1.0"})
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.loads(resp.read().decode())


def api_resolve_mnemonico(api_base: str, name: str, source_id: int) -> dict:
    url = f"{api_base}/api/mnemonico/resolve?name={urllib.parse.quote(name)}&source_id={source_id}"
    try:
        return api_get(url)
    except urllib.error.HTTPError as e:
        body = e.read().decode()
        try:
            msg = json.loads(body).get("error", body)
        except Exception:
            msg = body
        raise RuntimeError(f"Erro ao resolver mnemônico: {msg}") from e


def api_upload_csv(api_base: str, csv_path: str, console_id: int, source_id: int,
                   dry_run: bool = False) -> dict:
    endpoint = f"{api_base}/api/roms/import_csv"
    with open(csv_path, "rb") as f:
        csv_bytes = f.read()

    boundary = "----FillFromSourceBoundary"

    def field(name, value):
        return (
            f"--{boundary}\r\n"
            f'Content-Disposition: form-data; name="{name}"\r\n\r\n'
            f"{value}\r\n"
        ).encode()

    parts = [
        field("console_id", str(console_id)),
        field("source_id", str(source_id)),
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
            "User-Agent": "FillFromSource/1.0",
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


def api_catalog_manifest(api_base: str, mnemonico: str, source_id: int) -> dict:
    endpoint = f"{api_base}/api/catalog/manifest"
    payload = json.dumps({
        "mnemonicos": [{"name": mnemonico, "source_id": source_id}]
    }).encode()
    req = urllib.request.Request(
        endpoint,
        data=payload,
        headers={"Content-Type": "application/json", "User-Agent": "FillFromSource/1.0"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=60) as resp:
        return json.loads(resp.read().decode())


def api_fetch_existing_roms(api_base: str, mnemonico: str, source_id: int) -> list[dict]:
    endpoint = f"{api_base}/api/roms/fetch_roms_data"
    payload = json.dumps({
        "mnemonicos": [{"name": mnemonico, "source_id": source_id}],
        "check_links": False,
    }).encode()
    req = urllib.request.Request(
        endpoint,
        data=payload,
        headers={"Content-Type": "application/json", "User-Agent": "FillFromSource/1.0"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            data = json.loads(resp.read().decode())
    except urllib.error.HTTPError as e:
        body = e.read().decode()
        try:
            msg = json.loads(body).get("error", body)
        except Exception:
            msg = body
        raise RuntimeError(f"Erro ao buscar ROMs existentes: {msg}") from e
    return data.get(mnemonico, [])


def filter_new_rows(rows: list[dict], existing: list[dict]) -> list[dict]:
    existing_keys = set()
    for rom in existing:
        path = rom.get("path", "") or ""
        link = rom.get("link", "") or ""
        if path or link:
            existing_keys.add((path, link))
    return [r for r in rows if (r.get("name", ""), r.get("link", "")) not in existing_keys]


# ---------------------------------------------------------------------------
# archive.org scraper
# ---------------------------------------------------------------------------

def _archive_identifier(url: str) -> str:
    """Extract archive.org item identifier from a download URL."""
    # https://archive.org/download/IDENTIFIER[/path] or
    # https://archive.org/details/IDENTIFIER
    m = re.search(r"archive\.org/(?:download|details)/([^/?#]+)", url)
    if not m:
        raise ValueError(f"Não foi possível extrair o identificador do archive.org da URL: {url}")
    return m.group(1)


def scrape_archive_org(url: str, tipo: str) -> list[dict]:
    identifier = _archive_identifier(url)
    meta_url = f"https://archive.org/metadata/{identifier}"
    print(f"  Buscando metadados: {meta_url}")
    data = api_get(meta_url)

    files = data.get("files", [])
    ext = f".{tipo.lstrip('.')}".lower()
    matched = [f for f in files if f.get("name", "").lower().endswith(ext)]

    print(f"  Total de arquivos no item: {len(files)}, com extensão '{ext}': {len(matched)}")

    base_dl = f"https://archive.org/download/{identifier}"
    result = []
    for f in matched:
        name = f["name"]
        link = f"{base_dl}/{urllib.parse.quote(name, safe='/')}"
        size_bytes = int(f.get("size", 0) or 0)
        size_str = _fmt_size(size_bytes)
        result.append({"name": name, "link": link, "size": size_str})

    return result


# ---------------------------------------------------------------------------
# HuggingFace scraper
# ---------------------------------------------------------------------------

def _parse_hf_url(url: str) -> tuple[str, str, str, str]:
    url = url.rstrip("/")
    path = re.sub(r"^https?://huggingface\.co/datasets/", "", url)
    parts = path.split("/")
    if len(parts) < 2:
        raise ValueError(f"URL HuggingFace inválida: {url}")
    owner = parts[0]
    repo = parts[1]
    branch = "main"
    subdir = ""
    if len(parts) >= 4 and parts[2] == "tree":
        branch = parts[3]
        if len(parts) >= 5:
            subdir = "/".join(parts[4:])
    return owner, repo, branch, subdir


def _hf_list_files(owner: str, repo: str, branch: str, subdir: str = "") -> list[dict]:
    all_files = []
    cursor = None
    page = 1
    tree_path = f"{branch}/{subdir}".rstrip("/") if subdir else branch
    while True:
        api_url = f"{HF_API_BASE}/{owner}/{repo}/tree/{tree_path}?limit=1000&recursive=false"
        if cursor:
            api_url += f"&cursor={urllib.parse.quote(cursor, safe='')}"
        print(f"  Página {page}: {api_url[:80]}...", end="", flush=True)
        req = urllib.request.Request(api_url, headers={"User-Agent": "FillFromSource/1.0"})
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


def scrape_huggingface(url: str, tipo: str) -> list[dict]:
    owner, repo, branch, subdir = _parse_hf_url(url)
    display_path = f"{branch}/{subdir}" if subdir else branch
    print(f"  Dataset HuggingFace: {owner}/{repo} @ {display_path}")
    all_files = _hf_list_files(owner, repo, branch, subdir)

    ext = f".{tipo.lstrip('.')}".lower()
    matched = [f for f in all_files if f["path"].lower().endswith(ext)]
    print(f"  Total de arquivos: {len(all_files)}, com extensão '{ext}': {len(matched)}")

    result = []
    for f in matched:
        name = f["path"].rsplit("/", 1)[-1]
        encoded = urllib.parse.quote(f["path"], safe="")
        link = f"{HF_RESOLVE_BASE}/{owner}/{repo}/resolve/{branch}/{encoded}?download=true"
        size_bytes = f.get("lfs", {}).get("size") or f.get("size") or 0
        result.append({"name": name, "link": link, "size": _fmt_size(size_bytes)})

    return result


# ---------------------------------------------------------------------------
# digitalstoregames HTML index scraper
# ---------------------------------------------------------------------------

# Matches an anchor and captures: (1) href, (2) inner markup/text, (3) the
# markup that follows up to the next anchor (where the size string lives).
_ANCHOR_RE = re.compile(
    r'<a\b[^>]*?href\s*=\s*["\']([^"\']+)["\'][^>]*>(.*?)</a>(.*?)(?=<a\b|$)',
    re.IGNORECASE | re.DOTALL,
)
_TAG_RE = re.compile(r"<[^>]+>")
_SIZE_RE = re.compile(r"(\d+(?:[.,]\d+)?)\s*(KB|MB|GB|TB)", re.IGNORECASE)


def scrape_digitalstoregames(url: str, tipo: str) -> list[dict]:
    """
    Scrape an emulators.digitalstoregames.com HTML index page, e.g.
    https://emulators.digitalstoregames.com/acesso/ps3/ps3iso.html

    These pages are curated lists of <a> links pointing to direct download
    URLs (typically archive.org .iso files), each followed by a human-readable
    size such as "1.41 GB". We extract every link whose URL ends in the target
    extension, using the anchor text as the name and the size text that follows
    the link.
    """
    print(f"  Buscando página índice: {url}")
    req = urllib.request.Request(url, headers={"User-Agent": "FillFromSource/1.0"})
    with urllib.request.urlopen(req, timeout=60) as resp:
        charset = resp.headers.get_content_charset() or "utf-8"
        page = resp.read().decode(charset, errors="replace")

    ext = f".{tipo.lstrip('.')}".lower()

    seen = set()
    total_links = 0
    result = []
    for m in _ANCHOR_RE.finditer(page):
        total_links += 1
        href = html.unescape(m.group(1)).strip()
        # Strip query/fragment before checking the extension.
        path_part = href.split("?", 1)[0].split("#", 1)[0]
        if not path_part.lower().endswith(ext):
            continue

        # Name: anchor text, falling back to the URL's basename.
        name = html.unescape(_TAG_RE.sub("", m.group(2))).strip()
        if not name:
            name = urllib.parse.unquote(path_part.rstrip("/").rsplit("/", 1)[-1])

        # Size: first "<number> <unit>" found in the markup right after the link.
        tail = _TAG_RE.sub(" ", m.group(3))
        sm = _SIZE_RE.search(tail)
        size = f"{sm.group(1)} {sm.group(2).upper()}" if sm else "0"

        # Normalize the URL: encode raw spaces and other unsafe chars while
        # keeping any existing percent-encoding intact ('%' is in the safe set
        # to avoid double-encoding).
        link = urllib.parse.quote(href, safe=":/?#[]@!$&'()*+,;=%~")

        if link in seen:
            continue
        seen.add(link)
        result.append({"name": name, "link": link, "size": size})

    print(f"  Total de links na página: {total_links}, com extensão '{ext}': {len(result)}")
    return result


# ---------------------------------------------------------------------------
# Utilities
# ---------------------------------------------------------------------------

def _fmt_size(size_bytes: int) -> str:
    if not size_bytes:
        return "0"
    mb = size_bytes / (1024 * 1024)
    return f"{mb:.0f} MB"


def write_csv(rows: list[dict], path: str) -> None:
    with open(path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=["name", "link", "size"])
        writer.writeheader()
        writer.writerows(rows)


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main():
    parser = argparse.ArgumentParser(
        description="Scrape archive.org ou HuggingFace e importa ROMs no romsrepository."
    )
    parser.add_argument("--mnemonico", "-m", required=True,
                        help="Mnemônico do console (chave ou valor do mnemonico_map.json)")
    parser.add_argument("--sourceid", "-s", required=True, type=int,
                        help="ID da fonte (source_id)")
    parser.add_argument("--url", "-u", required=True,
                        help="URL do archive.org, huggingface.co ou digitalstoregames.com")
    parser.add_argument("--tipo", "-t", required=True,
                        help="Extensão de arquivo (chd, zip, rar, 7z, iso, ...)")
    parser.add_argument("--add", action="store_true",
                        help="Adiciona novos ROMs sem remover os existentes")
    parser.add_argument("--manifest", action="store_true",
                        help="Após o import, exibe o catalog manifest do mnemônico")
    parser.add_argument("--api-base", default=DEFAULT_API_BASE,
                        help=f"URL base da API (default: {DEFAULT_API_BASE})")
    parser.add_argument("--output", "-o", default=None,
                        help="Caminho para salvar o CSV gerado (mantido após upload)")
    parser.add_argument("--no-upload", action="store_true",
                        help="Apenas faz scrape, não envia para a base")
    parser.add_argument("--dry-run", action="store_true",
                        help="Envia com dry_run=true (sem gravação no banco)")
    args = parser.parse_args()

    # --- 1. Normalize mnemonic ---
    mmap = load_mnemonico_map()
    try:
        mnemonico = normalize_mnemonico(args.mnemonico, mmap)
    except ValueError as e:
        print(f"ERRO: {e}", file=sys.stderr)
        sys.exit(1)

    print(f"\n{'='*60}")
    print(f"Mnemônico : {mnemonico} (entrada: '{args.mnemonico}')")
    print(f"Source ID : {args.sourceid}")
    print(f"URL       : {args.url}")
    print(f"Tipo      : .{args.tipo}")
    print(f"API       : {args.api_base}")
    print(f"{'='*60}\n")

    # --- 2. Resolve console_id + check existing ROMs ---
    print("Resolvendo mnemônico via API...")
    try:
        info = api_resolve_mnemonico(args.api_base, mnemonico, args.sourceid)
    except RuntimeError as e:
        print(f"ERRO: {e}", file=sys.stderr)
        sys.exit(1)

    console_id = info["console_id"]
    rom_count = info.get("rom_count", 0)

    print(f"Console   : {info.get('console_title')} (console_id={console_id})")
    print(f"ROMs na base para source_id={args.sourceid}: {rom_count}\n")

    existing_roms = None
    if rom_count > 0:
        if not args.add:
            print(
                f"ABORTADO: Já existe coleção para o mnemônico '{mnemonico}' "
                f"e source_id={args.sourceid} ({rom_count} ROM(s) encontrada(s)).\n"
                "Use um source_id diferente ou remova os registros existentes antes de importar, "
                "ou use --add para adicionar novos ROMs.",
                file=sys.stderr,
            )
            sys.exit(1)
        print(f"Coleção existente ({rom_count} ROM(s)). Modo --add: buscando ROMs atuais...")
        try:
            existing_roms = api_fetch_existing_roms(args.api_base, mnemonico, args.sourceid)
        except RuntimeError as e:
            print(f"ERRO: {e}", file=sys.stderr)
            sys.exit(1)
        print(f"  {len(existing_roms)} ROM(s) existente(s) obtida(s) do servidor")

    # --- 3. Scrape ---
    url_lower = args.url.lower()
    if "digitalstoregames.com" in url_lower:
        print("Fonte: digitalstoregames (página índice HTML)")
        rows = scrape_digitalstoregames(args.url, args.tipo)
    elif "archive.org" in url_lower:
        print("Fonte: archive.org")
        rows = scrape_archive_org(args.url, args.tipo)
    elif "huggingface.co" in url_lower:
        print("Fonte: HuggingFace")
        rows = scrape_huggingface(args.url, args.tipo)
    else:
        print("ERRO: URL deve ser do archive.org, huggingface.co ou "
              "digitalstoregames.com", file=sys.stderr)
        sys.exit(1)

    if not rows:
        print(f"\nNenhum arquivo '.{args.tipo}' encontrado na URL informada. Operação cancelada.")
        sys.exit(0)

    print(f"\n{len(rows)} arquivo(s) encontrado(s).")

    # --- 4. Filter out existing ROMs (--add mode) ---
    if existing_roms is not None:
        before = len(rows)
        rows = filter_new_rows(rows, existing_roms)
        skipped = before - len(rows)
        if skipped > 0:
            print(f"  {skipped} ROM(s) já existente(s) ignorada(s).")
        if not rows:
            print("  Nenhuma ROM nova para adicionar. Operação cancelada.")
            sys.exit(0)
        print(f"  {len(rows)} ROM(s) nova(s) a serem adicionada(s).")

    # --- 5. Write CSV ---
    keep_csv = args.output is not None
    csv_path = args.output or os.path.join(
        tempfile.gettempdir(), f"fill_{mnemonico}_{args.sourceid}.csv"
    )
    write_csv(rows, csv_path)
    print(f"CSV salvo em: {csv_path}")

    if args.no_upload:
        print("--no-upload: pulando envio para a base.")
        sys.exit(0)

    # --- 6. Upload ---
    print(f"\nEnviando CSV → console_id={console_id}, source_id={args.sourceid}"
          + (" [DRY RUN]" if args.dry_run else "") + "...")
    try:
        result = api_upload_csv(args.api_base, csv_path, console_id, args.sourceid,
                                dry_run=args.dry_run)
    except RuntimeError as e:
        print(f"ERRO no upload: {e}", file=sys.stderr)
        sys.exit(1)
    finally:
        if not keep_csv and os.path.exists(csv_path):
            os.remove(csv_path)

    print("\nResultado do import:")
    print(json.dumps(result, indent=2, ensure_ascii=False))

    # --- 7. Manifest (optional) ---
    if args.manifest and not args.dry_run:
        print(f"\nBuscando catalog manifest para '{mnemonico}' source_id={args.sourceid}...")
        try:
            manifest = api_catalog_manifest(args.api_base, mnemonico, args.sourceid)
            total = manifest.get("total", "?")
            print(f"Manifest retornado: {total} entrada(s).")
            print(json.dumps(manifest, indent=2, ensure_ascii=False))
        except Exception as e:
            print(f"Aviso: erro ao buscar manifest: {e}", file=sys.stderr)

    print("\nConcluído.")


if __name__ == "__main__":
    main()
