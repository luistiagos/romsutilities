import argparse
import csv
import io
import os
import re
import time
from pathlib import Path
from typing import Dict, Iterable, List, Optional
from urllib.parse import quote

import requests
from dotenv import load_dotenv
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry


INFO_COLUMNS = [
    "info_id",
    "name",
    "publisher",
    "description",
    "releasedate",
    "genre",
    "players",
    "developer",
    "image_url",
    "video_url",
    "marquee_url",
    "thumbnail_url",
    "manual_url",
    "cover2d_url",
    "cover2d",
    "cover3d_url",
    "cover3d",
]

OUTPUT_COLUMNS = ["mnemonico", "path"] + INFO_COLUMNS
DEFAULT_INPUT_NAME = "catalog_manifest_ps2.txt"
DEFAULT_OUTPUT_NAME = "info_from_hfsplay_ps2.csv"
DEFAULT_MAX_ATTEMPTS = 4

ROM_EXTENSIONS = (
    ".sfc", ".smc", ".nes", ".gba", ".gbc", ".gb", ".n64", ".z64", ".v64",
    ".md", ".gen", ".smd", ".bin", ".iso", ".cue", ".chd", ".img", ".mdf",
    ".pbp", ".cso", ".nds", ".3ds", ".cia", ".gcm", ".nkit.iso", ".wbfs",
    ".wad", ".xex", ".xiso", ".pkg", ".vpk", ".pce", ".lnx", ".a78", ".a26",
    ".col", ".d64", ".tap", ".tzx", ".sna", ".z80", ".dsk", ".adf", ".rom",
    ".fig", ".swc", ".mgd",
)
ARCHIVE_EXTENSIONS = (".tar.gz", ".zip", ".7z", ".rar", ".bz2", ".xz", ".gz")


def create_session() -> requests.Session:
    session = requests.Session()
    retry = Retry(
        total=None,
        status=5,
        connect=2,
        read=2,
        other=0,
        redirect=0,
        backoff_factor=1,
        status_forcelist=[429, 500, 502, 503, 504],
    )
    adapter = HTTPAdapter(max_retries=retry)
    session.mount("http://", adapter)
    session.mount("https://", adapter)
    return session


def strip_archive_extension(path: str) -> str:
    lower = path.lower()
    for ext in ARCHIVE_EXTENSIONS:
        if lower.endswith(ext):
            return path[: -len(ext)]
    return path


def strip_rom_extension(name: str) -> str:
    lower = name.lower()
    for ext in ROM_EXTENSIONS:
        if lower.endswith(ext):
            return name[: -len(ext)]
    return name


def clean_rom_name(filename: str) -> str:
    name = strip_archive_extension(filename or "")
    name = strip_rom_extension(name)
    while "(" in name:
        prev = name
        name = re.sub(r"\([^)]*\)", "", name)
        if name == prev:
            break
    while "[" in name:
        prev = name
        name = re.sub(r"\[[^\]]*\]", "", name)
        if name == prev:
            break
    name = re.sub(r"\s+", " ", name).strip()
    name = re.sub(r"^[\s\-_]+|[\s\-_]+$", "", name)
    return name


def load_hfsplay_auth() -> Dict[str, str]:
    raw_cookie = (os.environ.get("HFSPLAY_COOKIE_HEADER", "") or os.environ.get("COOKIES_RAW", "")).strip()
    csrftoken = (os.environ.get("COOKIES_CSRFTOKEN", "") or "").strip()
    sessionid = (os.environ.get("COOKIES_SESSIONID", "") or "").strip()

    if raw_cookie:
        cookie_header = raw_cookie
    else:
        cookie_header = f"csrftoken={csrftoken}; sessionid={sessionid}" if csrftoken and sessionid else ""

    if not csrftoken and cookie_header:
        for part in cookie_header.split(";"):
            token = part.strip()
            if token.lower().startswith("csrftoken="):
                csrftoken = token.split("=", 1)[1].strip()
                break

    return {
        "cookie_header": cookie_header,
        "csrftoken": csrftoken,
    }


