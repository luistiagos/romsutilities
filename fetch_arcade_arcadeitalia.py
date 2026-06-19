"""
fetch_arcade_arcadeitalia.py
=============================
Busca dados de jogos arcade (fbneo / mame2003Plus) no ArcadeDB
(https://adb.arcadeitalia.net) e atualiza:

  - catalog_manifest.txt   → cover2d = imagem "title" do ArcadeDB
                              (SEMPRE sobrescreve, mesmo se já houver capa)
  - info_from_hfsplay2.csv → TODOS os campos disponíveis (nome, descrição,
                              imagens, fabricante, gênero, jogadores, ano)

Pode ser chamado standalone ou importado por run_missing_cover2d_libretro_igdb.py.

Uso standalone:
    python fetch_arcade_arcadeitalia.py
    python fetch_arcade_arcadeitalia.py --manifest catalog_manifest.txt --csv info_from_hfsplay2.csv
    python fetch_arcade_arcadeitalia.py --dry-run --limit 20 --reset
"""

import os
import re
import csv
import sys
import time
import json
import argparse
import requests
from datetime import datetime
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

# ---------------------------------------------------------------------------
# Defaults
# ---------------------------------------------------------------------------

DEFAULT_MANIFEST = r'E:\fetchimagers\catalog_manifest.txt'
DEFAULT_CSV      = r'E:\fetchimagers\info_from_hfsplay2.csv'

ARCADEDB_URL     = 'https://adb.arcadeitalia.net/service_scraper.php'
ARCADE_SYSTEMS   = {'fbneo', 'mame2003plus'}   # lowercase comparison

STATE_FILE_SUFFIX = '.arcadedb_progress.json'

CSV_FIELDNAMES = [
    'mnemonico', 'path', 'info_id', 'name', 'publisher', 'description',
    'releasedate', 'genre', 'players', 'developer',
    'image_url', 'video_url', 'marquee_url', 'thumbnail_url', 'manual_url',
    'cover2d_url', 'cover2d', 'cover3d_url', 'cover3d',
]

# ---------------------------------------------------------------------------
# HTTP session
# ---------------------------------------------------------------------------

def _create_session():
    session = requests.Session()
    retry = Retry(
        total=None, status=4, connect=0, read=0, other=0, redirect=0,
        backoff_factor=1, status_forcelist=[429, 500, 502, 503, 504],
    )
    adapter = HTTPAdapter(max_retries=retry)
    session.mount('http://', adapter)
    session.mount('https://', adapter)
    proxy = (os.environ.get('https_proxy') or os.environ.get('http_proxy')
             or os.environ.get('HTTPS_PROXY') or os.environ.get('HTTP_PROXY'))
    if proxy:
        session.proxies = {'http': proxy, 'https': proxy}
    return session

HTTP = _create_session()

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

_ROM_EXTS = ('.zip', '.7z', '.rar', '.chd', '.iso', '.bin', '.cue', '.rom',
             '.img', '.mdf', '.smc', '.sfc', '.nes', '.gba', '.gbc', '.gb',
             '.n64', '.z64', '.v64', '.md', '.gen', '.smd', '.pbp', '.cso',
             '.nds', '.3ds', '.sms', '.gg', '.a26', '.a78', '.lnx', '.ws',
             '.wsc', '.pce', '.ngp', '.ngc')


def strip_ext(name):
    nl = name.lower()
    for ext in ('.tar.gz',) + _ROM_EXTS:
        if nl.endswith(ext):
            return name[:-len(ext)]
    return name


def parse_path(manifest_path):
    """'fbneo/1942.zip' → ('fbneo', '1942.zip')"""
    p = manifest_path.strip()
    if '/' in p:
        parts = p.split('/', 1)
        return parts[0].strip(), parts[1].strip()
    return '', p


def is_arcade_system(console_key):
    return console_key.lower() in ARCADE_SYSTEMS

# ---------------------------------------------------------------------------
# ArcadeDB API
# ---------------------------------------------------------------------------

