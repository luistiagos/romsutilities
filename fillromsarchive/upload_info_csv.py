"""
Envia um CSV de INFO para o romsrepository e preenche/sobrescreve a tabela INFO.

Uso:
    python upload_info_csv.py --file infomegacd.csv
    python upload_info_csv.py --file infomegacd.csv --dry-run
    python upload_info_csv.py --file infomegacd.csv --api-base http://127.0.0.1:5000

Formato do CSV (use um dos dois):
    Opção A — coluna 'manifest_path':
        manifest_path,name,genre,developer,...
        megacd/Sonic CD (USA).chd,Sonic CD,Platformer,Sega,...

    Opção B — colunas 'mnemonico' + 'path':
        mnemonico,path,name,genre,...
        megacd,Sonic CD (USA).chd,Sonic CD,Platformer,...

Colunas INFO aceitas:
    name, genre, players, publisher, developer,
    image_url, video_url, marquee_url, thumbnail_url, manual_url,
    cover2d_url, cover3d_url, releasedate, description
"""

import argparse
import json
import sys
import urllib.error
import urllib.request
from pathlib import Path

DEFAULT_API_BASE = "https://emuladores.pythonanywhere.com"
ENDPOINT = "/api/info/import_csv"


def upload(api_base: str, csv_path: Path, dry_run: bool = False, limit: int = None) -> dict:
    with open(csv_path, "rb") as f:
        csv_bytes = f.read()

    boundary = "----InfoCsvUpload"

    def field(name, value):
        return (
            f"--{boundary}\r\n"
            f'Content-Disposition: form-data; name="{name}"\r\n\r\n'
            f"{value}\r\n"
        ).encode()

    parts = []
    if dry_run:
        parts.append(field("dry_run", "true"))
    if limit is not None:
        parts.append(field("limit", str(limit)))

    parts.append(
        (
            f"--{boundary}\r\n"
            f'Content-Disposition: form-data; name="file"; filename="{csv_path.name}"\r\n'
            f"Content-Type: text/csv\r\n\r\n"
        ).encode()
        + csv_bytes
        + b"\r\n"
    )
    parts.append(f"--{boundary}--\r\n".encode())

    body = b"".join(parts)
    url = api_base.rstrip("/") + ENDPOINT
    req = urllib.request.Request(
        url,
        data=body,
        headers={
            "Content-Type": f"multipart/form-data; boundary={boundary}",
            "User-Agent": "UploadInfoCsv/1.0",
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
    parser = argparse.ArgumentParser(
        description="Envia CSV de INFO para o romsrepository (sobrescreve campos existentes)."
    )
    parser.add_argument("--file", "-f", required=True, help="Caminho do arquivo CSV")
    parser.add_argument("--dry-run", action="store_true",
                        help="Simula o import sem gravar no banco")
    parser.add_argument("--limit", type=int, default=None,
                        help="Número máximo de linhas a processar")
    parser.add_argument("--api-base", default=DEFAULT_API_BASE,
                        help=f"URL base da API (default: {DEFAULT_API_BASE})")
    args = parser.parse_args()

    csv_path = Path(args.file)
    if not csv_path.exists():
        print(f"ERRO: arquivo não encontrado: {csv_path}", file=sys.stderr)
        sys.exit(1)

    print(f"Arquivo   : {csv_path}")
    print(f"API       : {args.api_base}")
    if args.dry_run:
        print("Modo      : DRY RUN (sem gravação)")
    if args.limit:
        print(f"Limite    : {args.limit} linhas")
    print()

    try:
        result = upload(args.api_base, csv_path, dry_run=args.dry_run, limit=args.limit)
    except RuntimeError as e:
        print(f"ERRO: {e}", file=sys.stderr)
        sys.exit(1)

    print(json.dumps(result, indent=2, ensure_ascii=False))

    if result.get("errors", 0):
        print(f"\nAtenção: {result['errors']} erro(s) durante o processamento. Verifique os logs do servidor.")


if __name__ == "__main__":
    main()