def hfsplay_headers(auth: Dict[str, str]) -> Dict[str, str]:
    return {
        "Cookie": auth["cookie_header"],
        "X-CSRFToken": auth.get("csrftoken", ""),
        "Referer": "https://db.hfsplay.fr/",
        "Origin": "https://db.hfsplay.fr",
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
        "Accept": "application/json, text/javascript, */*; q=0.01",
        "X-Requested-With": "XMLHttpRequest",
    }


def parse_missing_csv(text: str) -> List[Dict[str, str]]:
    text = (text or "").strip("\ufeff\n\r ")
    if not text:
        return []

    sample = text[:4096]
    try:
        delimiter = csv.Sniffer().sniff(sample, delimiters=",;|\t").delimiter
    except Exception:
        delimiter = ";" if ";" in sample else ","

    stream = io.StringIO(text)
    reader = csv.DictReader(stream, delimiter=delimiter)
    rows: List[Dict[str, str]] = []

    def add_item(mnemonic: str, rom_path: str, manifest_path: str = "") -> None:
        mnemonic = (mnemonic or "").strip()
        rom_path = (rom_path or "").strip()
        manifest_path = (manifest_path or "").strip()

        if manifest_path and "/" in manifest_path and (not mnemonic or not rom_path):
            m2, p2 = manifest_path.split("/", 1)
            mnemonic = mnemonic or m2.strip()
            rom_path = rom_path or p2.strip()

        if not mnemonic or not rom_path:
            return

        rows.append({
            "mnemonic": mnemonic,
            "rom_path": rom_path,
        })

    if reader.fieldnames:
        names = {str(n).strip().lower() for n in reader.fieldnames if n}
        has_known_headers = bool(names.intersection({"mnemonic", "rom_path", "manifest_path", "path", "filename"}))

        if has_known_headers:
            for row in reader:
                add_item(
                    row.get("mnemonic", ""),
                    row.get("rom_path") or row.get("path") or row.get("filename") or row.get("file_name") or row.get("arquivo") or "",
                    row.get("manifest_path", ""),
                )
            return rows

    # Fallback: headerless file, expected lines like mnemonic;rom_path.
    for line in text.splitlines():
        raw = line.strip()
        if not raw:
            continue
        if raw.lower().startswith("mnemonic") or raw.lower().startswith("mnemonico"):
            continue

        if delimiter == "," and "/" in raw:
            idx_slash = raw.find("/")
            idx_comma = raw.find(",")
            if idx_comma == -1 or idx_slash < idx_comma:
                add_item("", "", raw)
                continue

        parts = [p.strip() for p in raw.split(delimiter)]
        if len(parts) >= 2:
            add_item(parts[0], parts[1])
        elif len(parts) == 1 and "/" in parts[0]:
            add_item("", "", parts[0])

    return rows


def pick_best_result(data, target_system: Optional[str] = None) -> Optional[Dict]:
    results = []
    if isinstance(data, dict):
        results = data.get("results", [])
    elif isinstance(data, list):
        results = data
        
    if not results:
        return None
        
    if target_system:
        for r in results:
            sys_field = r.get("system") or {}
            if isinstance(sys_field, dict):
                system_name = str(sys_field.get("name") or sys_field.get("name_en") or sys_field.get("name_fr") or "").lower()
            else:
                system_name = str(sys_field).lower()
            if target_system.lower() in system_name:
                return r

    return results[0] if results else None


def _request_hfsplay_json(session: requests.Session, auth: Dict[str, str], url: str, max_attempts: int = DEFAULT_MAX_ATTEMPTS):
    last_error = None
    for attempt in range(1, max_attempts + 1):
        try:
            resp = session.get(url, headers=hfsplay_headers(auth), timeout=30)
            if resp.status_code in (401, 403):
                return None
            resp.raise_for_status()
            return resp.json()
        except (requests.exceptions.RequestException, ValueError) as exc:
            last_error = exc
            if attempt == max_attempts:
                break
            print(f"  [HTTP] tentativa {attempt}/{max_attempts} falhou para {url}: {exc}")
            time.sleep(min(2.0 * attempt, 6.0))
    if last_error:
        raise last_error
    return None


def fetch_hfsplay_game(session: requests.Session, auth: Dict[str, str], query_name: str, target_system: Optional[str] = None) -> Optional[Dict]:
    if not query_name:
        return None
    url = f"https://db.hfsplay.fr/api/v1/games?search={quote(query_name)}&format=json"
    data = _request_hfsplay_json(session, auth, url)
    return pick_best_result(data, target_system)