def fetch_arcadedb(rom_name):
    """
    Consulta ArcadeDB pelo nome ROM (sem extensão).
    Retorna dict com os campos do jogo ou None se não encontrado.

    Campos retornados:
        name, description, releasedate, publisher, developer,
        genre, players,
        image_title, image_snap, image_ingame, image_marquee, image_flyer
    """
    params = {
        'ajax': 'query_mame',
        'game_name': rom_name,
        'use_parent': '1',
    }
    headers = {
        'User-Agent': 'Mozilla/5.0 (compatible; LemuroidFetcher/1.0)',
        'Accept': 'application/json',
    }
    try:
        r = HTTP.get(ARCADEDB_URL, params=params, headers=headers, timeout=15)
        r.raise_for_status()
        data = r.json()
    except Exception as e:
        print(f"    [ArcadeDB] Erro HTTP '{rom_name}': {e}")
        return None

    # Resposta real: {"release": N, "result": [{...game...}, ...]}
    if not isinstance(data, dict):
        return None

    result_list = data.get('result')
    if not result_list or not isinstance(result_list, list):
        return None

    game = result_list[0]
    if not isinstance(game, dict):
        return None

    title        = (game.get('title') or game.get('game_name') or '').strip()
    history      = (game.get('history') or '').strip()
    year         = str(game.get('year') or '').strip()
    manufacturer = (game.get('manufacturer') or '').strip()
    genre        = (game.get('genre') or '').strip()
    players      = str(game.get('players') or '').strip()
    # Campos de imagem usam prefixo url_image_*
    image_title  = (game.get('url_image_title') or '').strip()
    image_ingame = (game.get('url_image_ingame') or '').strip()
    image_marquee= (game.get('url_image_marquee') or '').strip()
    image_flyer  = (game.get('url_image_flyer') or '').strip()
    image_cabinet= (game.get('url_image_cabinet') or '').strip()

    if not title and not image_title:
        return None

    return {
        'name':         title,
        'description':  history,
        'releasedate':  year,
        'publisher':    manufacturer,
        'developer':    manufacturer,
        'genre':        genre,
        'players':      players,
        'image_title':  image_title,
        'image_snap':   image_ingame,   # ingame screenshot como snap
        'image_ingame': image_ingame,
        'image_marquee':image_marquee,
        'image_flyer':  image_flyer,
    }

# ---------------------------------------------------------------------------
# Manifest helpers (self-contained copy — 4-column format)
# ---------------------------------------------------------------------------

def load_manifest(path):
    entries = []
    with open(path, encoding='utf-8') as f:
        for line in f:
            line = line.rstrip('\n\r').lstrip('﻿')
            if not line:
                entries.append({'path': '', 'title': '', 'cover2d_url': '', 'popularity': 0})
                continue
            parts = line.split('|')
            path_val  = parts[0].strip()
            title_val = parts[1].strip() if len(parts) > 1 else ''
            cover_val = parts[2].strip() if len(parts) > 2 else ''
            try:
                pop_val = int(parts[3].strip()) if len(parts) > 3 and parts[3].strip() else 0
            except ValueError:
                pop_val = 0
            entries.append({
                'path': path_val,
                'title': title_val,
                'cover2d_url': cover_val,
                'popularity': pop_val,
            })
    return entries


def save_manifest(path, entries):
    with open(path, 'w', encoding='utf-8', newline='\n') as f:
        for e in entries:
            if not e['path']:
                f.write('\n')
            else:
                f.write(
                    f"{e['path']}|{e.get('title','')}|"
                    f"{e.get('cover2d_url','')}|{e.get('popularity', 0) or 0}\n"
                )

# ---------------------------------------------------------------------------
# CSV helpers
# ---------------------------------------------------------------------------

def load_csv(path):
    if not os.path.exists(path):
        return CSV_FIELDNAMES[:], [], {}
    rows = []
    key_index = {}
    with open(path, encoding='utf-8', newline='') as f:
        reader = csv.DictReader(f)
        fieldnames = reader.fieldnames or CSV_FIELDNAMES[:]
        for i, row in enumerate(reader):
            rows.append(dict(row))
            k = row.get('path', '').strip()
            key_index[k] = i
    return fieldnames, rows, key_index


def save_csv(path, fieldnames, rows):
    with open(path, 'w', encoding='utf-8', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames, extrasaction='ignore')
        writer.writeheader()
        for row in rows:
            writer.writerow(row)


