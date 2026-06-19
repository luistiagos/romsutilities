"""
Gera catalog_manifest.txt para um mnemônico na pasta atual.
Formato de saída: uma linha por ROM — "mnemonico/filename"

Uso:
    python get_manifest.py --mnemonico snes --sourceid 1
    python get_manifest.py --mnemonico psx ps2 ps3 snes --sourceid 1
    python get_manifest.py --mnemonico psx  --sourceid 1 --api-base http://127.0.0.1:5000
"""

import argparse
import json
import sys
import urllib.request
import urllib.error
from pathlib import Path

DEFAULT_API_BASE = "https://emuladores.pythonanywhere.com"


def fetch_manifest_paths(api_base: str, mnemonicos: list[str], source_id: int) -> list[str]:
    endpoint = f"{api_base}/api/catalog/manifest"
    payload = json.dumps({
        "mnemonicos": [{"name": m, "source_id": source_id} for m in mnemonicos]
    }).encode()
    req = urllib.request.Request(
        endpoint,
        data=payload,
        headers={"Content-Type": "application/json", "User-Agent": "GetManifest/1.0"},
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
        raise RuntimeError(f"HTTP {e.code}: {msg}") from e

    entries = data.get("entries", [])
    return [e["manifest_path"] for e in entries if e.get("manifest_path")]


def main():
    parser = argparse.ArgumentParser(
        description="Gera catalog_manifest.txt com 'mnemonico/filename' por linha."
    )
    parser.add_argument("--mnemonico", "-m", nargs="+", required=True, help="Mnemônico(s) do(s) console(s) (ex: psx ps2 snes)")
    parser.add_argument("--sourceid", "-s", required=True, type=int, help="Source ID")
    parser.add_argument("--api-base", default=DEFAULT_API_BASE,
                        help=f"URL base da API (default: {DEFAULT_API_BASE})")
    args = parser.parse_args()

    print(f"Buscando ROMs: mnemonico(s)={args.mnemonico} source_id={args.sourceid} ...")

    try:
        paths = fetch_manifest_paths(args.api_base, args.mnemonico, args.sourceid)
    except RuntimeError as e:
        print(f"ERRO: {e}", file=sys.stderr)
        sys.exit(1)

    if not paths:
        print("Nenhuma ROM encontrada.")
        sys.exit(0)

    out_path = Path.cwd() / "catalog_manifest.txt"
    with open(out_path, "w", encoding="utf-8") as f:
        f.write("\n".join(paths) + "\n")

    print(f"Salvo em: {out_path}")
    print(f"Total: {len(paths)} ROMs")


if __name__ == "__main__":
    main()