def fetch_hfsplay_game_by_title(session: requests.Session, auth: Dict[str, str], title: str, target_system: Optional[str] = None) -> Optional[Dict]:
    if not title:
        return None
    url = f"https://db.hfsplay.fr/api/v1/games?title={quote(title)}&format=json"
    data = _request_hfsplay_json(session, auth, url)
    return pick_best_result(data, target_system)


def media_map_from_hfs(game_data: Optional[Dict]) -> Dict[str, str]:
    medias = {
        "image_url": "",
        "video_url": "",
        "marquee_url": "",
        "thumbnail_url": "",
        "manual_url": "",
        "cover2d_url": "",
        "cover2d": "",
        "cover3d_url": "",
        "cover3d": "",
    }
    if not game_data:
        return medias

    cover2d_candidates = []
    cover3d_candidates = []

    for media in game_data.get("medias", []) or []:
        media_type = str(media.get("type", "")).lower().strip()
        url = str(media.get("file", "") or "").strip()
        if not url:
            continue
        if media_type == "image" and not medias["image_url"]:
            medias["image_url"] = url
        elif media_type == "video" and not medias["video_url"]:
            medias["video_url"] = url
        elif media_type == "marquee" and not medias["marquee_url"]:
            medias["marquee_url"] = url
        elif media_type == "thumbnail" and not medias["thumbnail_url"]:
            medias["thumbnail_url"] = url
        elif media_type == "manual" and not medias["manual_url"]:
            medias["manual_url"] = url
        elif media_type == "cover2d":
            cover2d_candidates.append(url)
        elif media_type == "cover3d":
            cover3d_candidates.append(url)

    def pick_best_cover(urls: List[str]) -> str:
        if not urls:
            return ""
        for url in urls:
            if "front" in url.lower():
                return url
        # If no explicit front, try to avoid side/disk/back
        for url in urls:
            lower_url = url.lower()
            if "side" not in lower_url and "disk" not in lower_url and "back" not in lower_url and "cd" not in lower_url:
                return url
        return urls[0]

    best_cover2d = pick_best_cover(cover2d_candidates)
    if best_cover2d:
        medias["cover2d_url"] = best_cover2d
        medias["cover2d"] = best_cover2d
        
    best_cover3d = pick_best_cover(cover3d_candidates)
    if best_cover3d:
        medias["cover3d_url"] = best_cover3d
        medias["cover3d"] = best_cover3d

    if not medias["image_url"] and medias["cover2d_url"]:
        medias["image_url"] = medias["cover2d_url"]

    return medias


def info_row_from_game(mnemonic: str, rom_path: str, game_data: Optional[Dict]) -> Dict[str, str]:
    row = {col: "" for col in OUTPUT_COLUMNS}
    row["mnemonico"] = mnemonic
    row["path"] = rom_path

    if not game_data:
        return row

    medias = media_map_from_hfs(game_data)

    row.update(
        {
            "info_id": "",
            "name": str(game_data.get("title", "") or ""),
            "publisher": str(game_data.get("publisher", "") or ""),
            "description": str(game_data.get("description", "") or ""),
            "releasedate": str(game_data.get("releasedate", "") or ""),
            "genre": str(game_data.get("genre", "") or ""),
            "players": str(game_data.get("players", "") or ""),
            "developer": str(game_data.get("developer", "") or ""),
            "image_url": medias["image_url"],
            "video_url": medias["video_url"],
            "marquee_url": medias["marquee_url"],
            "thumbnail_url": medias["thumbnail_url"],
            "manual_url": medias["manual_url"],
            "cover2d_url": medias["cover2d_url"],
            "cover2d": medias["cover2d"],
            "cover3d_url": medias["cover3d_url"],
            "cover3d": medias["cover3d"],
        }
    )
    return row


def _load_completed_keys(output_path: Path) -> set[tuple[str, str]]:
    if not output_path.exists() or not output_path.is_file() or output_path.stat().st_size == 0:
        return set()

    completed: set[tuple[str, str]] = set()
    with output_path.open("r", newline="", encoding="utf-8-sig") as f:
        for row in csv.DictReader(f):
            mnemonic = (row.get("mnemonico") or row.get("mnemonic") or "").strip()
            rom_path = (row.get("path") or row.get("rom_path") or "").strip()
            if mnemonic and rom_path:
                completed.add((mnemonic, rom_path))
    return completed