def apply_arcade_to_csv_row(row, data):
    """Sobrescreve todos os campos disponíveis no ArcadeDB (não apenas preenche vazios)."""
    if data.get('name'):
        row['name'] = data['name']
    if data.get('publisher'):
        row['publisher'] = data['publisher']
    if data.get('developer'):
        row['developer'] = data['developer']
    if data.get('description'):
        row['description'] = data['description']
    if data.get('releasedate'):
        row['releasedate'] = data['releasedate']
    if data.get('genre'):
        row['genre'] = data['genre']
    if data.get('players'):
        row['players'] = data['players']
    # Imagens
    if data.get('image_title'):
        row['cover2d_url'] = data['image_title']
        row['cover2d']     = data['image_title']
        row['image_url']   = data['image_title']
    if data.get('image_snap'):
        row['thumbnail_url'] = data['image_snap']
    if data.get('image_marquee'):
        row['marquee_url'] = data['image_marquee']
    if data.get('image_flyer'):
        row['cover3d_url'] = data['image_flyer']
        row['cover3d']     = data['image_flyer']


def make_csv_row(data, console_key, filename):
    row = {f: '' for f in CSV_FIELDNAMES}
    row['mnemonico'] = console_key
    row['path']      = filename
    apply_arcade_to_csv_row(row, data)
    return row

# ---------------------------------------------------------------------------
# Main run function (standalone use)
# ---------------------------------------------------------------------------

def run(manifest_path, csv_path=None, limit=None, dry_run=False, reset=False,
        systems=None):
    """
    manifest_path : catalog_manifest.txt
    csv_path      : info_from_hfsplay2.csv (opcional)
    limit         : máx. entradas a processar
    dry_run       : não grava arquivos
    reset         : ignora progresso salvo
    systems       : conjunto de chaves de sistema (default: fbneo + mame2003plus)
    """
    if systems is None:
        systems = ARCADE_SYSTEMS

    state_file = manifest_path + STATE_FILE_SUFFIX
    last_path  = ''
    if not reset and os.path.exists(state_file):
        try:
            st = json.load(open(state_file))
            last_path = st.get('last_path', '')
            print(f"[State] Retomando após: {last_path}")
        except Exception:
            pass

    print(f"\n{'='*55}")
    print(f"Manifest   : {manifest_path}")
    print(f"CSV        : {csv_path or '(não fornecido)'}")
    print(f"Sistemas   : {', '.join(sorted(systems))}")
    print(f"Dry-run    : {'SIM' if dry_run else 'NÃO'}")
    print(f"{'='*55}\n")

    entries = load_manifest(manifest_path)
    arcade_count = sum(
        1 for e in entries
        if e['path'] and parse_path(e['path'])[0].lower() in systems
    )
    print(f"Entradas arcade no manifest: {arcade_count}\n")

    csv_fieldnames, csv_rows, csv_index = CSV_FIELDNAMES[:], [], {}
    if csv_path:
        csv_fieldnames, csv_rows, csv_index = load_csv(csv_path)

    stats = {
        'processed': 0, 'found': 0, 'not_found': 0,
        'manifest_updated': 0, 'title_updated': 0,
        'csv_updated': 0, 'csv_created': 0,
    }

    skipping = bool(last_path)
    processed = 0

    for entry in entries:
        if not entry['path']:
            continue

        console_key, filename = parse_path(entry['path'])
        if console_key.lower() not in systems:
            continue

        if skipping:
            if entry['path'] == last_path:
                skipping = False
            continue

        rom_name = strip_ext(filename)
        print(f"[{stats['processed']+1}] {entry['path']}  (ROM: {rom_name})")

        data = fetch_arcadedb(rom_name)
        time.sleep(0.35)

        if not data:
            print(f"    ✗ Não encontrado no ArcadeDB")
            stats['not_found'] += 1
        else:
            title_img = data.get('image_title', '')
            arc_name  = data.get('name', '')
            print(f"    OK '{arc_name}' -> {title_img or '(sem imagem title)'}")
            stats['found'] += 1

            # Manifest: sobrescreve título e capa sempre
            if not dry_run:
                if arc_name:
                    old = entry.get('title', '')
                    entry['title'] = arc_name
                    if old != arc_name:
                        stats['title_updated'] += 1
                if title_img:
                    entry['cover2d_url'] = title_img
            if title_img:
                stats['manifest_updated'] += 1

            # CSV
            if csv_path:
                if filename in csv_index:
                    idx = csv_index[filename]
                    if not dry_run:
                        apply_arcade_to_csv_row(csv_rows[idx], data)
                    stats['csv_updated'] += 1
                    print(f"    [CSV] Linha atualizada")
                else:
                    new_row = make_csv_row(data, console_key, filename)
                    if not dry_run:
                        csv_rows.append(new_row)
                        csv_index[filename] = len(csv_rows) - 1
                    stats['csv_created'] += 1
                    print(f"    [CSV] Nova linha criada")

        stats['processed'] += 1

        if not dry_run:
            try:
                json.dump(
                    {'last_path': entry['path'], 'timestamp': time.time()},
                    open(state_file, 'w'),
                )
            except Exception:
                pass

        processed += 1
        if limit and processed >= limit:
            print(f"\n[Limit] Atingido limite de {limit} registros.")
            break

    # Persist files
    if not dry_run:
        save_manifest(manifest_path, entries)
        print(f"\nOK Manifest salvo: {manifest_path}")
        if csv_path and (stats['csv_updated'] or stats['csv_created']):
            save_csv(csv_path, csv_fieldnames, csv_rows)
            print(f"OK CSV salvo: {csv_path}")
        if not limit and os.path.exists(state_file):
            os.remove(state_file)

    now = datetime.now()
    lines = [
        '=' * 55,
        f"SUMÁRIO ARCADEDB - {now.strftime('%d/%m/%Y %H:%M:%S')}",
        '=' * 55,
        f"Processados         : {stats['processed']}",
        f"Encontrados         : {stats['found']}",
        f"Não encontrados     : {stats['not_found']}",
        f"Manifest cover2d    : {stats['manifest_updated']}" + (' (dry-run)' if dry_run else ''),
        f"Títulos atualizados : {stats['title_updated']}" + (' (dry-run)' if dry_run else ''),
        '-' * 55,
        'CSV:',
        f"  Linhas atualizadas: {stats['csv_updated']}",
        f"  Linhas criadas    : {stats['csv_created']}",
        '=' * 55,
    ]
    summary = '\n'.join(lines)
    print('\n' + summary)

    fname = f"arcadedb_run_{now.strftime('%Y%m%d_%H%M%S')}.txt"
    try:
        with open(fname, 'w', encoding='utf-8') as f:
            f.write(summary + '\n')
        print(f"Sumário gravado em: {fname}")
    except Exception:
        pass

    return stats


def main():
    parser = argparse.ArgumentParser(
        description='Atualiza manifest e CSV arcade via ArcadeDB (fbneo/mame2003Plus)'
    )
    parser.add_argument('--manifest', default=DEFAULT_MANIFEST,
                        help=f'catalog_manifest.txt (padrão: {DEFAULT_MANIFEST})')
    parser.add_argument('--csv', default=DEFAULT_CSV,
                        help=f'info_from_hfsplay2.csv (padrão: {DEFAULT_CSV})')
    parser.add_argument('--limit', type=int, default=None,
                        help='Máx. registros a processar')
    parser.add_argument('--dry-run', action='store_true',
                        help='Simula sem gravar arquivos')
    parser.add_argument('--reset', action='store_true',
                        help='Ignora progresso salvo e começa do zero')
    args = parser.parse_args()

    if not os.path.exists(args.manifest):
        print(f"ERRO: manifest não encontrado: {args.manifest}")
        sys.exit(1)

    csv_path = args.csv if os.path.exists(args.csv) else None
    if args.csv and not csv_path:
        print(f"Aviso: CSV não encontrado, será criado: {args.csv}")
        csv_path = args.csv

    run(
        manifest_path=args.manifest,
        csv_path=csv_path,
        limit=args.limit,
        dry_run=args.dry_run,
        reset=args.reset,
    )


if __name__ == '__main__':
    main()