def iter_rows(items: Iterable[Dict[str, str]], session: requests.Session, auth: Dict[str, str], sleep_seconds: float, start_index: int = 0) -> Iterable[Dict[str, str]]:
    total = len(items) if isinstance(items, list) else None
    for idx, item in enumerate(items, start=1):
        mnemonic = item["mnemonic"]
        rom_path = item["rom_path"]
        base_name = clean_rom_name(rom_path)

        target_system = "playstation 2" if mnemonic.lower() == "ps2" else None

        game_data = fetch_hfsplay_game(session, auth, base_name, target_system)
        if not game_data:
            game_data = fetch_hfsplay_game_by_title(session, auth, base_name, target_system)

        if total is not None:
            status = "OK" if game_data else "NOT_FOUND"
            print(f"[{start_index + idx}/{start_index + total}] {status} {mnemonic}/{rom_path}")
        yield info_row_from_game(mnemonic, rom_path, game_data)

        if sleep_seconds > 0:
            time.sleep(sleep_seconds)


def run_build(
    input_csv: str | Path,
    output_csv: str | Path,
    *,
    env_file: str | Path | None = None,
    sleep_seconds: float = 0.7,
    resume: bool = True,
) -> int:
    if env_file:
        load_dotenv(env_file, override=True)
    else:
        load_dotenv(override=False)

    auth = load_hfsplay_auth()
    if not auth["cookie_header"]:
        print("ERRO: cookies HFSPlay ausentes. Configure COOKIES_CSRFTOKEN + COOKIES_SESSIONID ou HFSPLAY_COOKIE_HEADER.")
        return 1

    input_path = Path(input_csv)
    output_path = Path(output_csv)

    if not input_path.exists() or not input_path.is_file():
        print(f"ERRO: arquivo de entrada invalido: {input_path}")
        return 1

    text = input_path.read_text(encoding="utf-8-sig")
    items = parse_missing_csv(text)
    if not items:
        print("ERRO: nenhum item valido encontrado no CSV de entrada.")
        return 1

    output_path.parent.mkdir(parents=True, exist_ok=True)

    completed_keys = _load_completed_keys(output_path) if resume else set()
    if completed_keys:
        original_total = len(items)
        items = [item for item in items if (item["mnemonic"], item["rom_path"]) not in completed_keys]
        print(f"Retomando execucao: {len(completed_keys)} linhas ja existentes; faltam {len(items)} de {original_total}.")
    if not items:
        print(f"OK: nada a fazer, o CSV de saida ja contem todos os itens esperados: {output_path}")
        return 0

    session = create_session()
    rows = iter_rows(items, session, auth, sleep_seconds, start_index=len(completed_keys))

    file_exists = output_path.exists() and output_path.stat().st_size > 0 and resume
    mode = "a" if file_exists else "w"

    with output_path.open(mode, newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=OUTPUT_COLUMNS)
        if not file_exists:
            writer.writeheader()
        for row in rows:
            writer.writerow(row)
            f.flush()

    print(f"OK: CSV gerado em {output_path}")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Gera CSV com estrutura da INFO + mnemonico/path consultando HFSPlay."
    )
    parser.add_argument("input_csv", help="CSV de faltantes (mnemonic/rom_path ou manifest_path,mnemonic,rom_path)")
    parser.add_argument("output_csv", help="CSV de saida (estrutura INFO + mnemonico/path)")
    parser.add_argument("--env-file", default=None, help="Arquivo .env opcional para carregar cookies")
    parser.add_argument("--sleep", type=float, default=0.7, help="Pausa entre requests para evitar bloqueio")
    parser.add_argument("--no-resume", action="store_true", help="Reinicia o arquivo de saida em vez de retomar do CSV parcial existente")
    args = parser.parse_args()
    return run_build(
        args.input_csv,
        args.output_csv,
        env_file=args.env_file,
        sleep_seconds=args.sleep,
        resume=not args.no_resume,
    )


if __name__ == "__main__":
    raise SystemExit(main())
