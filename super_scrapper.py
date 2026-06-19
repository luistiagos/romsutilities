"""
run_missing_cover2d_libretro_igdb.py
=====================================
Preenche cover2d_url em entradas de um catalog_manifest_*.txt que ainda não
têm capa, buscando em uma cadeia configurável de providers.

Providers disponíveis:
    arcadedb, libretro, screenscraper, hfsdb, igdb, thegamesdb, hfsplay

Atualiza:
  - O próprio manifest (coluna cover2d_url após '|')
  - O CSV opcional (info_from_hfsplay_*.csv): atualiza campos vazios ou cria
    novo registro para jogos ainda não listados.

NÃO usa banco de dados nem PythonAnywhere.

Uso:
    python run_missing_cover2d_libretro_igdb.py \\
        --manifest catalog_manifest_ps2.txt \\
        --csv info_from_hfsplay_ps2.csv

    python run_missing_cover2d_libretro_igdb.py \
        --manifest catalog_manifest_ps2.txt \
        --providers libretro,screenscraper,hfsdb,igdb,thegamesdb,hfsplay

    python run_missing_cover2d_libretro_igdb.py \\
    IGDB_CLIENT_ID, IGDB_CLIENT_SECRET
    SCREENSCRAPER_DEV_LOGIN ou SCREENSCRAPER_DEV_ID + SCREENSCRAPER_DEV_PASSWORD
    SCREENSCRAPER_USER, SCREENSCRAPER_PASSWORD
    HFS_DEV_LOGIN ou HFSDB_DEV_LOGIN ou HFSDB_USER + HFSDB_PASSWORD
    THEGAMESDB_API_KEY ou GAMESDB_APIKEY
        --limit 50 --dry-run

Variáveis .env opcionais:
    IGDB_CLIENT_ID, IGDB_CLIENT_SECRET
"""

import os
import re
import csv
import sys
import time
import json
import base64
import argparse
import difflib
import requests
import xml.etree.ElementTree as ET
from datetime import datetime
from dotenv import load_dotenv
from urllib.parse import quote, urlencode
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

load_dotenv()

# ---------------------------------------------------------------------------
# Mapeamento console-mnemônico → nome repo Libretro
# ---------------------------------------------------------------------------
CONSOLE_TO_LIBRETRO = {
    'ps2':    ['Sony - PlayStation 2'],
    'ps1':    ['Sony - PlayStation'],
    'psx':    ['Sony - PlayStation'],
    'psp':    ['Sony - PlayStation Portable'],
    'nes':    ['Nintendo - Nintendo Entertainment System'],
    'snes':   ['Nintendo - Super Nintendo Entertainment System'],
    'n64':    ['Nintendo - Nintendo 64'],
    'gba':    ['Nintendo - Game Boy Advance'],
    'gbc':    ['Nintendo - Game Boy Color'],
    'gb':     ['Nintendo - Game Boy'],
    'nds':    ['Nintendo - Nintendo DS'],
    'genesis':['Sega - Mega Drive - Genesis'],
    'megadrive': ['Sega - Mega Drive - Genesis'],
    'saturn': ['Sega - Saturn'],
    'dreamcast': ['Sega - Dreamcast'],
    'gamegear':  ['Sega - Game Gear'],
    'mastersystem': ['Sega - Master System - Mark III'],
    'sms': ['Sega - Master System - Mark III'],
    'gc':     ['Nintendo - GameCube'],
    'ngc':    ['Nintendo - GameCube'],
    'wii':    ['Nintendo - Wii'],
    'xbox':   ['Microsoft - Xbox'],
    'xbox360':['Microsoft - Xbox 360'],
    'atari2600': ['Atari - 2600'],
    'a26':       ['Atari - 2600'],
    'a78':       ['Atari - 7800'],
    'jaguar':    ['Atari - Jaguar'],
    'atarijaguar': ['Atari - Jaguar'],
    'fbneo':     ['FBNeo - Arcade Games'],
    'gg':        ['Sega - Game Gear'],
    'lynx':      ['Atari - Lynx'],
    'mame2003Plus': ['MAME'],
    'megacd':    ['Sega - Mega-CD - Sega CD'],
    'neocd':     ['SNK - Neo Geo CD'],
    'neogeocd':  ['SNK - Neo Geo CD'],
    'ngcd':      ['SNK - Neo Geo CD'],
    'ngp':       ['SNK - Neo Geo Pocket'],
    'pce':       ['NEC - PC Engine - TurboGrafx 16'],
    'ws':        ['Bandai - WonderSwan'],
    '3ds':       ['Nintendo - Nintendo 3DS'],
    'sg1000':       ['Sega - SG-1000'],
    'colecovision': ['Coleco - ColecoVision'],
    'virtualboy':   ['Nintendo - Virtual Boy'],
    'gameandwatch': ['Handheld Electronic Game'],
    'gamewatch':    ['Handheld Electronic Game'],
    'c64':          ['Commodore - 64'],
    'amiga500':     ['Commodore - Amiga'],
    'amiga1200':    ['Commodore - Amiga'],
    'amigacd32':    ['Commodore - CD32'],
    'amigacdtv':    ['Commodore - CDTV'],
    'zxspectrum':   ['Sinclair - ZX Spectrum'],
    'amstradcpc':   ['Amstrad - CPC'],
    'vectrex':      ['GCE - Vectrex'],
    'intellivision':['Mattel - Intellivision'],
    'o2em':         ['Magnavox - Odyssey2'],
    'pokemini':     ['Nintendo - Pokemon Mini'],
    'supervision':  ['Watara - Supervision'],
    'msx':          ['Microsoft - MSX'],
    'msx2':         ['Microsoft - MSX2'],
    '3do':          ['The 3DO Company - 3DO'],
    # --- sistemas adicionais do catalog_manifest ---
    'adam':          ['Coleco - Adam'],
    'advision':      ['Entex - Adventure Vision'],
    'apfm1000':      ['APF - M1000'],
    'apple2':        ['Apple - Apple II'],
    'apple2gs':      ['Apple - Apple IIGS'],
    'aquarius':      ['Mattel - Aquarius'],
    'arcadia':       ['Emerson - Arcadia 2001'],
    'archimedes':    ['Acorn - Archimedes'],
    'arduboy':       ['Arduboy Inc - Arduboy'],
    'astrocade':     ['Bally - Astrocade'],
    'atari800':      ['Atari - 8-bit'],
    'atarist':       ['Atari - ST'],
    'atomiswave':    ['Sammy - Atomiswave'],
    'bbcmicro':      ['Acorn - BBC Micro'],
    'c128':          ['Commodore - 128'],
    'c20':           ['Commodore - VIC-20'],
    'casloopy':      ['Casio - Loopy'],
    'cdi':           ['Philips - CD-i'],
    'channelf':      ['Fairchild - Channel F'],
    'coco':          ['Tandy - Color Computer'],
    'cplus4':        ['Commodore - Plus-4'],
    'crvision':      ['VTech - CreatiVision'],
    'daphne':        ['Daphne'],
    'dos':           ['DOS'],
    'fds':           ['Nintendo - Family Computer Disk System'],
    'fm7':           ['Fujitsu - FM-7'],
    'fmtowns':       ['Fujitsu - FM Towns'],
    'gamate':        ['Bit Corporation - Gamate'],
    'gamecom':       ['Tiger - Game.com'],
    'gamepock':      ['Epoch - Game Pocket Computer'],
    'gmaster':       ['Hartung - Game Master'],
    'gp32':          ['GamePark - GP32'],
    'gx4000':        ['Amstrad - GX4000'],
    'hbmame':        ['MAME'],
    'jaguarcd':      ['Atari - Jaguar CD'],
    'lowresnx':      ['LowRes NX'],
    'mame':          ['MAME'],
    'megadrive-msu': ['Sega - Mega Drive - Genesis'],
    'megaduck':      ['Welback - Mega Duck'],
    'model2':        ['Sega - Model 2'],
    'multivision':   ['Othello - Multivision'],
    'naomi':         ['Sega - NAOMI'],
    'naomi2':        ['Sega - NAOMI 2'],
    'neogeo64':      ['SNK - Neo Geo 64'],
    'oricatmos':     ['Tangerine - Oric Atmos'],
    'pc88':          ['NEC - PC-88'],
    'pc98':          ['NEC - PC-98'],
    'pcfx':          ['NEC - PC-FX'],
    'pegasus':       ['Nintendo - Nintendo Entertainment System'],
    'pet':           ['Commodore - PET'],
    'pico8':         ['Lexaloffle - PICO-8'],
    'ps3':           ['Sony - PlayStation 3'],
    'satellaview':   ['Nintendo - Satellaview'],
    'scummvm':       ['ScummVM'],
    'scv':           ['Epoch - Super Cassette Vision'],
    'segastv':       ['Sega - ST-V'],
    'simcoupe':      ['MGT - SAM Coupe'],
    'snes-msu':      ['Nintendo - Super Nintendo Entertainment System'],
    'spectravideo':  ['Spectravideo - SVI-3x8'],
    'sufami':        ['Nintendo - Sufami Turbo'],
    'supracan':      ['Funtech - Super Acan'],
    'switch':        ['Nintendo - Nintendo Switch'],
    'thomson':       ['Thomson - MO', 'Thomson - TO'],
    'tic80':         ['TIC-80'],
    'triforce':      ['Sega - Triforce'],
    'tutor':         ['Tomy - Tutor'],
    'uzebox':        ['Uzebox'],
    'vc4000':        ['Interton - VC 4000'],
    'vg5k':          ['Philips - VG 5000'],
    'vsmile':        ['VTech - V.Smile'],
    'wasm4':         ['WASM-4'],
    'wiiu':          ['Nintendo - Wii U'],
    'wsc':           ['Bandai - WonderSwan Color'],
    'x1':            ['Sharp - X1'],
    'x68000':        ['Sharp - X68000'],
    'xegs':          ['Atari - XEGS'],
    'zx81':          ['Sinclair - ZX81'],
}

# IGDB platform IDs
IGDB_PLATFORM_MAP = [
    ('playstation 2',   [8]),
    ('playstation portable', [38]),
    ('playstation vita', [46]),
    ('playstation 3',   [9]),
    ('playstation 4',   [48]),
    ('playstation',     [7]),
    ('game boy advance', [24]),
    ('game boy color',  [22]),
    ('game boy',        [33]),
    ('nintendo 64',     [4]),
    ('nintendo 3ds',    [37]),
    ('nintendo ds',     [20]),
    ('super nintendo',  [19]),
    ('nintendo entertainment', [18]),
    ('game & watch',    [307]),
    ('game and watch',  [307]),
    ('gameandwatch',    [307]),
    ('gamewatch',       [307]),
    ('wii u',           [41]),
    ('wii',             [5]),
    ('mega drive',      [29]),
    ('genesis',         [29]),
    ('sega saturn',     [32]),
    ('saturn',          [32]),
    ('dreamcast',       [23]),
    ('game gear',       [35]),
    ('master system',   [64]),
    ('xbox 360',        [12]),
    ('xbox',            [11]),
    ('arcade',          [52]),
    ('fbneo',           [52]),
    ('colecovision',    [68]),
    ('virtual boy',     [87]),
    ('commodore 64',    [15]),
    ('amiga cd32',      [114]),
    ('amigacd32',       [114]),
    ('cd32',            [114]),
    ('amiga500',        [16]),
    ('amiga1200',       [16]),
    ('amigacdtv',       [16]),
    ('amiga',           [16]),
    ('zx spectrum',     [26]),
    ('amstrad cpc',     [25]),
    ('vectrex',         [70]),
    ('intellivision',   [67]),
    ('odyssey 2',       [133]),
    ('odyssey2',        [133]),
    ('videopac',        [133]),
    ('pokemon mini',    [75]),
    ('neo geo cd',      [136]),
    ('neo-geo cd',      [136]),
    ('neogeocd',        [136]),
    ('neocd',           [136]),
    ('ngcd',            [136]),
    ('atari jaguar',    [62]),
    ('jaguar',          [62]),
    ('sg-1000',         [43]),
    ('sega sg',         [43]),
    ('3do',             [50]),
    # --- adicionais ---
    ('dos',             [13]),
    ('atari 8-bit',     [65]),
    ('atari800',        [65]),
    ('xegs',            [65]),
    ('atari st',        [63]),
    ('atarist',         [63]),
    ('fm towns',        [118]),
    ('fmtowns',         [118]),
    ('sharp x68000',    [121]),
    ('x68000',          [121]),
    ('famicom disk',    [51]),
    ('fds',             [51]),
    ('apple ii',        [75]),
    ('apple2',          [75]),
    ('apple iigs',      [75]),
    ('vic-20',          [71]),
    ('vic20',           [71]),
    ('c20',             [71]),
    ('nintendo switch', [130]),
    ('switch',          [130]),
    ('wii u',           [41]),
    ('wiiu',            [41]),
    ('neo geo 64',      [80]),
    ('neogeo64',        [80]),
    ('pc-fx',           [274]),
    ('pcfx',            [274]),
    ('wonderswan color',[45]),
    ('wsc',             [45]),
    ('pc-88',           [149]),
    ('pc88',            [149]),
    ('pc-98',           [98]),
    ('pc98',            [98]),
    ('playstation 3',   [9]),
    ('ps3',             [9]),
    ('zx81',            [26]),
    ('jaguar cd',       [62]),
    ('jaguarcd',        [62]),
    ('satellaview',     [51]),
    ('scummvm',         []),
]

LIBRETRO_BASE = "https://raw.githubusercontent.com/libretro-thumbnails"

CSV_FIELDNAMES = [
    'mnemonico', 'path', 'info_id', 'name', 'publisher', 'description',
    'releasedate', 'genre', 'players', 'developer',
    'image_url', 'video_url', 'marquee_url', 'thumbnail_url', 'manual_url',
    'cover2d_url', 'cover2d', 'cover3d_url', 'cover3d',
]

# ---------------------------------------------------------------------------
# HTTP session (local — sem proxy PythonAnywhere)
# ---------------------------------------------------------------------------

def create_session():
    session = requests.Session()
    retry = Retry(
        total=None, status=4, connect=0, read=0, other=0, redirect=0,
        backoff_factor=1, status_forcelist=[429, 500, 502, 503, 504],
    )
    adapter = HTTPAdapter(max_retries=retry)
    session.mount("http://", adapter)
    session.mount("https://", adapter)
    proxy = (os.environ.get('https_proxy') or os.environ.get('http_proxy')
             or os.environ.get('HTTPS_PROXY') or os.environ.get('HTTP_PROXY'))
    if proxy:
        session.proxies = {'http': proxy, 'https': proxy}
    return session

HTTP = create_session()

# ---------------------------------------------------------------------------
# Nome helpers
# ---------------------------------------------------------------------------

ROM_EXTS = (
    '.chd', '.iso', '.bin', '.cue', '.img', '.mdf', '.sfc', '.smc', '.nes',
    '.gba', '.gbc', '.gb', '.n64', '.z64', '.v64', '.md', '.gen', '.smd',
    '.pbp', '.cso', '.nds', '.3ds', '.cia', '.gcm', '.wbfs', '.wad', '.rom',
    '.sms', '.gg', '.a26', '.a78', '.lnx', '.ws', '.wsc', '.pce', '.ngp', '.ngc',
    # new systems
    '.sg', '.col', '.vb', '.vboy', '.d64', '.z80', '.tzx', '.tap', '.sna',
    '.scl', '.trd', '.cpr', '.sv', '.int', '.vec', '.mgw',
)

def strip_ext(name):
    nl = name.lower()
    for ext in ('.tar.gz', '.zip', '.7z', '.rar') + ROM_EXTS:
        if nl.endswith(ext):
            return name[:-len(ext)]
    return name

def clean_name(filename, aggressive=False):
    name = strip_ext(filename or '')
    while '(' in name:
        name = re.sub(r'\([^)]*\)', '', name)
    while '[' in name:
        name = re.sub(r'\[[^\]]*\]', '', name)
    if aggressive:
        name = re.sub(r'[:\-\'\.!\&]', ' ', name)
        name = re.sub(r'\s+\d+$', '', name)
        name = re.sub(r'^the\s+', '', name, flags=re.IGNORECASE)
    return re.sub(r'\s+', ' ', name).strip().strip('-_ ')

def name_variations(name):
    vs = [name]
    ar = {' 1': ' I', ' 2': ' II', ' 3': ' III', ' 4': ' IV',
          ' 5': ' V', ' 6': ' VI', ' 7': ' VII', ' 8': ' VIII', ' 9': ' IX'}
    for a, r in ar.items():
        if a in name: vs.append(name.replace(a, r))
    for r, a in {v: k for k, v in ar.items()}.items():
        if r in name: vs.append(name.replace(r, a))
    for o, n in [(' and ', ' & '), (' & ', ' and '), (' & ', ' _ '), (' _ ', ' & ')]:
        if o.lower() in name.lower():
            vs.append(re.sub(re.escape(o), n, name, flags=re.IGNORECASE))
    return list(dict.fromkeys(vs))  # dedup preserving order


def fbneo_search_names(rom_stem):
    """Converte código ROM fbneo em variações de nomes pesquisáveis.

    Ex: '1943kai' → ['1943kai', '1943 kai', '1943']
        '3countb' → ['3countb', '3 count b', '3 count']
    """
    names = [rom_stem]
    # inserir espaço entre dígitos e letras
    spaced = re.sub(r'(\d+)([a-z])', r'\1 \2', rom_stem)
    spaced = re.sub(r'([a-z]{2,})(\d)', r'\1 \2', spaced).strip()
    if spaced != rom_stem:
        names.append(spaced)
    # remover sufixo de variante (j=japan, u=usa, b=bootleg, a=alt, w=world)
    base = re.sub(r'[jJuUbBaAwW]$', '', rom_stem).strip()
    if base and base != rom_stem:
        names.append(base)
        spaced_base = re.sub(r'(\d+)([a-z])', r'\1 \2', base)
        spaced_base = re.sub(r'([a-z]{2,})(\d)', r'\1 \2', spaced_base).strip()
        if spaced_base not in names:
            names.append(spaced_base)
    return list(dict.fromkeys(names))


def _is_bad_title(title, filename):
    """True se o título parece ser código ROM (lowercase sem espaços)."""
    if not title:
        return True
    stem = strip_ext(filename)
    if title == stem:
        return True
    # todo lowercase sem espaços = padrão de código ROM
    if re.match(r'^[a-z0-9]+$', title):
        return True
    return False


def parse_provider_order(value):
    providers = []
    raw_items = re.split(r'[,;]', value or DEFAULT_PROVIDER_ORDER)
    for raw in raw_items:
        name = raw.strip().lower()
        if not name:
            continue
        name = PROVIDER_ALIASES.get(name, name)
        if name not in AVAILABLE_PROVIDERS:
            print(f"[Providers] Ignorando provider desconhecido: {raw}")
            continue
        if name not in providers:
            providers.append(name)
    return providers or list(AVAILABLE_PROVIDERS)


def make_provider_result(source, cover_url='', metadata=None, media=None, raw=None,
                         csv_mode='fill'):
    metadata = dict(metadata or {})
    media = dict(media or {})
    cover_url = cover_url or media.get('cover2d_url') or media.get('image_url') or ''
    if cover_url:
        media.setdefault('cover2d_url', cover_url)
        media.setdefault('cover2d', cover_url)
        media.setdefault('image_url', cover_url)
        metadata.setdefault('cover_url', cover_url)
    return {
        'source': source,
        'cover_url': cover_url,
        'metadata': metadata,
        'media': media,
        'raw': raw,
        'csv_mode': csv_mode,
    }


def metadata_has_value(metadata):
    if not metadata:
        return False
    return any((metadata.get(k) or '').strip() if isinstance(metadata.get(k), str) else metadata.get(k)
               for k in ('name', 'publisher', 'developer', 'description', 'releasedate', 'genre', 'players', 'popularity'))


def merge_metadata(current, new_metadata):
    if not new_metadata:
        return current
    if current is None:
        current = {}
    for key, value in new_metadata.items():
        if value and not current.get(key):
            current[key] = value
    return current


def should_query_provider(provider_name, console_key, cover_url, entry, filename,
                          fix_titles=False, fix_popularity=False):
    key = (console_key or '').lower()
    needs_title = fix_titles and _is_bad_title(entry.get('title', ''), filename)
    needs_popularity = fix_popularity and not entry.get('popularity')
    needs_metadata = needs_title or needs_popularity

    if provider_name == 'arcadedb':
        return key in ARCADE_SYSTEM_KEYS
    if provider_name == 'libretro':
        return bool(console_key) and key not in ARCADE_SYSTEM_KEYS and not cover_url
    if provider_name == 'igdb':
        return key not in ARCADE_SYSTEM_KEYS or needs_metadata
    if provider_name in ('screenscraper', 'hfsdb', 'thegamesdb', 'hfsplay'):
        return not cover_url or needs_metadata
    return False


def _metadata_from_standard_game(game_name='', name='', publisher='', developer='',
                                 description='', releasedate='', genre='', players='',
                                 popularity=0, cover_url=''):
    return {
        'cover_url': cover_url or '',
        'name': name or game_name or '',
        'publisher': publisher or '',
        'developer': developer or '',
        'description': description or '',
        'releasedate': releasedate or '',
        'genre': genre or '',
        'players': players or '',
        'popularity': popularity or 0,
    }


# Limiar mínimo de similaridade para aceitar candidato do IGDB.
# 0.0 = qualquer match; 1.0 = match exato após normalização.
IGDB_SIMILARITY_THRESHOLD = 0.62

def _normalize_for_match(s):
    """Normaliza título para comparação: lowercase, sem pontuação, espaços simples,
    remove artigos comuns ('the ', 'a ') no início, troca números arábicos↔romanos."""
    if not s:
        return ''
    s = s.lower()
    s = re.sub(r"[^\w\s]", ' ', s, flags=re.UNICODE)
    s = re.sub(r'\s+', ' ', s).strip()
    s = re.sub(r'^(the|a|an)\s+', '', s)
    return s

def title_similarity(query, candidate):
    """Score 0..1 entre query e candidate. Combina Jaccard de tokens + SequenceMatcher
    + match exato de título principal (antes de ' - ' / ':')."""
    if not query or not candidate:
        return 0.0
    q = _normalize_for_match(query)
    c = _normalize_for_match(candidate)
    if not q or not c:
        return 0.0
    if q == c:
        return 1.0

    # Variações arábico↔romano: se alguma combinação bater 100%, retorna 1.0
    qvs = name_variations(q)
    cvs = name_variations(c)
    for qv in qvs:
        for cv in cvs:
            if qv == cv:
                return 1.0

    # Match de título principal (split ANTES de normalizar p/ preservar '-' e ':')
    def _main(s):
        return re.split(r'\s+[-:]\s+|\s*:\s*', s, maxsplit=1)[0].strip()
    qm = _normalize_for_match(_main(query))
    cm = _normalize_for_match(_main(candidate))
    if qm and cm and qm == cm:
        return 0.95

    # Jaccard de tokens
    qt = set(q.split())
    ct = set(c.split())
    jacc = (len(qt & ct) / len(qt | ct)) if (qt and ct) else 0.0

    # Melhor SequenceMatcher entre variações
    best_ratio = 0.0
    for qv in qvs:
        for cv in cvs:
            r = difflib.SequenceMatcher(None, qv, cv).ratio()
            if r > best_ratio:
                best_ratio = r

    # Peso varia com a razão de tamanhos: tamanhos parecidos → ratio pesa mais
    # (ajuda transliterações tipo "Shougi" vs "Shogi"); tamanhos discrepantes →
    # Jaccard pesa mais (rejeita substring genérico em string longa).
    length_ratio = min(len(q), len(c)) / max(len(q), len(c))
    w_ratio = 0.4 + 0.4 * length_ratio  # 0.4..0.8
    w_jacc = 1.0 - w_ratio
    return w_jacc * jacc + w_ratio * best_ratio

# ---------------------------------------------------------------------------
# Configuração Local (Hardcoded)
# ---------------------------------------------------------------------------

# Credenciais IGDB
DEFAULT_IGDB_CLIENT_ID = 'o5a9ol295axc9x3ypipr4h7smioeo5'
DEFAULT_IGDB_CLIENT_SECRET = 'uxq4nt4q89d973frzfl3lo6nhczmj7'

# Caminhos padrão dos arquivos
DEFAULT_MANIFEST = r'E:\fetchimagers\catalog_manifest_ps1.txt'
DEFAULT_CSV = r'E:\fetchimagers\info_from_hfsplay_ps1.csv'

STATE_FILE_SUFFIX = ".progress.json"

AVAILABLE_PROVIDERS = (
    'arcadedb', 'libretro', 'screenscraper', 'hfsdb', 'igdb', 'thegamesdb', 'hfsplay'
)
DEFAULT_PROVIDER_ORDER = 'arcadedb,libretro,screenscraper,hfsdb,igdb,thegamesdb,hfsplay'
PROVIDER_ALIASES = {
    'arcade': 'arcadedb',
    'arcadeitalia': 'arcadedb',
    'ss': 'screenscraper',
    'screen-scraper': 'screenscraper',
    'hfs': 'hfsdb',
    'hfsdb-token': 'hfsdb',
    'hfsplay-cookies': 'hfsplay',
    'gamesdb': 'thegamesdb',
    'tgdb': 'thegamesdb',
}
ARCADE_SYSTEM_KEYS = {'fbneo', 'mame', 'mame2003plus', 'neogeo'}

SCREENSCRAPER_SYSTEM_IDS = {
    '3do': 29, '3ds': 17, 'amstradcpc': 65, 'atari2600': 26, 'a26': 26,
    'a78': 41, 'jaguar': 27, 'atarijaguar': 27, 'gameandwatch': 52,
    'gamewatch': 52, 'c64': 66,
    'amiga500': 64, 'amiga1200': 111, 'amigacd32': 130, 'amigacdtv': 129,
    'colecovision': 48, 'dreamcast': 23,
    'fbneo': 75, 'mame': 75, 'mame2003plus': 75, 'gamegear': 21, 'gg': 21,
    'gb': 9, 'gba': 12, 'gbc': 10, 'gc': 13, 'ngc': 13, 'genesis': 1,
    'megadrive': 1, 'intellivision': 115, 'lynx': 28, 'mastersystem': 2,
    'sms': 2, 'megacd': 20, 'neocd': 70, 'neogeocd': 70, 'ngcd': 70,
    'msx': 113, 'msx2': 116, 'n64': 14,
    'nds': 15, 'nes': 3, 'ngp': 25, 'pce': 31, 'pokemini': 211,
    'ps1': 57, 'psx': 57, 'ps2': 58, 'psp': 61, 'psvita': 62,
    'saturn': 22, 'sg1000': 109, 'snes': 4, 'supervision': 207,
    'vectrex': 102, 'virtualboy': 11, 'wii': 16, 'ws': 45, 'xbox': 32,
    'xbox360': 33, 'zxspectrum': 76,
    # --- adicionais ---
    'adam': 51,        'advision': 78,     'apfm1000': 63,
    'apple2': 86,      'apple2gs': 86,     'aquarius': 219,
    'arcadia': 53,     'archimedes': 84,   'arduboy': 263,
    'astrocade': 44,   'atari800': 43,     'atarist': 42,
    'bbcmicro': 90,    'c20': 73,          'cdi': 117,
    'channelf': 68,    'coco': 144,        'crvision': 218,
    'daphne': 49,      'dos': 135,         'fds': 106,
    'fm7': 97,         'fmtowns': 98,      'gamate': 92,
    'gamecom': 121,    'gp32': 69,         'gx4000': 87,
    'hbmame': 75,      'jaguarcd': 171,    'mame': 75,
    'megadrive-msu': 1,'naomi': 56,        'neogeo64': 142,
    'oricatmos': 131,  'pc88': 89,         'pc98': 208,
    'pcfx': 71,        'pet': 240,         'pico8': 234,
    'ps3': 59,         'satellaview': 107, 'scummvm': 123,
    'scv': 67,         'segastv': 55,      'simcoupe': 213,
    'snes-msu': 4,     'sufami': 108,      'switch': 225,
    'thomson': 141,    'tutor': 94,        'vc4000': 124,
    'wiiu': 18,        'wsc': 46,          'x1': 88,
    'x68000': 79,      'zx81': 77,
}

HFSDB_SYSTEM_IDS = {
    '3do': ['82826'], '3ds': ['148845'], 'amstradcpc': ['239404'],
    'atari2600': ['84224'], 'a26': ['84224'], 'a78': ['84225'],
    'jaguar': ['84220'], 'atarijaguar': ['84220'],
    'gameandwatch': ['190542'], 'gamewatch': ['190542'],
    'c64': ['168000'], 'amiga500': ['36003'], 'amiga1200': ['36003'],
    'amigacd32': ['136126'], 'amigacdtv': ['35808'],
    'colecovision': ['83499'], 'dreamcast': ['83702'],
    'fbneo': ['29794'], 'mame': ['29794'], 'mame2003plus': ['29794'],
    'gamegear': ['33807'], 'gg': ['33807'], 'gb': ['36022'],
    'gba': ['89234'], 'gbc': ['89235'], 'gc': ['82825'], 'ngc': ['82825'],
    'genesis': ['33149'], 'megadrive': ['33149'], 'intellivision': ['84444'],
    'lynx': ['33756'], 'mastersystem': ['82166'], 'sms': ['82166'],
    'megacd': ['83493'], 'neocd': ['237944'], 'neogeocd': ['237944'],
    'ngcd': ['237944'], 'msx': ['113089'], 'n64': ['32765'],
    'nds': ['98132'], 'nes': ['36012'], 'ngp': ['33980'], 'pce': ['30273'],
    'ps1': ['82937'], 'psx': ['82937'], 'ps2': ['83494'], 'psp': ['91845'],
    'psvita': ['91844'], 'saturn': ['82924'], 'sg1000': ['75225'],
    'snes': ['82351'], 'supervision': ['190515'], 'vectrex': ['80424'],
    'virtualboy': ['36396'], 'wii': ['89530'], 'ws': ['36312'],
    'xbox': ['144719'], 'xbox360': ['145692'], 'zxspectrum': ['100295'],
    # --- adicionais ---
    'atari800': ['84222'],  'atarist': ['84223'],   'dos': ['100085'],
    'fds': ['189171'],      'jaguarcd': ['84221'],  'mame': ['29794'],
    'megadrive-msu': ['33149'], 'naomi': ['29794'], 'ps3': ['83935'],
    'snes-msu': ['82351'],  'sufami': ['189173'],   'wiiu': ['91833'],
    'wsc': ['36396'],       'x68000': ['103785'],   'zx81': ['100296'],
}

THEGAMESDB_SYSTEM_IDS = {
    '3do': ['25'], '3ds': ['4912'], 'amstradcpc': ['4914'],
    'atari2600': ['22'], 'a26': ['22'], 'a78': ['27'], 'c64': ['40'],
    'amiga500': ['4911'], 'amiga1200': ['4911'], 'amigacd32': ['4947'],
    'amigacdtv': ['4911'],
    'gameandwatch': ['4950'], 'gamewatch': ['4950'],
    'jaguar': ['28'], 'atarijaguar': ['28'], 'colecovision': ['31'],
    'dreamcast': ['16'], 'fbneo': ['23'],
    'mame': ['23'], 'mame2003plus': ['23'], 'gamegear': ['20'], 'gg': ['20'],
    'gb': ['4'], 'gba': ['5'], 'gbc': ['41'], 'gc': ['2'], 'ngc': ['2'],
    'genesis': ['18'], 'megadrive': ['36'], 'intellivision': ['32'],
    'lynx': ['4924'], 'mastersystem': ['35'], 'sms': ['35'], 'megacd': ['21'],
    'neocd': ['4956'], 'neogeocd': ['4956'], 'ngcd': ['4956'],
    'msx': ['4929'], 'n64': ['3'], 'nds': ['8'], 'nes': ['7'], 'ngp': ['4922'],
    'pce': ['34'], 'pokemini': ['4957'], 'ps1': ['10'], 'psx': ['10'],
    'ps2': ['11'], 'psp': ['13'], 'psvita': ['39'], 'saturn': ['17'],
    'sg1000': ['4949'], 'snes': ['6'], 'supervision': ['4959'],
    'vectrex': ['4939'], 'virtualboy': ['4918'], 'wii': ['9'], 'ws': ['4925'],
    'xbox': ['14'], 'xbox360': ['15'], 'zxspectrum': ['4913'],
    # --- adicionais ---
    'apple2': ['4942'],    'atari800': ['4943'],   'atarist': ['4955'],
    'bbcmicro': ['4944'],  'c20': ['4945'],        'cdi': ['4962'],
    'channelf': ['4928'],  'coco': ['4941'],       'dos': ['1'],
    'fds': ['4936'],       'fm7': ['4964'],        'fmtowns': ['4965'],
    'gamate': ['4962'],    'gp32': ['4969'],       'hbmame': ['23'],
    'jaguarcd': ['4929'],  'mame': ['23'],         'megadrive-msu': ['36'],
    'naomi': ['23'],       'neogeo64': ['4961'],   'pc88': ['4938'],
    'pc98': ['4937'],      'pcfx': ['4930'],       'pet': ['4940'],
    'ps3': ['12'],         'satellaview': ['4917'],'scummvm': ['4960'],
    'scv': ['4958'],       'simcoupe': ['4963'],   'snes-msu': ['6'],
    'sufami': ['4966'],    'switch': ['4971'],     'wiiu': ['38'],
    'wsc': ['4926'],       'x68000': ['4932'],     'zx81': ['4953'],
}

HFSPLAY_TARGET_SYSTEM_MAP = {
    'ps2': 'playstation 2', 'ps1': 'playstation', 'psx': 'playstation',
    'psp': 'playstation portable', '3ds': 'nintendo 3ds', 'nds': 'nintendo ds',
    'gba': 'game boy advance', 'gbc': 'game boy color', 'gb': 'game boy',
    'snes': 'super nintendo', 'nes': 'nintendo entertainment system',
    'n64': 'nintendo 64', 'genesis': 'sega mega drive', 'megadrive': 'sega mega drive',
    'md': 'sega mega drive', 'mastersystem': 'master system', 'sms': 'master system',
    'gamegear': 'game gear', 'gg': 'game gear', 'saturn': 'sega saturn',
    'dreamcast': 'dreamcast', 'xbox360': 'xbox 360', 'xbox': 'xbox',
    'atari2600': 'atari 2600', 'a26': 'atari 2600', 'a78': 'atari 7800',
    'jaguar': 'atari jaguar', 'atarijaguar': 'atari jaguar',
    'fbneo': 'arcade', 'mame2003plus': 'mame', 'lynx': 'atari lynx',
    'gameandwatch': 'game & watch', 'gamewatch': 'game & watch',
    'amiga500': 'amiga', 'amiga1200': 'amiga',
    'amigacd32': 'amiga cd32', 'amigacdtv': 'cdtv',
    'megacd': 'sega cd', 'gc': 'gamecube', 'ngc': 'gamecube',
    'o2em': 'odyssey 2',
    'neocd': 'neo-geo cd', 'neogeocd': 'neo-geo cd', 'ngcd': 'neo-geo cd',
    'ngp': 'neo geo pocket', 'pce': 'pc engine', 'ws': 'wonderswan',
    # --- adicionais ---
    'apple2': 'apple ii',          'apple2gs': 'apple iigs',
    'atari800': 'atari 8-bit',     'atarist': 'atari st',
    'bbcmicro': 'bbc micro',       'c20': 'vic-20',
    'c128': 'commodore 128',       'cdi': 'philips cd-i',
    'channelf': 'channel f',       'coco': 'color computer',
    'cplus4': 'commodore plus/4',  'dos': 'pc',
    'fds': 'famicom disk system',  'fm7': 'fujitsu fm-7',
    'fmtowns': 'fm towns',         'gp32': 'gp32',
    'hbmame': 'mame',              'mame': 'mame',
    'megadrive-msu': 'sega mega drive', 'naomi': 'naomi',
    'oricatmos': 'oric',           'pc88': 'pc-8800',
    'pc98': 'pc-98',               'pcfx': 'pc-fx',
    'pet': 'commodore pet',        'ps3': 'playstation 3',
    'scummvm': 'scummvm',          'snes-msu': 'super nintendo',
    'sufami': 'sufami turbo',      'switch': 'nintendo switch',
    'thomson': 'thomson mo',       'wiiu': 'wii u',
    'wsc': 'wonderswan color',     'x1': 'sharp x1',
    'x68000': 'sharp x68000',      'zx81': 'zx81',
}

# ---------------------------------------------------------------------------
# Libretro
# ---------------------------------------------------------------------------

def fetch_libretro_cover(filename, game_name, console_key):
    system_names = CONSOLE_TO_LIBRETRO.get(console_key.lower(), [])
    if not system_names:
        return None

    base_name = clean_name(game_name)
    variations = [strip_ext(filename)]
    for v in name_variations(strip_ext(filename)):
        if v not in variations:
            variations.append(v)
    for v in name_variations(base_name):
        if v not in variations:
            variations.append(v)
    if clean_name(game_name, aggressive=True) not in variations:
        variations.append(clean_name(game_name, aggressive=True))

    for system in system_names:
        repo = system.replace(' ', '_')
        base_url = f"{LIBRETRO_BASE}/{repo}/master/Named_Boxarts"
        for var in variations:
            if not var:
                continue
            for ext in ('.png', '.jpg'):
                url = f"{base_url}/{quote(var)}{ext}"
                try:
                    r = HTTP.head(url, timeout=10)
                    if r.status_code == 200:
                        print(f"    [Libretro] OK {url}")
                        return url
                except Exception:
                    continue
    return None


# ---------------------------------------------------------------------------
# ScreenScraper
# ---------------------------------------------------------------------------

def _screenscraper_dev_query():
    raw = (os.environ.get('SCREENSCRAPER_DEV_LOGIN') or '').strip()
    if raw:
        return raw.lstrip('?&')

    dev_id = (os.environ.get('SCREENSCRAPER_DEV_ID') or '').strip()
    dev_password = (os.environ.get('SCREENSCRAPER_DEV_PASSWORD') or '').strip()
    softname = (os.environ.get('SCREENSCRAPER_SOFTNAME') or 'Retrobat-Emulationstation').strip()
    if not dev_id or not dev_password:
        return ''

    return urlencode({'devid': dev_id, 'devpassword': dev_password, 'softname': softname})


def _screenscraper_user_query():
    user = (os.environ.get('SCREENSCRAPER_USER') or os.environ.get('ScreenScraperUser') or '').strip()
    password = (os.environ.get('SCREENSCRAPER_PASSWORD') or os.environ.get('ScreenScraperPass') or '').strip()
    if not user or not password:
        return ''
    return urlencode({'ssid': user, 'sspassword': password})


def _ss_text(node, default=''):
    return (node.text or '').strip() if node is not None else default


def _ss_child_by_attr(parent, tag, attr, values):
    if parent is None:
        return None
    for value in values:
        for node in parent.findall(tag):
            if node.attrib.get(attr, '') == value:
                return node
    return None


def _ss_find_media(media_list, media_names, language='en', region='us'):
    if media_list is None:
        return ''
    region_values = [language, region, 'wor', 'us', 'eu', 'jp', 'ss', 'cus', '']
    for media_name in media_names:
        medias = [node for node in media_list.findall('media') if node.attrib.get('type') == media_name]
        for region_value in region_values:
            for media in medias:
                if media.attrib.get('region', '') == region_value:
                    return _ss_text(media)
    return ''


def fetch_screenscraper_data(filename, game_name, console_key):
    dev_query = _screenscraper_dev_query()
    system_id = SCREENSCRAPER_SYSTEM_IDS.get((console_key or '').lower())
    if not dev_query or not system_id:
        return None

    query_name = clean_name(game_name or filename, aggressive=True) or clean_name(filename)
    params = {
        'output': 'xml',
        'recherche': query_name,
        'systemeid': str(system_id),
    }
    user_query = _screenscraper_user_query()
    query = dev_query
    if user_query:
        query += '&' + user_query
    query += '&' + urlencode(params)
    url = f'https://api.screenscraper.fr/api2/jeuRecherche.php?{query}'

    try:
        r = HTTP.get(url, timeout=20)
        if r.status_code in (401, 403):
            print("    [ScreenScraper] credenciais ausentes ou invalidas")
            return None
        r.raise_for_status()
        root = ET.fromstring(r.text)
    except Exception as e:
        print(f"    [ScreenScraper] Erro '{query_name}': {e}")
        return None

    games_parent = root.find('jeux') or root
    games = games_parent.findall('jeu')
    if not games:
        return None

    best_game = None
    best_score = 0.0
    for game in games:
        title_node = _ss_child_by_attr(game.find('noms'), 'nom', 'region', ['us', 'wor', 'ss', 'eu', 'jp', ''])
        title = _ss_text(title_node)
        score = title_similarity(query_name, title)
        if score > best_score:
            best_score = score
            best_game = game

    if best_game is None or best_score < IGDB_SIMILARITY_THRESHOLD:
        return None

    language = (os.environ.get('SCRAPER_LANGUAGE') or 'en').split('_', 1)[0].lower()
    region = (os.environ.get('SCRAPER_REGION') or 'us').lower()
    title = _ss_text(_ss_child_by_attr(best_game.find('noms'), 'nom', 'region', [region, 'wor', 'us', 'ss', 'eu', 'jp', '']))
    description = _ss_text(_ss_child_by_attr(best_game.find('synopsis'), 'synopsis', 'langue', [language, 'en', 'wor']))
    genre = _ss_text(_ss_child_by_attr(best_game.find('genres'), 'genre', 'langue', [language, 'en']))
    releasedate = _ss_text(_ss_child_by_attr(best_game.find('dates'), 'date', 'region', [region, 'wor', 'us', 'ss', 'eu', 'jp']))
    if len(releasedate) > 10:
        releasedate = releasedate[:10]

    medias = best_game.find('medias')
    cover_url = _ss_find_media(medias, ['box-2D', 'box-3D'], language, region)
    thumbnail_url = _ss_find_media(medias, ['ss', 'sstitle'], language, region)
    marquee_url = _ss_find_media(medias, ['wheel', 'wheel-hd', 'wheel-steel', 'wheel-carbon', 'screenmarqueesmall', 'screenmarquee'], language, region)
    manual_url = _ss_find_media(medias, ['manuel'], language, region)

    metadata = _metadata_from_standard_game(
        game_name=query_name,
        name=title,
        publisher=_ss_text(best_game.find('editeur')).replace('&nbsp;', ' '),
        developer=_ss_text(best_game.find('developpeur')).replace('&nbsp;', ' '),
        description=description,
        releasedate=releasedate,
        genre=genre,
        players=_ss_text(best_game.find('joueurs')),
        cover_url=cover_url,
    )
    media = {
        'cover2d_url': cover_url,
        'cover2d': cover_url,
        'image_url': cover_url or thumbnail_url,
        'thumbnail_url': thumbnail_url,
        'marquee_url': marquee_url,
        'manual_url': manual_url,
    }
    print(f"    [ScreenScraper] OK {metadata.get('name') or query_name} -> {cover_url or '(sem capa)'}")
    return make_provider_result('screenscraper', cover_url, metadata, media)


# ---------------------------------------------------------------------------
# HfsDB (token API used by RetroBat)
# ---------------------------------------------------------------------------

_HFSDB_TOKEN = {'token': None, 'expires_at': 0}

def _hfsdb_login():
    raw = (os.environ.get('HFS_DEV_LOGIN') or os.environ.get('HFSDB_DEV_LOGIN') or '').strip()
    if raw:
        return raw
    user = (os.environ.get('HFSDB_USER') or '').strip()
    password = (os.environ.get('HFSDB_PASSWORD') or '').strip()
    if user and password:
        return f'{user}:{password}'
    return ''

def get_hfsdb_token():
    if _HFSDB_TOKEN['token'] and time.time() < _HFSDB_TOKEN['expires_at'] - 60:
        return _HFSDB_TOKEN['token']

    login = _hfsdb_login()
    if not login or ':' not in login:
        return None

    user, password = login.split(':', 1)
    basic = base64.b64encode(login.encode('utf-8')).decode('ascii')
    headers = {
        'Authorization': f'Basic {basic}',
        'Accept': 'application/json',
    }
    try:
        r = HTTP.post(
            'https://db.hfsplay.fr/api/v1/auth/token',
            headers=headers,
            data={'username': user, 'password': password},
            timeout=20,
        )
        r.raise_for_status()
        data = r.json()
        token = data.get('token')
        if not token:
            return None
        _HFSDB_TOKEN['token'] = token
        _HFSDB_TOKEN['expires_at'] = time.time() + 1800
        print('[HfsDB] Token obtido.')
        return token
    except Exception as e:
        print(f'[HfsDB] Erro ao obter token: {e}')
        return None

def _hfsdb_title(game):
    for key in ('name_en', 'name_fr', 'title', 'name'):
        value = game.get(key) if isinstance(game, dict) else ''
        if value:
            return str(value)
    return ''

def _hfsdb_description(game):
    for key in ('description_en', 'description_fr', 'description'):
        value = game.get(key) if isinstance(game, dict) else ''
        if value:
            return str(value)
    return ''

def _hfsdb_metadata_value(game, wanted_names):
    wanted = set(wanted_names)
    for item in game.get('metadata', []) or []:
        if not isinstance(item, dict):
            continue
        name = str(item.get('name') or '')
        value = str(item.get('value') or '').strip()
        if name in wanted and value:
            return value
    return ''

def _hfsdb_release_date(game):
    for key in ('released_at_WORLD', 'released_at_US', 'released_at_PAL', 'released_at_JPN', 'releasedate'):
        value = str(game.get(key) or '').strip()
        if value:
            return value[:10]
    return ''

def _hfsdb_find_media(game, tags):
    medias = game.get('medias', []) if isinstance(game, dict) else []
    if not isinstance(medias, list):
        return ''

    for tag in tags:
        tag_name, _, tag_type = tag.partition('/')
        for media in medias:
            if not isinstance(media, dict):
                continue
            if str(media.get('type') or '') != tag_name:
                continue
            url = str(media.get('file') or '').strip()
            if not url:
                continue
            if not tag_type:
                return url

            metadata = media.get('metadata', []) or []
            for item in metadata if isinstance(metadata, list) else []:
                if not isinstance(item, dict):
                    continue
                if item.get('name') == f'{tag_name}type' and item.get('value') == tag_type:
                    return url
            if str(media.get('description') or '') == tag_type:
                return url
    return ''

def _hfsdb_media_map(game):
    cover_url = _hfsdb_find_media(game, ['cover2d/front', 'cover2d', 'artwork/Flyer', 'cover3d'])
    thumbnail_url = _hfsdb_find_media(game, ['screenshot/in game', 'screenshot/title', 'screenshot'])
    marquee_url = _hfsdb_find_media(game, ['wheel', 'artwork/Marquee'])
    manual_url = _hfsdb_find_media(game, ['manual'])
    cover3d_url = _hfsdb_find_media(game, ['cover3d'])
    return {
        'cover2d_url': cover_url,
        'cover2d': cover_url,
        'image_url': cover_url or thumbnail_url,
        'thumbnail_url': thumbnail_url,
        'marquee_url': marquee_url,
        'manual_url': manual_url,
        'cover3d_url': cover3d_url,
        'cover3d': cover3d_url,
    }

def _pick_best_hfsdb_result(query, data):
    results = data.get('results', []) if isinstance(data, dict) else []
    if not isinstance(results, list) or not results:
        return None
    best_game = None
    best_score = 0.0
    for game in results:
        if not isinstance(game, dict):
            continue
        score = title_similarity(query, _hfsdb_title(game))
        if score > best_score:
            best_score = score
            best_game = game
    if best_game and best_score >= IGDB_SIMILARITY_THRESHOLD:
        return best_game
    return results[0] if len(results) == 1 else None

def fetch_hfsdb_data(filename, game_name, console_key):
    token = get_hfsdb_token()
    if not token:
        return None

    key = (console_key or '').lower()
    query = clean_name(filename) or game_name
    base_url = 'https://db.hfsplay.fr/api/v1/games'
    headers = {'Authorization': f'Token {token}', 'Accept': 'application/json'}

    urls = []
    if key in ARCADE_SYSTEM_KEYS:
        urls.append(f'{base_url}?medias__description={quote(strip_ext(filename))}&system_id=29794')
    else:
        system_ids = HFSDB_SYSTEM_IDS.get(key, [])
        for system_id in system_ids:
            urls.append(f'{base_url}?search={quote(query)}&system={quote(system_id)}&limit=25')
        if not urls:
            urls.append(f'{base_url}?search={quote(query)}&limit=25')

    for url in urls:
        try:
            r = HTTP.get(url, headers=headers, timeout=25)
            if r.status_code in (401, 403):
                print('    [HfsDB] token recusado')
                return None
            r.raise_for_status()
            data = r.json()
        except Exception as e:
            print(f"    [HfsDB] Erro '{query}': {e}")
            continue

        game = _pick_best_hfsdb_result(query, data)
        if not game:
            continue

        media = _hfsdb_media_map(game)
        cover_url = media.get('cover2d_url') or media.get('image_url') or ''
        publisher = game.get('publisher') or _hfsdb_metadata_value(game, ['editor', 'manufacturer'])
        developer = game.get('developer') or _hfsdb_metadata_value(game, ['developer'])
        metadata = _metadata_from_standard_game(
            game_name=query,
            name=_hfsdb_title(game),
            publisher=str(publisher or ''),
            developer=str(developer or ''),
            description=_hfsdb_description(game),
            releasedate=_hfsdb_release_date(game),
            genre=str(game.get('genre') or _hfsdb_metadata_value(game, ['genre']) or ''),
            players=str(game.get('players') or _hfsdb_metadata_value(game, ['players']) or '').replace(' joueurs', '').replace(' joueur', '').replace('+ de ', ''),
            cover_url=cover_url,
        )
        print(f"    [HfsDB] OK {metadata.get('name') or query} -> {cover_url or '(sem capa)'}")
        return make_provider_result('hfsdb', cover_url, metadata, media)

    return None

# ---------------------------------------------------------------------------
# IGDB
# ---------------------------------------------------------------------------

_TOKEN = {'access_token': None, 'expires_at': 0}

def get_igdb_token(client_id, client_secret):
    global _TOKEN
    if not client_id or not client_secret:
        return None
    if _TOKEN['access_token'] and time.time() < _TOKEN['expires_at'] - 60:
        return _TOKEN['access_token']
    try:
        r = HTTP.post('https://id.twitch.tv/oauth2/token', timeout=15,
                      params={'client_id': client_id, 'client_secret': client_secret,
                              'grant_type': 'client_credentials'})
        r.raise_for_status()
        d = r.json()
        _TOKEN['access_token'] = d['access_token']
        _TOKEN['expires_at'] = time.time() + d.get('expires_in', 3600)
        print("[IGDB] Token obtido.")
        return _TOKEN['access_token']
    except Exception as e:
        print(f"[IGDB] Erro ao obter token: {e}")
        return None

def get_igdb_platform_ids(console_key):
    key = console_key.lower()
    systems = CONSOLE_TO_LIBRETRO.get(key, [])
    combined = ' '.join(systems + [key]).lower()
    for kw, ids in IGDB_PLATFORM_MAP:
        if kw in combined:
            return ids
    return []

def fetch_igdb_data(game_name, client_id, client_secret, platform_ids=None):
    """Retorna dict com cover_url e metadados, ou None."""
    token = get_igdb_token(client_id, client_secret)
    if not token:
        return None

    headers = {
        'Client-ID': client_id,
        'Authorization': f'Bearer {token}',
        'Accept': 'application/json',
    }

    base = clean_name(game_name)
    variants = [base] + name_variations(base)
    if clean_name(game_name, aggressive=True) not in variants:
        variants.append(clean_name(game_name, aggressive=True))

    for variant in variants:
        if not variant:
            continue
        try:
            pf = ''
            if platform_ids:
                pf = f'where platforms = ({",".join(str(p) for p in platform_ids)});'
            query = (
                f'fields id,name,cover,first_release_date,genres.name,'
                f'involved_companies.company.name,involved_companies.developer,'
                f'summary,game_modes.name,platforms,total_rating_count,follows,rating;'
                f' search "{variant.replace(chr(34), "")}"; {pf} limit 10;'
            )
            r = HTTP.post('https://api.igdb.com/v4/games', headers=headers, data=query, timeout=15)
            r.raise_for_status()
            games = r.json()
            if not games:
                continue

            # Filtra por plataforma (se informada) e escolhe o melhor por similaridade
            best_game = None
            best_score = 0.0
            for cand in games:
                if not isinstance(cand, dict):
                    continue
                if platform_ids and cand.get('platforms'):
                    if not any(p in platform_ids for p in cand['platforms']):
                        continue
                cname = cand.get('name', '')
                score = title_similarity(variant, cname)
                # desempate: maior popularidade ganha em scores próximos
                pop = int(cand.get('total_rating_count') or cand.get('follows') or 0)
                # peso pequeno de popularidade (até +0.05) para desempatar
                eff = score + min(pop, 1000) / 20000.0
                if eff > best_score:
                    best_score = eff
                    best_game = cand

            if not best_game or best_score < IGDB_SIMILARITY_THRESHOLD:
                top = games[0].get('name', '?') if games else '?'
                print(f"    [IGDB] '{variant}' rejeitado (melhor='{top}' score={best_score:.2f})")
                continue

            game = best_game

            cover_url = None
            cover_id = game.get('cover')
            if cover_id:
                cr = HTTP.post('https://api.igdb.com/v4/covers', headers=headers,
                               data=f'fields image_id; where id = {cover_id};', timeout=15)
                if cr.ok and cr.json():
                    iid = cr.json()[0]['image_id']
                    cover_url = f'https://images.igdb.com/igdb/image/upload/t_cover_big/{iid}.jpg'

            # Metadados
            publisher = ''
            developer = ''
            for ic in game.get('involved_companies', []):
                if not isinstance(ic, dict):
                    continue
                cname = ic.get('company', {}).get('name', '') if isinstance(ic.get('company'), dict) else ''
                if ic.get('developer') and not developer:
                    developer = cname
                elif not ic.get('developer') and not publisher:
                    publisher = cname

            releasedate = ''
            ts = game.get('first_release_date')
            if ts:
                releasedate = datetime.utcfromtimestamp(ts).strftime('%Y-%m-%d')

            genre = ', '.join(g['name'] for g in game.get('genres', []) if isinstance(g, dict))

            popularity = int(game.get('total_rating_count') or game.get('follows') or 0)

            result = {
                'cover_url': cover_url,
                'name': game.get('name', ''),
                'publisher': publisher,
                'developer': developer,
                'description': game.get('summary', ''),
                'releasedate': releasedate,
                'genre': genre,
                'players': '',
                'popularity': popularity,
            }
            pop_str = f" pop={popularity}" if popularity else ""
            if cover_url:
                print(f"    [IGDB] OK {game.get('name')}{pop_str} -> {cover_url}")
            else:
                print(f"    [IGDB] OK '{game.get('name')}'{pop_str} (sem capa)")
            return result

        except Exception as e:
            print(f"    [IGDB] Erro '{variant}': {e}")
            continue

    return None


# ---------------------------------------------------------------------------
# TheGamesDB
# ---------------------------------------------------------------------------

def _thegamesdb_api_key():
    return (os.environ.get('THEGAMESDB_API_KEY') or os.environ.get('GAMESDB_APIKEY') or '').strip()


def _tgdb_platform_ids(console_key):
    return THEGAMESDB_SYSTEM_IDS.get((console_key or '').lower(), [])


def _tgdb_games_list(data):
    games = data.get('data', {}).get('games', []) if isinstance(data, dict) else []
    if isinstance(games, dict):
        games = list(games.values())
    return games if isinstance(games, list) else []


def _tgdb_pick_best_game(query, games):
    best_game = None
    best_score = 0.0
    for game in games:
        if not isinstance(game, dict):
            continue
        title = str(game.get('game_title') or game.get('name') or '')
        score = title_similarity(query, title)
        if score > best_score:
            best_score = score
            best_game = game
    if best_game and best_score >= IGDB_SIMILARITY_THRESHOLD:
        return best_game
    return games[0] if len(games) == 1 else None


def _tgdb_boxart_url(data, game_id):
    boxart = data.get('include', {}).get('boxart', {}) if isinstance(data, dict) else {}
    if not isinstance(boxart, dict):
        return ''
    base_url = boxart.get('base_url', {}) or {}
    base = base_url.get('thumb') or base_url.get('large') or base_url.get('original') or ''
    images_by_game = boxart.get('data', {}) or {}
    images = images_by_game.get(str(game_id), []) if isinstance(images_by_game, dict) else []
    if isinstance(images, dict):
        images = [images]
    if not isinstance(images, list):
        return ''

    chosen = None
    for image in images:
        if not isinstance(image, dict):
            continue
        if image.get('type') == 'boxart' and image.get('side') == 'front':
            chosen = image
            break
    if chosen is None:
        chosen = next((image for image in images if isinstance(image, dict) and image.get('filename')), None)
    if not chosen:
        return ''
    filename = str(chosen.get('filename') or '').strip()
    if not filename:
        return ''
    return base + filename if base else filename


def _tgdb_string_list(value):
    if isinstance(value, str):
        return value
    if isinstance(value, list):
        return ', '.join(str(v) for v in value if isinstance(v, str))
    return ''


def fetch_thegamesdb_data(filename, game_name, console_key):
    api_key = _thegamesdb_api_key()
    if not api_key:
        return None

    query = clean_name(game_name or filename, aggressive=True) or clean_name(filename)
    params = {
        'apikey': api_key,
        'fields': 'players,publishers,genres,overview,last_updated,rating,platform,coop,youtube,alternates',
        'include': 'boxart',
        'name': query,
    }
    platform_ids = _tgdb_platform_ids(console_key)
    if platform_ids:
        params['filter[platform]'] = ','.join(platform_ids)

    try:
        r = HTTP.get('https://api.thegamesdb.net/v1/Games/ByGameName', params=params, timeout=25)
        if r.status_code in (401, 403):
            print('    [TheGamesDB] API key recusada')
            return None
        r.raise_for_status()
        data = r.json()
    except Exception as e:
        print(f"    [TheGamesDB] Erro '{query}': {e}")
        return None

    games = _tgdb_games_list(data)
    game = _tgdb_pick_best_game(query, games)
    if not game:
        return None

    game_id = game.get('id')
    cover_url = _tgdb_boxart_url(data, game_id) if game_id is not None else ''
    metadata = _metadata_from_standard_game(
        game_name=query,
        name=str(game.get('game_title') or ''),
        publisher=_tgdb_string_list(game.get('publishers')),
        developer=_tgdb_string_list(game.get('developers')),
        description=str(game.get('overview') or ''),
        releasedate=str(game.get('release_date') or '')[:10],
        genre=_tgdb_string_list(game.get('genres')),
        players=str(game.get('players') or ''),
        cover_url=cover_url,
    )
    media = {
        'cover2d_url': cover_url,
        'cover2d': cover_url,
        'image_url': cover_url,
    }
    print(f"    [TheGamesDB] OK {metadata.get('name') or query} -> {cover_url or '(sem capa)'}")
    return make_provider_result('thegamesdb', cover_url, metadata, media)

# ---------------------------------------------------------------------------
# Manifest helpers
# ---------------------------------------------------------------------------

def load_manifest(path):
    """Retorna lista de dicts: {path, title, cover2d_url, popularity, raw_line}.
    Formato: sistema/file|title|cover2d_url|popularity
    """
    entries = []
    with open(path, encoding='utf-8') as f:
        for line in f:
            line = line.rstrip('\n\r').lstrip('\ufeff')
            if not line:
                entries.append({'path': '', 'title': '', 'cover2d_url': '', 'popularity': 0, 'raw_line': line})
                continue
            parts = line.split('|')
            path_val = parts[0].strip()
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
                'raw_line': line,
            })
    return entries


def fetch_arcadedb_provider(filename, console_key):
    if (console_key or '').lower() not in ARCADE_SYSTEM_KEYS:
        return None
    try:
        from fetch_arcade_arcadeitalia import (
            fetch_arcadedb,
            apply_arcade_to_csv_row,
            make_csv_row,
        )
    except ImportError:
        print("    [ArcadeDB] módulo não disponível")
        return None

    arcade_data = fetch_arcadedb(strip_ext(filename))
    time.sleep(0.35)
    if not arcade_data:
        print("    ✗ Não encontrado no ArcadeDB")
        return None

    cover_url = arcade_data.get('image_title') or arcade_data.get('image_flyer') or ''
    metadata = _metadata_from_standard_game(
        name=arcade_data.get('name', ''),
        publisher=arcade_data.get('publisher', ''),
        developer=arcade_data.get('developer', ''),
        description=arcade_data.get('description', ''),
        releasedate=arcade_data.get('releasedate', ''),
        genre=arcade_data.get('genre', ''),
        players=arcade_data.get('players', ''),
        cover_url=cover_url,
    )
    media = {
        'cover2d_url': cover_url,
        'cover2d': cover_url,
        'image_url': cover_url,
        'thumbnail_url': arcade_data.get('image_snap', ''),
        'marquee_url': arcade_data.get('image_marquee', ''),
        'cover3d_url': arcade_data.get('image_flyer', ''),
        'cover3d': arcade_data.get('image_flyer', ''),
    }
    print(f"    [ArcadeDB] '{metadata['name']}' -> {cover_url or '(sem title img)'}")
    return make_provider_result(
        'arcadedb', cover_url, metadata, media,
        raw={
            'data': arcade_data,
            'apply_csv': apply_arcade_to_csv_row,
            'make_csv_row': make_csv_row,
        },
        csv_mode='overwrite',
    )


def fetch_hfsplay_provider(filename, game_name, console_key):
    try:
        try:
            import build_info_csv_from_missing_media_hfsplay as hfs
        except Exception:
            hfs = None

        if not hfs:
            return None

        auth = hfs.load_hfsplay_auth()
        try:
            query = hfs.clean_rom_name(filename)
        except Exception:
            query = game_name

        target_system = HFSPLAY_TARGET_SYSTEM_MAP.get((console_key or '').lower())
        game_data = None
        try:
            game_data = hfs.fetch_hfsplay_game(HTTP, auth, query, target_system)
        except Exception:
            game_data = None

        if not game_data:
            try:
                game_data = hfs.fetch_hfsplay_game_by_title(HTTP, auth, query, target_system)
            except Exception:
                game_data = None

        if not game_data:
            return None

        medias = hfs.media_map_from_hfs(game_data)
        cover_url = (
            medias.get('cover2d_url') or medias.get('image_url')
            or medias.get('cover2d') or medias.get('cover3d_url') or ''
        )
        metadata = _metadata_from_standard_game(
            game_name=game_name,
            name=(game_data.get('title') or game_name) if isinstance(game_data, dict) else game_name,
            publisher=game_data.get('publisher', '') if isinstance(game_data, dict) else '',
            developer=game_data.get('developer', '') if isinstance(game_data, dict) else '',
            description=game_data.get('description', '') if isinstance(game_data, dict) else '',
            releasedate=game_data.get('releasedate', '') if isinstance(game_data, dict) else '',
            genre=game_data.get('genre', '') if isinstance(game_data, dict) else '',
            players=str(game_data.get('players', '') or '') if isinstance(game_data, dict) else '',
            cover_url=cover_url,
        )
        if cover_url:
            print(f"    [HFSPlay] OK {game_data.get('title')} -> {cover_url}")
        else:
            print(f"    [HFSPlay] OK {game_data.get('title')} (sem capa)")
        return make_provider_result('hfsplay', cover_url, metadata, medias)
    except Exception as e:
        print(f"    [HFSPlay] Erro: {e}")
        return None

def save_manifest(path, entries):
    with open(path, 'w', encoding='utf-8', newline='\n') as f:
        for e in entries:
            if not e['path']:
                f.write('\n')
            else:
                cover = e.get('cover2d_url', '')
                title = e.get('title', '')
                pop = e.get('popularity', 0) or 0
                f.write(f"{e['path']}|{title}|{cover}|{pop}\n")

def parse_path(manifest_path):
    """'ps2/Game Name (USA).chd' → (console_key='ps2', filename='Game Name (USA).chd')"""
    p = manifest_path.strip()
    if '/' in p:
        parts = p.split('/', 1)
        return parts[0].strip(), parts[1].strip()
    return '', p

# ---------------------------------------------------------------------------
# CSV helpers
# ---------------------------------------------------------------------------

def load_csv(path):
    """Retorna (fieldnames, list_of_dicts, key_index).
    key_index: {normalized_path → index_in_list}
    """
    if not os.path.exists(path):
        return CSV_FIELDNAMES[:], [], {}

    rows = []
    key_index = {}
    with open(path, encoding='utf-8', newline='') as f:
        reader = csv.DictReader(f)
        fieldnames = reader.fieldnames or CSV_FIELDNAMES[:]
        for i, row in enumerate(reader):
            rows.append(dict(row))
            key_index[row.get('path', '').strip()] = i

    return fieldnames, rows, key_index

def save_csv(path, fieldnames, rows):
    with open(path, 'w', encoding='utf-8', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames, extrasaction='ignore')
        writer.writeheader()
        for row in rows:
            writer.writerow(row)

def _set_if_empty(row, field, value):
    """Define field somente se estiver vazio."""
    if value and not row.get(field, '').strip():
        row[field] = value
        return True
    return False

def update_csv_row(row, cover_url, igdb_data, console_key, filename, media=None):
    """Atualiza campos vazios de uma linha CSV com dados coletados."""
    media = media or {}
    changed = False
    changed |= _set_if_empty(row, 'cover2d_url', cover_url)
    changed |= _set_if_empty(row, 'cover2d', cover_url)
    changed |= _set_if_empty(row, 'image_url', media.get('image_url') or cover_url)
    changed |= _set_if_empty(row, 'thumbnail_url', media.get('thumbnail_url'))
    changed |= _set_if_empty(row, 'marquee_url', media.get('marquee_url'))
    changed |= _set_if_empty(row, 'manual_url', media.get('manual_url'))
    changed |= _set_if_empty(row, 'cover3d_url', media.get('cover3d_url'))
    changed |= _set_if_empty(row, 'cover3d', media.get('cover3d'))
    if igdb_data:
        changed |= _set_if_empty(row, 'name', igdb_data.get('name'))
        changed |= _set_if_empty(row, 'publisher', igdb_data.get('publisher'))
        changed |= _set_if_empty(row, 'developer', igdb_data.get('developer'))
        changed |= _set_if_empty(row, 'description', igdb_data.get('description'))
        changed |= _set_if_empty(row, 'releasedate', igdb_data.get('releasedate'))
        changed |= _set_if_empty(row, 'genre', igdb_data.get('genre'))
        changed |= _set_if_empty(row, 'players', igdb_data.get('players'))
    return changed

def make_new_csv_row(cover_url, igdb_data, console_key, filename, media=None):
    """Cria nova linha CSV para um jogo não encontrado no CSV."""
    media = media or {}
    game_name = clean_name(filename)
    row = {f: '' for f in CSV_FIELDNAMES}
    row['mnemonico'] = console_key
    row['path'] = filename
    row['cover2d_url'] = cover_url or ''
    row['cover2d'] = cover_url or ''
    row['image_url'] = media.get('image_url') or cover_url or ''
    row['thumbnail_url'] = media.get('thumbnail_url') or ''
    row['marquee_url'] = media.get('marquee_url') or ''
    row['manual_url'] = media.get('manual_url') or ''
    row['cover3d_url'] = media.get('cover3d_url') or ''
    row['cover3d'] = media.get('cover3d') or ''
    row['name'] = game_name
    if igdb_data:
        row['name'] = igdb_data.get('name') or game_name
        row['publisher'] = igdb_data.get('publisher', '')
        row['developer'] = igdb_data.get('developer', '')
        row['description'] = igdb_data.get('description', '')
        row['releasedate'] = igdb_data.get('releasedate', '')
        row['genre'] = igdb_data.get('genre', '')
        row['players'] = igdb_data.get('players', '')
    return row


def metadata_still_needed(entry, filename, metadata, fix_popularity=False):
    metadata = metadata or {}
    if _is_bad_title(entry.get('title', ''), filename) and not metadata.get('name'):
        return True
    if fix_popularity and not entry.get('popularity') and not metadata.get('popularity'):
        return True
    return False


def fetch_provider_result(provider_name, filename, game_name, console_key,
                          has_igdb=False, igdb_client_id='', igdb_client_secret=''):
    key = (console_key or '').lower()

    if provider_name == 'arcadedb':
        return fetch_arcadedb_provider(filename, console_key)

    if provider_name == 'libretro':
        cover = fetch_libretro_cover(filename, game_name, console_key)
        return make_provider_result('libretro', cover) if cover else None

    if provider_name == 'screenscraper':
        return fetch_screenscraper_data(filename, game_name, console_key)

    if provider_name == 'hfsdb':
        return fetch_hfsdb_data(filename, game_name, console_key)

    if provider_name == 'igdb':
        if not has_igdb:
            return None
        platform_ids = get_igdb_platform_ids(console_key)
        search_names = fbneo_search_names(strip_ext(filename)) if key in ARCADE_SYSTEM_KEYS else [game_name]
        for search_name in search_names:
            data = fetch_igdb_data(search_name, igdb_client_id, igdb_client_secret, platform_ids)
            if data:
                cover = data.get('cover_url') or ''
                media = {'cover2d_url': cover, 'cover2d': cover, 'image_url': cover}
                return make_provider_result('igdb', cover, data, media)
        return None

    if provider_name == 'thegamesdb':
        return fetch_thegamesdb_data(filename, game_name, console_key)

    if provider_name == 'hfsplay':
        return fetch_hfsplay_provider(filename, game_name, console_key)

    return None

# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def run(manifest_path, csv_path=None, limit=None, dry_run=False, reset=False,
    igdb_client_id='', igdb_client_secret='', fix_titles=False, fix_popularity=False,
    providers=None):

    state_file = manifest_path + '.progress.json'
    last_path = ''
    if not reset and os.path.exists(state_file):
        try:
            st = json.load(open(state_file))
            last_path = st.get('last_path', '')
            print(f"[State] Retomando após: {last_path}")
        except Exception:
            pass

    has_igdb = bool(igdb_client_id and igdb_client_secret)
    enabled_providers = parse_provider_order(providers)
    print(f"\n{'='*55}")
    print(f"Manifest   : {manifest_path}")
    print(f"CSV        : {csv_path or '(não fornecido)'}")
    print(f"Providers  : {', '.join(enabled_providers)}")
    print(f"IGDB       : {'OK' if has_igdb else 'NO (nao configurado)'}")
    print(f"Dry-run    : {'SIM' if dry_run else 'NÃO'}")
    print(f"Fix-titles : {'SIM' if fix_titles else 'NÃO'}")
    print(f"Fix-pop    : {'SIM' if fix_popularity else 'NÃO'}")
    print(f"{'='*55}\n")

    # Carrega manifest
    entries = load_manifest(manifest_path)

    def _needs_processing(e):
        if not e['path']:
            return False
        if not e['cover2d_url']:
            return True
        _, fn = parse_path(e['path'])
        if fix_titles and _is_bad_title(e.get('title', ''), fn):
            return True
        if fix_popularity and not e.get('popularity'):
            return True
        return False

    total_entries = len([e for e in entries if _needs_processing(e)])
    print(f"Entradas a processar: {total_entries}\n")

    # Carrega CSV (se fornecido)
    csv_fieldnames, csv_rows, csv_index = (CSV_FIELDNAMES[:], [], {})
    if csv_path:
        csv_fieldnames, csv_rows, csv_index = load_csv(csv_path)

    # Contadores
    stats = {
        'processed': 0,
        'providers': {name: 0 for name in AVAILABLE_PROVIDERS},
        'not_found': 0,
        'manifest_updated': 0,
        'title_updated': 0,
        'pop_updated': 0,
        'csv_updated': 0,
        'csv_created': 0,
    }

    skipping = bool(last_path)
    processed = 0

    for entry in entries:
        if not entry['path']:
            continue

        # Resume: pula até achar o último processado
        if skipping:
            if entry['path'] == last_path:
                skipping = False
            continue

        console_key, filename = parse_path(entry['path'])

        # Só processa entradas sem cover2d (ou com título errado se fix_titles)
        if not _needs_processing(entry):
            continue

        game_name = clean_name(filename)
        print(f"[{stats['processed']+1}] {entry['path']}")
        print(f"    Título atual: {entry.get('title','')!r}  Nome limpo: {game_name}")

        cover_url = None
        metadata = None
        media = {}
        source = None
        source_result = None
        csv_result = None

        for provider_name in enabled_providers:
            if not should_query_provider(
                provider_name, console_key, cover_url, entry, filename,
                fix_titles=fix_titles, fix_popularity=fix_popularity,
            ):
                continue

            result = fetch_provider_result(
                provider_name,
                filename,
                game_name,
                console_key,
                has_igdb=has_igdb,
                igdb_client_id=igdb_client_id,
                igdb_client_secret=igdb_client_secret,
            )
            if not result:
                continue

            result_cover = result.get('cover_url') or ''
            result_metadata = result.get('metadata') or {}
            result_media = result.get('media') or {}

            if metadata_has_value(result_metadata):
                metadata = merge_metadata(metadata, result_metadata)

            for media_key, media_value in result_media.items():
                if media_value and not media.get(media_key):
                    media[media_key] = media_value

            if result.get('csv_mode') == 'overwrite':
                csv_result = result
            elif csv_result is None and (result_cover or metadata_has_value(result_metadata) or any(result_media.values())):
                csv_result = result

            if result_cover and not cover_url:
                cover_url = result_cover
                source = result.get('source') or provider_name
                source_result = result
                stats['providers'][source] = stats['providers'].get(source, 0) + 1

            if cover_url and not metadata_still_needed(entry, filename, metadata, fix_popularity):
                break

        already_has_cover = bool(entry.get('cover2d_url'))
        if not cover_url and not already_has_cover:
            print(f"    ✗ Capa não encontrada")
            stats['not_found'] += 1
        elif cover_url and not already_has_cover:
            print(f"    OK Capa via {source}: {cover_url}")

        force_overwrite = bool(source_result and source_result.get('csv_mode') == 'overwrite')
        if cover_url and (force_overwrite or not entry['cover2d_url']):
            if not dry_run:
                entry['cover2d_url'] = cover_url
            stats['manifest_updated'] += 1

        if metadata and metadata.get('name') and (force_overwrite or _is_bad_title(entry.get('title', ''), filename)):
            old_title = entry.get('title', '')
            new_title = metadata['name']
            if not dry_run:
                entry['title'] = new_title
            print(f"    [Título] {old_title!r} → {new_title!r}")
            stats['title_updated'] += 1

        if metadata and metadata.get('popularity') and not entry.get('popularity'):
            if not dry_run:
                entry['popularity'] = metadata['popularity']
            print(f"    [Pop] {metadata['popularity']}")
            stats['pop_updated'] += 1

        if csv_path and (cover_url or metadata_has_value(metadata) or any(media.values())):
            if csv_result and csv_result.get('csv_mode') == 'overwrite' and csv_result.get('raw'):
                raw = csv_result['raw']
                arcade_data = raw.get('data')
                apply_csv = raw.get('apply_csv')
                make_csv_row = raw.get('make_csv_row')
                if filename in csv_index:
                    if not dry_run:
                        apply_csv(csv_rows[csv_index[filename]], arcade_data)
                    stats['csv_updated'] += 1
                    print(f"    [CSV] Linha atualizada")
                else:
                    if not dry_run:
                        new_row = make_csv_row(arcade_data, console_key, filename)
                        csv_rows.append(new_row)
                        csv_index[filename] = len(csv_rows) - 1
                    stats['csv_created'] += 1
                    print(f"    [CSV] Nova linha criada")
            else:
                if filename in csv_index:
                    idx = csv_index[filename]
                    changed = update_csv_row(csv_rows[idx], cover_url, metadata, console_key, filename, media)
                    if changed:
                        stats['csv_updated'] += 1
                        print(f"    [CSV] Linha atualizada")
                else:
                    new_row = make_new_csv_row(cover_url, metadata, console_key, filename, media)
                    if not dry_run:
                        csv_rows.append(new_row)
                        csv_index[filename] = len(csv_rows) - 1
                    stats['csv_created'] += 1
                    print(f"    [CSV] Nova linha criada")

        stats['processed'] += 1

        # Salva progresso
        if not dry_run:
            try:
                json.dump({'last_path': entry['path'], 'timestamp': time.time()},
                          open(state_file, 'w'))
            except Exception:
                pass

        processed += 1
        if limit and processed >= limit:
            print(f"\n[Limit] Atingido limite de {limit} registros.")
            break

    # Persiste arquivos
    if not dry_run:
        save_manifest(manifest_path, entries)
        print(f"\nOK Manifest salvo: {manifest_path}")

        if csv_path and (stats['csv_updated'] or stats['csv_created']):
            save_csv(csv_path, csv_fieldnames, csv_rows)
            print(f"OK CSV salvo: {csv_path}")

        # Remove state se terminou sem limite
        if not limit and os.path.exists(state_file):
            os.remove(state_file)

    # Sumário final
    now = datetime.now()
    lines = [
        '=' * 55,
        f"SUMARIO - {now.strftime('%d/%m/%Y %H:%M:%S')}",
        '=' * 55,
        f"Processados         : {stats['processed']}",
        f"Capas adicionadas   : {stats['manifest_updated']}" + (' (dry-run)' if dry_run else ''),
        f"Títulos corrigidos  : {stats['title_updated']}" + (' (dry-run)' if dry_run else ''),
        f"Popularidade salva  : {stats['pop_updated']}" + (' (dry-run)' if dry_run else ''),
        f"Não encontrados     : {stats['not_found']}",
        '-' * 55,
        'FONTES:',
    ]
    for provider_name in enabled_providers:
        lines.append(f"  {provider_name:<16}: {stats['providers'].get(provider_name, 0)}")
    lines.extend([
        '-' * 55,
        'CSV:',
        f"  Linhas atualizadas: {stats['csv_updated']}",
        f"  Linhas criadas    : {stats['csv_created']}",
        '=' * 55,
    ])
    summary = '\n'.join(lines)
    print('\n' + summary)

    fname = f"cover2d_run_{now.strftime('%Y%m%d_%H%M%S')}.txt"
    try:
        with open(fname, 'w', encoding='utf-8') as f:
            f.write(summary + '\n')
        print(f"\nSumário gravado em: {fname}")
    except Exception:
        pass


def main():
    parser = argparse.ArgumentParser(
        description='Preenche cover2d via providers configuráveis, atualiza manifest e CSV'
    )
    parser.add_argument('--manifest', default=DEFAULT_MANIFEST,
                        help=f'Caminho do catalog_manifest_*.txt (Padrão: {DEFAULT_MANIFEST})')
    parser.add_argument('--csv', default=DEFAULT_CSV,
                        help=f'Caminho do info_from_hfsplay_*.csv (Padrão: {DEFAULT_CSV})')
    parser.add_argument('--limit', type=int, default=None,
                        help='Máximo de registros a processar')
    parser.add_argument('--dry-run', action='store_true',
                        help='Simula sem gravar arquivos')
    parser.add_argument('--reset', action='store_true',
                        help='Ignora progresso salvo e começa do zero')
    parser.add_argument('--igdb-client-id', default=DEFAULT_IGDB_CLIENT_ID)
    parser.add_argument('--igdb-client-secret', default=DEFAULT_IGDB_CLIENT_SECRET)
    parser.add_argument('--providers', default=DEFAULT_PROVIDER_ORDER,
                        help=f'Ordem dos providers separados por vírgula (Padrão: {DEFAULT_PROVIDER_ORDER})')
    parser.add_argument('--fix-titles', action='store_true',
                        help='Corrige títulos tipo código ROM via IGDB (inclusive entradas com capa)')
    parser.add_argument('--fix-popularity', action='store_true',
                        help='Preenche popularidade=0 via IGDB para entradas que já têm capa/título')
    args = parser.parse_args()

    # Validação mínima
    if not args.manifest or not os.path.exists(args.manifest):
        print(f"ERRO: Arquivo manifest não encontrado: {args.manifest}")
        return

    run(
        manifest_path=args.manifest,
        csv_path=args.csv,
        limit=args.limit,
        dry_run=args.dry_run,
        reset=args.reset,
        igdb_client_id=args.igdb_client_id,
        igdb_client_secret=args.igdb_client_secret,
        fix_titles=args.fix_titles,
        fix_popularity=args.fix_popularity,
        providers=args.providers,
    )


if __name__ == '__main__':
    main()
"""
run_missing_cover2d_libretro_igdb.py
=====================================
Preenche cover2d_url em entradas de um catalog_manifest_*.txt que ainda não
têm capa, buscando em uma cadeia configurável de providers.

Providers disponíveis:
    arcadedb, libretro, screenscraper, hfsdb, igdb, thegamesdb, hfsplay

Atualiza:
  - O próprio manifest (coluna cover2d_url após '|')
  - O CSV opcional (info_from_hfsplay_*.csv): atualiza campos vazios ou cria
    novo registro para jogos ainda não listados.

NÃO usa banco de dados nem PythonAnywhere.

Uso:
    python run_missing_cover2d_libretro_igdb.py \\
        --manifest catalog_manifest_ps2.txt \\
        --csv info_from_hfsplay_ps2.csv

    python run_missing_cover2d_libretro_igdb.py \
        --manifest catalog_manifest_ps2.txt \
        --providers libretro,screenscraper,hfsdb,igdb,thegamesdb,hfsplay

    python run_missing_cover2d_libretro_igdb.py \\
    IGDB_CLIENT_ID, IGDB_CLIENT_SECRET
    SCREENSCRAPER_DEV_LOGIN ou SCREENSCRAPER_DEV_ID + SCREENSCRAPER_DEV_PASSWORD
    SCREENSCRAPER_USER, SCREENSCRAPER_PASSWORD
    HFS_DEV_LOGIN ou HFSDB_DEV_LOGIN ou HFSDB_USER + HFSDB_PASSWORD
    THEGAMESDB_API_KEY ou GAMESDB_APIKEY
        --limit 50 --dry-run

Variáveis .env opcionais:
    IGDB_CLIENT_ID, IGDB_CLIENT_SECRET
"""

import os
import re
import csv
import sys
import time
import json
import base64
import argparse
import difflib
import requests
import xml.etree.ElementTree as ET
from datetime import datetime
from dotenv import load_dotenv
from urllib.parse import quote, urlencode
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

load_dotenv()

# ---------------------------------------------------------------------------
# Mapeamento console-mnemônico → nome repo Libretro
# ---------------------------------------------------------------------------
CONSOLE_TO_LIBRETRO = {
    'ps2':    ['Sony - PlayStation 2'],
    'ps1':    ['Sony - PlayStation'],
    'psx':    ['Sony - PlayStation'],
    'psp':    ['Sony - PlayStation Portable'],
    'nes':    ['Nintendo - Nintendo Entertainment System'],
    'snes':   ['Nintendo - Super Nintendo Entertainment System'],
    'n64':    ['Nintendo - Nintendo 64'],
    'gba':    ['Nintendo - Game Boy Advance'],
    'gbc':    ['Nintendo - Game Boy Color'],
    'gb':     ['Nintendo - Game Boy'],
    'nds':    ['Nintendo - Nintendo DS'],
    'genesis':['Sega - Mega Drive - Genesis'],
    'megadrive': ['Sega - Mega Drive - Genesis'],
    'saturn': ['Sega - Saturn'],
    'dreamcast': ['Sega - Dreamcast'],
    'gamegear':  ['Sega - Game Gear'],
    'mastersystem': ['Sega - Master System - Mark III'],
    'sms': ['Sega - Master System - Mark III'],
    'gc':     ['Nintendo - GameCube'],
    'ngc':    ['Nintendo - GameCube'],
    'wii':    ['Nintendo - Wii'],
    'xbox':   ['Microsoft - Xbox'],
    'xbox360':['Microsoft - Xbox 360'],
    'atari2600': ['Atari - 2600'],
    'a26':       ['Atari - 2600'],
    'a78':       ['Atari - 7800'],
    'jaguar':    ['Atari - Jaguar'],
    'atarijaguar': ['Atari - Jaguar'],
    'fbneo':     ['FBNeo - Arcade Games'],
    'gg':        ['Sega - Game Gear'],
    'lynx':      ['Atari - Lynx'],
    'mame2003Plus': ['MAME'],
    'megacd':    ['Sega - Mega-CD - Sega CD'],
    'neocd':     ['SNK - Neo Geo CD'],
    'neogeocd':  ['SNK - Neo Geo CD'],
    'ngcd':      ['SNK - Neo Geo CD'],
    'ngp':       ['SNK - Neo Geo Pocket'],
    'pce':       ['NEC - PC Engine - TurboGrafx 16'],
    'ws':        ['Bandai - WonderSwan'],
    '3ds':       ['Nintendo - Nintendo 3DS'],
    'sg1000':       ['Sega - SG-1000'],
    'colecovision': ['Coleco - ColecoVision'],
    'virtualboy':   ['Nintendo - Virtual Boy'],
    'gameandwatch': ['Handheld Electronic Game'],
    'gamewatch':    ['Handheld Electronic Game'],
    'c64':          ['Commodore - 64'],
    'amiga500':     ['Commodore - Amiga'],
    'amiga1200':    ['Commodore - Amiga'],
    'amigacd32':    ['Commodore - CD32'],
    'amigacdtv':    ['Commodore - CDTV'],
    'zxspectrum':   ['Sinclair - ZX Spectrum'],
    'amstradcpc':   ['Amstrad - CPC'],
    'vectrex':      ['GCE - Vectrex'],
    'intellivision':['Mattel - Intellivision'],
    'o2em':         ['Magnavox - Odyssey2'],
    'pokemini':     ['Nintendo - Pokemon Mini'],
    'supervision':  ['Watara - Supervision'],
    'msx':          ['Microsoft - MSX'],
    'msx2':         ['Microsoft - MSX2'],
    '3do':          ['The 3DO Company - 3DO'],
    # --- sistemas adicionais do catalog_manifest ---
    'adam':          ['Coleco - Adam'],
    'advision':      ['Entex - Adventure Vision'],
    'apfm1000':      ['APF - M1000'],
    'apple2':        ['Apple - Apple II'],
    'apple2gs':      ['Apple - Apple IIGS'],
    'aquarius':      ['Mattel - Aquarius'],
    'arcadia':       ['Emerson - Arcadia 2001'],
    'archimedes':    ['Acorn - Archimedes'],
    'arduboy':       ['Arduboy Inc - Arduboy'],
    'astrocade':     ['Bally - Astrocade'],
    'atari800':      ['Atari - 8-bit'],
    'atarist':       ['Atari - ST'],
    'atomiswave':    ['Sammy - Atomiswave'],
    'bbcmicro':      ['Acorn - BBC Micro'],
    'c128':          ['Commodore - 128'],
    'c20':           ['Commodore - VIC-20'],
    'casloopy':      ['Casio - Loopy'],
    'cdi':           ['Philips - CD-i'],
    'channelf':      ['Fairchild - Channel F'],
    'coco':          ['Tandy - Color Computer'],
    'cplus4':        ['Commodore - Plus-4'],
    'crvision':      ['VTech - CreatiVision'],
    'daphne':        ['Daphne'],
    'dos':           ['DOS'],
    'fds':           ['Nintendo - Family Computer Disk System'],
    'fm7':           ['Fujitsu - FM-7'],
    'fmtowns':       ['Fujitsu - FM Towns'],
    'gamate':        ['Bit Corporation - Gamate'],
    'gamecom':       ['Tiger - Game.com'],
    'gamepock':      ['Epoch - Game Pocket Computer'],
    'gmaster':       ['Hartung - Game Master'],
    'gp32':          ['GamePark - GP32'],
    'gx4000':        ['Amstrad - GX4000'],
    'hbmame':        ['MAME'],
    'jaguarcd':      ['Atari - Jaguar CD'],
    'lowresnx':      ['LowRes NX'],
    'mame':          ['MAME'],
    'megadrive-msu': ['Sega - Mega Drive - Genesis'],
    'megaduck':      ['Welback - Mega Duck'],
    'model2':        ['Sega - Model 2'],
    'multivision':   ['Othello - Multivision'],
    'naomi':         ['Sega - NAOMI'],
    'naomi2':        ['Sega - NAOMI 2'],
    'neogeo64':      ['SNK - Neo Geo 64'],
    'oricatmos':     ['Tangerine - Oric Atmos'],
    'pc88':          ['NEC - PC-88'],
    'pc98':          ['NEC - PC-98'],
    'pcfx':          ['NEC - PC-FX'],
    'pegasus':       ['Nintendo - Nintendo Entertainment System'],
    'pet':           ['Commodore - PET'],
    'pico8':         ['Lexaloffle - PICO-8'],
    'ps3':           ['Sony - PlayStation 3'],
    'satellaview':   ['Nintendo - Satellaview'],
    'scummvm':       ['ScummVM'],
    'scv':           ['Epoch - Super Cassette Vision'],
    'segastv':       ['Sega - ST-V'],
    'simcoupe':      ['MGT - SAM Coupe'],
    'snes-msu':      ['Nintendo - Super Nintendo Entertainment System'],
    'spectravideo':  ['Spectravideo - SVI-3x8'],
    'sufami':        ['Nintendo - Sufami Turbo'],
    'supracan':      ['Funtech - Super Acan'],
    'switch':        ['Nintendo - Nintendo Switch'],
    'thomson':       ['Thomson - MO', 'Thomson - TO'],
    'tic80':         ['TIC-80'],
    'triforce':      ['Sega - Triforce'],
    'tutor':         ['Tomy - Tutor'],
    'uzebox':        ['Uzebox'],
    'vc4000':        ['Interton - VC 4000'],
    'vg5k':          ['Philips - VG 5000'],
    'vsmile':        ['VTech - V.Smile'],
    'wasm4':         ['WASM-4'],
    'wiiu':          ['Nintendo - Wii U'],
    'wsc':           ['Bandai - WonderSwan Color'],
    'x1':            ['Sharp - X1'],
    'x68000':        ['Sharp - X68000'],
    'xegs':          ['Atari - XEGS'],
    'zx81':          ['Sinclair - ZX81'],
}

# IGDB platform IDs
IGDB_PLATFORM_MAP = [
    ('playstation 2',   [8]),
    ('playstation portable', [38]),
    ('playstation vita', [46]),
    ('playstation 3',   [9]),
    ('playstation 4',   [48]),
    ('playstation',     [7]),
    ('game boy advance', [24]),
    ('game boy color',  [22]),
    ('game boy',        [33]),
    ('nintendo 64',     [4]),
    ('nintendo 3ds',    [37]),
    ('nintendo ds',     [20]),
    ('super nintendo',  [19]),
    ('nintendo entertainment', [18]),
    ('game & watch',    [307]),
    ('game and watch',  [307]),
    ('gameandwatch',    [307]),
    ('gamewatch',       [307]),
    ('wii u',           [41]),
    ('wii',             [5]),
    ('mega drive',      [29]),
    ('genesis',         [29]),
    ('sega saturn',     [32]),
    ('saturn',          [32]),
    ('dreamcast',       [23]),
    ('game gear',       [35]),
    ('master system',   [64]),
    ('xbox 360',        [12]),
    ('xbox',            [11]),
    ('arcade',          [52]),
    ('fbneo',           [52]),
    ('colecovision',    [68]),
    ('virtual boy',     [87]),
    ('commodore 64',    [15]),
    ('amiga cd32',      [114]),
    ('amigacd32',       [114]),
    ('cd32',            [114]),
    ('amiga500',        [16]),
    ('amiga1200',       [16]),
    ('amigacdtv',       [16]),
    ('amiga',           [16]),
    ('zx spectrum',     [26]),
    ('amstrad cpc',     [25]),
    ('vectrex',         [70]),
    ('intellivision',   [67]),
    ('odyssey 2',       [133]),
    ('odyssey2',        [133]),
    ('videopac',        [133]),
    ('pokemon mini',    [75]),
    ('neo geo cd',      [136]),
    ('neo-geo cd',      [136]),
    ('neogeocd',        [136]),
    ('neocd',           [136]),
    ('ngcd',            [136]),
    ('atari jaguar',    [62]),
    ('jaguar',          [62]),
    ('sg-1000',         [43]),
    ('sega sg',         [43]),
    ('3do',             [50]),
    # --- adicionais ---
    ('dos',             [13]),
    ('atari 8-bit',     [65]),
    ('atari800',        [65]),
    ('xegs',            [65]),
    ('atari st',        [63]),
    ('atarist',         [63]),
    ('fm towns',        [118]),
    ('fmtowns',         [118]),
    ('sharp x68000',    [121]),
    ('x68000',          [121]),
    ('famicom disk',    [51]),
    ('fds',             [51]),
    ('apple ii',        [75]),
    ('apple2',          [75]),
    ('apple iigs',      [75]),
    ('vic-20',          [71]),
    ('vic20',           [71]),
    ('c20',             [71]),
    ('nintendo switch', [130]),
    ('switch',          [130]),
    ('wii u',           [41]),
    ('wiiu',            [41]),
    ('neo geo 64',      [80]),
    ('neogeo64',        [80]),
    ('pc-fx',           [274]),
    ('pcfx',            [274]),
    ('wonderswan color',[45]),
    ('wsc',             [45]),
    ('pc-88',           [149]),
    ('pc88',            [149]),
    ('pc-98',           [98]),
    ('pc98',            [98]),
    ('playstation 3',   [9]),
    ('ps3',             [9]),
    ('zx81',            [26]),
    ('jaguar cd',       [62]),
    ('jaguarcd',        [62]),
    ('satellaview',     [51]),
    ('scummvm',         []),
]

LIBRETRO_BASE = "https://raw.githubusercontent.com/libretro-thumbnails"

CSV_FIELDNAMES = [
    'mnemonico', 'path', 'info_id', 'name', 'publisher', 'description',
    'releasedate', 'genre', 'players', 'developer',
    'image_url', 'video_url', 'marquee_url', 'thumbnail_url', 'manual_url',
    'cover2d_url', 'cover2d', 'cover3d_url', 'cover3d',
]

# ---------------------------------------------------------------------------
# HTTP session (local — sem proxy PythonAnywhere)
# ---------------------------------------------------------------------------

def create_session():
    session = requests.Session()
    retry = Retry(
        total=None, status=4, connect=0, read=0, other=0, redirect=0,
        backoff_factor=1, status_forcelist=[429, 500, 502, 503, 504],
    )
    adapter = HTTPAdapter(max_retries=retry)
    session.mount("http://", adapter)
    session.mount("https://", adapter)
    proxy = (os.environ.get('https_proxy') or os.environ.get('http_proxy')
             or os.environ.get('HTTPS_PROXY') or os.environ.get('HTTP_PROXY'))
    if proxy:
        session.proxies = {'http': proxy, 'https': proxy}
    return session

HTTP = create_session()

# ---------------------------------------------------------------------------
# Nome helpers
# ---------------------------------------------------------------------------

ROM_EXTS = (
    '.chd', '.iso', '.bin', '.cue', '.img', '.mdf', '.sfc', '.smc', '.nes',
    '.gba', '.gbc', '.gb', '.n64', '.z64', '.v64', '.md', '.gen', '.smd',
    '.pbp', '.cso', '.nds', '.3ds', '.cia', '.gcm', '.wbfs', '.wad', '.rom',
    '.sms', '.gg', '.a26', '.a78', '.lnx', '.ws', '.wsc', '.pce', '.ngp', '.ngc',
    # new systems
    '.sg', '.col', '.vb', '.vboy', '.d64', '.z80', '.tzx', '.tap', '.sna',
    '.scl', '.trd', '.cpr', '.sv', '.int', '.vec', '.mgw',
)

def strip_ext(name):
    nl = name.lower()
    for ext in ('.tar.gz', '.zip', '.7z', '.rar') + ROM_EXTS:
        if nl.endswith(ext):
            return name[:-len(ext)]
    return name

def clean_name(filename, aggressive=False):
    name = strip_ext(filename or '')
    while '(' in name:
        name = re.sub(r'\([^)]*\)', '', name)
    while '[' in name:
        name = re.sub(r'\[[^\]]*\]', '', name)
    if aggressive:
        name = re.sub(r'[:\-\'\.!\&]', ' ', name)
        name = re.sub(r'\s+\d+$', '', name)
        name = re.sub(r'^the\s+', '', name, flags=re.IGNORECASE)
    return re.sub(r'\s+', ' ', name).strip().strip('-_ ')

def name_variations(name):
    vs = [name]
    ar = {' 1': ' I', ' 2': ' II', ' 3': ' III', ' 4': ' IV',
          ' 5': ' V', ' 6': ' VI', ' 7': ' VII', ' 8': ' VIII', ' 9': ' IX'}
    for a, r in ar.items():
        if a in name: vs.append(name.replace(a, r))
    for r, a in {v: k for k, v in ar.items()}.items():
        if r in name: vs.append(name.replace(r, a))
    for o, n in [(' and ', ' & '), (' & ', ' and '), (' & ', ' _ '), (' _ ', ' & ')]:
        if o.lower() in name.lower():
            vs.append(re.sub(re.escape(o), n, name, flags=re.IGNORECASE))
    return list(dict.fromkeys(vs))  # dedup preserving order


def fbneo_search_names(rom_stem):
    """Converte código ROM fbneo em variações de nomes pesquisáveis.

    Ex: '1943kai' → ['1943kai', '1943 kai', '1943']
        '3countb' → ['3countb', '3 count b', '3 count']
    """
    names = [rom_stem]
    # inserir espaço entre dígitos e letras
    spaced = re.sub(r'(\d+)([a-z])', r'\1 \2', rom_stem)
    spaced = re.sub(r'([a-z]{2,})(\d)', r'\1 \2', spaced).strip()
    if spaced != rom_stem:
        names.append(spaced)
    # remover sufixo de variante (j=japan, u=usa, b=bootleg, a=alt, w=world)
    base = re.sub(r'[jJuUbBaAwW]$', '', rom_stem).strip()
    if base and base != rom_stem:
        names.append(base)
        spaced_base = re.sub(r'(\d+)([a-z])', r'\1 \2', base)
        spaced_base = re.sub(r'([a-z]{2,})(\d)', r'\1 \2', spaced_base).strip()
        if spaced_base not in names:
            names.append(spaced_base)
    return list(dict.fromkeys(names))


def _is_bad_title(title, filename):
    """True se o título parece ser código ROM (lowercase sem espaços)."""
    if not title:
        return True
    stem = strip_ext(filename)
    if title == stem:
        return True
    # todo lowercase sem espaços = padrão de código ROM
    if re.match(r'^[a-z0-9]+$', title):
        return True
    return False


def parse_provider_order(value):
    providers = []
    raw_items = re.split(r'[,;]', value or DEFAULT_PROVIDER_ORDER)
    for raw in raw_items:
        name = raw.strip().lower()
        if not name:
            continue
        name = PROVIDER_ALIASES.get(name, name)
        if name not in AVAILABLE_PROVIDERS:
            print(f"[Providers] Ignorando provider desconhecido: {raw}")
            continue
        if name not in providers:
            providers.append(name)
    return providers or list(AVAILABLE_PROVIDERS)


def make_provider_result(source, cover_url='', metadata=None, media=None, raw=None,
                         csv_mode='fill'):
    metadata = dict(metadata or {})
    media = dict(media or {})
    cover_url = cover_url or media.get('cover2d_url') or media.get('image_url') or ''
    if cover_url:
        media.setdefault('cover2d_url', cover_url)
        media.setdefault('cover2d', cover_url)
        media.setdefault('image_url', cover_url)
        metadata.setdefault('cover_url', cover_url)
    return {
        'source': source,
        'cover_url': cover_url,
        'metadata': metadata,
        'media': media,
        'raw': raw,
        'csv_mode': csv_mode,
    }


def metadata_has_value(metadata):
    if not metadata:
        return False
    return any((metadata.get(k) or '').strip() if isinstance(metadata.get(k), str) else metadata.get(k)
               for k in ('name', 'publisher', 'developer', 'description', 'releasedate', 'genre', 'players', 'popularity'))


def merge_metadata(current, new_metadata):
    if not new_metadata:
        return current
    if current is None:
        current = {}
    for key, value in new_metadata.items():
        if value and not current.get(key):
            current[key] = value
    return current


def should_query_provider(provider_name, console_key, cover_url, entry, filename,
                          fix_titles=False, fix_popularity=False):
    key = (console_key or '').lower()
    needs_title = fix_titles and _is_bad_title(entry.get('title', ''), filename)
    needs_popularity = fix_popularity and not entry.get('popularity')
    needs_metadata = needs_title or needs_popularity

    if provider_name == 'arcadedb':
        return key in ARCADE_SYSTEM_KEYS
    if provider_name == 'libretro':
        return bool(console_key) and key not in ARCADE_SYSTEM_KEYS and not cover_url
    if provider_name == 'igdb':
        return key not in ARCADE_SYSTEM_KEYS or needs_metadata
    if provider_name in ('screenscraper', 'hfsdb', 'thegamesdb', 'hfsplay'):
        return not cover_url or needs_metadata
    return False


def _metadata_from_standard_game(game_name='', name='', publisher='', developer='',
                                 description='', releasedate='', genre='', players='',
                                 popularity=0, cover_url=''):
    return {
        'cover_url': cover_url or '',
        'name': name or game_name or '',
        'publisher': publisher or '',
        'developer': developer or '',
        'description': description or '',
        'releasedate': releasedate or '',
        'genre': genre or '',
        'players': players or '',
        'popularity': popularity or 0,
    }


# Limiar mínimo de similaridade para aceitar candidato do IGDB.
# 0.0 = qualquer match; 1.0 = match exato após normalização.
IGDB_SIMILARITY_THRESHOLD = 0.62

def _normalize_for_match(s):
    """Normaliza título para comparação: lowercase, sem pontuação, espaços simples,
    remove artigos comuns ('the ', 'a ') no início, troca números arábicos↔romanos."""
    if not s:
        return ''
    s = s.lower()
    s = re.sub(r"[^\w\s]", ' ', s, flags=re.UNICODE)
    s = re.sub(r'\s+', ' ', s).strip()
    s = re.sub(r'^(the|a|an)\s+', '', s)
    return s

def title_similarity(query, candidate):
    """Score 0..1 entre query e candidate. Combina Jaccard de tokens + SequenceMatcher
    + match exato de título principal (antes de ' - ' / ':')."""
    if not query or not candidate:
        return 0.0
    q = _normalize_for_match(query)
    c = _normalize_for_match(candidate)
    if not q or not c:
        return 0.0
    if q == c:
        return 1.0

    # Variações arábico↔romano: se alguma combinação bater 100%, retorna 1.0
    qvs = name_variations(q)
    cvs = name_variations(c)
    for qv in qvs:
        for cv in cvs:
            if qv == cv:
                return 1.0

    # Match de título principal (split ANTES de normalizar p/ preservar '-' e ':')
    def _main(s):
        return re.split(r'\s+[-:]\s+|\s*:\s*', s, maxsplit=1)[0].strip()
    qm = _normalize_for_match(_main(query))
    cm = _normalize_for_match(_main(candidate))
    if qm and cm and qm == cm:
        return 0.95

    # Jaccard de tokens
    qt = set(q.split())
    ct = set(c.split())
    jacc = (len(qt & ct) / len(qt | ct)) if (qt and ct) else 0.0

    # Melhor SequenceMatcher entre variações
    best_ratio = 0.0
    for qv in qvs:
        for cv in cvs:
            r = difflib.SequenceMatcher(None, qv, cv).ratio()
            if r > best_ratio:
                best_ratio = r

    # Peso varia com a razão de tamanhos: tamanhos parecidos → ratio pesa mais
    # (ajuda transliterações tipo "Shougi" vs "Shogi"); tamanhos discrepantes →
    # Jaccard pesa mais (rejeita substring genérico em string longa).
    length_ratio = min(len(q), len(c)) / max(len(q), len(c))
    w_ratio = 0.4 + 0.4 * length_ratio  # 0.4..0.8
    w_jacc = 1.0 - w_ratio
    return w_jacc * jacc + w_ratio * best_ratio

# ---------------------------------------------------------------------------
# Configuração Local (Hardcoded)
# ---------------------------------------------------------------------------

# Credenciais IGDB
DEFAULT_IGDB_CLIENT_ID = 'o5a9ol295axc9x3ypipr4h7smioeo5'
DEFAULT_IGDB_CLIENT_SECRET = 'uxq4nt4q89d973frzfl3lo6nhczmj7'

# Caminhos padrão dos arquivos
DEFAULT_MANIFEST = r'E:\fetchimagers\catalog_manifest_ps1.txt'
DEFAULT_CSV = r'E:\fetchimagers\info_from_hfsplay_ps1.csv'

STATE_FILE_SUFFIX = ".progress.json"

AVAILABLE_PROVIDERS = (
    'arcadedb', 'libretro', 'screenscraper', 'hfsdb', 'igdb', 'thegamesdb', 'hfsplay'
)
DEFAULT_PROVIDER_ORDER = 'arcadedb,libretro,screenscraper,hfsdb,igdb,thegamesdb,hfsplay'
PROVIDER_ALIASES = {
    'arcade': 'arcadedb',
    'arcadeitalia': 'arcadedb',
    'ss': 'screenscraper',
    'screen-scraper': 'screenscraper',
    'hfs': 'hfsdb',
    'hfsdb-token': 'hfsdb',
    'hfsplay-cookies': 'hfsplay',
    'gamesdb': 'thegamesdb',
    'tgdb': 'thegamesdb',
}
ARCADE_SYSTEM_KEYS = {'fbneo', 'mame', 'mame2003plus', 'neogeo'}

SCREENSCRAPER_SYSTEM_IDS = {
    '3do': 29, '3ds': 17, 'amstradcpc': 65, 'atari2600': 26, 'a26': 26,
    'a78': 41, 'jaguar': 27, 'atarijaguar': 27, 'gameandwatch': 52,
    'gamewatch': 52, 'c64': 66,
    'amiga500': 64, 'amiga1200': 111, 'amigacd32': 130, 'amigacdtv': 129,
    'colecovision': 48, 'dreamcast': 23,
    'fbneo': 75, 'mame': 75, 'mame2003plus': 75, 'gamegear': 21, 'gg': 21,
    'gb': 9, 'gba': 12, 'gbc': 10, 'gc': 13, 'ngc': 13, 'genesis': 1,
    'megadrive': 1, 'intellivision': 115, 'lynx': 28, 'mastersystem': 2,
    'sms': 2, 'megacd': 20, 'neocd': 70, 'neogeocd': 70, 'ngcd': 70,
    'msx': 113, 'msx2': 116, 'n64': 14,
    'nds': 15, 'nes': 3, 'ngp': 25, 'pce': 31, 'pokemini': 211,
    'ps1': 57, 'psx': 57, 'ps2': 58, 'psp': 61, 'psvita': 62,
    'saturn': 22, 'sg1000': 109, 'snes': 4, 'supervision': 207,
    'vectrex': 102, 'virtualboy': 11, 'wii': 16, 'ws': 45, 'xbox': 32,
    'xbox360': 33, 'zxspectrum': 76,
    # --- adicionais ---
    'adam': 51,        'advision': 78,     'apfm1000': 63,
    'apple2': 86,      'apple2gs': 86,     'aquarius': 219,
    'arcadia': 53,     'archimedes': 84,   'arduboy': 263,
    'astrocade': 44,   'atari800': 43,     'atarist': 42,
    'bbcmicro': 90,    'c20': 73,          'cdi': 117,
    'channelf': 68,    'coco': 144,        'crvision': 218,
    'daphne': 49,      'dos': 135,         'fds': 106,
    'fm7': 97,         'fmtowns': 98,      'gamate': 92,
    'gamecom': 121,    'gp32': 69,         'gx4000': 87,
    'hbmame': 75,      'jaguarcd': 171,    'mame': 75,
    'megadrive-msu': 1,'naomi': 56,        'neogeo64': 142,
    'oricatmos': 131,  'pc88': 89,         'pc98': 208,
    'pcfx': 71,        'pet': 240,         'pico8': 234,
    'ps3': 59,         'satellaview': 107, 'scummvm': 123,
    'scv': 67,         'segastv': 55,      'simcoupe': 213,
    'snes-msu': 4,     'sufami': 108,      'switch': 225,
    'thomson': 141,    'tutor': 94,        'vc4000': 124,
    'wiiu': 18,        'wsc': 46,          'x1': 88,
    'x68000': 79,      'zx81': 77,
}

HFSDB_SYSTEM_IDS = {
    '3do': ['82826'], '3ds': ['148845'], 'amstradcpc': ['239404'],
    'atari2600': ['84224'], 'a26': ['84224'], 'a78': ['84225'],
    'jaguar': ['84220'], 'atarijaguar': ['84220'],
    'gameandwatch': ['190542'], 'gamewatch': ['190542'],
    'c64': ['168000'], 'amiga500': ['36003'], 'amiga1200': ['36003'],
    'amigacd32': ['136126'], 'amigacdtv': ['35808'],
    'colecovision': ['83499'], 'dreamcast': ['83702'],
    'fbneo': ['29794'], 'mame': ['29794'], 'mame2003plus': ['29794'],
    'gamegear': ['33807'], 'gg': ['33807'], 'gb': ['36022'],
    'gba': ['89234'], 'gbc': ['89235'], 'gc': ['82825'], 'ngc': ['82825'],
    'genesis': ['33149'], 'megadrive': ['33149'], 'intellivision': ['84444'],
    'lynx': ['33756'], 'mastersystem': ['82166'], 'sms': ['82166'],
    'megacd': ['83493'], 'neocd': ['237944'], 'neogeocd': ['237944'],
    'ngcd': ['237944'], 'msx': ['113089'], 'n64': ['32765'],
    'nds': ['98132'], 'nes': ['36012'], 'ngp': ['33980'], 'pce': ['30273'],
    'ps1': ['82937'], 'psx': ['82937'], 'ps2': ['83494'], 'psp': ['91845'],
    'psvita': ['91844'], 'saturn': ['82924'], 'sg1000': ['75225'],
    'snes': ['82351'], 'supervision': ['190515'], 'vectrex': ['80424'],
    'virtualboy': ['36396'], 'wii': ['89530'], 'ws': ['36312'],
    'xbox': ['144719'], 'xbox360': ['145692'], 'zxspectrum': ['100295'],
    # --- adicionais ---
    'atari800': ['84222'],  'atarist': ['84223'],   'dos': ['100085'],
    'fds': ['189171'],      'jaguarcd': ['84221'],  'mame': ['29794'],
    'megadrive-msu': ['33149'], 'naomi': ['29794'], 'ps3': ['83935'],
    'snes-msu': ['82351'],  'sufami': ['189173'],   'wiiu': ['91833'],
    'wsc': ['36396'],       'x68000': ['103785'],   'zx81': ['100296'],
}

THEGAMESDB_SYSTEM_IDS = {
    '3do': ['25'], '3ds': ['4912'], 'amstradcpc': ['4914'],
    'atari2600': ['22'], 'a26': ['22'], 'a78': ['27'], 'c64': ['40'],
    'amiga500': ['4911'], 'amiga1200': ['4911'], 'amigacd32': ['4947'],
    'amigacdtv': ['4911'],
    'gameandwatch': ['4950'], 'gamewatch': ['4950'],
    'jaguar': ['28'], 'atarijaguar': ['28'], 'colecovision': ['31'],
    'dreamcast': ['16'], 'fbneo': ['23'],
    'mame': ['23'], 'mame2003plus': ['23'], 'gamegear': ['20'], 'gg': ['20'],
    'gb': ['4'], 'gba': ['5'], 'gbc': ['41'], 'gc': ['2'], 'ngc': ['2'],
    'genesis': ['18'], 'megadrive': ['36'], 'intellivision': ['32'],
    'lynx': ['4924'], 'mastersystem': ['35'], 'sms': ['35'], 'megacd': ['21'],
    'neocd': ['4956'], 'neogeocd': ['4956'], 'ngcd': ['4956'],
    'msx': ['4929'], 'n64': ['3'], 'nds': ['8'], 'nes': ['7'], 'ngp': ['4922'],
    'pce': ['34'], 'pokemini': ['4957'], 'ps1': ['10'], 'psx': ['10'],
    'ps2': ['11'], 'psp': ['13'], 'psvita': ['39'], 'saturn': ['17'],
    'sg1000': ['4949'], 'snes': ['6'], 'supervision': ['4959'],
    'vectrex': ['4939'], 'virtualboy': ['4918'], 'wii': ['9'], 'ws': ['4925'],
    'xbox': ['14'], 'xbox360': ['15'], 'zxspectrum': ['4913'],
    # --- adicionais ---
    'apple2': ['4942'],    'atari800': ['4943'],   'atarist': ['4955'],
    'bbcmicro': ['4944'],  'c20': ['4945'],        'cdi': ['4962'],
    'channelf': ['4928'],  'coco': ['4941'],       'dos': ['1'],
    'fds': ['4936'],       'fm7': ['4964'],        'fmtowns': ['4965'],
    'gamate': ['4962'],    'gp32': ['4969'],       'hbmame': ['23'],
    'jaguarcd': ['4929'],  'mame': ['23'],         'megadrive-msu': ['36'],
    'naomi': ['23'],       'neogeo64': ['4961'],   'pc88': ['4938'],
    'pc98': ['4937'],      'pcfx': ['4930'],       'pet': ['4940'],
    'ps3': ['12'],         'satellaview': ['4917'],'scummvm': ['4960'],
    'scv': ['4958'],       'simcoupe': ['4963'],   'snes-msu': ['6'],
    'sufami': ['4966'],    'switch': ['4971'],     'wiiu': ['38'],
    'wsc': ['4926'],       'x68000': ['4932'],     'zx81': ['4953'],
}

HFSPLAY_TARGET_SYSTEM_MAP = {
    'ps2': 'playstation 2', 'ps1': 'playstation', 'psx': 'playstation',
    'psp': 'playstation portable', '3ds': 'nintendo 3ds', 'nds': 'nintendo ds',
    'gba': 'game boy advance', 'gbc': 'game boy color', 'gb': 'game boy',
    'snes': 'super nintendo', 'nes': 'nintendo entertainment system',
    'n64': 'nintendo 64', 'genesis': 'sega mega drive', 'megadrive': 'sega mega drive',
    'md': 'sega mega drive', 'mastersystem': 'master system', 'sms': 'master system',
    'gamegear': 'game gear', 'gg': 'game gear', 'saturn': 'sega saturn',
    'dreamcast': 'dreamcast', 'xbox360': 'xbox 360', 'xbox': 'xbox',
    'atari2600': 'atari 2600', 'a26': 'atari 2600', 'a78': 'atari 7800',
    'jaguar': 'atari jaguar', 'atarijaguar': 'atari jaguar',
    'fbneo': 'arcade', 'mame2003plus': 'mame', 'lynx': 'atari lynx',
    'gameandwatch': 'game & watch', 'gamewatch': 'game & watch',
    'amiga500': 'amiga', 'amiga1200': 'amiga',
    'amigacd32': 'amiga cd32', 'amigacdtv': 'cdtv',
    'megacd': 'sega cd', 'gc': 'gamecube', 'ngc': 'gamecube',
    'o2em': 'odyssey 2',
    'neocd': 'neo-geo cd', 'neogeocd': 'neo-geo cd', 'ngcd': 'neo-geo cd',
    'ngp': 'neo geo pocket', 'pce': 'pc engine', 'ws': 'wonderswan',
    # --- adicionais ---
    'apple2': 'apple ii',          'apple2gs': 'apple iigs',
    'atari800': 'atari 8-bit',     'atarist': 'atari st',
    'bbcmicro': 'bbc micro',       'c20': 'vic-20',
    'c128': 'commodore 128',       'cdi': 'philips cd-i',
    'channelf': 'channel f',       'coco': 'color computer',
    'cplus4': 'commodore plus/4',  'dos': 'pc',
    'fds': 'famicom disk system',  'fm7': 'fujitsu fm-7',
    'fmtowns': 'fm towns',         'gp32': 'gp32',
    'hbmame': 'mame',              'mame': 'mame',
    'megadrive-msu': 'sega mega drive', 'naomi': 'naomi',
    'oricatmos': 'oric',           'pc88': 'pc-8800',
    'pc98': 'pc-98',               'pcfx': 'pc-fx',
    'pet': 'commodore pet',        'ps3': 'playstation 3',
    'scummvm': 'scummvm',          'snes-msu': 'super nintendo',
    'sufami': 'sufami turbo',      'switch': 'nintendo switch',
    'thomson': 'thomson mo',       'wiiu': 'wii u',
    'wsc': 'wonderswan color',     'x1': 'sharp x1',
    'x68000': 'sharp x68000',      'zx81': 'zx81',
}

# ---------------------------------------------------------------------------
# Libretro
# ---------------------------------------------------------------------------

def fetch_libretro_cover(filename, game_name, console_key):
    system_names = CONSOLE_TO_LIBRETRO.get(console_key.lower(), [])
    if not system_names:
        return None

    base_name = clean_name(game_name)
    variations = [strip_ext(filename)]
    for v in name_variations(strip_ext(filename)):
        if v not in variations:
            variations.append(v)
    for v in name_variations(base_name):
        if v not in variations:
            variations.append(v)
    if clean_name(game_name, aggressive=True) not in variations:
        variations.append(clean_name(game_name, aggressive=True))

    for system in system_names:
        repo = system.replace(' ', '_')
        base_url = f"{LIBRETRO_BASE}/{repo}/master/Named_Boxarts"
        for var in variations:
            if not var:
                continue
            for ext in ('.png', '.jpg'):
                url = f"{base_url}/{quote(var)}{ext}"
                try:
                    r = HTTP.head(url, timeout=10)
                    if r.status_code == 200:
                        print(f"    [Libretro] OK {url}")
                        return url
                except Exception:
                    continue
    return None


# ---------------------------------------------------------------------------
# ScreenScraper
# ---------------------------------------------------------------------------

def _screenscraper_dev_query():
    raw = (os.environ.get('SCREENSCRAPER_DEV_LOGIN') or '').strip()
    if raw:
        return raw.lstrip('?&')

    dev_id = (os.environ.get('SCREENSCRAPER_DEV_ID') or '').strip()
    dev_password = (os.environ.get('SCREENSCRAPER_DEV_PASSWORD') or '').strip()
    softname = (os.environ.get('SCREENSCRAPER_SOFTNAME') or 'Retrobat-Emulationstation').strip()
    if not dev_id or not dev_password:
        return ''

    return urlencode({'devid': dev_id, 'devpassword': dev_password, 'softname': softname})


def _screenscraper_user_query():
    user = (os.environ.get('SCREENSCRAPER_USER') or os.environ.get('ScreenScraperUser') or '').strip()
    password = (os.environ.get('SCREENSCRAPER_PASSWORD') or os.environ.get('ScreenScraperPass') or '').strip()
    if not user or not password:
        return ''
    return urlencode({'ssid': user, 'sspassword': password})


def _ss_text(node, default=''):
    return (node.text or '').strip() if node is not None else default


def _ss_child_by_attr(parent, tag, attr, values):
    if parent is None:
        return None
    for value in values:
        for node in parent.findall(tag):
            if node.attrib.get(attr, '') == value:
                return node
    return None


def _ss_find_media(media_list, media_names, language='en', region='us'):
    if media_list is None:
        return ''
    region_values = [language, region, 'wor', 'us', 'eu', 'jp', 'ss', 'cus', '']
    for media_name in media_names:
        medias = [node for node in media_list.findall('media') if node.attrib.get('type') == media_name]
        for region_value in region_values:
            for media in medias:
                if media.attrib.get('region', '') == region_value:
                    return _ss_text(media)
    return ''


def fetch_screenscraper_data(filename, game_name, console_key):
    dev_query = _screenscraper_dev_query()
    system_id = SCREENSCRAPER_SYSTEM_IDS.get((console_key or '').lower())
    if not dev_query or not system_id:
        return None

    query_name = clean_name(game_name or filename, aggressive=True) or clean_name(filename)
    params = {
        'output': 'xml',
        'recherche': query_name,
        'systemeid': str(system_id),
    }
    user_query = _screenscraper_user_query()
    query = dev_query
    if user_query:
        query += '&' + user_query
    query += '&' + urlencode(params)
    url = f'https://api.screenscraper.fr/api2/jeuRecherche.php?{query}'

    try:
        r = HTTP.get(url, timeout=20)
        if r.status_code in (401, 403):
            print("    [ScreenScraper] credenciais ausentes ou invalidas")
            return None
        r.raise_for_status()
        root = ET.fromstring(r.text)
    except Exception as e:
        print(f"    [ScreenScraper] Erro '{query_name}': {e}")
        return None

    games_parent = root.find('jeux') or root
    games = games_parent.findall('jeu')
    if not games:
        return None

    best_game = None
    best_score = 0.0
    for game in games:
        title_node = _ss_child_by_attr(game.find('noms'), 'nom', 'region', ['us', 'wor', 'ss', 'eu', 'jp', ''])
        title = _ss_text(title_node)
        score = title_similarity(query_name, title)
        if score > best_score:
            best_score = score
            best_game = game

    if best_game is None or best_score < IGDB_SIMILARITY_THRESHOLD:
        return None

    language = (os.environ.get('SCRAPER_LANGUAGE') or 'en').split('_', 1)[0].lower()
    region = (os.environ.get('SCRAPER_REGION') or 'us').lower()
    title = _ss_text(_ss_child_by_attr(best_game.find('noms'), 'nom', 'region', [region, 'wor', 'us', 'ss', 'eu', 'jp', '']))
    description = _ss_text(_ss_child_by_attr(best_game.find('synopsis'), 'synopsis', 'langue', [language, 'en', 'wor']))
    genre = _ss_text(_ss_child_by_attr(best_game.find('genres'), 'genre', 'langue', [language, 'en']))
    releasedate = _ss_text(_ss_child_by_attr(best_game.find('dates'), 'date', 'region', [region, 'wor', 'us', 'ss', 'eu', 'jp']))
    if len(releasedate) > 10:
        releasedate = releasedate[:10]

    medias = best_game.find('medias')
    cover_url = _ss_find_media(medias, ['box-2D', 'box-3D'], language, region)
    thumbnail_url = _ss_find_media(medias, ['ss', 'sstitle'], language, region)
    marquee_url = _ss_find_media(medias, ['wheel', 'wheel-hd', 'wheel-steel', 'wheel-carbon', 'screenmarqueesmall', 'screenmarquee'], language, region)
    manual_url = _ss_find_media(medias, ['manuel'], language, region)

    metadata = _metadata_from_standard_game(
        game_name=query_name,
        name=title,
        publisher=_ss_text(best_game.find('editeur')).replace('&nbsp;', ' '),
        developer=_ss_text(best_game.find('developpeur')).replace('&nbsp;', ' '),
        description=description,
        releasedate=releasedate,
        genre=genre,
        players=_ss_text(best_game.find('joueurs')),
        cover_url=cover_url,
    )
    media = {
        'cover2d_url': cover_url,
        'cover2d': cover_url,
        'image_url': cover_url or thumbnail_url,
        'thumbnail_url': thumbnail_url,
        'marquee_url': marquee_url,
        'manual_url': manual_url,
    }
    print(f"    [ScreenScraper] OK {metadata.get('name') or query_name} -> {cover_url or '(sem capa)'}")
    return make_provider_result('screenscraper', cover_url, metadata, media)


# ---------------------------------------------------------------------------
# HfsDB (token API used by RetroBat)
# ---------------------------------------------------------------------------

_HFSDB_TOKEN = {'token': None, 'expires_at': 0}

def _hfsdb_login():
    raw = (os.environ.get('HFS_DEV_LOGIN') or os.environ.get('HFSDB_DEV_LOGIN') or '').strip()
    if raw:
        return raw
    user = (os.environ.get('HFSDB_USER') or '').strip()
    password = (os.environ.get('HFSDB_PASSWORD') or '').strip()
    if user and password:
        return f'{user}:{password}'
    return ''

def get_hfsdb_token():
    if _HFSDB_TOKEN['token'] and time.time() < _HFSDB_TOKEN['expires_at'] - 60:
        return _HFSDB_TOKEN['token']

    login = _hfsdb_login()
    if not login or ':' not in login:
        return None

    user, password = login.split(':', 1)
    basic = base64.b64encode(login.encode('utf-8')).decode('ascii')
    headers = {
        'Authorization': f'Basic {basic}',
        'Accept': 'application/json',
    }
    try:
        r = HTTP.post(
            'https://db.hfsplay.fr/api/v1/auth/token',
            headers=headers,
            data={'username': user, 'password': password},
            timeout=20,
        )
        r.raise_for_status()
        data = r.json()
        token = data.get('token')
        if not token:
            return None
        _HFSDB_TOKEN['token'] = token
        _HFSDB_TOKEN['expires_at'] = time.time() + 1800
        print('[HfsDB] Token obtido.')
        return token
    except Exception as e:
        print(f'[HfsDB] Erro ao obter token: {e}')
        return None

def _hfsdb_title(game):
    for key in ('name_en', 'name_fr', 'title', 'name'):
        value = game.get(key) if isinstance(game, dict) else ''
        if value:
            return str(value)
    return ''

def _hfsdb_description(game):
    for key in ('description_en', 'description_fr', 'description'):
        value = game.get(key) if isinstance(game, dict) else ''
        if value:
            return str(value)
    return ''

def _hfsdb_metadata_value(game, wanted_names):
    wanted = set(wanted_names)
    for item in game.get('metadata', []) or []:
        if not isinstance(item, dict):
            continue
        name = str(item.get('name') or '')
        value = str(item.get('value') or '').strip()
        if name in wanted and value:
            return value
    return ''

def _hfsdb_release_date(game):
    for key in ('released_at_WORLD', 'released_at_US', 'released_at_PAL', 'released_at_JPN', 'releasedate'):
        value = str(game.get(key) or '').strip()
        if value:
            return value[:10]
    return ''

def _hfsdb_find_media(game, tags):
    medias = game.get('medias', []) if isinstance(game, dict) else []
    if not isinstance(medias, list):
        return ''

    for tag in tags:
        tag_name, _, tag_type = tag.partition('/')
        for media in medias:
            if not isinstance(media, dict):
                continue
            if str(media.get('type') or '') != tag_name:
                continue
            url = str(media.get('file') or '').strip()
            if not url:
                continue
            if not tag_type:
                return url

            metadata = media.get('metadata', []) or []
            for item in metadata if isinstance(metadata, list) else []:
                if not isinstance(item, dict):
                    continue
                if item.get('name') == f'{tag_name}type' and item.get('value') == tag_type:
                    return url
            if str(media.get('description') or '') == tag_type:
                return url
    return ''

def _hfsdb_media_map(game):
    cover_url = _hfsdb_find_media(game, ['cover2d/front', 'cover2d', 'artwork/Flyer', 'cover3d'])
    thumbnail_url = _hfsdb_find_media(game, ['screenshot/in game', 'screenshot/title', 'screenshot'])
    marquee_url = _hfsdb_find_media(game, ['wheel', 'artwork/Marquee'])
    manual_url = _hfsdb_find_media(game, ['manual'])
    cover3d_url = _hfsdb_find_media(game, ['cover3d'])
    return {
        'cover2d_url': cover_url,
        'cover2d': cover_url,
        'image_url': cover_url or thumbnail_url,
        'thumbnail_url': thumbnail_url,
        'marquee_url': marquee_url,
        'manual_url': manual_url,
        'cover3d_url': cover3d_url,
        'cover3d': cover3d_url,
    }

def _pick_best_hfsdb_result(query, data):
    results = data.get('results', []) if isinstance(data, dict) else []
    if not isinstance(results, list) or not results:
        return None
    best_game = None
    best_score = 0.0
    for game in results:
        if not isinstance(game, dict):
            continue
        score = title_similarity(query, _hfsdb_title(game))
        if score > best_score:
            best_score = score
            best_game = game
    if best_game and best_score >= IGDB_SIMILARITY_THRESHOLD:
        return best_game
    return results[0] if len(results) == 1 else None

def fetch_hfsdb_data(filename, game_name, console_key):
    token = get_hfsdb_token()
    if not token:
        return None

    key = (console_key or '').lower()
    query = clean_name(filename) or game_name
    base_url = 'https://db.hfsplay.fr/api/v1/games'
    headers = {'Authorization': f'Token {token}', 'Accept': 'application/json'}

    urls = []
    if key in ARCADE_SYSTEM_KEYS:
        urls.append(f'{base_url}?medias__description={quote(strip_ext(filename))}&system_id=29794')
    else:
        system_ids = HFSDB_SYSTEM_IDS.get(key, [])
        for system_id in system_ids:
            urls.append(f'{base_url}?search={quote(query)}&system={quote(system_id)}&limit=25')
        if not urls:
            urls.append(f'{base_url}?search={quote(query)}&limit=25')

    for url in urls:
        try:
            r = HTTP.get(url, headers=headers, timeout=25)
            if r.status_code in (401, 403):
                print('    [HfsDB] token recusado')
                return None
            r.raise_for_status()
            data = r.json()
        except Exception as e:
            print(f"    [HfsDB] Erro '{query}': {e}")
            continue

        game = _pick_best_hfsdb_result(query, data)
        if not game:
            continue

        media = _hfsdb_media_map(game)
        cover_url = media.get('cover2d_url') or media.get('image_url') or ''
        publisher = game.get('publisher') or _hfsdb_metadata_value(game, ['editor', 'manufacturer'])
        developer = game.get('developer') or _hfsdb_metadata_value(game, ['developer'])
        metadata = _metadata_from_standard_game(
            game_name=query,
            name=_hfsdb_title(game),
            publisher=str(publisher or ''),
            developer=str(developer or ''),
            description=_hfsdb_description(game),
            releasedate=_hfsdb_release_date(game),
            genre=str(game.get('genre') or _hfsdb_metadata_value(game, ['genre']) or ''),
            players=str(game.get('players') or _hfsdb_metadata_value(game, ['players']) or '').replace(' joueurs', '').replace(' joueur', '').replace('+ de ', ''),
            cover_url=cover_url,
        )
        print(f"    [HfsDB] OK {metadata.get('name') or query} -> {cover_url or '(sem capa)'}")
        return make_provider_result('hfsdb', cover_url, metadata, media)

    return None

# ---------------------------------------------------------------------------
# IGDB
# ---------------------------------------------------------------------------

_TOKEN = {'access_token': None, 'expires_at': 0}

def get_igdb_token(client_id, client_secret):
    global _TOKEN
    if not client_id or not client_secret:
        return None
    if _TOKEN['access_token'] and time.time() < _TOKEN['expires_at'] - 60:
        return _TOKEN['access_token']
    try:
        r = HTTP.post('https://id.twitch.tv/oauth2/token', timeout=15,
                      params={'client_id': client_id, 'client_secret': client_secret,
                              'grant_type': 'client_credentials'})
        r.raise_for_status()
        d = r.json()
        _TOKEN['access_token'] = d['access_token']
        _TOKEN['expires_at'] = time.time() + d.get('expires_in', 3600)
        print("[IGDB] Token obtido.")
        return _TOKEN['access_token']
    except Exception as e:
        print(f"[IGDB] Erro ao obter token: {e}")
        return None

def get_igdb_platform_ids(console_key):
    key = console_key.lower()
    systems = CONSOLE_TO_LIBRETRO.get(key, [])
    combined = ' '.join(systems + [key]).lower()
    for kw, ids in IGDB_PLATFORM_MAP:
        if kw in combined:
            return ids
    return []

def fetch_igdb_data(game_name, client_id, client_secret, platform_ids=None):
    """Retorna dict com cover_url e metadados, ou None."""
    token = get_igdb_token(client_id, client_secret)
    if not token:
        return None

    headers = {
        'Client-ID': client_id,
        'Authorization': f'Bearer {token}',
        'Accept': 'application/json',
    }

    base = clean_name(game_name)
    variants = [base] + name_variations(base)
    if clean_name(game_name, aggressive=True) not in variants:
        variants.append(clean_name(game_name, aggressive=True))

    for variant in variants:
        if not variant:
            continue
        try:
            pf = ''
            if platform_ids:
                pf = f'where platforms = ({",".join(str(p) for p in platform_ids)});'
            query = (
                f'fields id,name,cover,first_release_date,genres.name,'
                f'involved_companies.company.name,involved_companies.developer,'
                f'summary,game_modes.name,platforms,total_rating_count,follows,rating;'
                f' search "{variant.replace(chr(34), "")}"; {pf} limit 10;'
            )
            r = HTTP.post('https://api.igdb.com/v4/games', headers=headers, data=query, timeout=15)
            r.raise_for_status()
            games = r.json()
            if not games:
                continue

            # Filtra por plataforma (se informada) e escolhe o melhor por similaridade
            best_game = None
            best_score = 0.0
            for cand in games:
                if not isinstance(cand, dict):
                    continue
                if platform_ids and cand.get('platforms'):
                    if not any(p in platform_ids for p in cand['platforms']):
                        continue
                cname = cand.get('name', '')
                score = title_similarity(variant, cname)
                # desempate: maior popularidade ganha em scores próximos
                pop = int(cand.get('total_rating_count') or cand.get('follows') or 0)
                # peso pequeno de popularidade (até +0.05) para desempatar
                eff = score + min(pop, 1000) / 20000.0
                if eff > best_score:
                    best_score = eff
                    best_game = cand

            if not best_game or best_score < IGDB_SIMILARITY_THRESHOLD:
                top = games[0].get('name', '?') if games else '?'
                print(f"    [IGDB] '{variant}' rejeitado (melhor='{top}' score={best_score:.2f})")
                continue

            game = best_game

            cover_url = None
            cover_id = game.get('cover')
            if cover_id:
                cr = HTTP.post('https://api.igdb.com/v4/covers', headers=headers,
                               data=f'fields image_id; where id = {cover_id};', timeout=15)
                if cr.ok and cr.json():
                    iid = cr.json()[0]['image_id']
                    cover_url = f'https://images.igdb.com/igdb/image/upload/t_cover_big/{iid}.jpg'

            # Metadados
            publisher = ''
            developer = ''
            for ic in game.get('involved_companies', []):
                if not isinstance(ic, dict):
                    continue
                cname = ic.get('company', {}).get('name', '') if isinstance(ic.get('company'), dict) else ''
                if ic.get('developer') and not developer:
                    developer = cname
                elif not ic.get('developer') and not publisher:
                    publisher = cname

            releasedate = ''
            ts = game.get('first_release_date')
            if ts:
                releasedate = datetime.utcfromtimestamp(ts).strftime('%Y-%m-%d')

            genre = ', '.join(g['name'] for g in game.get('genres', []) if isinstance(g, dict))

            popularity = int(game.get('total_rating_count') or game.get('follows') or 0)

            result = {
                'cover_url': cover_url,
                'name': game.get('name', ''),
                'publisher': publisher,
                'developer': developer,
                'description': game.get('summary', ''),
                'releasedate': releasedate,
                'genre': genre,
                'players': '',
                'popularity': popularity,
            }
            pop_str = f" pop={popularity}" if popularity else ""
            if cover_url:
                print(f"    [IGDB] OK {game.get('name')}{pop_str} -> {cover_url}")
            else:
                print(f"    [IGDB] OK '{game.get('name')}'{pop_str} (sem capa)")
            return result

        except Exception as e:
            print(f"    [IGDB] Erro '{variant}': {e}")
            continue

    return None


# ---------------------------------------------------------------------------
# TheGamesDB
# ---------------------------------------------------------------------------

def _thegamesdb_api_key():
    return (os.environ.get('THEGAMESDB_API_KEY') or os.environ.get('GAMESDB_APIKEY') or '').strip()


def _tgdb_platform_ids(console_key):
    return THEGAMESDB_SYSTEM_IDS.get((console_key or '').lower(), [])


def _tgdb_games_list(data):
    games = data.get('data', {}).get('games', []) if isinstance(data, dict) else []
    if isinstance(games, dict):
        games = list(games.values())
    return games if isinstance(games, list) else []


def _tgdb_pick_best_game(query, games):
    best_game = None
    best_score = 0.0
    for game in games:
        if not isinstance(game, dict):
            continue
        title = str(game.get('game_title') or game.get('name') or '')
        score = title_similarity(query, title)
        if score > best_score:
            best_score = score
            best_game = game
    if best_game and best_score >= IGDB_SIMILARITY_THRESHOLD:
        return best_game
    return games[0] if len(games) == 1 else None


def _tgdb_boxart_url(data, game_id):
    boxart = data.get('include', {}).get('boxart', {}) if isinstance(data, dict) else {}
    if not isinstance(boxart, dict):
        return ''
    base_url = boxart.get('base_url', {}) or {}
    base = base_url.get('thumb') or base_url.get('large') or base_url.get('original') or ''
    images_by_game = boxart.get('data', {}) or {}
    images = images_by_game.get(str(game_id), []) if isinstance(images_by_game, dict) else []
    if isinstance(images, dict):
        images = [images]
    if not isinstance(images, list):
        return ''

    chosen = None
    for image in images:
        if not isinstance(image, dict):
            continue
        if image.get('type') == 'boxart' and image.get('side') == 'front':
            chosen = image
            break
    if chosen is None:
        chosen = next((image for image in images if isinstance(image, dict) and image.get('filename')), None)
    if not chosen:
        return ''
    filename = str(chosen.get('filename') or '').strip()
    if not filename:
        return ''
    return base + filename if base else filename


def _tgdb_string_list(value):
    if isinstance(value, str):
        return value
    if isinstance(value, list):
        return ', '.join(str(v) for v in value if isinstance(v, str))
    return ''


def fetch_thegamesdb_data(filename, game_name, console_key):
    api_key = _thegamesdb_api_key()
    if not api_key:
        return None

    query = clean_name(game_name or filename, aggressive=True) or clean_name(filename)
    params = {
        'apikey': api_key,
        'fields': 'players,publishers,genres,overview,last_updated,rating,platform,coop,youtube,alternates',
        'include': 'boxart',
        'name': query,
    }
    platform_ids = _tgdb_platform_ids(console_key)
    if platform_ids:
        params['filter[platform]'] = ','.join(platform_ids)

    try:
        r = HTTP.get('https://api.thegamesdb.net/v1/Games/ByGameName', params=params, timeout=25)
        if r.status_code in (401, 403):
            print('    [TheGamesDB] API key recusada')
            return None
        r.raise_for_status()
        data = r.json()
    except Exception as e:
        print(f"    [TheGamesDB] Erro '{query}': {e}")
        return None

    games = _tgdb_games_list(data)
    game = _tgdb_pick_best_game(query, games)
    if not game:
        return None

    game_id = game.get('id')
    cover_url = _tgdb_boxart_url(data, game_id) if game_id is not None else ''
    metadata = _metadata_from_standard_game(
        game_name=query,
        name=str(game.get('game_title') or ''),
        publisher=_tgdb_string_list(game.get('publishers')),
        developer=_tgdb_string_list(game.get('developers')),
        description=str(game.get('overview') or ''),
        releasedate=str(game.get('release_date') or '')[:10],
        genre=_tgdb_string_list(game.get('genres')),
        players=str(game.get('players') or ''),
        cover_url=cover_url,
    )
    media = {
        'cover2d_url': cover_url,
        'cover2d': cover_url,
        'image_url': cover_url,
    }
    print(f"    [TheGamesDB] OK {metadata.get('name') or query} -> {cover_url or '(sem capa)'}")
    return make_provider_result('thegamesdb', cover_url, metadata, media)

# ---------------------------------------------------------------------------
# Manifest helpers
# ---------------------------------------------------------------------------

def load_manifest(path):
    """Retorna lista de dicts: {path, title, cover2d_url, popularity, raw_line}.
    Formato: sistema/file|title|cover2d_url|popularity
    """
    entries = []
    with open(path, encoding='utf-8') as f:
        for line in f:
            line = line.rstrip('\n\r').lstrip('\ufeff')
            if not line:
                entries.append({'path': '', 'title': '', 'cover2d_url': '', 'popularity': 0, 'raw_line': line})
                continue
            parts = line.split('|')
            path_val = parts[0].strip()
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
                'raw_line': line,
            })
    return entries


def fetch_arcadedb_provider(filename, console_key):
    if (console_key or '').lower() not in ARCADE_SYSTEM_KEYS:
        return None
    try:
        from fetch_arcade_arcadeitalia import (
            fetch_arcadedb,
            apply_arcade_to_csv_row,
            make_csv_row,
        )
    except ImportError:
        print("    [ArcadeDB] módulo não disponível")
        return None

    arcade_data = fetch_arcadedb(strip_ext(filename))
    time.sleep(0.35)
    if not arcade_data:
        print("    ✗ Não encontrado no ArcadeDB")
        return None

    cover_url = arcade_data.get('image_title') or arcade_data.get('image_flyer') or ''
    metadata = _metadata_from_standard_game(
        name=arcade_data.get('name', ''),
        publisher=arcade_data.get('publisher', ''),
        developer=arcade_data.get('developer', ''),
        description=arcade_data.get('description', ''),
        releasedate=arcade_data.get('releasedate', ''),
        genre=arcade_data.get('genre', ''),
        players=arcade_data.get('players', ''),
        cover_url=cover_url,
    )
    media = {
        'cover2d_url': cover_url,
        'cover2d': cover_url,
        'image_url': cover_url,
        'thumbnail_url': arcade_data.get('image_snap', ''),
        'marquee_url': arcade_data.get('image_marquee', ''),
        'cover3d_url': arcade_data.get('image_flyer', ''),
        'cover3d': arcade_data.get('image_flyer', ''),
    }
    print(f"    [ArcadeDB] '{metadata['name']}' -> {cover_url or '(sem title img)'}")
    return make_provider_result(
        'arcadedb', cover_url, metadata, media,
        raw={
            'data': arcade_data,
            'apply_csv': apply_arcade_to_csv_row,
            'make_csv_row': make_csv_row,
        },
        csv_mode='overwrite',
    )


def fetch_hfsplay_provider(filename, game_name, console_key):
    try:
        try:
            import build_info_csv_from_missing_media_hfsplay as hfs
        except Exception:
            hfs = None

        if not hfs:
            return None

        auth = hfs.load_hfsplay_auth()
        try:
            query = hfs.clean_rom_name(filename)
        except Exception:
            query = game_name

        target_system = HFSPLAY_TARGET_SYSTEM_MAP.get((console_key or '').lower())
        game_data = None
        try:
            game_data = hfs.fetch_hfsplay_game(HTTP, auth, query, target_system)
        except Exception:
            game_data = None

        if not game_data:
            try:
                game_data = hfs.fetch_hfsplay_game_by_title(HTTP, auth, query, target_system)
            except Exception:
                game_data = None

        if not game_data:
            return None

        medias = hfs.media_map_from_hfs(game_data)
        cover_url = (
            medias.get('cover2d_url') or medias.get('image_url')
            or medias.get('cover2d') or medias.get('cover3d_url') or ''
        )
        metadata = _metadata_from_standard_game(
            game_name=game_name,
            name=(game_data.get('title') or game_name) if isinstance(game_data, dict) else game_name,
            publisher=game_data.get('publisher', '') if isinstance(game_data, dict) else '',
            developer=game_data.get('developer', '') if isinstance(game_data, dict) else '',
            description=game_data.get('description', '') if isinstance(game_data, dict) else '',
            releasedate=game_data.get('releasedate', '') if isinstance(game_data, dict) else '',
            genre=game_data.get('genre', '') if isinstance(game_data, dict) else '',
            players=str(game_data.get('players', '') or '') if isinstance(game_data, dict) else '',
            cover_url=cover_url,
        )
        if cover_url:
            print(f"    [HFSPlay] OK {game_data.get('title')} -> {cover_url}")
        else:
            print(f"    [HFSPlay] OK {game_data.get('title')} (sem capa)")
        return make_provider_result('hfsplay', cover_url, metadata, medias)
    except Exception as e:
        print(f"    [HFSPlay] Erro: {e}")
        return None

def save_manifest(path, entries):
    with open(path, 'w', encoding='utf-8', newline='\n') as f:
        for e in entries:
            if not e['path']:
                f.write('\n')
            else:
                cover = e.get('cover2d_url', '')
                title = e.get('title', '')
                pop = e.get('popularity', 0) or 0
                f.write(f"{e['path']}|{title}|{cover}|{pop}\n")

def parse_path(manifest_path):
    """'ps2/Game Name (USA).chd' → (console_key='ps2', filename='Game Name (USA).chd')"""
    p = manifest_path.strip()
    if '/' in p:
        parts = p.split('/', 1)
        return parts[0].strip(), parts[1].strip()
    return '', p

# ---------------------------------------------------------------------------
# CSV helpers
# ---------------------------------------------------------------------------

def load_csv(path):
    """Retorna (fieldnames, list_of_dicts, key_index).
    key_index: {normalized_path → index_in_list}
    """
    if not os.path.exists(path):
        return CSV_FIELDNAMES[:], [], {}

    rows = []
    key_index = {}
    with open(path, encoding='utf-8', newline='') as f:
        reader = csv.DictReader(f)
        fieldnames = reader.fieldnames or CSV_FIELDNAMES[:]
        for i, row in enumerate(reader):
            rows.append(dict(row))
            key_index[row.get('path', '').strip()] = i

    return fieldnames, rows, key_index

def save_csv(path, fieldnames, rows):
    with open(path, 'w', encoding='utf-8', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames, extrasaction='ignore')
        writer.writeheader()
        for row in rows:
            writer.writerow(row)

def _set_if_empty(row, field, value):
    """Define field somente se estiver vazio."""
    if value and not row.get(field, '').strip():
        row[field] = value
        return True
    return False

def update_csv_row(row, cover_url, igdb_data, console_key, filename, media=None):
    """Atualiza campos vazios de uma linha CSV com dados coletados."""
    media = media or {}
    changed = False
    changed |= _set_if_empty(row, 'cover2d_url', cover_url)
    changed |= _set_if_empty(row, 'cover2d', cover_url)
    changed |= _set_if_empty(row, 'image_url', media.get('image_url') or cover_url)
    changed |= _set_if_empty(row, 'thumbnail_url', media.get('thumbnail_url'))
    changed |= _set_if_empty(row, 'marquee_url', media.get('marquee_url'))
    changed |= _set_if_empty(row, 'manual_url', media.get('manual_url'))
    changed |= _set_if_empty(row, 'cover3d_url', media.get('cover3d_url'))
    changed |= _set_if_empty(row, 'cover3d', media.get('cover3d'))
    if igdb_data:
        changed |= _set_if_empty(row, 'name', igdb_data.get('name'))
        changed |= _set_if_empty(row, 'publisher', igdb_data.get('publisher'))
        changed |= _set_if_empty(row, 'developer', igdb_data.get('developer'))
        changed |= _set_if_empty(row, 'description', igdb_data.get('description'))
        changed |= _set_if_empty(row, 'releasedate', igdb_data.get('releasedate'))
        changed |= _set_if_empty(row, 'genre', igdb_data.get('genre'))
        changed |= _set_if_empty(row, 'players', igdb_data.get('players'))
    return changed

def make_new_csv_row(cover_url, igdb_data, console_key, filename, media=None):
    """Cria nova linha CSV para um jogo não encontrado no CSV."""
    media = media or {}
    game_name = clean_name(filename)
    row = {f: '' for f in CSV_FIELDNAMES}
    row['mnemonico'] = console_key
    row['path'] = filename
    row['cover2d_url'] = cover_url or ''
    row['cover2d'] = cover_url or ''
    row['image_url'] = media.get('image_url') or cover_url or ''
    row['thumbnail_url'] = media.get('thumbnail_url') or ''
    row['marquee_url'] = media.get('marquee_url') or ''
    row['manual_url'] = media.get('manual_url') or ''
    row['cover3d_url'] = media.get('cover3d_url') or ''
    row['cover3d'] = media.get('cover3d') or ''
    row['name'] = game_name
    if igdb_data:
        row['name'] = igdb_data.get('name') or game_name
        row['publisher'] = igdb_data.get('publisher', '')
        row['developer'] = igdb_data.get('developer', '')
        row['description'] = igdb_data.get('description', '')
        row['releasedate'] = igdb_data.get('releasedate', '')
        row['genre'] = igdb_data.get('genre', '')
        row['players'] = igdb_data.get('players', '')
    return row


def metadata_still_needed(entry, filename, metadata, fix_popularity=False):
    metadata = metadata or {}
    if _is_bad_title(entry.get('title', ''), filename) and not metadata.get('name'):
        return True
    if fix_popularity and not entry.get('popularity') and not metadata.get('popularity'):
        return True
    return False


def fetch_provider_result(provider_name, filename, game_name, console_key,
                          has_igdb=False, igdb_client_id='', igdb_client_secret=''):
    key = (console_key or '').lower()

    if provider_name == 'arcadedb':
        return fetch_arcadedb_provider(filename, console_key)

    if provider_name == 'libretro':
        cover = fetch_libretro_cover(filename, game_name, console_key)
        return make_provider_result('libretro', cover) if cover else None

    if provider_name == 'screenscraper':
        return fetch_screenscraper_data(filename, game_name, console_key)

    if provider_name == 'hfsdb':
        return fetch_hfsdb_data(filename, game_name, console_key)

    if provider_name == 'igdb':
        if not has_igdb:
            return None
        platform_ids = get_igdb_platform_ids(console_key)
        search_names = fbneo_search_names(strip_ext(filename)) if key in ARCADE_SYSTEM_KEYS else [game_name]
        for search_name in search_names:
            data = fetch_igdb_data(search_name, igdb_client_id, igdb_client_secret, platform_ids)
            if data:
                cover = data.get('cover_url') or ''
                media = {'cover2d_url': cover, 'cover2d': cover, 'image_url': cover}
                return make_provider_result('igdb', cover, data, media)
        return None

    if provider_name == 'thegamesdb':
        return fetch_thegamesdb_data(filename, game_name, console_key)

    if provider_name == 'hfsplay':
        return fetch_hfsplay_provider(filename, game_name, console_key)

    return None

# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def run(manifest_path, csv_path=None, limit=None, dry_run=False, reset=False,
    igdb_client_id='', igdb_client_secret='', fix_titles=False, fix_popularity=False,
    providers=None):

    state_file = manifest_path + '.progress.json'
    last_path = ''
    if not reset and os.path.exists(state_file):
        try:
            st = json.load(open(state_file))
            last_path = st.get('last_path', '')
            print(f"[State] Retomando após: {last_path}")
        except Exception:
            pass

    has_igdb = bool(igdb_client_id and igdb_client_secret)
    enabled_providers = parse_provider_order(providers)
    print(f"\n{'='*55}")
    print(f"Manifest   : {manifest_path}")
    print(f"CSV        : {csv_path or '(não fornecido)'}")
    print(f"Providers  : {', '.join(enabled_providers)}")
    print(f"IGDB       : {'OK' if has_igdb else 'NO (nao configurado)'}")
    print(f"Dry-run    : {'SIM' if dry_run else 'NÃO'}")
    print(f"Fix-titles : {'SIM' if fix_titles else 'NÃO'}")
    print(f"Fix-pop    : {'SIM' if fix_popularity else 'NÃO'}")
    print(f"{'='*55}\n")

    # Carrega manifest
    entries = load_manifest(manifest_path)

    def _needs_processing(e):
        if not e['path']:
            return False
        if not e['cover2d_url']:
            return True
        _, fn = parse_path(e['path'])
        if fix_titles and _is_bad_title(e.get('title', ''), fn):
            return True
        if fix_popularity and not e.get('popularity'):
            return True
        return False

    total_entries = len([e for e in entries if _needs_processing(e)])
    print(f"Entradas a processar: {total_entries}\n")

    # Carrega CSV (se fornecido)
    csv_fieldnames, csv_rows, csv_index = (CSV_FIELDNAMES[:], [], {})
    if csv_path:
        csv_fieldnames, csv_rows, csv_index = load_csv(csv_path)

    # Contadores
    stats = {
        'processed': 0,
        'providers': {name: 0 for name in AVAILABLE_PROVIDERS},
        'not_found': 0,
        'manifest_updated': 0,
        'title_updated': 0,
        'pop_updated': 0,
        'csv_updated': 0,
        'csv_created': 0,
    }

    skipping = bool(last_path)
    processed = 0

    for entry in entries:
        if not entry['path']:
            continue

        # Resume: pula até achar o último processado
        if skipping:
            if entry['path'] == last_path:
                skipping = False
            continue

        console_key, filename = parse_path(entry['path'])

        # Só processa entradas sem cover2d (ou com título errado se fix_titles)
        if not _needs_processing(entry):
            continue

        game_name = clean_name(filename)
        print(f"[{stats['processed']+1}] {entry['path']}")
        print(f"    Título atual: {entry.get('title','')!r}  Nome limpo: {game_name}")

        cover_url = None
        metadata = None
        media = {}
        source = None
        source_result = None
        csv_result = None

        for provider_name in enabled_providers:
            if not should_query_provider(
                provider_name, console_key, cover_url, entry, filename,
                fix_titles=fix_titles, fix_popularity=fix_popularity,
            ):
                continue

            result = fetch_provider_result(
                provider_name,
                filename,
                game_name,
                console_key,
                has_igdb=has_igdb,
                igdb_client_id=igdb_client_id,
                igdb_client_secret=igdb_client_secret,
            )
            if not result:
                continue

            result_cover = result.get('cover_url') or ''
            result_metadata = result.get('metadata') or {}
            result_media = result.get('media') or {}

            if metadata_has_value(result_metadata):
                metadata = merge_metadata(metadata, result_metadata)

            for media_key, media_value in result_media.items():
                if media_value and not media.get(media_key):
                    media[media_key] = media_value

            if result.get('csv_mode') == 'overwrite':
                csv_result = result
            elif csv_result is None and (result_cover or metadata_has_value(result_metadata) or any(result_media.values())):
                csv_result = result

            if result_cover and not cover_url:
                cover_url = result_cover
                source = result.get('source') or provider_name
                source_result = result
                stats['providers'][source] = stats['providers'].get(source, 0) + 1

            if cover_url and not metadata_still_needed(entry, filename, metadata, fix_popularity):
                break

        already_has_cover = bool(entry.get('cover2d_url'))
        if not cover_url and not already_has_cover:
            print(f"    ✗ Capa não encontrada")
            stats['not_found'] += 1
        elif cover_url and not already_has_cover:
            print(f"    OK Capa via {source}: {cover_url}")

        force_overwrite = bool(source_result and source_result.get('csv_mode') == 'overwrite')
        if cover_url and (force_overwrite or not entry['cover2d_url']):
            if not dry_run:
                entry['cover2d_url'] = cover_url
            stats['manifest_updated'] += 1

        if metadata and metadata.get('name') and (force_overwrite or _is_bad_title(entry.get('title', ''), filename)):
            old_title = entry.get('title', '')
            new_title = metadata['name']
            if not dry_run:
                entry['title'] = new_title
            print(f"    [Título] {old_title!r} → {new_title!r}")
            stats['title_updated'] += 1

        if metadata and metadata.get('popularity') and not entry.get('popularity'):
            if not dry_run:
                entry['popularity'] = metadata['popularity']
            print(f"    [Pop] {metadata['popularity']}")
            stats['pop_updated'] += 1

        if csv_path and (cover_url or metadata_has_value(metadata) or any(media.values())):
            if csv_result and csv_result.get('csv_mode') == 'overwrite' and csv_result.get('raw'):
                raw = csv_result['raw']
                arcade_data = raw.get('data')
                apply_csv = raw.get('apply_csv')
                make_csv_row = raw.get('make_csv_row')
                if filename in csv_index:
                    if not dry_run:
                        apply_csv(csv_rows[csv_index[filename]], arcade_data)
                    stats['csv_updated'] += 1
                    print(f"    [CSV] Linha atualizada")
                else:
                    if not dry_run:
                        new_row = make_csv_row(arcade_data, console_key, filename)
                        csv_rows.append(new_row)
                        csv_index[filename] = len(csv_rows) - 1
                    stats['csv_created'] += 1
                    print(f"    [CSV] Nova linha criada")
            else:
                if filename in csv_index:
                    idx = csv_index[filename]
                    changed = update_csv_row(csv_rows[idx], cover_url, metadata, console_key, filename, media)
                    if changed:
                        stats['csv_updated'] += 1
                        print(f"    [CSV] Linha atualizada")
                else:
                    new_row = make_new_csv_row(cover_url, metadata, console_key, filename, media)
                    if not dry_run:
                        csv_rows.append(new_row)
                        csv_index[filename] = len(csv_rows) - 1
                    stats['csv_created'] += 1
                    print(f"    [CSV] Nova linha criada")

        stats['processed'] += 1

        # Salva progresso
        if not dry_run:
            try:
                json.dump({'last_path': entry['path'], 'timestamp': time.time()},
                          open(state_file, 'w'))
            except Exception:
                pass

        processed += 1
        if limit and processed >= limit:
            print(f"\n[Limit] Atingido limite de {limit} registros.")
            break

    # Persiste arquivos
    if not dry_run:
        save_manifest(manifest_path, entries)
        print(f"\nOK Manifest salvo: {manifest_path}")

        if csv_path and (stats['csv_updated'] or stats['csv_created']):
            save_csv(csv_path, csv_fieldnames, csv_rows)
            print(f"OK CSV salvo: {csv_path}")

        # Remove state se terminou sem limite
        if not limit and os.path.exists(state_file):
            os.remove(state_file)

    # Sumário final
    now = datetime.now()
    lines = [
        '=' * 55,
        f"SUMARIO - {now.strftime('%d/%m/%Y %H:%M:%S')}",
        '=' * 55,
        f"Processados         : {stats['processed']}",
        f"Capas adicionadas   : {stats['manifest_updated']}" + (' (dry-run)' if dry_run else ''),
        f"Títulos corrigidos  : {stats['title_updated']}" + (' (dry-run)' if dry_run else ''),
        f"Popularidade salva  : {stats['pop_updated']}" + (' (dry-run)' if dry_run else ''),
        f"Não encontrados     : {stats['not_found']}",
        '-' * 55,
        'FONTES:',
    ]
    for provider_name in enabled_providers:
        lines.append(f"  {provider_name:<16}: {stats['providers'].get(provider_name, 0)}")
    lines.extend([
        '-' * 55,
        'CSV:',
        f"  Linhas atualizadas: {stats['csv_updated']}",
        f"  Linhas criadas    : {stats['csv_created']}",
        '=' * 55,
    ])
    summary = '\n'.join(lines)
    print('\n' + summary)

    fname = f"cover2d_run_{now.strftime('%Y%m%d_%H%M%S')}.txt"
    try:
        with open(fname, 'w', encoding='utf-8') as f:
            f.write(summary + '\n')
        print(f"\nSumário gravado em: {fname}")
    except Exception:
        pass


def main():
    parser = argparse.ArgumentParser(
        description='Preenche cover2d via providers configuráveis, atualiza manifest e CSV'
    )
    parser.add_argument('--manifest', default=DEFAULT_MANIFEST,
                        help=f'Caminho do catalog_manifest_*.txt (Padrão: {DEFAULT_MANIFEST})')
    parser.add_argument('--csv', default=DEFAULT_CSV,
                        help=f'Caminho do info_from_hfsplay_*.csv (Padrão: {DEFAULT_CSV})')
    parser.add_argument('--limit', type=int, default=None,
                        help='Máximo de registros a processar')
    parser.add_argument('--dry-run', action='store_true',
                        help='Simula sem gravar arquivos')
    parser.add_argument('--reset', action='store_true',
                        help='Ignora progresso salvo e começa do zero')
    parser.add_argument('--igdb-client-id', default=DEFAULT_IGDB_CLIENT_ID)
    parser.add_argument('--igdb-client-secret', default=DEFAULT_IGDB_CLIENT_SECRET)
    parser.add_argument('--providers', default=DEFAULT_PROVIDER_ORDER,
                        help=f'Ordem dos providers separados por vírgula (Padrão: {DEFAULT_PROVIDER_ORDER})')
    parser.add_argument('--fix-titles', action='store_true',
                        help='Corrige títulos tipo código ROM via IGDB (inclusive entradas com capa)')
    parser.add_argument('--fix-popularity', action='store_true',
                        help='Preenche popularidade=0 via IGDB para entradas que já têm capa/título')
    args = parser.parse_args()

    # Validação mínima
    if not args.manifest or not os.path.exists(args.manifest):
        print(f"ERRO: Arquivo manifest não encontrado: {args.manifest}")
        return

    run(
        manifest_path=args.manifest,
        csv_path=args.csv,
        limit=args.limit,
        dry_run=args.dry_run,
        reset=args.reset,
        igdb_client_id=args.igdb_client_id,
        igdb_client_secret=args.igdb_client_secret,
        fix_titles=args.fix_titles,
        fix_popularity=args.fix_popularity,
        providers=args.providers,
    )


if __name__ == '__main__':
    main()
"""
run_missing_cover2d_libretro_igdb.py
=====================================
Preenche cover2d_url em entradas de um catalog_manifest_*.txt que ainda não
têm capa, buscando em uma cadeia configurável de providers.

Providers disponíveis:
    arcadedb, libretro, screenscraper, hfsdb, igdb, thegamesdb, hfsplay

Atualiza:
  - O próprio manifest (coluna cover2d_url após '|')
  - O CSV opcional (info_from_hfsplay_*.csv): atualiza campos vazios ou cria
    novo registro para jogos ainda não listados.

NÃO usa banco de dados nem PythonAnywhere.

Uso:
    python run_missing_cover2d_libretro_igdb.py \\
        --manifest catalog_manifest_ps2.txt \\
        --csv info_from_hfsplay_ps2.csv

    python run_missing_cover2d_libretro_igdb.py \
        --manifest catalog_manifest_ps2.txt \
        --providers libretro,screenscraper,hfsdb,igdb,thegamesdb,hfsplay

    python run_missing_cover2d_libretro_igdb.py \\
    IGDB_CLIENT_ID, IGDB_CLIENT_SECRET
    SCREENSCRAPER_DEV_LOGIN ou SCREENSCRAPER_DEV_ID + SCREENSCRAPER_DEV_PASSWORD
    SCREENSCRAPER_USER, SCREENSCRAPER_PASSWORD
    HFS_DEV_LOGIN ou HFSDB_DEV_LOGIN ou HFSDB_USER + HFSDB_PASSWORD
    THEGAMESDB_API_KEY ou GAMESDB_APIKEY
        --limit 50 --dry-run

Variáveis .env opcionais:
    IGDB_CLIENT_ID, IGDB_CLIENT_SECRET
"""

import os
import re
import csv
import sys
import time
import json
import base64
import argparse
import difflib
import requests
import xml.etree.ElementTree as ET
from datetime import datetime
from dotenv import load_dotenv
from urllib.parse import quote, urlencode
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

load_dotenv()

# ---------------------------------------------------------------------------
# Mapeamento console-mnemônico → nome repo Libretro
# ---------------------------------------------------------------------------
CONSOLE_TO_LIBRETRO = {
    'ps2':    ['Sony - PlayStation 2'],
    'ps1':    ['Sony - PlayStation'],
    'psx':    ['Sony - PlayStation'],
    'psp':    ['Sony - PlayStation Portable'],
    'nes':    ['Nintendo - Nintendo Entertainment System'],
    'snes':   ['Nintendo - Super Nintendo Entertainment System'],
    'n64':    ['Nintendo - Nintendo 64'],
    'gba':    ['Nintendo - Game Boy Advance'],
    'gbc':    ['Nintendo - Game Boy Color'],
    'gb':     ['Nintendo - Game Boy'],
    'nds':    ['Nintendo - Nintendo DS'],
    'genesis':['Sega - Mega Drive - Genesis'],
    'megadrive': ['Sega - Mega Drive - Genesis'],
    'saturn': ['Sega - Saturn'],
    'dreamcast': ['Sega - Dreamcast'],
    'gamegear':  ['Sega - Game Gear'],
    'mastersystem': ['Sega - Master System - Mark III'],
    'sms': ['Sega - Master System - Mark III'],
    'gc':     ['Nintendo - GameCube'],
    'ngc':    ['Nintendo - GameCube'],
    'wii':    ['Nintendo - Wii'],
    'xbox':   ['Microsoft - Xbox'],
    'xbox360':['Microsoft - Xbox 360'],
    'atari2600': ['Atari - 2600'],
    'a26':       ['Atari - 2600'],
    'a78':       ['Atari - 7800'],
    'jaguar':    ['Atari - Jaguar'],
    'atarijaguar': ['Atari - Jaguar'],
    'fbneo':     ['FBNeo - Arcade Games'],
    'gg':        ['Sega - Game Gear'],
    'lynx':      ['Atari - Lynx'],
    'mame2003Plus': ['MAME'],
    'megacd':    ['Sega - Mega-CD - Sega CD'],
    'neocd':     ['SNK - Neo Geo CD'],
    'neogeocd':  ['SNK - Neo Geo CD'],
    'ngcd':      ['SNK - Neo Geo CD'],
    'ngp':       ['SNK - Neo Geo Pocket'],
    'pce':       ['NEC - PC Engine - TurboGrafx 16'],
    'ws':        ['Bandai - WonderSwan'],
    '3ds':       ['Nintendo - Nintendo 3DS'],
    'sg1000':       ['Sega - SG-1000'],
    'colecovision': ['Coleco - ColecoVision'],
    'virtualboy':   ['Nintendo - Virtual Boy'],
    'gameandwatch': ['Handheld Electronic Game'],
    'gamewatch':    ['Handheld Electronic Game'],
    'c64':          ['Commodore - 64'],
    'amiga500':     ['Commodore - Amiga'],
    'amiga1200':    ['Commodore - Amiga'],
    'amigacd32':    ['Commodore - CD32'],
    'amigacdtv':    ['Commodore - CDTV'],
    'zxspectrum':   ['Sinclair - ZX Spectrum'],
    'amstradcpc':   ['Amstrad - CPC'],
    'vectrex':      ['GCE - Vectrex'],
    'intellivision':['Mattel - Intellivision'],
    'o2em':         ['Magnavox - Odyssey2'],
    'pokemini':     ['Nintendo - Pokemon Mini'],
    'supervision':  ['Watara - Supervision'],
    'msx':          ['Microsoft - MSX'],
    'msx2':         ['Microsoft - MSX2'],
    '3do':          ['The 3DO Company - 3DO'],
    # --- sistemas adicionais do catalog_manifest ---
    'adam':          ['Coleco - Adam'],
    'advision':      ['Entex - Adventure Vision'],
    'apfm1000':      ['APF - M1000'],
    'apple2':        ['Apple - Apple II'],
    'apple2gs':      ['Apple - Apple IIGS'],
    'aquarius':      ['Mattel - Aquarius'],
    'arcadia':       ['Emerson - Arcadia 2001'],
    'archimedes':    ['Acorn - Archimedes'],
    'arduboy':       ['Arduboy Inc - Arduboy'],
    'astrocade':     ['Bally - Astrocade'],
    'atari800':      ['Atari - 8-bit'],
    'atarist':       ['Atari - ST'],
    'atomiswave':    ['Sammy - Atomiswave'],
    'bbcmicro':      ['Acorn - BBC Micro'],
    'c128':          ['Commodore - 128'],
    'c20':           ['Commodore - VIC-20'],
    'casloopy':      ['Casio - Loopy'],
    'cdi':           ['Philips - CD-i'],
    'channelf':      ['Fairchild - Channel F'],
    'coco':          ['Tandy - Color Computer'],
    'cplus4':        ['Commodore - Plus-4'],
    'crvision':      ['VTech - CreatiVision'],
    'daphne':        ['Daphne'],
    'dos':           ['DOS'],
    'fds':           ['Nintendo - Family Computer Disk System'],
    'fm7':           ['Fujitsu - FM-7'],
    'fmtowns':       ['Fujitsu - FM Towns'],
    'gamate':        ['Bit Corporation - Gamate'],
    'gamecom':       ['Tiger - Game.com'],
    'gamepock':      ['Epoch - Game Pocket Computer'],
    'gmaster':       ['Hartung - Game Master'],
    'gp32':          ['GamePark - GP32'],
    'gx4000':        ['Amstrad - GX4000'],
    'hbmame':        ['MAME'],
    'jaguarcd':      ['Atari - Jaguar CD'],
    'lowresnx':      ['LowRes NX'],
    'mame':          ['MAME'],
    'megadrive-msu': ['Sega - Mega Drive - Genesis'],
    'megaduck':      ['Welback - Mega Duck'],
    'model2':        ['Sega - Model 2'],
    'multivision':   ['Othello - Multivision'],
    'naomi':         ['Sega - NAOMI'],
    'naomi2':        ['Sega - NAOMI 2'],
    'neogeo64':      ['SNK - Neo Geo 64'],
    'oricatmos':     ['Tangerine - Oric Atmos'],
    'pc88':          ['NEC - PC-88'],
    'pc98':          ['NEC - PC-98'],
    'pcfx':          ['NEC - PC-FX'],
    'pegasus':       ['Nintendo - Nintendo Entertainment System'],
    'pet':           ['Commodore - PET'],
    'pico8':         ['Lexaloffle - PICO-8'],
    'ps3':           ['Sony - PlayStation 3'],
    'satellaview':   ['Nintendo - Satellaview'],
    'scummvm':       ['ScummVM'],
    'scv':           ['Epoch - Super Cassette Vision'],
    'segastv':       ['Sega - ST-V'],
    'simcoupe':      ['MGT - SAM Coupe'],
    'snes-msu':      ['Nintendo - Super Nintendo Entertainment System'],
    'spectravideo':  ['Spectravideo - SVI-3x8'],
    'sufami':        ['Nintendo - Sufami Turbo'],
    'supracan':      ['Funtech - Super Acan'],
    'switch':        ['Nintendo - Nintendo Switch'],
    'thomson':       ['Thomson - MO', 'Thomson - TO'],
    'tic80':         ['TIC-80'],
    'triforce':      ['Sega - Triforce'],
    'tutor':         ['Tomy - Tutor'],
    'uzebox':        ['Uzebox'],
    'vc4000':        ['Interton - VC 4000'],
    'vg5k':          ['Philips - VG 5000'],
    'vsmile':        ['VTech - V.Smile'],
    'wasm4':         ['WASM-4'],
    'wiiu':          ['Nintendo - Wii U'],
    'wsc':           ['Bandai - WonderSwan Color'],
    'x1':            ['Sharp - X1'],
    'x68000':        ['Sharp - X68000'],
    'xegs':          ['Atari - XEGS'],
    'zx81':          ['Sinclair - ZX81'],
}

# IGDB platform IDs
IGDB_PLATFORM_MAP = [
    ('playstation 2',   [8]),
    ('playstation portable', [38]),
    ('playstation vita', [46]),
    ('playstation 3',   [9]),
    ('playstation 4',   [48]),
    ('playstation',     [7]),
    ('game boy advance', [24]),
    ('game boy color',  [22]),
    ('game boy',        [33]),
    ('nintendo 64',     [4]),
    ('nintendo 3ds',    [37]),
    ('nintendo ds',     [20]),
    ('super nintendo',  [19]),
    ('nintendo entertainment', [18]),
    ('game & watch',    [307]),
    ('game and watch',  [307]),
    ('gameandwatch',    [307]),
    ('gamewatch',       [307]),
    ('wii u',           [41]),
    ('wii',             [5]),
    ('mega drive',      [29]),
    ('genesis',         [29]),
    ('sega saturn',     [32]),
    ('saturn',          [32]),
    ('dreamcast',       [23]),
    ('game gear',       [35]),
    ('master system',   [64]),
    ('xbox 360',        [12]),
    ('xbox',            [11]),
    ('arcade',          [52]),
    ('fbneo',           [52]),
    ('colecovision',    [68]),
    ('virtual boy',     [87]),
    ('commodore 64',    [15]),
    ('amiga cd32',      [114]),
    ('amigacd32',       [114]),
    ('cd32',            [114]),
    ('amiga500',        [16]),
    ('amiga1200',       [16]),
    ('amigacdtv',       [16]),
    ('amiga',           [16]),
    ('zx spectrum',     [26]),
    ('amstrad cpc',     [25]),
    ('vectrex',         [70]),
    ('intellivision',   [67]),
    ('odyssey 2',       [133]),
    ('odyssey2',        [133]),
    ('videopac',        [133]),
    ('pokemon mini',    [75]),
    ('neo geo cd',      [136]),
    ('neo-geo cd',      [136]),
    ('neogeocd',        [136]),
    ('neocd',           [136]),
    ('ngcd',            [136]),
    ('atari jaguar',    [62]),
    ('jaguar',          [62]),
    ('sg-1000',         [43]),
    ('sega sg',         [43]),
    ('3do',             [50]),
    # --- adicionais ---
    ('dos',             [13]),
    ('atari 8-bit',     [65]),
    ('atari800',        [65]),
    ('xegs',            [65]),
    ('atari st',        [63]),
    ('atarist',         [63]),
    ('fm towns',        [118]),
    ('fmtowns',         [118]),
    ('sharp x68000',    [121]),
    ('x68000',          [121]),
    ('famicom disk',    [51]),
    ('fds',             [51]),
    ('apple ii',        [75]),
    ('apple2',          [75]),
    ('apple iigs',      [75]),
    ('vic-20',          [71]),
    ('vic20',           [71]),
    ('c20',             [71]),
    ('nintendo switch', [130]),
    ('switch',          [130]),
    ('wii u',           [41]),
    ('wiiu',            [41]),
    ('neo geo 64',      [80]),
    ('neogeo64',        [80]),
    ('pc-fx',           [274]),
    ('pcfx',            [274]),
    ('wonderswan color',[45]),
    ('wsc',             [45]),
    ('pc-88',           [149]),
    ('pc88',            [149]),
    ('pc-98',           [98]),
    ('pc98',            [98]),
    ('playstation 3',   [9]),
    ('ps3',             [9]),
    ('zx81',            [26]),
    ('jaguar cd',       [62]),
    ('jaguarcd',        [62]),
    ('satellaview',     [51]),
    ('scummvm',         []),
]

LIBRETRO_BASE = "https://raw.githubusercontent.com/libretro-thumbnails"

CSV_FIELDNAMES = [
    'mnemonico', 'path', 'info_id', 'name', 'publisher', 'description',
    'releasedate', 'genre', 'players', 'developer',
    'image_url', 'video_url', 'marquee_url', 'thumbnail_url', 'manual_url',
    'cover2d_url', 'cover2d', 'cover3d_url', 'cover3d',
]

# ---------------------------------------------------------------------------
# HTTP session (local — sem proxy PythonAnywhere)
# ---------------------------------------------------------------------------

def create_session():
    session = requests.Session()
    retry = Retry(
        total=None, status=4, connect=0, read=0, other=0, redirect=0,
        backoff_factor=1, status_forcelist=[429, 500, 502, 503, 504],
    )
    adapter = HTTPAdapter(max_retries=retry)
    session.mount("http://", adapter)
    session.mount("https://", adapter)
    proxy = (os.environ.get('https_proxy') or os.environ.get('http_proxy')
             or os.environ.get('HTTPS_PROXY') or os.environ.get('HTTP_PROXY'))
    if proxy:
        session.proxies = {'http': proxy, 'https': proxy}
    return session

HTTP = create_session()

# ---------------------------------------------------------------------------
# Nome helpers
# ---------------------------------------------------------------------------

ROM_EXTS = (
    '.chd', '.iso', '.bin', '.cue', '.img', '.mdf', '.sfc', '.smc', '.nes',
    '.gba', '.gbc', '.gb', '.n64', '.z64', '.v64', '.md', '.gen', '.smd',
    '.pbp', '.cso', '.nds', '.3ds', '.cia', '.gcm', '.wbfs', '.wad', '.rom',
    '.sms', '.gg', '.a26', '.a78', '.lnx', '.ws', '.wsc', '.pce', '.ngp', '.ngc',
    # new systems
    '.sg', '.col', '.vb', '.vboy', '.d64', '.z80', '.tzx', '.tap', '.sna',
    '.scl', '.trd', '.cpr', '.sv', '.int', '.vec', '.mgw',
)

def strip_ext(name):
    nl = name.lower()
    for ext in ('.tar.gz', '.zip', '.7z', '.rar') + ROM_EXTS:
        if nl.endswith(ext):
            return name[:-len(ext)]
    return name

def clean_name(filename, aggressive=False):
    name = strip_ext(filename or '')
    while '(' in name:
        name = re.sub(r'\([^)]*\)', '', name)
    while '[' in name:
        name = re.sub(r'\[[^\]]*\]', '', name)
    if aggressive:
        name = re.sub(r'[:\-\'\.!\&]', ' ', name)
        name = re.sub(r'\s+\d+$', '', name)
        name = re.sub(r'^the\s+', '', name, flags=re.IGNORECASE)
    return re.sub(r'\s+', ' ', name).strip().strip('-_ ')

def name_variations(name):
    vs = [name]
    ar = {' 1': ' I', ' 2': ' II', ' 3': ' III', ' 4': ' IV',
          ' 5': ' V', ' 6': ' VI', ' 7': ' VII', ' 8': ' VIII', ' 9': ' IX'}
    for a, r in ar.items():
        if a in name: vs.append(name.replace(a, r))
    for r, a in {v: k for k, v in ar.items()}.items():
        if r in name: vs.append(name.replace(r, a))
    for o, n in [(' and ', ' & '), (' & ', ' and '), (' & ', ' _ '), (' _ ', ' & ')]:
        if o.lower() in name.lower():
            vs.append(re.sub(re.escape(o), n, name, flags=re.IGNORECASE))
    return list(dict.fromkeys(vs))  # dedup preserving order


def fbneo_search_names(rom_stem):
    """Converte código ROM fbneo em variações de nomes pesquisáveis.

    Ex: '1943kai' → ['1943kai', '1943 kai', '1943']
        '3countb' → ['3countb', '3 count b', '3 count']
    """
    names = [rom_stem]
    # inserir espaço entre dígitos e letras
    spaced = re.sub(r'(\d+)([a-z])', r'\1 \2', rom_stem)
    spaced = re.sub(r'([a-z]{2,})(\d)', r'\1 \2', spaced).strip()
    if spaced != rom_stem:
        names.append(spaced)
    # remover sufixo de variante (j=japan, u=usa, b=bootleg, a=alt, w=world)
    base = re.sub(r'[jJuUbBaAwW]$', '', rom_stem).strip()
    if base and base != rom_stem:
        names.append(base)
        spaced_base = re.sub(r'(\d+)([a-z])', r'\1 \2', base)
        spaced_base = re.sub(r'([a-z]{2,})(\d)', r'\1 \2', spaced_base).strip()
        if spaced_base not in names:
            names.append(spaced_base)
    return list(dict.fromkeys(names))


def _is_bad_title(title, filename):
    """True se o título parece ser código ROM (lowercase sem espaços)."""
    if not title:
        return True
    stem = strip_ext(filename)
    if title == stem:
        return True
    # todo lowercase sem espaços = padrão de código ROM
    if re.match(r'^[a-z0-9]+$', title):
        return True
    return False


def parse_provider_order(value):
    providers = []
    raw_items = re.split(r'[,;]', value or DEFAULT_PROVIDER_ORDER)
    for raw in raw_items:
        name = raw.strip().lower()
        if not name:
            continue
        name = PROVIDER_ALIASES.get(name, name)
        if name not in AVAILABLE_PROVIDERS:
            print(f"[Providers] Ignorando provider desconhecido: {raw}")
            continue
        if name not in providers:
            providers.append(name)
    return providers or list(AVAILABLE_PROVIDERS)


def make_provider_result(source, cover_url='', metadata=None, media=None, raw=None,
                         csv_mode='fill'):
    metadata = dict(metadata or {})
    media = dict(media or {})
    cover_url = cover_url or media.get('cover2d_url') or media.get('image_url') or ''
    if cover_url:
        media.setdefault('cover2d_url', cover_url)
        media.setdefault('cover2d', cover_url)
        media.setdefault('image_url', cover_url)
        metadata.setdefault('cover_url', cover_url)
    return {
        'source': source,
        'cover_url': cover_url,
        'metadata': metadata,
        'media': media,
        'raw': raw,
        'csv_mode': csv_mode,
    }


def metadata_has_value(metadata):
    if not metadata:
        return False
    return any((metadata.get(k) or '').strip() if isinstance(metadata.get(k), str) else metadata.get(k)
               for k in ('name', 'publisher', 'developer', 'description', 'releasedate', 'genre', 'players', 'popularity'))


def merge_metadata(current, new_metadata):
    if not new_metadata:
        return current
    if current is None:
        current = {}
    for key, value in new_metadata.items():
        if value and not current.get(key):
            current[key] = value
    return current


def should_query_provider(provider_name, console_key, cover_url, entry, filename,
                          fix_titles=False, fix_popularity=False):
    key = (console_key or '').lower()
    needs_title = fix_titles and _is_bad_title(entry.get('title', ''), filename)
    needs_popularity = fix_popularity and not entry.get('popularity')
    needs_metadata = needs_title or needs_popularity

    if provider_name == 'arcadedb':
        return key in ARCADE_SYSTEM_KEYS
    if provider_name == 'libretro':
        return bool(console_key) and key not in ARCADE_SYSTEM_KEYS and not cover_url
    if provider_name == 'igdb':
        return key not in ARCADE_SYSTEM_KEYS or needs_metadata
    if provider_name in ('screenscraper', 'hfsdb', 'thegamesdb', 'hfsplay'):
        return not cover_url or needs_metadata
    return False


def _metadata_from_standard_game(game_name='', name='', publisher='', developer='',
                                 description='', releasedate='', genre='', players='',
                                 popularity=0, cover_url=''):
    return {
        'cover_url': cover_url or '',
        'name': name or game_name or '',
        'publisher': publisher or '',
        'developer': developer or '',
        'description': description or '',
        'releasedate': releasedate or '',
        'genre': genre or '',
        'players': players or '',
        'popularity': popularity or 0,
    }


# Limiar mínimo de similaridade para aceitar candidato do IGDB.
# 0.0 = qualquer match; 1.0 = match exato após normalização.
IGDB_SIMILARITY_THRESHOLD = 0.62

def _normalize_for_match(s):
    """Normaliza título para comparação: lowercase, sem pontuação, espaços simples,
    remove artigos comuns ('the ', 'a ') no início, troca números arábicos↔romanos."""
    if not s:
        return ''
    s = s.lower()
    s = re.sub(r"[^\w\s]", ' ', s, flags=re.UNICODE)
    s = re.sub(r'\s+', ' ', s).strip()
    s = re.sub(r'^(the|a|an)\s+', '', s)
    return s

def title_similarity(query, candidate):
    """Score 0..1 entre query e candidate. Combina Jaccard de tokens + SequenceMatcher
    + match exato de título principal (antes de ' - ' / ':')."""
    if not query or not candidate:
        return 0.0
    q = _normalize_for_match(query)
    c = _normalize_for_match(candidate)
    if not q or not c:
        return 0.0
    if q == c:
        return 1.0

    # Variações arábico↔romano: se alguma combinação bater 100%, retorna 1.0
    qvs = name_variations(q)
    cvs = name_variations(c)
    for qv in qvs:
        for cv in cvs:
            if qv == cv:
                return 1.0

    # Match de título principal (split ANTES de normalizar p/ preservar '-' e ':')
    def _main(s):
        return re.split(r'\s+[-:]\s+|\s*:\s*', s, maxsplit=1)[0].strip()
    qm = _normalize_for_match(_main(query))
    cm = _normalize_for_match(_main(candidate))
    if qm and cm and qm == cm:
        return 0.95

    # Jaccard de tokens
    qt = set(q.split())
    ct = set(c.split())
    jacc = (len(qt & ct) / len(qt | ct)) if (qt and ct) else 0.0

    # Melhor SequenceMatcher entre variações
    best_ratio = 0.0
    for qv in qvs:
        for cv in cvs:
            r = difflib.SequenceMatcher(None, qv, cv).ratio()
            if r > best_ratio:
                best_ratio = r

    # Peso varia com a razão de tamanhos: tamanhos parecidos → ratio pesa mais
    # (ajuda transliterações tipo "Shougi" vs "Shogi"); tamanhos discrepantes →
    # Jaccard pesa mais (rejeita substring genérico em string longa).
    length_ratio = min(len(q), len(c)) / max(len(q), len(c))
    w_ratio = 0.4 + 0.4 * length_ratio  # 0.4..0.8
    w_jacc = 1.0 - w_ratio
    return w_jacc * jacc + w_ratio * best_ratio

# ---------------------------------------------------------------------------
# Configuração Local (Hardcoded)
# ---------------------------------------------------------------------------

# Credenciais IGDB
DEFAULT_IGDB_CLIENT_ID = 'o5a9ol295axc9x3ypipr4h7smioeo5'
DEFAULT_IGDB_CLIENT_SECRET = 'uxq4nt4q89d973frzfl3lo6nhczmj7'

# Caminhos padrão dos arquivos
DEFAULT_MANIFEST = r'E:\fetchimagers\catalog_manifest_ps1.txt'
DEFAULT_CSV = r'E:\fetchimagers\info_from_hfsplay_ps1.csv'

STATE_FILE_SUFFIX = ".progress.json"

AVAILABLE_PROVIDERS = (
    'arcadedb', 'libretro', 'screenscraper', 'hfsdb', 'igdb', 'thegamesdb', 'hfsplay'
)
DEFAULT_PROVIDER_ORDER = 'arcadedb,libretro,screenscraper,hfsdb,igdb,thegamesdb,hfsplay'
PROVIDER_ALIASES = {
    'arcade': 'arcadedb',
    'arcadeitalia': 'arcadedb',
    'ss': 'screenscraper',
    'screen-scraper': 'screenscraper',
    'hfs': 'hfsdb',
    'hfsdb-token': 'hfsdb',
    'hfsplay-cookies': 'hfsplay',
    'gamesdb': 'thegamesdb',
    'tgdb': 'thegamesdb',
}
ARCADE_SYSTEM_KEYS = {'fbneo', 'mame', 'mame2003plus', 'neogeo'}

SCREENSCRAPER_SYSTEM_IDS = {
    '3do': 29, '3ds': 17, 'amstradcpc': 65, 'atari2600': 26, 'a26': 26,
    'a78': 41, 'jaguar': 27, 'atarijaguar': 27, 'gameandwatch': 52,
    'gamewatch': 52, 'c64': 66,
    'amiga500': 64, 'amiga1200': 111, 'amigacd32': 130, 'amigacdtv': 129,
    'colecovision': 48, 'dreamcast': 23,
    'fbneo': 75, 'mame': 75, 'mame2003plus': 75, 'gamegear': 21, 'gg': 21,
    'gb': 9, 'gba': 12, 'gbc': 10, 'gc': 13, 'ngc': 13, 'genesis': 1,
    'megadrive': 1, 'intellivision': 115, 'lynx': 28, 'mastersystem': 2,
    'sms': 2, 'megacd': 20, 'neocd': 70, 'neogeocd': 70, 'ngcd': 70,
    'msx': 113, 'msx2': 116, 'n64': 14,
    'nds': 15, 'nes': 3, 'ngp': 25, 'pce': 31, 'pokemini': 211,
    'ps1': 57, 'psx': 57, 'ps2': 58, 'psp': 61, 'psvita': 62,
    'saturn': 22, 'sg1000': 109, 'snes': 4, 'supervision': 207,
    'vectrex': 102, 'virtualboy': 11, 'wii': 16, 'ws': 45, 'xbox': 32,
    'xbox360': 33, 'zxspectrum': 76,
    # --- adicionais ---
    'adam': 51,        'advision': 78,     'apfm1000': 63,
    'apple2': 86,      'apple2gs': 86,     'aquarius': 219,
    'arcadia': 53,     'archimedes': 84,   'arduboy': 263,
    'astrocade': 44,   'atari800': 43,     'atarist': 42,
    'bbcmicro': 90,    'c20': 73,          'cdi': 117,
    'channelf': 68,    'coco': 144,        'crvision': 218,
    'daphne': 49,      'dos': 135,         'fds': 106,
    'fm7': 97,         'fmtowns': 98,      'gamate': 92,
    'gamecom': 121,    'gp32': 69,         'gx4000': 87,
    'hbmame': 75,      'jaguarcd': 171,    'mame': 75,
    'megadrive-msu': 1,'naomi': 56,        'neogeo64': 142,
    'oricatmos': 131,  'pc88': 89,         'pc98': 208,
    'pcfx': 71,        'pet': 240,         'pico8': 234,
    'ps3': 59,         'satellaview': 107, 'scummvm': 123,
    'scv': 67,         'segastv': 55,      'simcoupe': 213,
    'snes-msu': 4,     'sufami': 108,      'switch': 225,
    'thomson': 141,    'tutor': 94,        'vc4000': 124,
    'wiiu': 18,        'wsc': 46,          'x1': 88,
    'x68000': 79,      'zx81': 77,
}

HFSDB_SYSTEM_IDS = {
    '3do': ['82826'], '3ds': ['148845'], 'amstradcpc': ['239404'],
    'atari2600': ['84224'], 'a26': ['84224'], 'a78': ['84225'],
    'jaguar': ['84220'], 'atarijaguar': ['84220'],
    'gameandwatch': ['190542'], 'gamewatch': ['190542'],
    'c64': ['168000'], 'amiga500': ['36003'], 'amiga1200': ['36003'],
    'amigacd32': ['136126'], 'amigacdtv': ['35808'],
    'colecovision': ['83499'], 'dreamcast': ['83702'],
    'fbneo': ['29794'], 'mame': ['29794'], 'mame2003plus': ['29794'],
    'gamegear': ['33807'], 'gg': ['33807'], 'gb': ['36022'],
    'gba': ['89234'], 'gbc': ['89235'], 'gc': ['82825'], 'ngc': ['82825'],
    'genesis': ['33149'], 'megadrive': ['33149'], 'intellivision': ['84444'],
    'lynx': ['33756'], 'mastersystem': ['82166'], 'sms': ['82166'],
    'megacd': ['83493'], 'neocd': ['237944'], 'neogeocd': ['237944'],
    'ngcd': ['237944'], 'msx': ['113089'], 'n64': ['32765'],
    'nds': ['98132'], 'nes': ['36012'], 'ngp': ['33980'], 'pce': ['30273'],
    'ps1': ['82937'], 'psx': ['82937'], 'ps2': ['83494'], 'psp': ['91845'],
    'psvita': ['91844'], 'saturn': ['82924'], 'sg1000': ['75225'],
    'snes': ['82351'], 'supervision': ['190515'], 'vectrex': ['80424'],
    'virtualboy': ['36396'], 'wii': ['89530'], 'ws': ['36312'],
    'xbox': ['144719'], 'xbox360': ['145692'], 'zxspectrum': ['100295'],
    # --- adicionais ---
    'atari800': ['84222'],  'atarist': ['84223'],   'dos': ['100085'],
    'fds': ['189171'],      'jaguarcd': ['84221'],  'mame': ['29794'],
    'megadrive-msu': ['33149'], 'naomi': ['29794'], 'ps3': ['83935'],
    'snes-msu': ['82351'],  'sufami': ['189173'],   'wiiu': ['91833'],
    'wsc': ['36396'],       'x68000': ['103785'],   'zx81': ['100296'],
}

THEGAMESDB_SYSTEM_IDS = {
    '3do': ['25'], '3ds': ['4912'], 'amstradcpc': ['4914'],
    'atari2600': ['22'], 'a26': ['22'], 'a78': ['27'], 'c64': ['40'],
    'amiga500': ['4911'], 'amiga1200': ['4911'], 'amigacd32': ['4947'],
    'amigacdtv': ['4911'],
    'gameandwatch': ['4950'], 'gamewatch': ['4950'],
    'jaguar': ['28'], 'atarijaguar': ['28'], 'colecovision': ['31'],
    'dreamcast': ['16'], 'fbneo': ['23'],
    'mame': ['23'], 'mame2003plus': ['23'], 'gamegear': ['20'], 'gg': ['20'],
    'gb': ['4'], 'gba': ['5'], 'gbc': ['41'], 'gc': ['2'], 'ngc': ['2'],
    'genesis': ['18'], 'megadrive': ['36'], 'intellivision': ['32'],
    'lynx': ['4924'], 'mastersystem': ['35'], 'sms': ['35'], 'megacd': ['21'],
    'neocd': ['4956'], 'neogeocd': ['4956'], 'ngcd': ['4956'],
    'msx': ['4929'], 'n64': ['3'], 'nds': ['8'], 'nes': ['7'], 'ngp': ['4922'],
    'pce': ['34'], 'pokemini': ['4957'], 'ps1': ['10'], 'psx': ['10'],
    'ps2': ['11'], 'psp': ['13'], 'psvita': ['39'], 'saturn': ['17'],
    'sg1000': ['4949'], 'snes': ['6'], 'supervision': ['4959'],
    'vectrex': ['4939'], 'virtualboy': ['4918'], 'wii': ['9'], 'ws': ['4925'],
    'xbox': ['14'], 'xbox360': ['15'], 'zxspectrum': ['4913'],
    # --- adicionais ---
    'apple2': ['4942'],    'atari800': ['4943'],   'atarist': ['4955'],
    'bbcmicro': ['4944'],  'c20': ['4945'],        'cdi': ['4962'],
    'channelf': ['4928'],  'coco': ['4941'],       'dos': ['1'],
    'fds': ['4936'],       'fm7': ['4964'],        'fmtowns': ['4965'],
    'gamate': ['4962'],    'gp32': ['4969'],       'hbmame': ['23'],
    'jaguarcd': ['4929'],  'mame': ['23'],         'megadrive-msu': ['36'],
    'naomi': ['23'],       'neogeo64': ['4961'],   'pc88': ['4938'],
    'pc98': ['4937'],      'pcfx': ['4930'],       'pet': ['4940'],
    'ps3': ['12'],         'satellaview': ['4917'],'scummvm': ['4960'],
    'scv': ['4958'],       'simcoupe': ['4963'],   'snes-msu': ['6'],
    'sufami': ['4966'],    'switch': ['4971'],     'wiiu': ['38'],
    'wsc': ['4926'],       'x68000': ['4932'],     'zx81': ['4953'],
}

HFSPLAY_TARGET_SYSTEM_MAP = {
    'ps2': 'playstation 2', 'ps1': 'playstation', 'psx': 'playstation',
    'psp': 'playstation portable', '3ds': 'nintendo 3ds', 'nds': 'nintendo ds',
    'gba': 'game boy advance', 'gbc': 'game boy color', 'gb': 'game boy',
    'snes': 'super nintendo', 'nes': 'nintendo entertainment system',
    'n64': 'nintendo 64', 'genesis': 'sega mega drive', 'megadrive': 'sega mega drive',
    'md': 'sega mega drive', 'mastersystem': 'master system', 'sms': 'master system',
    'gamegear': 'game gear', 'gg': 'game gear', 'saturn': 'sega saturn',
    'dreamcast': 'dreamcast', 'xbox360': 'xbox 360', 'xbox': 'xbox',
    'atari2600': 'atari 2600', 'a26': 'atari 2600', 'a78': 'atari 7800',
    'jaguar': 'atari jaguar', 'atarijaguar': 'atari jaguar',
    'fbneo': 'arcade', 'mame2003plus': 'mame', 'lynx': 'atari lynx',
    'gameandwatch': 'game & watch', 'gamewatch': 'game & watch',
    'amiga500': 'amiga', 'amiga1200': 'amiga',
    'amigacd32': 'amiga cd32', 'amigacdtv': 'cdtv',
    'megacd': 'sega cd', 'gc': 'gamecube', 'ngc': 'gamecube',
    'o2em': 'odyssey 2',
    'neocd': 'neo-geo cd', 'neogeocd': 'neo-geo cd', 'ngcd': 'neo-geo cd',
    'ngp': 'neo geo pocket', 'pce': 'pc engine', 'ws': 'wonderswan',
    # --- adicionais ---
    'apple2': 'apple ii',          'apple2gs': 'apple iigs',
    'atari800': 'atari 8-bit',     'atarist': 'atari st',
    'bbcmicro': 'bbc micro',       'c20': 'vic-20',
    'c128': 'commodore 128',       'cdi': 'philips cd-i',
    'channelf': 'channel f',       'coco': 'color computer',
    'cplus4': 'commodore plus/4',  'dos': 'pc',
    'fds': 'famicom disk system',  'fm7': 'fujitsu fm-7',
    'fmtowns': 'fm towns',         'gp32': 'gp32',
    'hbmame': 'mame',              'mame': 'mame',
    'megadrive-msu': 'sega mega drive', 'naomi': 'naomi',
    'oricatmos': 'oric',           'pc88': 'pc-8800',
    'pc98': 'pc-98',               'pcfx': 'pc-fx',
    'pet': 'commodore pet',        'ps3': 'playstation 3',
    'scummvm': 'scummvm',          'snes-msu': 'super nintendo',
    'sufami': 'sufami turbo',      'switch': 'nintendo switch',
    'thomson': 'thomson mo',       'wiiu': 'wii u',
    'wsc': 'wonderswan color',     'x1': 'sharp x1',
    'x68000': 'sharp x68000',      'zx81': 'zx81',
}

# ---------------------------------------------------------------------------
# Libretro
# ---------------------------------------------------------------------------

def fetch_libretro_cover(filename, game_name, console_key):
    system_names = CONSOLE_TO_LIBRETRO.get(console_key.lower(), [])
    if not system_names:
        return None

    base_name = clean_name(game_name)
    variations = [strip_ext(filename)]
    for v in name_variations(strip_ext(filename)):
        if v not in variations:
            variations.append(v)
    for v in name_variations(base_name):
        if v not in variations:
            variations.append(v)
    if clean_name(game_name, aggressive=True) not in variations:
        variations.append(clean_name(game_name, aggressive=True))

    for system in system_names:
        repo = system.replace(' ', '_')
        base_url = f"{LIBRETRO_BASE}/{repo}/master/Named_Boxarts"
        for var in variations:
            if not var:
                continue
            for ext in ('.png', '.jpg'):
                url = f"{base_url}/{quote(var)}{ext}"
                try:
                    r = HTTP.head(url, timeout=10)
                    if r.status_code == 200:
                        print(f"    [Libretro] OK {url}")
                        return url
                except Exception:
                    continue
    return None


# ---------------------------------------------------------------------------
# ScreenScraper
# ---------------------------------------------------------------------------

def _screenscraper_dev_query():
    raw = (os.environ.get('SCREENSCRAPER_DEV_LOGIN') or '').strip()
    if raw:
        return raw.lstrip('?&')

    dev_id = (os.environ.get('SCREENSCRAPER_DEV_ID') or '').strip()
    dev_password = (os.environ.get('SCREENSCRAPER_DEV_PASSWORD') or '').strip()
    softname = (os.environ.get('SCREENSCRAPER_SOFTNAME') or 'Retrobat-Emulationstation').strip()
    if not dev_id or not dev_password:
        return ''

    return urlencode({'devid': dev_id, 'devpassword': dev_password, 'softname': softname})


def _screenscraper_user_query():
    user = (os.environ.get('SCREENSCRAPER_USER') or os.environ.get('ScreenScraperUser') or '').strip()
    password = (os.environ.get('SCREENSCRAPER_PASSWORD') or os.environ.get('ScreenScraperPass') or '').strip()
    if not user or not password:
        return ''
    return urlencode({'ssid': user, 'sspassword': password})


def _ss_text(node, default=''):
    return (node.text or '').strip() if node is not None else default


def _ss_child_by_attr(parent, tag, attr, values):
    if parent is None:
        return None
    for value in values:
        for node in parent.findall(tag):
            if node.attrib.get(attr, '') == value:
                return node
    return None


def _ss_find_media(media_list, media_names, language='en', region='us'):
    if media_list is None:
        return ''
    region_values = [language, region, 'wor', 'us', 'eu', 'jp', 'ss', 'cus', '']
    for media_name in media_names:
        medias = [node for node in media_list.findall('media') if node.attrib.get('type') == media_name]
        for region_value in region_values:
            for media in medias:
                if media.attrib.get('region', '') == region_value:
                    return _ss_text(media)
    return ''


def fetch_screenscraper_data(filename, game_name, console_key):
    dev_query = _screenscraper_dev_query()
    system_id = SCREENSCRAPER_SYSTEM_IDS.get((console_key or '').lower())
    if not dev_query or not system_id:
        return None

    query_name = clean_name(game_name or filename, aggressive=True) or clean_name(filename)
    params = {
        'output': 'xml',
        'recherche': query_name,
        'systemeid': str(system_id),
    }
    user_query = _screenscraper_user_query()
    query = dev_query
    if user_query:
        query += '&' + user_query
    query += '&' + urlencode(params)
    url = f'https://api.screenscraper.fr/api2/jeuRecherche.php?{query}'

    try:
        r = HTTP.get(url, timeout=20)
        if r.status_code in (401, 403):
            print("    [ScreenScraper] credenciais ausentes ou invalidas")
            return None
        r.raise_for_status()
        root = ET.fromstring(r.text)
    except Exception as e:
        print(f"    [ScreenScraper] Erro '{query_name}': {e}")
        return None

    games_parent = root.find('jeux') or root
    games = games_parent.findall('jeu')
    if not games:
        return None

    best_game = None
    best_score = 0.0
    for game in games:
        title_node = _ss_child_by_attr(game.find('noms'), 'nom', 'region', ['us', 'wor', 'ss', 'eu', 'jp', ''])
        title = _ss_text(title_node)
        score = title_similarity(query_name, title)
        if score > best_score:
            best_score = score
            best_game = game

    if best_game is None or best_score < IGDB_SIMILARITY_THRESHOLD:
        return None

    language = (os.environ.get('SCRAPER_LANGUAGE') or 'en').split('_', 1)[0].lower()
    region = (os.environ.get('SCRAPER_REGION') or 'us').lower()
    title = _ss_text(_ss_child_by_attr(best_game.find('noms'), 'nom', 'region', [region, 'wor', 'us', 'ss', 'eu', 'jp', '']))
    description = _ss_text(_ss_child_by_attr(best_game.find('synopsis'), 'synopsis', 'langue', [language, 'en', 'wor']))
    genre = _ss_text(_ss_child_by_attr(best_game.find('genres'), 'genre', 'langue', [language, 'en']))
    releasedate = _ss_text(_ss_child_by_attr(best_game.find('dates'), 'date', 'region', [region, 'wor', 'us', 'ss', 'eu', 'jp']))
    if len(releasedate) > 10:
        releasedate = releasedate[:10]

    medias = best_game.find('medias')
    cover_url = _ss_find_media(medias, ['box-2D', 'box-3D'], language, region)
    thumbnail_url = _ss_find_media(medias, ['ss', 'sstitle'], language, region)
    marquee_url = _ss_find_media(medias, ['wheel', 'wheel-hd', 'wheel-steel', 'wheel-carbon', 'screenmarqueesmall', 'screenmarquee'], language, region)
    manual_url = _ss_find_media(medias, ['manuel'], language, region)

    metadata = _metadata_from_standard_game(
        game_name=query_name,
        name=title,
        publisher=_ss_text(best_game.find('editeur')).replace('&nbsp;', ' '),
        developer=_ss_text(best_game.find('developpeur')).replace('&nbsp;', ' '),
        description=description,
        releasedate=releasedate,
        genre=genre,
        players=_ss_text(best_game.find('joueurs')),
        cover_url=cover_url,
    )
    media = {
        'cover2d_url': cover_url,
        'cover2d': cover_url,
        'image_url': cover_url or thumbnail_url,
        'thumbnail_url': thumbnail_url,
        'marquee_url': marquee_url,
        'manual_url': manual_url,
    }
    print(f"    [ScreenScraper] OK {metadata.get('name') or query_name} -> {cover_url or '(sem capa)'}")
    return make_provider_result('screenscraper', cover_url, metadata, media)


# ---------------------------------------------------------------------------
# HfsDB (token API used by RetroBat)
# ---------------------------------------------------------------------------

_HFSDB_TOKEN = {'token': None, 'expires_at': 0}

def _hfsdb_login():
    raw = (os.environ.get('HFS_DEV_LOGIN') or os.environ.get('HFSDB_DEV_LOGIN') or '').strip()
    if raw:
        return raw
    user = (os.environ.get('HFSDB_USER') or '').strip()
    password = (os.environ.get('HFSDB_PASSWORD') or '').strip()
    if user and password:
        return f'{user}:{password}'
    return ''

def get_hfsdb_token():
    if _HFSDB_TOKEN['token'] and time.time() < _HFSDB_TOKEN['expires_at'] - 60:
        return _HFSDB_TOKEN['token']

    login = _hfsdb_login()
    if not login or ':' not in login:
        return None

    user, password = login.split(':', 1)
    basic = base64.b64encode(login.encode('utf-8')).decode('ascii')
    headers = {
        'Authorization': f'Basic {basic}',
        'Accept': 'application/json',
    }
    try:
        r = HTTP.post(
            'https://db.hfsplay.fr/api/v1/auth/token',
            headers=headers,
            data={'username': user, 'password': password},
            timeout=20,
        )
        r.raise_for_status()
        data = r.json()
        token = data.get('token')
        if not token:
            return None
        _HFSDB_TOKEN['token'] = token
        _HFSDB_TOKEN['expires_at'] = time.time() + 1800
        print('[HfsDB] Token obtido.')
        return token
    except Exception as e:
        print(f'[HfsDB] Erro ao obter token: {e}')
        return None

def _hfsdb_title(game):
    for key in ('name_en', 'name_fr', 'title', 'name'):
        value = game.get(key) if isinstance(game, dict) else ''
        if value:
            return str(value)
    return ''

def _hfsdb_description(game):
    for key in ('description_en', 'description_fr', 'description'):
        value = game.get(key) if isinstance(game, dict) else ''
        if value:
            return str(value)
    return ''

def _hfsdb_metadata_value(game, wanted_names):
    wanted = set(wanted_names)
    for item in game.get('metadata', []) or []:
        if not isinstance(item, dict):
            continue
        name = str(item.get('name') or '')
        value = str(item.get('value') or '').strip()
        if name in wanted and value:
            return value
    return ''

def _hfsdb_release_date(game):
    for key in ('released_at_WORLD', 'released_at_US', 'released_at_PAL', 'released_at_JPN', 'releasedate'):
        value = str(game.get(key) or '').strip()
        if value:
            return value[:10]
    return ''

def _hfsdb_find_media(game, tags):
    medias = game.get('medias', []) if isinstance(game, dict) else []
    if not isinstance(medias, list):
        return ''

    for tag in tags:
        tag_name, _, tag_type = tag.partition('/')
        for media in medias:
            if not isinstance(media, dict):
                continue
            if str(media.get('type') or '') != tag_name:
                continue
            url = str(media.get('file') or '').strip()
            if not url:
                continue
            if not tag_type:
                return url

            metadata = media.get('metadata', []) or []
            for item in metadata if isinstance(metadata, list) else []:
                if not isinstance(item, dict):
                    continue
                if item.get('name') == f'{tag_name}type' and item.get('value') == tag_type:
                    return url
            if str(media.get('description') or '') == tag_type:
                return url
    return ''

def _hfsdb_media_map(game):
    cover_url = _hfsdb_find_media(game, ['cover2d/front', 'cover2d', 'artwork/Flyer', 'cover3d'])
    thumbnail_url = _hfsdb_find_media(game, ['screenshot/in game', 'screenshot/title', 'screenshot'])
    marquee_url = _hfsdb_find_media(game, ['wheel', 'artwork/Marquee'])
    manual_url = _hfsdb_find_media(game, ['manual'])
    cover3d_url = _hfsdb_find_media(game, ['cover3d'])
    return {
        'cover2d_url': cover_url,
        'cover2d': cover_url,
        'image_url': cover_url or thumbnail_url,
        'thumbnail_url': thumbnail_url,
        'marquee_url': marquee_url,
        'manual_url': manual_url,
        'cover3d_url': cover3d_url,
        'cover3d': cover3d_url,
    }

def _pick_best_hfsdb_result(query, data):
    results = data.get('results', []) if isinstance(data, dict) else []
    if not isinstance(results, list) or not results:
        return None
    best_game = None
    best_score = 0.0
    for game in results:
        if not isinstance(game, dict):
            continue
        score = title_similarity(query, _hfsdb_title(game))
        if score > best_score:
            best_score = score
            best_game = game
    if best_game and best_score >= IGDB_SIMILARITY_THRESHOLD:
        return best_game
    return results[0] if len(results) == 1 else None

def fetch_hfsdb_data(filename, game_name, console_key):
    token = get_hfsdb_token()
    if not token:
        return None

    key = (console_key or '').lower()
    query = clean_name(filename) or game_name
    base_url = 'https://db.hfsplay.fr/api/v1/games'
    headers = {'Authorization': f'Token {token}', 'Accept': 'application/json'}

    urls = []
    if key in ARCADE_SYSTEM_KEYS:
        urls.append(f'{base_url}?medias__description={quote(strip_ext(filename))}&system_id=29794')
    else:
        system_ids = HFSDB_SYSTEM_IDS.get(key, [])
        for system_id in system_ids:
            urls.append(f'{base_url}?search={quote(query)}&system={quote(system_id)}&limit=25')
        if not urls:
            urls.append(f'{base_url}?search={quote(query)}&limit=25')

    for url in urls:
        try:
            r = HTTP.get(url, headers=headers, timeout=25)
            if r.status_code in (401, 403):
                print('    [HfsDB] token recusado')
                return None
            r.raise_for_status()
            data = r.json()
        except Exception as e:
            print(f"    [HfsDB] Erro '{query}': {e}")
            continue

        game = _pick_best_hfsdb_result(query, data)
        if not game:
            continue

        media = _hfsdb_media_map(game)
        cover_url = media.get('cover2d_url') or media.get('image_url') or ''
        publisher = game.get('publisher') or _hfsdb_metadata_value(game, ['editor', 'manufacturer'])
        developer = game.get('developer') or _hfsdb_metadata_value(game, ['developer'])
        metadata = _metadata_from_standard_game(
            game_name=query,
            name=_hfsdb_title(game),
            publisher=str(publisher or ''),
            developer=str(developer or ''),
            description=_hfsdb_description(game),
            releasedate=_hfsdb_release_date(game),
            genre=str(game.get('genre') or _hfsdb_metadata_value(game, ['genre']) or ''),
            players=str(game.get('players') or _hfsdb_metadata_value(game, ['players']) or '').replace(' joueurs', '').replace(' joueur', '').replace('+ de ', ''),
            cover_url=cover_url,
        )
        print(f"    [HfsDB] OK {metadata.get('name') or query} -> {cover_url or '(sem capa)'}")
        return make_provider_result('hfsdb', cover_url, metadata, media)

    return None

# ---------------------------------------------------------------------------
# IGDB
# ---------------------------------------------------------------------------

_TOKEN = {'access_token': None, 'expires_at': 0}

def get_igdb_token(client_id, client_secret):
    global _TOKEN
    if not client_id or not client_secret:
        return None
    if _TOKEN['access_token'] and time.time() < _TOKEN['expires_at'] - 60:
        return _TOKEN['access_token']
    try:
        r = HTTP.post('https://id.twitch.tv/oauth2/token', timeout=15,
                      params={'client_id': client_id, 'client_secret': client_secret,
                              'grant_type': 'client_credentials'})
        r.raise_for_status()
        d = r.json()
        _TOKEN['access_token'] = d['access_token']
        _TOKEN['expires_at'] = time.time() + d.get('expires_in', 3600)
        print("[IGDB] Token obtido.")
        return _TOKEN['access_token']
    except Exception as e:
        print(f"[IGDB] Erro ao obter token: {e}")
        return None

def get_igdb_platform_ids(console_key):
    key = console_key.lower()
    systems = CONSOLE_TO_LIBRETRO.get(key, [])
    combined = ' '.join(systems + [key]).lower()
    for kw, ids in IGDB_PLATFORM_MAP:
        if kw in combined:
            return ids
    return []

def fetch_igdb_data(game_name, client_id, client_secret, platform_ids=None):
    """Retorna dict com cover_url e metadados, ou None."""
    token = get_igdb_token(client_id, client_secret)
    if not token:
        return None

    headers = {
        'Client-ID': client_id,
        'Authorization': f'Bearer {token}',
        'Accept': 'application/json',
    }

    base = clean_name(game_name)
    variants = [base] + name_variations(base)
    if clean_name(game_name, aggressive=True) not in variants:
        variants.append(clean_name(game_name, aggressive=True))

    for variant in variants:
        if not variant:
            continue
        try:
            pf = ''
            if platform_ids:
                pf = f'where platforms = ({",".join(str(p) for p in platform_ids)});'
            query = (
                f'fields id,name,cover,first_release_date,genres.name,'
                f'involved_companies.company.name,involved_companies.developer,'
                f'summary,game_modes.name,platforms,total_rating_count,follows,rating;'
                f' search "{variant.replace(chr(34), "")}"; {pf} limit 10;'
            )
            r = HTTP.post('https://api.igdb.com/v4/games', headers=headers, data=query, timeout=15)
            r.raise_for_status()
            games = r.json()
            if not games:
                continue

            # Filtra por plataforma (se informada) e escolhe o melhor por similaridade
            best_game = None
            best_score = 0.0
            for cand in games:
                if not isinstance(cand, dict):
                    continue
                if platform_ids and cand.get('platforms'):
                    if not any(p in platform_ids for p in cand['platforms']):
                        continue
                cname = cand.get('name', '')
                score = title_similarity(variant, cname)
                # desempate: maior popularidade ganha em scores próximos
                pop = int(cand.get('total_rating_count') or cand.get('follows') or 0)
                # peso pequeno de popularidade (até +0.05) para desempatar
                eff = score + min(pop, 1000) / 20000.0
                if eff > best_score:
                    best_score = eff
                    best_game = cand

            if not best_game or best_score < IGDB_SIMILARITY_THRESHOLD:
                top = games[0].get('name', '?') if games else '?'
                print(f"    [IGDB] '{variant}' rejeitado (melhor='{top}' score={best_score:.2f})")
                continue

            game = best_game

            cover_url = None
            cover_id = game.get('cover')
            if cover_id:
                cr = HTTP.post('https://api.igdb.com/v4/covers', headers=headers,
                               data=f'fields image_id; where id = {cover_id};', timeout=15)
                if cr.ok and cr.json():
                    iid = cr.json()[0]['image_id']
                    cover_url = f'https://images.igdb.com/igdb/image/upload/t_cover_big/{iid}.jpg'

            # Metadados
            publisher = ''
            developer = ''
            for ic in game.get('involved_companies', []):
                if not isinstance(ic, dict):
                    continue
                cname = ic.get('company', {}).get('name', '') if isinstance(ic.get('company'), dict) else ''
                if ic.get('developer') and not developer:
                    developer = cname
                elif not ic.get('developer') and not publisher:
                    publisher = cname

            releasedate = ''
            ts = game.get('first_release_date')
            if ts:
                releasedate = datetime.utcfromtimestamp(ts).strftime('%Y-%m-%d')

            genre = ', '.join(g['name'] for g in game.get('genres', []) if isinstance(g, dict))

            popularity = int(game.get('total_rating_count') or game.get('follows') or 0)

            result = {
                'cover_url': cover_url,
                'name': game.get('name', ''),
                'publisher': publisher,
                'developer': developer,
                'description': game.get('summary', ''),
                'releasedate': releasedate,
                'genre': genre,
                'players': '',
                'popularity': popularity,
            }
            pop_str = f" pop={popularity}" if popularity else ""
            if cover_url:
                print(f"    [IGDB] OK {game.get('name')}{pop_str} -> {cover_url}")
            else:
                print(f"    [IGDB] OK '{game.get('name')}'{pop_str} (sem capa)")
            return result

        except Exception as e:
            print(f"    [IGDB] Erro '{variant}': {e}")
            continue

    return None


# ---------------------------------------------------------------------------
# TheGamesDB
# ---------------------------------------------------------------------------

def _thegamesdb_api_key():
    return (os.environ.get('THEGAMESDB_API_KEY') or os.environ.get('GAMESDB_APIKEY') or '').strip()


def _tgdb_platform_ids(console_key):
    return THEGAMESDB_SYSTEM_IDS.get((console_key or '').lower(), [])


def _tgdb_games_list(data):
    games = data.get('data', {}).get('games', []) if isinstance(data, dict) else []
    if isinstance(games, dict):
        games = list(games.values())
    return games if isinstance(games, list) else []


def _tgdb_pick_best_game(query, games):
    best_game = None
    best_score = 0.0
    for game in games:
        if not isinstance(game, dict):
            continue
        title = str(game.get('game_title') or game.get('name') or '')
        score = title_similarity(query, title)
        if score > best_score:
            best_score = score
            best_game = game
    if best_game and best_score >= IGDB_SIMILARITY_THRESHOLD:
        return best_game
    return games[0] if len(games) == 1 else None


def _tgdb_boxart_url(data, game_id):
    boxart = data.get('include', {}).get('boxart', {}) if isinstance(data, dict) else {}
    if not isinstance(boxart, dict):
        return ''
    base_url = boxart.get('base_url', {}) or {}
    base = base_url.get('thumb') or base_url.get('large') or base_url.get('original') or ''
    images_by_game = boxart.get('data', {}) or {}
    images = images_by_game.get(str(game_id), []) if isinstance(images_by_game, dict) else []
    if isinstance(images, dict):
        images = [images]
    if not isinstance(images, list):
        return ''

    chosen = None
    for image in images:
        if not isinstance(image, dict):
            continue
        if image.get('type') == 'boxart' and image.get('side') == 'front':
            chosen = image
            break
    if chosen is None:
        chosen = next((image for image in images if isinstance(image, dict) and image.get('filename')), None)
    if not chosen:
        return ''
    filename = str(chosen.get('filename') or '').strip()
    if not filename:
        return ''
    return base + filename if base else filename


def _tgdb_string_list(value):
    if isinstance(value, str):
        return value
    if isinstance(value, list):
        return ', '.join(str(v) for v in value if isinstance(v, str))
    return ''


def fetch_thegamesdb_data(filename, game_name, console_key):
    api_key = _thegamesdb_api_key()
    if not api_key:
        return None

    query = clean_name(game_name or filename, aggressive=True) or clean_name(filename)
    params = {
        'apikey': api_key,
        'fields': 'players,publishers,genres,overview,last_updated,rating,platform,coop,youtube,alternates',
        'include': 'boxart',
        'name': query,
    }
    platform_ids = _tgdb_platform_ids(console_key)
    if platform_ids:
        params['filter[platform]'] = ','.join(platform_ids)

    try:
        r = HTTP.get('https://api.thegamesdb.net/v1/Games/ByGameName', params=params, timeout=25)
        if r.status_code in (401, 403):
            print('    [TheGamesDB] API key recusada')
            return None
        r.raise_for_status()
        data = r.json()
    except Exception as e:
        print(f"    [TheGamesDB] Erro '{query}': {e}")
        return None

    games = _tgdb_games_list(data)
    game = _tgdb_pick_best_game(query, games)
    if not game:
        return None

    game_id = game.get('id')
    cover_url = _tgdb_boxart_url(data, game_id) if game_id is not None else ''
    metadata = _metadata_from_standard_game(
        game_name=query,
        name=str(game.get('game_title') or ''),
        publisher=_tgdb_string_list(game.get('publishers')),
        developer=_tgdb_string_list(game.get('developers')),
        description=str(game.get('overview') or ''),
        releasedate=str(game.get('release_date') or '')[:10],
        genre=_tgdb_string_list(game.get('genres')),
        players=str(game.get('players') or ''),
        cover_url=cover_url,
    )
    media = {
        'cover2d_url': cover_url,
        'cover2d': cover_url,
        'image_url': cover_url,
    }
    print(f"    [TheGamesDB] OK {metadata.get('name') or query} -> {cover_url or '(sem capa)'}")
    return make_provider_result('thegamesdb', cover_url, metadata, media)

# ---------------------------------------------------------------------------
# Manifest helpers
# ---------------------------------------------------------------------------

def load_manifest(path):
    """Retorna lista de dicts: {path, title, cover2d_url, popularity, raw_line}.
    Formato: sistema/file|title|cover2d_url|popularity
    """
    entries = []
    with open(path, encoding='utf-8') as f:
        for line in f:
            line = line.rstrip('\n\r').lstrip('\ufeff')
            if not line:
                entries.append({'path': '', 'title': '', 'cover2d_url': '', 'popularity': 0, 'raw_line': line})
                continue
            parts = line.split('|')
            path_val = parts[0].strip()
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
                'raw_line': line,
            })
    return entries


def fetch_arcadedb_provider(filename, console_key):
    if (console_key or '').lower() not in ARCADE_SYSTEM_KEYS:
        return None
    try:
        from fetch_arcade_arcadeitalia import (
            fetch_arcadedb,
            apply_arcade_to_csv_row,
            make_csv_row,
        )
    except ImportError:
        print("    [ArcadeDB] módulo não disponível")
        return None

    arcade_data = fetch_arcadedb(strip_ext(filename))
    time.sleep(0.35)
    if not arcade_data:
        print("    ✗ Não encontrado no ArcadeDB")
        return None

    cover_url = arcade_data.get('image_title') or arcade_data.get('image_flyer') or ''
    metadata = _metadata_from_standard_game(
        name=arcade_data.get('name', ''),
        publisher=arcade_data.get('publisher', ''),
        developer=arcade_data.get('developer', ''),
        description=arcade_data.get('description', ''),
        releasedate=arcade_data.get('releasedate', ''),
        genre=arcade_data.get('genre', ''),
        players=arcade_data.get('players', ''),
        cover_url=cover_url,
    )
    media = {
        'cover2d_url': cover_url,
        'cover2d': cover_url,
        'image_url': cover_url,
        'thumbnail_url': arcade_data.get('image_snap', ''),
        'marquee_url': arcade_data.get('image_marquee', ''),
        'cover3d_url': arcade_data.get('image_flyer', ''),
        'cover3d': arcade_data.get('image_flyer', ''),
    }
    print(f"    [ArcadeDB] '{metadata['name']}' -> {cover_url or '(sem title img)'}")
    return make_provider_result(
        'arcadedb', cover_url, metadata, media,
        raw={
            'data': arcade_data,
            'apply_csv': apply_arcade_to_csv_row,
            'make_csv_row': make_csv_row,
        },
        csv_mode='overwrite',
    )


def fetch_hfsplay_provider(filename, game_name, console_key):
    try:
        try:
            import build_info_csv_from_missing_media_hfsplay as hfs
        except Exception:
            hfs = None

        if not hfs:
            return None

        auth = hfs.load_hfsplay_auth()
        try:
            query = hfs.clean_rom_name(filename)
        except Exception:
            query = game_name

        target_system = HFSPLAY_TARGET_SYSTEM_MAP.get((console_key or '').lower())
        game_data = None
        try:
            game_data = hfs.fetch_hfsplay_game(HTTP, auth, query, target_system)
        except Exception:
            game_data = None

        if not game_data:
            try:
                game_data = hfs.fetch_hfsplay_game_by_title(HTTP, auth, query, target_system)
            except Exception:
                game_data = None

        if not game_data:
            return None

        medias = hfs.media_map_from_hfs(game_data)
        cover_url = (
            medias.get('cover2d_url') or medias.get('image_url')
            or medias.get('cover2d') or medias.get('cover3d_url') or ''
        )
        metadata = _metadata_from_standard_game(
            game_name=game_name,
            name=(game_data.get('title') or game_name) if isinstance(game_data, dict) else game_name,
            publisher=game_data.get('publisher', '') if isinstance(game_data, dict) else '',
            developer=game_data.get('developer', '') if isinstance(game_data, dict) else '',
            description=game_data.get('description', '') if isinstance(game_data, dict) else '',
            releasedate=game_data.get('releasedate', '') if isinstance(game_data, dict) else '',
            genre=game_data.get('genre', '') if isinstance(game_data, dict) else '',
            players=str(game_data.get('players', '') or '') if isinstance(game_data, dict) else '',
            cover_url=cover_url,
        )
        if cover_url:
            print(f"    [HFSPlay] OK {game_data.get('title')} -> {cover_url}")
        else:
            print(f"    [HFSPlay] OK {game_data.get('title')} (sem capa)")
        return make_provider_result('hfsplay', cover_url, metadata, medias)
    except Exception as e:
        print(f"    [HFSPlay] Erro: {e}")
        return None

def save_manifest(path, entries):
    with open(path, 'w', encoding='utf-8', newline='\n') as f:
        for e in entries:
            if not e['path']:
                f.write('\n')
            else:
                cover = e.get('cover2d_url', '')
                title = e.get('title', '')
                pop = e.get('popularity', 0) or 0
                f.write(f"{e['path']}|{title}|{cover}|{pop}\n")

def parse_path(manifest_path):
    """'ps2/Game Name (USA).chd' → (console_key='ps2', filename='Game Name (USA).chd')"""
    p = manifest_path.strip()
    if '/' in p:
        parts = p.split('/', 1)
        return parts[0].strip(), parts[1].strip()
    return '', p

# ---------------------------------------------------------------------------
# CSV helpers
# ---------------------------------------------------------------------------

def load_csv(path):
    """Retorna (fieldnames, list_of_dicts, key_index).
    key_index: {normalized_path → index_in_list}
    """
    if not os.path.exists(path):
        return CSV_FIELDNAMES[:], [], {}

    rows = []
    key_index = {}
    with open(path, encoding='utf-8', newline='') as f:
        reader = csv.DictReader(f)
        fieldnames = reader.fieldnames or CSV_FIELDNAMES[:]
        for i, row in enumerate(reader):
            rows.append(dict(row))
            key_index[row.get('path', '').strip()] = i

    return fieldnames, rows, key_index

def save_csv(path, fieldnames, rows):
    with open(path, 'w', encoding='utf-8', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames, extrasaction='ignore')
        writer.writeheader()
        for row in rows:
            writer.writerow(row)

def _set_if_empty(row, field, value):
    """Define field somente se estiver vazio."""
    if value and not row.get(field, '').strip():
        row[field] = value
        return True
    return False

def update_csv_row(row, cover_url, igdb_data, console_key, filename, media=None):
    """Atualiza campos vazios de uma linha CSV com dados coletados."""
    media = media or {}
    changed = False
    changed |= _set_if_empty(row, 'cover2d_url', cover_url)
    changed |= _set_if_empty(row, 'cover2d', cover_url)
    changed |= _set_if_empty(row, 'image_url', media.get('image_url') or cover_url)
    changed |= _set_if_empty(row, 'thumbnail_url', media.get('thumbnail_url'))
    changed |= _set_if_empty(row, 'marquee_url', media.get('marquee_url'))
    changed |= _set_if_empty(row, 'manual_url', media.get('manual_url'))
    changed |= _set_if_empty(row, 'cover3d_url', media.get('cover3d_url'))
    changed |= _set_if_empty(row, 'cover3d', media.get('cover3d'))
    if igdb_data:
        changed |= _set_if_empty(row, 'name', igdb_data.get('name'))
        changed |= _set_if_empty(row, 'publisher', igdb_data.get('publisher'))
        changed |= _set_if_empty(row, 'developer', igdb_data.get('developer'))
        changed |= _set_if_empty(row, 'description', igdb_data.get('description'))
        changed |= _set_if_empty(row, 'releasedate', igdb_data.get('releasedate'))
        changed |= _set_if_empty(row, 'genre', igdb_data.get('genre'))
        changed |= _set_if_empty(row, 'players', igdb_data.get('players'))
    return changed

def make_new_csv_row(cover_url, igdb_data, console_key, filename, media=None):
    """Cria nova linha CSV para um jogo não encontrado no CSV."""
    media = media or {}
    game_name = clean_name(filename)
    row = {f: '' for f in CSV_FIELDNAMES}
    row['mnemonico'] = console_key
    row['path'] = filename
    row['cover2d_url'] = cover_url or ''
    row['cover2d'] = cover_url or ''
    row['image_url'] = media.get('image_url') or cover_url or ''
    row['thumbnail_url'] = media.get('thumbnail_url') or ''
    row['marquee_url'] = media.get('marquee_url') or ''
    row['manual_url'] = media.get('manual_url') or ''
    row['cover3d_url'] = media.get('cover3d_url') or ''
    row['cover3d'] = media.get('cover3d') or ''
    row['name'] = game_name
    if igdb_data:
        row['name'] = igdb_data.get('name') or game_name
        row['publisher'] = igdb_data.get('publisher', '')
        row['developer'] = igdb_data.get('developer', '')
        row['description'] = igdb_data.get('description', '')
        row['releasedate'] = igdb_data.get('releasedate', '')
        row['genre'] = igdb_data.get('genre', '')
        row['players'] = igdb_data.get('players', '')
    return row


def metadata_still_needed(entry, filename, metadata, fix_popularity=False):
    metadata = metadata or {}
    if _is_bad_title(entry.get('title', ''), filename) and not metadata.get('name'):
        return True
    if fix_popularity and not entry.get('popularity') and not metadata.get('popularity'):
        return True
    return False


def fetch_provider_result(provider_name, filename, game_name, console_key,
                          has_igdb=False, igdb_client_id='', igdb_client_secret=''):
    key = (console_key or '').lower()

    if provider_name == 'arcadedb':
        return fetch_arcadedb_provider(filename, console_key)

    if provider_name == 'libretro':
        cover = fetch_libretro_cover(filename, game_name, console_key)
        return make_provider_result('libretro', cover) if cover else None

    if provider_name == 'screenscraper':
        return fetch_screenscraper_data(filename, game_name, console_key)

    if provider_name == 'hfsdb':
        return fetch_hfsdb_data(filename, game_name, console_key)

    if provider_name == 'igdb':
        if not has_igdb:
            return None
        platform_ids = get_igdb_platform_ids(console_key)
        search_names = fbneo_search_names(strip_ext(filename)) if key in ARCADE_SYSTEM_KEYS else [game_name]
        for search_name in search_names:
            data = fetch_igdb_data(search_name, igdb_client_id, igdb_client_secret, platform_ids)
            if data:
                cover = data.get('cover_url') or ''
                media = {'cover2d_url': cover, 'cover2d': cover, 'image_url': cover}
                return make_provider_result('igdb', cover, data, media)
        return None

    if provider_name == 'thegamesdb':
        return fetch_thegamesdb_data(filename, game_name, console_key)

    if provider_name == 'hfsplay':
        return fetch_hfsplay_provider(filename, game_name, console_key)

    return None

# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def run(manifest_path, csv_path=None, limit=None, dry_run=False, reset=False,
    igdb_client_id='', igdb_client_secret='', fix_titles=False, fix_popularity=False,
    providers=None):

    state_file = manifest_path + '.progress.json'
    last_path = ''
    if not reset and os.path.exists(state_file):
        try:
            st = json.load(open(state_file))
            last_path = st.get('last_path', '')
            print(f"[State] Retomando após: {last_path}")
        except Exception:
            pass

    has_igdb = bool(igdb_client_id and igdb_client_secret)
    enabled_providers = parse_provider_order(providers)
    print(f"\n{'='*55}")
    print(f"Manifest   : {manifest_path}")
    print(f"CSV        : {csv_path or '(não fornecido)'}")
    print(f"Providers  : {', '.join(enabled_providers)}")
    print(f"IGDB       : {'OK' if has_igdb else 'NO (nao configurado)'}")
    print(f"Dry-run    : {'SIM' if dry_run else 'NÃO'}")
    print(f"Fix-titles : {'SIM' if fix_titles else 'NÃO'}")
    print(f"Fix-pop    : {'SIM' if fix_popularity else 'NÃO'}")
    print(f"{'='*55}\n")

    # Carrega manifest
    entries = load_manifest(manifest_path)

    def _needs_processing(e):
        if not e['path']:
            return False
        if not e['cover2d_url']:
            return True
        _, fn = parse_path(e['path'])
        if fix_titles and _is_bad_title(e.get('title', ''), fn):
            return True
        if fix_popularity and not e.get('popularity'):
            return True
        return False

    total_entries = len([e for e in entries if _needs_processing(e)])
    print(f"Entradas a processar: {total_entries}\n")

    # Carrega CSV (se fornecido)
    csv_fieldnames, csv_rows, csv_index = (CSV_FIELDNAMES[:], [], {})
    if csv_path:
        csv_fieldnames, csv_rows, csv_index = load_csv(csv_path)

    # Contadores
    stats = {
        'processed': 0,
        'providers': {name: 0 for name in AVAILABLE_PROVIDERS},
        'not_found': 0,
        'manifest_updated': 0,
        'title_updated': 0,
        'pop_updated': 0,
        'csv_updated': 0,
        'csv_created': 0,
    }

    skipping = bool(last_path)
    processed = 0

    for entry in entries:
        if not entry['path']:
            continue

        # Resume: pula até achar o último processado
        if skipping:
            if entry['path'] == last_path:
                skipping = False
            continue

        console_key, filename = parse_path(entry['path'])

        # Só processa entradas sem cover2d (ou com título errado se fix_titles)
        if not _needs_processing(entry):
            continue

        game_name = clean_name(filename)
        print(f"[{stats['processed']+1}] {entry['path']}")
        print(f"    Título atual: {entry.get('title','')!r}  Nome limpo: {game_name}")

        cover_url = None
        metadata = None
        media = {}
        source = None
        source_result = None
        csv_result = None

        for provider_name in enabled_providers:
            if not should_query_provider(
                provider_name, console_key, cover_url, entry, filename,
                fix_titles=fix_titles, fix_popularity=fix_popularity,
            ):
                continue

            result = fetch_provider_result(
                provider_name,
                filename,
                game_name,
                console_key,
                has_igdb=has_igdb,
                igdb_client_id=igdb_client_id,
                igdb_client_secret=igdb_client_secret,
            )
            if not result:
                continue

            result_cover = result.get('cover_url') or ''
            result_metadata = result.get('metadata') or {}
            result_media = result.get('media') or {}

            if metadata_has_value(result_metadata):
                metadata = merge_metadata(metadata, result_metadata)

            for media_key, media_value in result_media.items():
                if media_value and not media.get(media_key):
                    media[media_key] = media_value

            if result.get('csv_mode') == 'overwrite':
                csv_result = result
            elif csv_result is None and (result_cover or metadata_has_value(result_metadata) or any(result_media.values())):
                csv_result = result

            if result_cover and not cover_url:
                cover_url = result_cover
                source = result.get('source') or provider_name
                source_result = result
                stats['providers'][source] = stats['providers'].get(source, 0) + 1

            if cover_url and not metadata_still_needed(entry, filename, metadata, fix_popularity):
                break

        already_has_cover = bool(entry.get('cover2d_url'))
        if not cover_url and not already_has_cover:
            print(f"    ✗ Capa não encontrada")
            stats['not_found'] += 1
        elif cover_url and not already_has_cover:
            print(f"    OK Capa via {source}: {cover_url}")

        force_overwrite = bool(source_result and source_result.get('csv_mode') == 'overwrite')
        if cover_url and (force_overwrite or not entry['cover2d_url']):
            if not dry_run:
                entry['cover2d_url'] = cover_url
            stats['manifest_updated'] += 1

        if metadata and metadata.get('name') and (force_overwrite or _is_bad_title(entry.get('title', ''), filename)):
            old_title = entry.get('title', '')
            new_title = metadata['name']
            if not dry_run:
                entry['title'] = new_title
            print(f"    [Título] {old_title!r} → {new_title!r}")
            stats['title_updated'] += 1

        if metadata and metadata.get('popularity') and not entry.get('popularity'):
            if not dry_run:
                entry['popularity'] = metadata['popularity']
            print(f"    [Pop] {metadata['popularity']}")
            stats['pop_updated'] += 1

        if csv_path and (cover_url or metadata_has_value(metadata) or any(media.values())):
            if csv_result and csv_result.get('csv_mode') == 'overwrite' and csv_result.get('raw'):
                raw = csv_result['raw']
                arcade_data = raw.get('data')
                apply_csv = raw.get('apply_csv')
                make_csv_row = raw.get('make_csv_row')
                if filename in csv_index:
                    if not dry_run:
                        apply_csv(csv_rows[csv_index[filename]], arcade_data)
                    stats['csv_updated'] += 1
                    print(f"    [CSV] Linha atualizada")
                else:
                    if not dry_run:
                        new_row = make_csv_row(arcade_data, console_key, filename)
                        csv_rows.append(new_row)
                        csv_index[filename] = len(csv_rows) - 1
                    stats['csv_created'] += 1
                    print(f"    [CSV] Nova linha criada")
            else:
                if filename in csv_index:
                    idx = csv_index[filename]
                    changed = update_csv_row(csv_rows[idx], cover_url, metadata, console_key, filename, media)
                    if changed:
                        stats['csv_updated'] += 1
                        print(f"    [CSV] Linha atualizada")
                else:
                    new_row = make_new_csv_row(cover_url, metadata, console_key, filename, media)
                    if not dry_run:
                        csv_rows.append(new_row)
                        csv_index[filename] = len(csv_rows) - 1
                    stats['csv_created'] += 1
                    print(f"    [CSV] Nova linha criada")

        stats['processed'] += 1

        # Salva progresso
        if not dry_run:
            try:
                json.dump({'last_path': entry['path'], 'timestamp': time.time()},
                          open(state_file, 'w'))
            except Exception:
                pass

        processed += 1
        if limit and processed >= limit:
            print(f"\n[Limit] Atingido limite de {limit} registros.")
            break

    # Persiste arquivos
    if not dry_run:
        save_manifest(manifest_path, entries)
        print(f"\nOK Manifest salvo: {manifest_path}")

        if csv_path and (stats['csv_updated'] or stats['csv_created']):
            save_csv(csv_path, csv_fieldnames, csv_rows)
            print(f"OK CSV salvo: {csv_path}")

        # Remove state se terminou sem limite
        if not limit and os.path.exists(state_file):
            os.remove(state_file)

    # Sumário final
    now = datetime.now()
    lines = [
        '=' * 55,
        f"SUMARIO - {now.strftime('%d/%m/%Y %H:%M:%S')}",
        '=' * 55,
        f"Processados         : {stats['processed']}",
        f"Capas adicionadas   : {stats['manifest_updated']}" + (' (dry-run)' if dry_run else ''),
        f"Títulos corrigidos  : {stats['title_updated']}" + (' (dry-run)' if dry_run else ''),
        f"Popularidade salva  : {stats['pop_updated']}" + (' (dry-run)' if dry_run else ''),
        f"Não encontrados     : {stats['not_found']}",
        '-' * 55,
        'FONTES:',
    ]
    for provider_name in enabled_providers:
        lines.append(f"  {provider_name:<16}: {stats['providers'].get(provider_name, 0)}")
    lines.extend([
        '-' * 55,
        'CSV:',
        f"  Linhas atualizadas: {stats['csv_updated']}",
        f"  Linhas criadas    : {stats['csv_created']}",
        '=' * 55,
    ])
    summary = '\n'.join(lines)
    print('\n' + summary)

    fname = f"cover2d_run_{now.strftime('%Y%m%d_%H%M%S')}.txt"
    try:
        with open(fname, 'w', encoding='utf-8') as f:
            f.write(summary + '\n')
        print(f"\nSumário gravado em: {fname}")
    except Exception:
        pass


def main():
    parser = argparse.ArgumentParser(
        description='Preenche cover2d via providers configuráveis, atualiza manifest e CSV'
    )
    parser.add_argument('--manifest', default=DEFAULT_MANIFEST,
                        help=f'Caminho do catalog_manifest_*.txt (Padrão: {DEFAULT_MANIFEST})')
    parser.add_argument('--csv', default=DEFAULT_CSV,
                        help=f'Caminho do info_from_hfsplay_*.csv (Padrão: {DEFAULT_CSV})')
    parser.add_argument('--limit', type=int, default=None,
                        help='Máximo de registros a processar')
    parser.add_argument('--dry-run', action='store_true',
                        help='Simula sem gravar arquivos')
    parser.add_argument('--reset', action='store_true',
                        help='Ignora progresso salvo e começa do zero')
    parser.add_argument('--igdb-client-id', default=DEFAULT_IGDB_CLIENT_ID)
    parser.add_argument('--igdb-client-secret', default=DEFAULT_IGDB_CLIENT_SECRET)
    parser.add_argument('--providers', default=DEFAULT_PROVIDER_ORDER,
                        help=f'Ordem dos providers separados por vírgula (Padrão: {DEFAULT_PROVIDER_ORDER})')
    parser.add_argument('--fix-titles', action='store_true',
                        help='Corrige títulos tipo código ROM via IGDB (inclusive entradas com capa)')
    parser.add_argument('--fix-popularity', action='store_true',
                        help='Preenche popularidade=0 via IGDB para entradas que já têm capa/título')
    args = parser.parse_args()

    # Validação mínima
    if not args.manifest or not os.path.exists(args.manifest):
        print(f"ERRO: Arquivo manifest não encontrado: {args.manifest}")
        return

    run(
        manifest_path=args.manifest,
        csv_path=args.csv,
        limit=args.limit,
        dry_run=args.dry_run,
        reset=args.reset,
        igdb_client_id=args.igdb_client_id,
        igdb_client_secret=args.igdb_client_secret,
        fix_titles=args.fix_titles,
        fix_popularity=args.fix_popularity,
        providers=args.providers,
    )


if __name__ == '__main__':
    main()
"""
run_missing_cover2d_libretro_igdb.py
=====================================
Preenche cover2d_url em entradas de um catalog_manifest_*.txt que ainda não
têm capa, buscando em uma cadeia configurável de providers.

Providers disponíveis:
    arcadedb, libretro, screenscraper, hfsdb, igdb, thegamesdb, hfsplay

Atualiza:
  - O próprio manifest (coluna cover2d_url após '|')
  - O CSV opcional (info_from_hfsplay_*.csv): atualiza campos vazios ou cria
    novo registro para jogos ainda não listados.

NÃO usa banco de dados nem PythonAnywhere.

Uso:
    python run_missing_cover2d_libretro_igdb.py \\
        --manifest catalog_manifest_ps2.txt \\
        --csv info_from_hfsplay_ps2.csv

    python run_missing_cover2d_libretro_igdb.py \
        --manifest catalog_manifest_ps2.txt \
        --providers libretro,screenscraper,hfsdb,igdb,thegamesdb,hfsplay

    python run_missing_cover2d_libretro_igdb.py \\
    IGDB_CLIENT_ID, IGDB_CLIENT_SECRET
    SCREENSCRAPER_DEV_LOGIN ou SCREENSCRAPER_DEV_ID + SCREENSCRAPER_DEV_PASSWORD
    SCREENSCRAPER_USER, SCREENSCRAPER_PASSWORD
    HFS_DEV_LOGIN ou HFSDB_DEV_LOGIN ou HFSDB_USER + HFSDB_PASSWORD
    THEGAMESDB_API_KEY ou GAMESDB_APIKEY
        --limit 50 --dry-run

Variáveis .env opcionais:
    IGDB_CLIENT_ID, IGDB_CLIENT_SECRET
"""

import os
import re
import csv
import sys
import time
import json
import base64
import argparse
import difflib
import requests
import xml.etree.ElementTree as ET
from datetime import datetime
from dotenv import load_dotenv
from urllib.parse import quote, urlencode
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

load_dotenv()

# ---------------------------------------------------------------------------
# Mapeamento console-mnemônico → nome repo Libretro
# ---------------------------------------------------------------------------
CONSOLE_TO_LIBRETRO = {
    'ps2':    ['Sony - PlayStation 2'],
    'ps1':    ['Sony - PlayStation'],
    'psx':    ['Sony - PlayStation'],
    'psp':    ['Sony - PlayStation Portable'],
    'nes':    ['Nintendo - Nintendo Entertainment System'],
    'snes':   ['Nintendo - Super Nintendo Entertainment System'],
    'n64':    ['Nintendo - Nintendo 64'],
    'gba':    ['Nintendo - Game Boy Advance'],
    'gbc':    ['Nintendo - Game Boy Color'],
    'gb':     ['Nintendo - Game Boy'],
    'nds':    ['Nintendo - Nintendo DS'],
    'genesis':['Sega - Mega Drive - Genesis'],
    'megadrive': ['Sega - Mega Drive - Genesis'],
    'saturn': ['Sega - Saturn'],
    'dreamcast': ['Sega - Dreamcast'],
    'gamegear':  ['Sega - Game Gear'],
    'mastersystem': ['Sega - Master System - Mark III'],
    'sms': ['Sega - Master System - Mark III'],
    'gc':     ['Nintendo - GameCube'],
    'ngc':    ['Nintendo - GameCube'],
    'wii':    ['Nintendo - Wii'],
    'xbox':   ['Microsoft - Xbox'],
    'xbox360':['Microsoft - Xbox 360'],
    'atari2600': ['Atari - 2600'],
    'a26':       ['Atari - 2600'],
    'a78':       ['Atari - 7800'],
    'jaguar':    ['Atari - Jaguar'],
    'atarijaguar': ['Atari - Jaguar'],
    'fbneo':     ['FBNeo - Arcade Games'],
    'gg':        ['Sega - Game Gear'],
    'lynx':      ['Atari - Lynx'],
    'mame2003Plus': ['MAME'],
    'megacd':    ['Sega - Mega-CD - Sega CD'],
    'neocd':     ['SNK - Neo Geo CD'],
    'neogeocd':  ['SNK - Neo Geo CD'],
    'ngcd':      ['SNK - Neo Geo CD'],
    'ngp':       ['SNK - Neo Geo Pocket'],
    'pce':       ['NEC - PC Engine - TurboGrafx 16'],
    'ws':        ['Bandai - WonderSwan'],
    '3ds':       ['Nintendo - Nintendo 3DS'],
    'sg1000':       ['Sega - SG-1000'],
    'colecovision': ['Coleco - ColecoVision'],
    'virtualboy':   ['Nintendo - Virtual Boy'],
    'gameandwatch': ['Handheld Electronic Game'],
    'gamewatch':    ['Handheld Electronic Game'],
    'c64':          ['Commodore - 64'],
    'amiga500':     ['Commodore - Amiga'],
    'amiga1200':    ['Commodore - Amiga'],
    'amigacd32':    ['Commodore - CD32'],
    'amigacdtv':    ['Commodore - CDTV'],
    'zxspectrum':   ['Sinclair - ZX Spectrum'],
    'amstradcpc':   ['Amstrad - CPC'],
    'vectrex':      ['GCE - Vectrex'],
    'intellivision':['Mattel - Intellivision'],
    'o2em':         ['Magnavox - Odyssey2'],
    'pokemini':     ['Nintendo - Pokemon Mini'],
    'supervision':  ['Watara - Supervision'],
    'msx':          ['Microsoft - MSX'],
    'msx2':         ['Microsoft - MSX2'],
    '3do':          ['The 3DO Company - 3DO'],
    # --- sistemas adicionais do catalog_manifest ---
    'adam':          ['Coleco - Adam'],
    'advision':      ['Entex - Adventure Vision'],
    'apfm1000':      ['APF - M1000'],
    'apple2':        ['Apple - Apple II'],
    'apple2gs':      ['Apple - Apple IIGS'],
    'aquarius':      ['Mattel - Aquarius'],
    'arcadia':       ['Emerson - Arcadia 2001'],
    'archimedes':    ['Acorn - Archimedes'],
    'arduboy':       ['Arduboy Inc - Arduboy'],
    'astrocade':     ['Bally - Astrocade'],
    'atari800':      ['Atari - 8-bit'],
    'atarist':       ['Atari - ST'],
    'atomiswave':    ['Sammy - Atomiswave'],
    'bbcmicro':      ['Acorn - BBC Micro'],
    'c128':          ['Commodore - 128'],
    'c20':           ['Commodore - VIC-20'],
    'casloopy':      ['Casio - Loopy'],
    'cdi':           ['Philips - CD-i'],
    'channelf':      ['Fairchild - Channel F'],
    'coco':          ['Tandy - Color Computer'],
    'cplus4':        ['Commodore - Plus-4'],
    'crvision':      ['VTech - CreatiVision'],
    'daphne':        ['Daphne'],
    'dos':           ['DOS'],
    'fds':           ['Nintendo - Family Computer Disk System'],
    'fm7':           ['Fujitsu - FM-7'],
    'fmtowns':       ['Fujitsu - FM Towns'],
    'gamate':        ['Bit Corporation - Gamate'],
    'gamecom':       ['Tiger - Game.com'],
    'gamepock':      ['Epoch - Game Pocket Computer'],
    'gmaster':       ['Hartung - Game Master'],
    'gp32':          ['GamePark - GP32'],
    'gx4000':        ['Amstrad - GX4000'],
    'hbmame':        ['MAME'],
    'jaguarcd':      ['Atari - Jaguar CD'],
    'lowresnx':      ['LowRes NX'],
    'mame':          ['MAME'],
    'megadrive-msu': ['Sega - Mega Drive - Genesis'],
    'megaduck':      ['Welback - Mega Duck'],
    'model2':        ['Sega - Model 2'],
    'multivision':   ['Othello - Multivision'],
    'naomi':         ['Sega - NAOMI'],
    'naomi2':        ['Sega - NAOMI 2'],
    'neogeo64':      ['SNK - Neo Geo 64'],
    'oricatmos':     ['Tangerine - Oric Atmos'],
    'pc88':          ['NEC - PC-88'],
    'pc98':          ['NEC - PC-98'],
    'pcfx':          ['NEC - PC-FX'],
    'pegasus':       ['Nintendo - Nintendo Entertainment System'],
    'pet':           ['Commodore - PET'],
    'pico8':         ['Lexaloffle - PICO-8'],
    'ps3':           ['Sony - PlayStation 3'],
    'satellaview':   ['Nintendo - Satellaview'],
    'scummvm':       ['ScummVM'],
    'scv':           ['Epoch - Super Cassette Vision'],
    'segastv':       ['Sega - ST-V'],
    'simcoupe':      ['MGT - SAM Coupe'],
    'snes-msu':      ['Nintendo - Super Nintendo Entertainment System'],
    'spectravideo':  ['Spectravideo - SVI-3x8'],
    'sufami':        ['Nintendo - Sufami Turbo'],
    'supracan':      ['Funtech - Super Acan'],
    'switch':        ['Nintendo - Nintendo Switch'],
    'thomson':       ['Thomson - MO', 'Thomson - TO'],
    'tic80':         ['TIC-80'],
    'triforce':      ['Sega - Triforce'],
    'tutor':         ['Tomy - Tutor'],
    'uzebox':        ['Uzebox'],
    'vc4000':        ['Interton - VC 4000'],
    'vg5k':          ['Philips - VG 5000'],
    'vsmile':        ['VTech - V.Smile'],
    'wasm4':         ['WASM-4'],
    'wiiu':          ['Nintendo - Wii U'],
    'wsc':           ['Bandai - WonderSwan Color'],
    'x1':            ['Sharp - X1'],
    'x68000':        ['Sharp - X68000'],
    'xegs':          ['Atari - XEGS'],
    'zx81':          ['Sinclair - ZX81'],
}

# IGDB platform IDs
IGDB_PLATFORM_MAP = [
    ('playstation 2',   [8]),
    ('playstation portable', [38]),
    ('playstation vita', [46]),
    ('playstation 3',   [9]),
    ('playstation 4',   [48]),
    ('playstation',     [7]),
    ('game boy advance', [24]),
    ('game boy color',  [22]),
    ('game boy',        [33]),
    ('nintendo 64',     [4]),
    ('nintendo 3ds',    [37]),
    ('nintendo ds',     [20]),
    ('super nintendo',  [19]),
    ('nintendo entertainment', [18]),
    ('game & watch',    [307]),
    ('game and watch',  [307]),
    ('gameandwatch',    [307]),
    ('gamewatch',       [307]),
    ('wii u',           [41]),
    ('wii',             [5]),
    ('mega drive',      [29]),
    ('genesis',         [29]),
    ('sega saturn',     [32]),
    ('saturn',          [32]),
    ('dreamcast',       [23]),
    ('game gear',       [35]),
    ('master system',   [64]),
    ('xbox 360',        [12]),
    ('xbox',            [11]),
    ('arcade',          [52]),
    ('fbneo',           [52]),
    ('colecovision',    [68]),
    ('virtual boy',     [87]),
    ('commodore 64',    [15]),
    ('amiga cd32',      [114]),
    ('amigacd32',       [114]),
    ('cd32',            [114]),
    ('amiga500',        [16]),
    ('amiga1200',       [16]),
    ('amigacdtv',       [16]),
    ('amiga',           [16]),
    ('zx spectrum',     [26]),
    ('amstrad cpc',     [25]),
    ('vectrex',         [70]),
    ('intellivision',   [67]),
    ('odyssey 2',       [133]),
    ('odyssey2',        [133]),
    ('videopac',        [133]),
    ('pokemon mini',    [75]),
    ('neo geo cd',      [136]),
    ('neo-geo cd',      [136]),
    ('neogeocd',        [136]),
    ('neocd',           [136]),
    ('ngcd',            [136]),
    ('atari jaguar',    [62]),
    ('jaguar',          [62]),
    ('sg-1000',         [43]),
    ('sega sg',         [43]),
    ('3do',             [50]),
    # --- adicionais ---
    ('dos',             [13]),
    ('atari 8-bit',     [65]),
    ('atari800',        [65]),
    ('xegs',            [65]),
    ('atari st',        [63]),
    ('atarist',         [63]),
    ('fm towns',        [118]),
    ('fmtowns',         [118]),
    ('sharp x68000',    [121]),
    ('x68000',          [121]),
    ('famicom disk',    [51]),
    ('fds',             [51]),
    ('apple ii',        [75]),
    ('apple2',          [75]),
    ('apple iigs',      [75]),
    ('vic-20',          [71]),
    ('vic20',           [71]),
    ('c20',             [71]),
    ('nintendo switch', [130]),
    ('switch',          [130]),
    ('wii u',           [41]),
    ('wiiu',            [41]),
    ('neo geo 64',      [80]),
    ('neogeo64',        [80]),
    ('pc-fx',           [274]),
    ('pcfx',            [274]),
    ('wonderswan color',[45]),
    ('wsc',             [45]),
    ('pc-88',           [149]),
    ('pc88',            [149]),
    ('pc-98',           [98]),
    ('pc98',            [98]),
    ('playstation 3',   [9]),
    ('ps3',             [9]),
    ('zx81',            [26]),
    ('jaguar cd',       [62]),
    ('jaguarcd',        [62]),
    ('satellaview',     [51]),
    ('scummvm',         []),
]

LIBRETRO_BASE = "https://raw.githubusercontent.com/libretro-thumbnails"

CSV_FIELDNAMES = [
    'mnemonico', 'path', 'info_id', 'name', 'publisher', 'description',
    'releasedate', 'genre', 'players', 'developer',
    'image_url', 'video_url', 'marquee_url', 'thumbnail_url', 'manual_url',
    'cover2d_url', 'cover2d', 'cover3d_url', 'cover3d',
]

# ---------------------------------------------------------------------------
# HTTP session (local — sem proxy PythonAnywhere)
# ---------------------------------------------------------------------------

def create_session():
    session = requests.Session()
    retry = Retry(
        total=None, status=4, connect=0, read=0, other=0, redirect=0,
        backoff_factor=1, status_forcelist=[429, 500, 502, 503, 504],
    )
    adapter = HTTPAdapter(max_retries=retry)
    session.mount("http://", adapter)
    session.mount("https://", adapter)
    proxy = (os.environ.get('https_proxy') or os.environ.get('http_proxy')
             or os.environ.get('HTTPS_PROXY') or os.environ.get('HTTP_PROXY'))
    if proxy:
        session.proxies = {'http': proxy, 'https': proxy}
    return session

HTTP = create_session()

# ---------------------------------------------------------------------------
# Nome helpers
# ---------------------------------------------------------------------------

ROM_EXTS = (
    '.chd', '.iso', '.bin', '.cue', '.img', '.mdf', '.sfc', '.smc', '.nes',
    '.gba', '.gbc', '.gb', '.n64', '.z64', '.v64', '.md', '.gen', '.smd',
    '.pbp', '.cso', '.nds', '.3ds', '.cia', '.gcm', '.wbfs', '.wad', '.rom',
    '.sms', '.gg', '.a26', '.a78', '.lnx', '.ws', '.wsc', '.pce', '.ngp', '.ngc',
    # new systems
    '.sg', '.col', '.vb', '.vboy', '.d64', '.z80', '.tzx', '.tap', '.sna',
    '.scl', '.trd', '.cpr', '.sv', '.int', '.vec', '.mgw',
)

def strip_ext(name):
    nl = name.lower()
    for ext in ('.tar.gz', '.zip', '.7z', '.rar') + ROM_EXTS:
        if nl.endswith(ext):
            return name[:-len(ext)]
    return name

def clean_name(filename, aggressive=False):
    name = strip_ext(filename or '')
    while '(' in name:
        name = re.sub(r'\([^)]*\)', '', name)
    while '[' in name:
        name = re.sub(r'\[[^\]]*\]', '', name)
    if aggressive:
        name = re.sub(r'[:\-\'\.!\&]', ' ', name)
        name = re.sub(r'\s+\d+$', '', name)
        name = re.sub(r'^the\s+', '', name, flags=re.IGNORECASE)
    return re.sub(r'\s+', ' ', name).strip().strip('-_ ')

def name_variations(name):
    vs = [name]
    ar = {' 1': ' I', ' 2': ' II', ' 3': ' III', ' 4': ' IV',
          ' 5': ' V', ' 6': ' VI', ' 7': ' VII', ' 8': ' VIII', ' 9': ' IX'}
    for a, r in ar.items():
        if a in name: vs.append(name.replace(a, r))
    for r, a in {v: k for k, v in ar.items()}.items():
        if r in name: vs.append(name.replace(r, a))
    for o, n in [(' and ', ' & '), (' & ', ' and '), (' & ', ' _ '), (' _ ', ' & ')]:
        if o.lower() in name.lower():
            vs.append(re.sub(re.escape(o), n, name, flags=re.IGNORECASE))
    return list(dict.fromkeys(vs))  # dedup preserving order


def fbneo_search_names(rom_stem):
    """Converte código ROM fbneo em variações de nomes pesquisáveis.

    Ex: '1943kai' → ['1943kai', '1943 kai', '1943']
        '3countb' → ['3countb', '3 count b', '3 count']
    """
    names = [rom_stem]
    # inserir espaço entre dígitos e letras
    spaced = re.sub(r'(\d+)([a-z])', r'\1 \2', rom_stem)
    spaced = re.sub(r'([a-z]{2,})(\d)', r'\1 \2', spaced).strip()
    if spaced != rom_stem:
        names.append(spaced)
    # remover sufixo de variante (j=japan, u=usa, b=bootleg, a=alt, w=world)
    base = re.sub(r'[jJuUbBaAwW]$', '', rom_stem).strip()
    if base and base != rom_stem:
        names.append(base)
        spaced_base = re.sub(r'(\d+)([a-z])', r'\1 \2', base)
        spaced_base = re.sub(r'([a-z]{2,})(\d)', r'\1 \2', spaced_base).strip()
        if spaced_base not in names:
            names.append(spaced_base)
    return list(dict.fromkeys(names))


def _is_bad_title(title, filename):
    """True se o título parece ser código ROM (lowercase sem espaços)."""
    if not title:
        return True
    stem = strip_ext(filename)
    if title == stem:
        return True
    # todo lowercase sem espaços = padrão de código ROM
    if re.match(r'^[a-z0-9]+$', title):
        return True
    return False


def parse_provider_order(value):
    providers = []
    raw_items = re.split(r'[,;]', value or DEFAULT_PROVIDER_ORDER)
    for raw in raw_items:
        name = raw.strip().lower()
        if not name:
            continue
        name = PROVIDER_ALIASES.get(name, name)
        if name not in AVAILABLE_PROVIDERS:
            print(f"[Providers] Ignorando provider desconhecido: {raw}")
            continue
        if name not in providers:
            providers.append(name)
    return providers or list(AVAILABLE_PROVIDERS)


def make_provider_result(source, cover_url='', metadata=None, media=None, raw=None,
                         csv_mode='fill'):
    metadata = dict(metadata or {})
    media = dict(media or {})
    cover_url = cover_url or media.get('cover2d_url') or media.get('image_url') or ''
    if cover_url:
        media.setdefault('cover2d_url', cover_url)
        media.setdefault('cover2d', cover_url)
        media.setdefault('image_url', cover_url)
        metadata.setdefault('cover_url', cover_url)
    return {
        'source': source,
        'cover_url': cover_url,
        'metadata': metadata,
        'media': media,
        'raw': raw,
        'csv_mode': csv_mode,
    }


def metadata_has_value(metadata):
    if not metadata:
        return False
    return any((metadata.get(k) or '').strip() if isinstance(metadata.get(k), str) else metadata.get(k)
               for k in ('name', 'publisher', 'developer', 'description', 'releasedate', 'genre', 'players', 'popularity'))


def merge_metadata(current, new_metadata):
    if not new_metadata:
        return current
    if current is None:
        current = {}
    for key, value in new_metadata.items():
        if value and not current.get(key):
            current[key] = value
    return current


def should_query_provider(provider_name, console_key, cover_url, entry, filename,
                          fix_titles=False, fix_popularity=False):
    key = (console_key or '').lower()
    needs_title = fix_titles and _is_bad_title(entry.get('title', ''), filename)
    needs_popularity = fix_popularity and not entry.get('popularity')
    needs_metadata = needs_title or needs_popularity

    if provider_name == 'arcadedb':
        return key in ARCADE_SYSTEM_KEYS
    if provider_name == 'libretro':
        return bool(console_key) and key not in ARCADE_SYSTEM_KEYS and not cover_url
    if provider_name == 'igdb':
        return key not in ARCADE_SYSTEM_KEYS or needs_metadata
    if provider_name in ('screenscraper', 'hfsdb', 'thegamesdb', 'hfsplay'):
        return not cover_url or needs_metadata
    return False


def _metadata_from_standard_game(game_name='', name='', publisher='', developer='',
                                 description='', releasedate='', genre='', players='',
                                 popularity=0, cover_url=''):
    return {
        'cover_url': cover_url or '',
        'name': name or game_name or '',
        'publisher': publisher or '',
        'developer': developer or '',
        'description': description or '',
        'releasedate': releasedate or '',
        'genre': genre or '',
        'players': players or '',
        'popularity': popularity or 0,
    }


# Limiar mínimo de similaridade para aceitar candidato do IGDB.
# 0.0 = qualquer match; 1.0 = match exato após normalização.
IGDB_SIMILARITY_THRESHOLD = 0.62

def _normalize_for_match(s):
    """Normaliza título para comparação: lowercase, sem pontuação, espaços simples,
    remove artigos comuns ('the ', 'a ') no início, troca números arábicos↔romanos."""
    if not s:
        return ''
    s = s.lower()
    s = re.sub(r"[^\w\s]", ' ', s, flags=re.UNICODE)
    s = re.sub(r'\s+', ' ', s).strip()
    s = re.sub(r'^(the|a|an)\s+', '', s)
    return s

def title_similarity(query, candidate):
    """Score 0..1 entre query e candidate. Combina Jaccard de tokens + SequenceMatcher
    + match exato de título principal (antes de ' - ' / ':')."""
    if not query or not candidate:
        return 0.0
    q = _normalize_for_match(query)
    c = _normalize_for_match(candidate)
    if not q or not c:
        return 0.0
    if q == c:
        return 1.0

    # Variações arábico↔romano: se alguma combinação bater 100%, retorna 1.0
    qvs = name_variations(q)
    cvs = name_variations(c)
    for qv in qvs:
        for cv in cvs:
            if qv == cv:
                return 1.0

    # Match de título principal (split ANTES de normalizar p/ preservar '-' e ':')
    def _main(s):
        return re.split(r'\s+[-:]\s+|\s*:\s*', s, maxsplit=1)[0].strip()
    qm = _normalize_for_match(_main(query))
    cm = _normalize_for_match(_main(candidate))
    if qm and cm and qm == cm:
        return 0.95

    # Jaccard de tokens
    qt = set(q.split())
    ct = set(c.split())
    jacc = (len(qt & ct) / len(qt | ct)) if (qt and ct) else 0.0

    # Melhor SequenceMatcher entre variações
    best_ratio = 0.0
    for qv in qvs:
        for cv in cvs:
            r = difflib.SequenceMatcher(None, qv, cv).ratio()
            if r > best_ratio:
                best_ratio = r

    # Peso varia com a razão de tamanhos: tamanhos parecidos → ratio pesa mais
    # (ajuda transliterações tipo "Shougi" vs "Shogi"); tamanhos discrepantes →
    # Jaccard pesa mais (rejeita substring genérico em string longa).
    length_ratio = min(len(q), len(c)) / max(len(q), len(c))
    w_ratio = 0.4 + 0.4 * length_ratio  # 0.4..0.8
    w_jacc = 1.0 - w_ratio
    return w_jacc * jacc + w_ratio * best_ratio

# ---------------------------------------------------------------------------
# Configuração Local (Hardcoded)
# ---------------------------------------------------------------------------

# Credenciais IGDB
DEFAULT_IGDB_CLIENT_ID = 'o5a9ol295axc9x3ypipr4h7smioeo5'
DEFAULT_IGDB_CLIENT_SECRET = 'uxq4nt4q89d973frzfl3lo6nhczmj7'

# Caminhos padrão dos arquivos
DEFAULT_MANIFEST = r'E:\fetchimagers\catalog_manifest_ps1.txt'
DEFAULT_CSV = r'E:\fetchimagers\info_from_hfsplay_ps1.csv'

STATE_FILE_SUFFIX = ".progress.json"

AVAILABLE_PROVIDERS = (
    'arcadedb', 'libretro', 'screenscraper', 'hfsdb', 'igdb', 'thegamesdb', 'hfsplay', 'huggingface'
)
DEFAULT_PROVIDER_ORDER = 'arcadedb,libretro,screenscraper,hfsdb,igdb,thegamesdb,hfsplay,huggingface'
PROVIDER_ALIASES = {
    'arcade': 'arcadedb',
    'arcadeitalia': 'arcadedb',
    'ss': 'screenscraper',
    'screen-scraper': 'screenscraper',
    'hfs': 'hfsdb',
    'hfsdb-token': 'hfsdb',
    'hfsplay-cookies': 'hfsplay',
    'gamesdb': 'thegamesdb',
    'tgdb': 'thegamesdb',
}
ARCADE_SYSTEM_KEYS = {'fbneo', 'mame', 'mame2003plus', 'neogeo'}

SCREENSCRAPER_SYSTEM_IDS = {
    '3do': 29, '3ds': 17, 'amstradcpc': 65, 'atari2600': 26, 'a26': 26,
    'a78': 41, 'jaguar': 27, 'atarijaguar': 27, 'gameandwatch': 52,
    'gamewatch': 52, 'c64': 66,
    'amiga500': 64, 'amiga1200': 111, 'amigacd32': 130, 'amigacdtv': 129,
    'colecovision': 48, 'dreamcast': 23,
    'fbneo': 75, 'mame': 75, 'mame2003plus': 75, 'gamegear': 21, 'gg': 21,
    'gb': 9, 'gba': 12, 'gbc': 10, 'gc': 13, 'ngc': 13, 'genesis': 1,
    'megadrive': 1, 'intellivision': 115, 'lynx': 28, 'mastersystem': 2,
    'sms': 2, 'megacd': 20, 'neocd': 70, 'neogeocd': 70, 'ngcd': 70,
    'msx': 113, 'msx2': 116, 'n64': 14,
    'nds': 15, 'nes': 3, 'ngp': 25, 'pce': 31, 'pokemini': 211,
    'ps1': 57, 'psx': 57, 'ps2': 58, 'psp': 61, 'psvita': 62,
    'saturn': 22, 'sg1000': 109, 'snes': 4, 'supervision': 207,
    'vectrex': 102, 'virtualboy': 11, 'wii': 16, 'ws': 45, 'xbox': 32,
    'xbox360': 33, 'zxspectrum': 76,
    # --- adicionais ---
    'adam': 51,        'advision': 78,     'apfm1000': 63,
    'apple2': 86,      'apple2gs': 86,     'aquarius': 219,
    'arcadia': 53,     'archimedes': 84,   'arduboy': 263,
    'astrocade': 44,   'atari800': 43,     'atarist': 42,
    'bbcmicro': 90,    'c20': 73,          'cdi': 117,
    'channelf': 68,    'coco': 144,        'crvision': 218,
    'daphne': 49,      'dos': 135,         'fds': 106,
    'fm7': 97,         'fmtowns': 98,      'gamate': 92,
    'gamecom': 121,    'gp32': 69,         'gx4000': 87,
    'hbmame': 75,      'jaguarcd': 171,    'mame': 75,
    'megadrive-msu': 1,'naomi': 56,        'neogeo64': 142,
    'oricatmos': 131,  'pc88': 89,         'pc98': 208,
    'pcfx': 71,        'pet': 240,         'pico8': 234,
    'ps3': 59,         'satellaview': 107, 'scummvm': 123,
    'scv': 67,         'segastv': 55,      'simcoupe': 213,
    'snes-msu': 4,     'sufami': 108,      'switch': 225,
    'thomson': 141,    'tutor': 94,        'vc4000': 124,
    'wiiu': 18,        'wsc': 46,          'x1': 88,
    'x68000': 79,      'zx81': 77,
}

HFSDB_SYSTEM_IDS = {
    '3do': ['82826'], '3ds': ['148845'], 'amstradcpc': ['239404'],
    'atari2600': ['84224'], 'a26': ['84224'], 'a78': ['84225'],
    'jaguar': ['84220'], 'atarijaguar': ['84220'],
    'gameandwatch': ['190542'], 'gamewatch': ['190542'],
    'c64': ['168000'], 'amiga500': ['36003'], 'amiga1200': ['36003'],
    'amigacd32': ['136126'], 'amigacdtv': ['35808'],
    'colecovision': ['83499'], 'dreamcast': ['83702'],
    'fbneo': ['29794'], 'mame': ['29794'], 'mame2003plus': ['29794'],
    'gamegear': ['33807'], 'gg': ['33807'], 'gb': ['36022'],
    'gba': ['89234'], 'gbc': ['89235'], 'gc': ['82825'], 'ngc': ['82825'],
    'genesis': ['33149'], 'megadrive': ['33149'], 'intellivision': ['84444'],
    'lynx': ['33756'], 'mastersystem': ['82166'], 'sms': ['82166'],
    'megacd': ['83493'], 'neocd': ['237944'], 'neogeocd': ['237944'],
    'ngcd': ['237944'], 'msx': ['113089'], 'n64': ['32765'],
    'nds': ['98132'], 'nes': ['36012'], 'ngp': ['33980'], 'pce': ['30273'],
    'ps1': ['82937'], 'psx': ['82937'], 'ps2': ['83494'], 'psp': ['91845'],
    'psvita': ['91844'], 'saturn': ['82924'], 'sg1000': ['75225'],
    'snes': ['82351'], 'supervision': ['190515'], 'vectrex': ['80424'],
    'virtualboy': ['36396'], 'wii': ['89530'], 'ws': ['36312'],
    'xbox': ['144719'], 'xbox360': ['145692'], 'zxspectrum': ['100295'],
    # --- adicionais ---
    'atari800': ['84222'],  'atarist': ['84223'],   'dos': ['100085'],
    'fds': ['189171'],      'jaguarcd': ['84221'],  'mame': ['29794'],
    'megadrive-msu': ['33149'], 'naomi': ['29794'], 'ps3': ['83935'],
    'snes-msu': ['82351'],  'sufami': ['189173'],   'wiiu': ['91833'],
    'wsc': ['36396'],       'x68000': ['103785'],   'zx81': ['100296'],
}

THEGAMESDB_SYSTEM_IDS = {
    '3do': ['25'], '3ds': ['4912'], 'amstradcpc': ['4914'],
    'atari2600': ['22'], 'a26': ['22'], 'a78': ['27'], 'c64': ['40'],
    'amiga500': ['4911'], 'amiga1200': ['4911'], 'amigacd32': ['4947'],
    'amigacdtv': ['4911'],
    'gameandwatch': ['4950'], 'gamewatch': ['4950'],
    'jaguar': ['28'], 'atarijaguar': ['28'], 'colecovision': ['31'],
    'dreamcast': ['16'], 'fbneo': ['23'],
    'mame': ['23'], 'mame2003plus': ['23'], 'gamegear': ['20'], 'gg': ['20'],
    'gb': ['4'], 'gba': ['5'], 'gbc': ['41'], 'gc': ['2'], 'ngc': ['2'],
    'genesis': ['18'], 'megadrive': ['36'], 'intellivision': ['32'],
    'lynx': ['4924'], 'mastersystem': ['35'], 'sms': ['35'], 'megacd': ['21'],
    'neocd': ['4956'], 'neogeocd': ['4956'], 'ngcd': ['4956'],
    'msx': ['4929'], 'n64': ['3'], 'nds': ['8'], 'nes': ['7'], 'ngp': ['4922'],
    'pce': ['34'], 'pokemini': ['4957'], 'ps1': ['10'], 'psx': ['10'],
    'ps2': ['11'], 'psp': ['13'], 'psvita': ['39'], 'saturn': ['17'],
    'sg1000': ['4949'], 'snes': ['6'], 'supervision': ['4959'],
    'vectrex': ['4939'], 'virtualboy': ['4918'], 'wii': ['9'], 'ws': ['4925'],
    'xbox': ['14'], 'xbox360': ['15'], 'zxspectrum': ['4913'],
    # --- adicionais ---
    'apple2': ['4942'],    'atari800': ['4943'],   'atarist': ['4955'],
    'bbcmicro': ['4944'],  'c20': ['4945'],        'cdi': ['4962'],
    'channelf': ['4928'],  'coco': ['4941'],       'dos': ['1'],
    'fds': ['4936'],       'fm7': ['4964'],        'fmtowns': ['4965'],
    'gamate': ['4962'],    'gp32': ['4969'],       'hbmame': ['23'],
    'jaguarcd': ['4929'],  'mame': ['23'],         'megadrive-msu': ['36'],
    'naomi': ['23'],       'neogeo64': ['4961'],   'pc88': ['4938'],
    'pc98': ['4937'],      'pcfx': ['4930'],       'pet': ['4940'],
    'ps3': ['12'],         'satellaview': ['4917'],'scummvm': ['4960'],
    'scv': ['4958'],       'simcoupe': ['4963'],   'snes-msu': ['6'],
    'sufami': ['4966'],    'switch': ['4971'],     'wiiu': ['38'],
    'wsc': ['4926'],       'x68000': ['4932'],     'zx81': ['4953'],
}

HFSPLAY_TARGET_SYSTEM_MAP = {
    'ps2': 'playstation 2', 'ps1': 'playstation', 'psx': 'playstation',
    'psp': 'playstation portable', '3ds': 'nintendo 3ds', 'nds': 'nintendo ds',
    'gba': 'game boy advance', 'gbc': 'game boy color', 'gb': 'game boy',
    'snes': 'super nintendo', 'nes': 'nintendo entertainment system',
    'n64': 'nintendo 64', 'genesis': 'sega mega drive', 'megadrive': 'sega mega drive',
    'md': 'sega mega drive', 'mastersystem': 'master system', 'sms': 'master system',
    'gamegear': 'game gear', 'gg': 'game gear', 'saturn': 'sega saturn',
    'dreamcast': 'dreamcast', 'xbox360': 'xbox 360', 'xbox': 'xbox',
    'atari2600': 'atari 2600', 'a26': 'atari 2600', 'a78': 'atari 7800',
    'jaguar': 'atari jaguar', 'atarijaguar': 'atari jaguar',
    'fbneo': 'arcade', 'mame2003plus': 'mame', 'lynx': 'atari lynx',
    'gameandwatch': 'game & watch', 'gamewatch': 'game & watch',
    'amiga500': 'amiga', 'amiga1200': 'amiga',
    'amigacd32': 'amiga cd32', 'amigacdtv': 'cdtv',
    'megacd': 'sega cd', 'gc': 'gamecube', 'ngc': 'gamecube',
    'o2em': 'odyssey 2',
    'neocd': 'neo-geo cd', 'neogeocd': 'neo-geo cd', 'ngcd': 'neo-geo cd',
    'ngp': 'neo geo pocket', 'pce': 'pc engine', 'ws': 'wonderswan',
    # --- adicionais ---
    'apple2': 'apple ii',          'apple2gs': 'apple iigs',
    'atari800': 'atari 8-bit',     'atarist': 'atari st',
    'bbcmicro': 'bbc micro',       'c20': 'vic-20',
    'c128': 'commodore 128',       'cdi': 'philips cd-i',
    'channelf': 'channel f',       'coco': 'color computer',
    'cplus4': 'commodore plus/4',  'dos': 'pc',
    'fds': 'famicom disk system',  'fm7': 'fujitsu fm-7',
    'fmtowns': 'fm towns',         'gp32': 'gp32',
    'hbmame': 'mame',              'mame': 'mame',
    'megadrive-msu': 'sega mega drive', 'naomi': 'naomi',
    'oricatmos': 'oric',           'pc88': 'pc-8800',
    'pc98': 'pc-98',               'pcfx': 'pc-fx',
    'pet': 'commodore pet',        'ps3': 'playstation 3',
    'scummvm': 'scummvm',          'snes-msu': 'super nintendo',
    'sufami': 'sufami turbo',      'switch': 'nintendo switch',
    'thomson': 'thomson mo',       'wiiu': 'wii u',
    'wsc': 'wonderswan color',     'x1': 'sharp x1',
    'x68000': 'sharp x68000',      'zx81': 'zx81',
}

# ---------------------------------------------------------------------------
# Libretro
# ---------------------------------------------------------------------------

def fetch_libretro_cover(filename, game_name, console_key):
    system_names = CONSOLE_TO_LIBRETRO.get(console_key.lower(), [])
    if not system_names:
        return None

    base_name = clean_name(game_name)
    variations = [strip_ext(filename)]
    for v in name_variations(strip_ext(filename)):
        if v not in variations:
            variations.append(v)
    for v in name_variations(base_name):
        if v not in variations:
            variations.append(v)
    if clean_name(game_name, aggressive=True) not in variations:
        variations.append(clean_name(game_name, aggressive=True))

    for system in system_names:
        repo = system.replace(' ', '_')
        base_url = f"{LIBRETRO_BASE}/{repo}/master/Named_Boxarts"
        for var in variations:
            if not var:
                continue
            for ext in ('.png', '.jpg'):
                url = f"{base_url}/{quote(var)}{ext}"
                try:
                    r = HTTP.head(url, timeout=10)
                    if r.status_code == 200:
                        print(f"    [Libretro] OK {url}")
                        return url
                except Exception:
                    continue
    return None


# ---------------------------------------------------------------------------
# ScreenScraper
# ---------------------------------------------------------------------------

def _screenscraper_dev_query():
    raw = (os.environ.get('SCREENSCRAPER_DEV_LOGIN') or '').strip()
    if raw:
        return raw.lstrip('?&')

    dev_id = (os.environ.get('SCREENSCRAPER_DEV_ID') or '').strip()
    dev_password = (os.environ.get('SCREENSCRAPER_DEV_PASSWORD') or '').strip()
    softname = (os.environ.get('SCREENSCRAPER_SOFTNAME') or 'Retrobat-Emulationstation').strip()
    if not dev_id or not dev_password:
        return ''

    return urlencode({'devid': dev_id, 'devpassword': dev_password, 'softname': softname})


def _screenscraper_user_query():
    user = (os.environ.get('SCREENSCRAPER_USER') or os.environ.get('ScreenScraperUser') or '').strip()
    password = (os.environ.get('SCREENSCRAPER_PASSWORD') or os.environ.get('ScreenScraperPass') or '').strip()
    if not user or not password:
        return ''
    return urlencode({'ssid': user, 'sspassword': password})


def _ss_text(node, default=''):
    return (node.text or '').strip() if node is not None else default


def _ss_child_by_attr(parent, tag, attr, values):
    if parent is None:
        return None
    for value in values:
        for node in parent.findall(tag):
            if node.attrib.get(attr, '') == value:
                return node
    return None


def _ss_find_media(media_list, media_names, language='en', region='us'):
    if media_list is None:
        return ''
    region_values = [language, region, 'wor', 'us', 'eu', 'jp', 'ss', 'cus', '']
    for media_name in media_names:
        medias = [node for node in media_list.findall('media') if node.attrib.get('type') == media_name]
        for region_value in region_values:
            for media in medias:
                if media.attrib.get('region', '') == region_value:
                    return _ss_text(media)
    return ''


def fetch_screenscraper_data(filename, game_name, console_key):
    dev_query = _screenscraper_dev_query()
    system_id = SCREENSCRAPER_SYSTEM_IDS.get((console_key or '').lower())
    if not dev_query or not system_id:
        return None

    query_name = clean_name(game_name or filename, aggressive=True) or clean_name(filename)
    params = {
        'output': 'xml',
        'recherche': query_name,
        'systemeid': str(system_id),
    }
    user_query = _screenscraper_user_query()
    query = dev_query
    if user_query:
        query += '&' + user_query
    query += '&' + urlencode(params)
    url = f'https://api.screenscraper.fr/api2/jeuRecherche.php?{query}'

    try:
        r = HTTP.get(url, timeout=20)
        if r.status_code in (401, 403):
            print("    [ScreenScraper] credenciais ausentes ou invalidas")
            return None
        r.raise_for_status()
        root = ET.fromstring(r.text)
    except Exception as e:
        print(f"    [ScreenScraper] Erro '{query_name}': {e}")
        return None

    games_parent = root.find('jeux') or root
    games = games_parent.findall('jeu')
    if not games:
        return None

    best_game = None
    best_score = 0.0
    for game in games:
        title_node = _ss_child_by_attr(game.find('noms'), 'nom', 'region', ['us', 'wor', 'ss', 'eu', 'jp', ''])
        title = _ss_text(title_node)
        score = title_similarity(query_name, title)
        if score > best_score:
            best_score = score
            best_game = game

    if best_game is None or best_score < IGDB_SIMILARITY_THRESHOLD:
        return None

    language = (os.environ.get('SCRAPER_LANGUAGE') or 'en').split('_', 1)[0].lower()
    region = (os.environ.get('SCRAPER_REGION') or 'us').lower()
    title = _ss_text(_ss_child_by_attr(best_game.find('noms'), 'nom', 'region', [region, 'wor', 'us', 'ss', 'eu', 'jp', '']))
    description = _ss_text(_ss_child_by_attr(best_game.find('synopsis'), 'synopsis', 'langue', [language, 'en', 'wor']))
    genre = _ss_text(_ss_child_by_attr(best_game.find('genres'), 'genre', 'langue', [language, 'en']))
    releasedate = _ss_text(_ss_child_by_attr(best_game.find('dates'), 'date', 'region', [region, 'wor', 'us', 'ss', 'eu', 'jp']))
    if len(releasedate) > 10:
        releasedate = releasedate[:10]

    medias = best_game.find('medias')
    cover_url = _ss_find_media(medias, ['box-2D', 'box-3D'], language, region)
    thumbnail_url = _ss_find_media(medias, ['ss', 'sstitle'], language, region)
    marquee_url = _ss_find_media(medias, ['wheel', 'wheel-hd', 'wheel-steel', 'wheel-carbon', 'screenmarqueesmall', 'screenmarquee'], language, region)
    manual_url = _ss_find_media(medias, ['manuel'], language, region)

    metadata = _metadata_from_standard_game(
        game_name=query_name,
        name=title,
        publisher=_ss_text(best_game.find('editeur')).replace('&nbsp;', ' '),
        developer=_ss_text(best_game.find('developpeur')).replace('&nbsp;', ' '),
        description=description,
        releasedate=releasedate,
        genre=genre,
        players=_ss_text(best_game.find('joueurs')),
        cover_url=cover_url,
    )
    media = {
        'cover2d_url': cover_url,
        'cover2d': cover_url,
        'image_url': cover_url or thumbnail_url,
        'thumbnail_url': thumbnail_url,
        'marquee_url': marquee_url,
        'manual_url': manual_url,
    }
    print(f"    [ScreenScraper] OK {metadata.get('name') or query_name} -> {cover_url or '(sem capa)'}")
    return make_provider_result('screenscraper', cover_url, metadata, media)


# ---------------------------------------------------------------------------
# HfsDB (token API used by RetroBat)
# ---------------------------------------------------------------------------

_HFSDB_TOKEN = {'token': None, 'expires_at': 0}

def _hfsdb_login():
    raw = (os.environ.get('HFS_DEV_LOGIN') or os.environ.get('HFSDB_DEV_LOGIN') or '').strip()
    if raw:
        return raw
    user = (os.environ.get('HFSDB_USER') or '').strip()
    password = (os.environ.get('HFSDB_PASSWORD') or '').strip()
    if user and password:
        return f'{user}:{password}'
    return ''

def get_hfsdb_token():
    if _HFSDB_TOKEN['token'] and time.time() < _HFSDB_TOKEN['expires_at'] - 60:
        return _HFSDB_TOKEN['token']

    login = _hfsdb_login()
    if not login or ':' not in login:
        return None

    user, password = login.split(':', 1)
    basic = base64.b64encode(login.encode('utf-8')).decode('ascii')
    headers = {
        'Authorization': f'Basic {basic}',
        'Accept': 'application/json',
    }
    try:
        r = HTTP.post(
            'https://db.hfsplay.fr/api/v1/auth/token',
            headers=headers,
            data={'username': user, 'password': password},
            timeout=20,
        )
        r.raise_for_status()
        data = r.json()
        token = data.get('token')
        if not token:
            return None
        _HFSDB_TOKEN['token'] = token
        _HFSDB_TOKEN['expires_at'] = time.time() + 1800
        print('[HfsDB] Token obtido.')
        return token
    except Exception as e:
        print(f'[HfsDB] Erro ao obter token: {e}')
        return None

def _hfsdb_title(game):
    for key in ('name_en', 'name_fr', 'title', 'name'):
        value = game.get(key) if isinstance(game, dict) else ''
        if value:
            return str(value)
    return ''

def _hfsdb_description(game):
    for key in ('description_en', 'description_fr', 'description'):
        value = game.get(key) if isinstance(game, dict) else ''
        if value:
            return str(value)
    return ''

def _hfsdb_metadata_value(game, wanted_names):
    wanted = set(wanted_names)
    for item in game.get('metadata', []) or []:
        if not isinstance(item, dict):
            continue
        name = str(item.get('name') or '')
        value = str(item.get('value') or '').strip()
        if name in wanted and value:
            return value
    return ''

def _hfsdb_release_date(game):
    for key in ('released_at_WORLD', 'released_at_US', 'released_at_PAL', 'released_at_JPN', 'releasedate'):
        value = str(game.get(key) or '').strip()
        if value:
            return value[:10]
    return ''

def _hfsdb_find_media(game, tags):
    medias = game.get('medias', []) if isinstance(game, dict) else []
    if not isinstance(medias, list):
        return ''

    for tag in tags:
        tag_name, _, tag_type = tag.partition('/')
        for media in medias:
            if not isinstance(media, dict):
                continue
            if str(media.get('type') or '') != tag_name:
                continue
            url = str(media.get('file') or '').strip()
            if not url:
                continue
            if not tag_type:
                return url

            metadata = media.get('metadata', []) or []
            for item in metadata if isinstance(metadata, list) else []:
                if not isinstance(item, dict):
                    continue
                if item.get('name') == f'{tag_name}type' and item.get('value') == tag_type:
                    return url
            if str(media.get('description') or '') == tag_type:
                return url
    return ''

def _hfsdb_media_map(game):
    cover_url = _hfsdb_find_media(game, ['cover2d/front', 'cover2d', 'artwork/Flyer', 'cover3d'])
    thumbnail_url = _hfsdb_find_media(game, ['screenshot/in game', 'screenshot/title', 'screenshot'])
    marquee_url = _hfsdb_find_media(game, ['wheel', 'artwork/Marquee'])
    manual_url = _hfsdb_find_media(game, ['manual'])
    cover3d_url = _hfsdb_find_media(game, ['cover3d'])
    return {
        'cover2d_url': cover_url,
        'cover2d': cover_url,
        'image_url': cover_url or thumbnail_url,
        'thumbnail_url': thumbnail_url,
        'marquee_url': marquee_url,
        'manual_url': manual_url,
        'cover3d_url': cover3d_url,
        'cover3d': cover3d_url,
    }

def _pick_best_hfsdb_result(query, data):
    results = data.get('results', []) if isinstance(data, dict) else []
    if not isinstance(results, list) or not results:
        return None
    best_game = None
    best_score = 0.0
    for game in results:
        if not isinstance(game, dict):
            continue
        score = title_similarity(query, _hfsdb_title(game))
        if score > best_score:
            best_score = score
            best_game = game
    if best_game and best_score >= IGDB_SIMILARITY_THRESHOLD:
        return best_game
    return results[0] if len(results) == 1 else None

def fetch_hfsdb_data(filename, game_name, console_key):
    token = get_hfsdb_token()
    if not token:
        return None

    key = (console_key or '').lower()
    query = clean_name(filename) or game_name
    base_url = 'https://db.hfsplay.fr/api/v1/games'
    headers = {'Authorization': f'Token {token}', 'Accept': 'application/json'}

    urls = []
    if key in ARCADE_SYSTEM_KEYS:
        urls.append(f'{base_url}?medias__description={quote(strip_ext(filename))}&system_id=29794')
    else:
        system_ids = HFSDB_SYSTEM_IDS.get(key, [])
        for system_id in system_ids:
            urls.append(f'{base_url}?search={quote(query)}&system={quote(system_id)}&limit=25')
        if not urls:
            urls.append(f'{base_url}?search={quote(query)}&limit=25')

    for url in urls:
        try:
            r = HTTP.get(url, headers=headers, timeout=25)
            if r.status_code in (401, 403):
                print('    [HfsDB] token recusado')
                return None
            r.raise_for_status()
            data = r.json()
        except Exception as e:
            print(f"    [HfsDB] Erro '{query}': {e}")
            continue

        game = _pick_best_hfsdb_result(query, data)
        if not game:
            continue

        media = _hfsdb_media_map(game)
        cover_url = media.get('cover2d_url') or media.get('image_url') or ''
        publisher = game.get('publisher') or _hfsdb_metadata_value(game, ['editor', 'manufacturer'])
        developer = game.get('developer') or _hfsdb_metadata_value(game, ['developer'])
        metadata = _metadata_from_standard_game(
            game_name=query,
            name=_hfsdb_title(game),
            publisher=str(publisher or ''),
            developer=str(developer or ''),
            description=_hfsdb_description(game),
            releasedate=_hfsdb_release_date(game),
            genre=str(game.get('genre') or _hfsdb_metadata_value(game, ['genre']) or ''),
            players=str(game.get('players') or _hfsdb_metadata_value(game, ['players']) or '').replace(' joueurs', '').replace(' joueur', '').replace('+ de ', ''),
            cover_url=cover_url,
        )
        print(f"    [HfsDB] OK {metadata.get('name') or query} -> {cover_url or '(sem capa)'}")
        return make_provider_result('hfsdb', cover_url, metadata, media)

    return None

# ---------------------------------------------------------------------------
# IGDB
# ---------------------------------------------------------------------------

_TOKEN = {'access_token': None, 'expires_at': 0}

def get_igdb_token(client_id, client_secret):
    global _TOKEN
    if not client_id or not client_secret:
        return None
    if _TOKEN['access_token'] and time.time() < _TOKEN['expires_at'] - 60:
        return _TOKEN['access_token']
    try:
        r = HTTP.post('https://id.twitch.tv/oauth2/token', timeout=15,
                      params={'client_id': client_id, 'client_secret': client_secret,
                              'grant_type': 'client_credentials'})
        r.raise_for_status()
        d = r.json()
        _TOKEN['access_token'] = d['access_token']
        _TOKEN['expires_at'] = time.time() + d.get('expires_in', 3600)
        print("[IGDB] Token obtido.")
        return _TOKEN['access_token']
    except Exception as e:
        print(f"[IGDB] Erro ao obter token: {e}")
        return None

def get_igdb_platform_ids(console_key):
    key = console_key.lower()
    systems = CONSOLE_TO_LIBRETRO.get(key, [])
    combined = ' '.join(systems + [key]).lower()
    for kw, ids in IGDB_PLATFORM_MAP:
        if kw in combined:
            return ids
    return []

def fetch_igdb_data(game_name, client_id, client_secret, platform_ids=None):
    """Retorna dict com cover_url e metadados, ou None."""
    token = get_igdb_token(client_id, client_secret)
    if not token:
        return None

    headers = {
        'Client-ID': client_id,
        'Authorization': f'Bearer {token}',
        'Accept': 'application/json',
    }

    base = clean_name(game_name)
    variants = [base] + name_variations(base)
    if clean_name(game_name, aggressive=True) not in variants:
        variants.append(clean_name(game_name, aggressive=True))

    for variant in variants:
        if not variant:
            continue
        try:
            pf = ''
            if platform_ids:
                pf = f'where platforms = ({",".join(str(p) for p in platform_ids)});'
            query = (
                f'fields id,name,cover,first_release_date,genres.name,'
                f'involved_companies.company.name,involved_companies.developer,'
                f'summary,game_modes.name,platforms,total_rating_count,follows,rating;'
                f' search "{variant.replace(chr(34), "")}"; {pf} limit 10;'
            )
            r = HTTP.post('https://api.igdb.com/v4/games', headers=headers, data=query, timeout=15)
            r.raise_for_status()
            games = r.json()
            if not games:
                continue

            # Filtra por plataforma (se informada) e escolhe o melhor por similaridade
            best_game = None
            best_score = 0.0
            for cand in games:
                if not isinstance(cand, dict):
                    continue
                if platform_ids and cand.get('platforms'):
                    if not any(p in platform_ids for p in cand['platforms']):
                        continue
                cname = cand.get('name', '')
                score = title_similarity(variant, cname)
                # desempate: maior popularidade ganha em scores próximos
                pop = int(cand.get('total_rating_count') or cand.get('follows') or 0)
                # peso pequeno de popularidade (até +0.05) para desempatar
                eff = score + min(pop, 1000) / 20000.0
                if eff > best_score:
                    best_score = eff
                    best_game = cand

            if not best_game or best_score < IGDB_SIMILARITY_THRESHOLD:
                top = games[0].get('name', '?') if games else '?'
                print(f"    [IGDB] '{variant}' rejeitado (melhor='{top}' score={best_score:.2f})")
                continue

            game = best_game

            cover_url = None
            cover_id = game.get('cover')
            if cover_id:
                cr = HTTP.post('https://api.igdb.com/v4/covers', headers=headers,
                               data=f'fields image_id; where id = {cover_id};', timeout=15)
                if cr.ok and cr.json():
                    iid = cr.json()[0]['image_id']
                    cover_url = f'https://images.igdb.com/igdb/image/upload/t_cover_big/{iid}.jpg'

            # Metadados
            publisher = ''
            developer = ''
            for ic in game.get('involved_companies', []):
                if not isinstance(ic, dict):
                    continue
                cname = ic.get('company', {}).get('name', '') if isinstance(ic.get('company'), dict) else ''
                if ic.get('developer') and not developer:
                    developer = cname
                elif not ic.get('developer') and not publisher:
                    publisher = cname

            releasedate = ''
            ts = game.get('first_release_date')
            if ts:
                releasedate = datetime.utcfromtimestamp(ts).strftime('%Y-%m-%d')

            genre = ', '.join(g['name'] for g in game.get('genres', []) if isinstance(g, dict))

            popularity = int(game.get('total_rating_count') or game.get('follows') or 0)

            result = {
                'cover_url': cover_url,
                'name': game.get('name', ''),
                'publisher': publisher,
                'developer': developer,
                'description': game.get('summary', ''),
                'releasedate': releasedate,
                'genre': genre,
                'players': '',
                'popularity': popularity,
            }
            pop_str = f" pop={popularity}" if popularity else ""
            if cover_url:
                print(f"    [IGDB] OK {game.get('name')}{pop_str} -> {cover_url}")
            else:
                print(f"    [IGDB] OK '{game.get('name')}'{pop_str} (sem capa)")
            return result

        except Exception as e:
            print(f"    [IGDB] Erro '{variant}': {e}")
            continue

    return None


# ---------------------------------------------------------------------------
# TheGamesDB
# ---------------------------------------------------------------------------

def _thegamesdb_api_key():
    return (os.environ.get('THEGAMESDB_API_KEY') or os.environ.get('GAMESDB_APIKEY') or '').strip()


def _tgdb_platform_ids(console_key):
    return THEGAMESDB_SYSTEM_IDS.get((console_key or '').lower(), [])


def _tgdb_games_list(data):
    games = data.get('data', {}).get('games', []) if isinstance(data, dict) else []
    if isinstance(games, dict):
        games = list(games.values())
    return games if isinstance(games, list) else []


def _tgdb_pick_best_game(query, games):
    best_game = None
    best_score = 0.0
    for game in games:
        if not isinstance(game, dict):
            continue
        title = str(game.get('game_title') or game.get('name') or '')
        score = title_similarity(query, title)
        if score > best_score:
            best_score = score
            best_game = game
    if best_game and best_score >= IGDB_SIMILARITY_THRESHOLD:
        return best_game
    return games[0] if len(games) == 1 else None


def _tgdb_boxart_url(data, game_id):
    boxart = data.get('include', {}).get('boxart', {}) if isinstance(data, dict) else {}
    if not isinstance(boxart, dict):
        return ''
    base_url = boxart.get('base_url', {}) or {}
    base = base_url.get('thumb') or base_url.get('large') or base_url.get('original') or ''
    images_by_game = boxart.get('data', {}) or {}
    images = images_by_game.get(str(game_id), []) if isinstance(images_by_game, dict) else []
    if isinstance(images, dict):
        images = [images]
    if not isinstance(images, list):
        return ''

    chosen = None
    for image in images:
        if not isinstance(image, dict):
            continue
        if image.get('type') == 'boxart' and image.get('side') == 'front':
            chosen = image
            break
    if chosen is None:
        chosen = next((image for image in images if isinstance(image, dict) and image.get('filename')), None)
    if not chosen:
        return ''
    filename = str(chosen.get('filename') or '').strip()
    if not filename:
        return ''
    return base + filename if base else filename


def _tgdb_string_list(value):
    if isinstance(value, str):
        return value
    if isinstance(value, list):
        return ', '.join(str(v) for v in value if isinstance(v, str))
    return ''


def fetch_thegamesdb_data(filename, game_name, console_key):
    api_key = _thegamesdb_api_key()
    if not api_key:
        return None

    query = clean_name(game_name or filename, aggressive=True) or clean_name(filename)
    params = {
        'apikey': api_key,
        'fields': 'players,publishers,genres,overview,last_updated,rating,platform,coop,youtube,alternates',
        'include': 'boxart',
        'name': query,
    }
    platform_ids = _tgdb_platform_ids(console_key)
    if platform_ids:
        params['filter[platform]'] = ','.join(platform_ids)

    try:
        r = HTTP.get('https://api.thegamesdb.net/v1/Games/ByGameName', params=params, timeout=25)
        if r.status_code in (401, 403):
            print('    [TheGamesDB] API key recusada')
            return None
        r.raise_for_status()
        data = r.json()
    except Exception as e:
        print(f"    [TheGamesDB] Erro '{query}': {e}")
        return None

    games = _tgdb_games_list(data)
    game = _tgdb_pick_best_game(query, games)
    if not game:
        return None

    game_id = game.get('id')
    cover_url = _tgdb_boxart_url(data, game_id) if game_id is not None else ''
    metadata = _metadata_from_standard_game(
        game_name=query,
        name=str(game.get('game_title') or ''),
        publisher=_tgdb_string_list(game.get('publishers')),
        developer=_tgdb_string_list(game.get('developers')),
        description=str(game.get('overview') or ''),
        releasedate=str(game.get('release_date') or '')[:10],
        genre=_tgdb_string_list(game.get('genres')),
        players=str(game.get('players') or ''),
        cover_url=cover_url,
    )
    media = {
        'cover2d_url': cover_url,
        'cover2d': cover_url,
        'image_url': cover_url,
    }
    print(f"    [TheGamesDB] OK {metadata.get('name') or query} -> {cover_url or '(sem capa)'}")
    return make_provider_result('thegamesdb', cover_url, metadata, media)

# ---------------------------------------------------------------------------
# Manifest helpers
# ---------------------------------------------------------------------------

def load_manifest(path):
    """Retorna lista de dicts: {path, title, cover2d_url, popularity, raw_line}.
    Formato: sistema/file|title|cover2d_url|popularity
    """
    entries = []
    with open(path, encoding='utf-8') as f:
        for line in f:
            line = line.rstrip('\n\r').lstrip('\ufeff')
            if not line:
                entries.append({'path': '', 'title': '', 'cover2d_url': '', 'popularity': 0, 'raw_line': line})
                continue
            parts = line.split('|')
            path_val = parts[0].strip()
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
                'raw_line': line,
            })
    return entries


def fetch_arcadedb_provider(filename, console_key):
    if (console_key or '').lower() not in ARCADE_SYSTEM_KEYS:
        return None
    try:
        from fetch_arcade_arcadeitalia import (
            fetch_arcadedb,
            apply_arcade_to_csv_row,
            make_csv_row,
        )
    except ImportError:
        print("    [ArcadeDB] módulo não disponível")
        return None

    arcade_data = fetch_arcadedb(strip_ext(filename))
    time.sleep(0.35)
    if not arcade_data:
        print("    ✗ Não encontrado no ArcadeDB")
        return None

    cover_url = arcade_data.get('image_title') or arcade_data.get('image_flyer') or ''
    metadata = _metadata_from_standard_game(
        name=arcade_data.get('name', ''),
        publisher=arcade_data.get('publisher', ''),
        developer=arcade_data.get('developer', ''),
        description=arcade_data.get('description', ''),
        releasedate=arcade_data.get('releasedate', ''),
        genre=arcade_data.get('genre', ''),
        players=arcade_data.get('players', ''),
        cover_url=cover_url,
    )
    media = {
        'cover2d_url': cover_url,
        'cover2d': cover_url,
        'image_url': cover_url,
        'thumbnail_url': arcade_data.get('image_snap', ''),
        'marquee_url': arcade_data.get('image_marquee', ''),
        'cover3d_url': arcade_data.get('image_flyer', ''),
        'cover3d': arcade_data.get('image_flyer', ''),
    }
    print(f"    [ArcadeDB] '{metadata['name']}' -> {cover_url or '(sem title img)'}")
    return make_provider_result(
        'arcadedb', cover_url, metadata, media,
        raw={
            'data': arcade_data,
            'apply_csv': apply_arcade_to_csv_row,
            'make_csv_row': make_csv_row,
        },
        csv_mode='overwrite',
    )


def fetch_hfsplay_provider(filename, game_name, console_key):
    try:
        try:
            import build_info_csv_from_missing_media_hfsplay as hfs
        except Exception:
            hfs = None

        if not hfs:
            return None

        auth = hfs.load_hfsplay_auth()
        try:
            query = hfs.clean_rom_name(filename)
        except Exception:
            query = game_name

        target_system = HFSPLAY_TARGET_SYSTEM_MAP.get((console_key or '').lower())
        game_data = None
        try:
            game_data = hfs.fetch_hfsplay_game(HTTP, auth, query, target_system)
        except Exception:
            game_data = None

        if not game_data:
            try:
                game_data = hfs.fetch_hfsplay_game_by_title(HTTP, auth, query, target_system)
            except Exception:
                game_data = None

        if not game_data:
            return None

        medias = hfs.media_map_from_hfs(game_data)
        cover_url = (
            medias.get('cover2d_url') or medias.get('image_url')
            or medias.get('cover2d') or medias.get('cover3d_url') or ''
        )
        metadata = _metadata_from_standard_game(
            game_name=game_name,
            name=(game_data.get('title') or game_name) if isinstance(game_data, dict) else game_name,
            publisher=game_data.get('publisher', '') if isinstance(game_data, dict) else '',
            developer=game_data.get('developer', '') if isinstance(game_data, dict) else '',
            description=game_data.get('description', '') if isinstance(game_data, dict) else '',
            releasedate=game_data.get('releasedate', '') if isinstance(game_data, dict) else '',
            genre=game_data.get('genre', '') if isinstance(game_data, dict) else '',
            players=str(game_data.get('players', '') or '') if isinstance(game_data, dict) else '',
            cover_url=cover_url,
        )
        if cover_url:
            print(f"    [HFSPlay] OK {game_data.get('title')} -> {cover_url}")
        else:
            print(f"    [HFSPlay] OK {game_data.get('title')} (sem capa)")
        return make_provider_result('hfsplay', cover_url, metadata, medias)
    except Exception as e:
        print(f"    [HFSPlay] Erro: {e}")
        return None

def save_manifest(path, entries):
    with open(path, 'w', encoding='utf-8', newline='\n') as f:
        for e in entries:
            if not e['path']:
                f.write('\n')
            else:
                cover = e.get('cover2d_url', '')
                title = e.get('title', '')
                pop = e.get('popularity', 0) or 0
                f.write(f"{e['path']}|{title}|{cover}|{pop}\n")

def parse_path(manifest_path):
    """'ps2/Game Name (USA).chd' → (console_key='ps2', filename='Game Name (USA).chd')"""
    p = manifest_path.strip()
    if '/' in p:
        parts = p.split('/', 1)
        return parts[0].strip(), parts[1].strip()
    return '', p

# ---------------------------------------------------------------------------
# CSV helpers
# ---------------------------------------------------------------------------

def load_csv(path):
    """Retorna (fieldnames, list_of_dicts, key_index).
    key_index: {normalized_path → index_in_list}
    """
    if not os.path.exists(path):
        return CSV_FIELDNAMES[:], [], {}

    rows = []
    key_index = {}
    with open(path, encoding='utf-8', newline='') as f:
        reader = csv.DictReader(f)
        fieldnames = reader.fieldnames or CSV_FIELDNAMES[:]
        for i, row in enumerate(reader):
            rows.append(dict(row))
            key_index[row.get('path', '').strip()] = i

    return fieldnames, rows, key_index

def save_csv(path, fieldnames, rows):
    with open(path, 'w', encoding='utf-8', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames, extrasaction='ignore')
        writer.writeheader()
        for row in rows:
            writer.writerow(row)

def _set_if_empty(row, field, value):
    """Define field somente se estiver vazio."""
    if value and not row.get(field, '').strip():
        row[field] = value
        return True
    return False

def update_csv_row(row, cover_url, igdb_data, console_key, filename, media=None):
    """Atualiza campos vazios de uma linha CSV com dados coletados."""
    media = media or {}
    changed = False
    changed |= _set_if_empty(row, 'cover2d_url', cover_url)
    changed |= _set_if_empty(row, 'cover2d', cover_url)
    changed |= _set_if_empty(row, 'image_url', media.get('image_url') or cover_url)
    changed |= _set_if_empty(row, 'thumbnail_url', media.get('thumbnail_url'))
    changed |= _set_if_empty(row, 'marquee_url', media.get('marquee_url'))
    changed |= _set_if_empty(row, 'manual_url', media.get('manual_url'))
    changed |= _set_if_empty(row, 'cover3d_url', media.get('cover3d_url'))
    changed |= _set_if_empty(row, 'cover3d', media.get('cover3d'))
    if igdb_data:
        changed |= _set_if_empty(row, 'name', igdb_data.get('name'))
        changed |= _set_if_empty(row, 'publisher', igdb_data.get('publisher'))
        changed |= _set_if_empty(row, 'developer', igdb_data.get('developer'))
        changed |= _set_if_empty(row, 'description', igdb_data.get('description'))
        changed |= _set_if_empty(row, 'releasedate', igdb_data.get('releasedate'))
        changed |= _set_if_empty(row, 'genre', igdb_data.get('genre'))
        changed |= _set_if_empty(row, 'players', igdb_data.get('players'))
    return changed

def make_new_csv_row(cover_url, igdb_data, console_key, filename, media=None):
    """Cria nova linha CSV para um jogo não encontrado no CSV."""
    media = media or {}
    game_name = clean_name(filename)
    row = {f: '' for f in CSV_FIELDNAMES}
    row['mnemonico'] = console_key
    row['path'] = filename
    row['cover2d_url'] = cover_url or ''
    row['cover2d'] = cover_url or ''
    row['image_url'] = media.get('image_url') or cover_url or ''
    row['thumbnail_url'] = media.get('thumbnail_url') or ''
    row['marquee_url'] = media.get('marquee_url') or ''
    row['manual_url'] = media.get('manual_url') or ''
    row['cover3d_url'] = media.get('cover3d_url') or ''
    row['cover3d'] = media.get('cover3d') or ''
    row['name'] = game_name
    if igdb_data:
        row['name'] = igdb_data.get('name') or game_name
        row['publisher'] = igdb_data.get('publisher', '')
        row['developer'] = igdb_data.get('developer', '')
        row['description'] = igdb_data.get('description', '')
        row['releasedate'] = igdb_data.get('releasedate', '')
        row['genre'] = igdb_data.get('genre', '')
        row['players'] = igdb_data.get('players', '')
    return row


def metadata_still_needed(entry, filename, metadata, fix_popularity=False):
    metadata = metadata or {}
    if _is_bad_title(entry.get('title', ''), filename) and not metadata.get('name'):
        return True
    if fix_popularity and not entry.get('popularity') and not metadata.get('popularity'):
        return True
    return False


HF_DATASET = 'luistiagos/medias'
HF_API_BASE = 'https://huggingface.co/api/datasets/' + HF_DATASET + '/tree/main'
HF_RESOLVE_BASE = 'https://huggingface.co/datasets/' + HF_DATASET + '/resolve/main'
IMAGE_EXTS = ('.png', '.jpg', '.jpeg', '.webp', '.gif')
VIDEO_EXTS = ('.mp4', '.avi', '.mkv', '.webm', '.mov')


def _hf_list_dir(console_key, subdir):
    """Lists files in HuggingFace dataset folder; returns list of {name, path} dicts."""
    url = f"{HF_API_BASE}/{console_key}/{subdir}"
    try:
        resp = HTTP.get(url, timeout=15)
        if resp.status_code == 200:
            return [e for e in resp.json() if e.get('type') == 'file']
    except Exception:
        pass
    return []


def _hf_best_match(rom_stem, candidates, valid_exts):
    """Returns (score, entry) for the best-matching candidate file."""
    best_score = 0.0
    best_entry = None
    for entry in candidates:
        name = entry.get('name', '')
        nl = name.lower()
        if not any(nl.endswith(ext) for ext in valid_exts):
            continue
        # Strip extension for comparison
        stem = name
        for ext in valid_exts:
            if nl.endswith(ext):
                stem = name[:-len(ext)]
                break
        score = title_similarity(rom_stem, stem)
        if score > best_score:
            best_score = score
            best_entry = entry
    return best_score, best_entry


def fetch_huggingface_media(filename, game_name, console_key):
    """Fallback provider: busca imagem/video no dataset HuggingFace luistiagos/medias."""
    if not console_key:
        return None
    rom_stem = strip_ext(filename or '')

    cover_url = ''
    video_url = ''

    # Tenta imagens
    img_files = _hf_list_dir(console_key, 'images')
    if img_files:
        score, entry = _hf_best_match(rom_stem, img_files, IMAGE_EXTS)
        if score >= 0.85 and entry:
            cover_url = f"{HF_RESOLVE_BASE}/{entry['path']}"
            print(f"    [HuggingFace] Imagem: {entry['name']} (score={score:.2f})")

    # Tenta videos
    vid_files = _hf_list_dir(console_key, 'videos')
    if vid_files:
        score, entry = _hf_best_match(rom_stem, vid_files, VIDEO_EXTS)
        if score >= 0.85 and entry:
            video_url = f"{HF_RESOLVE_BASE}/{entry['path']}"
            print(f"    [HuggingFace] Video: {entry['name']} (score={score:.2f})")

    if not cover_url and not video_url:
        return None

    media = {}
    if cover_url:
        media['cover2d_url'] = cover_url
        media['cover2d'] = cover_url
        media['image_url'] = cover_url
    if video_url:
        media['video_url'] = video_url

    return make_provider_result('huggingface', cover_url, media=media)


def fetch_provider_result(provider_name, filename, game_name, console_key,
                          has_igdb=False, igdb_client_id='', igdb_client_secret=''):
    key = (console_key or '').lower()

    if provider_name == 'arcadedb':
        return fetch_arcadedb_provider(filename, console_key)

    if provider_name == 'libretro':
        cover = fetch_libretro_cover(filename, game_name, console_key)
        return make_provider_result('libretro', cover) if cover else None

    if provider_name == 'screenscraper':
        return fetch_screenscraper_data(filename, game_name, console_key)

    if provider_name == 'hfsdb':
        return fetch_hfsdb_data(filename, game_name, console_key)

    if provider_name == 'igdb':
        if not has_igdb:
            return None
        platform_ids = get_igdb_platform_ids(console_key)
        search_names = fbneo_search_names(strip_ext(filename)) if key in ARCADE_SYSTEM_KEYS else [game_name]
        for search_name in search_names:
            data = fetch_igdb_data(search_name, igdb_client_id, igdb_client_secret, platform_ids)
            if data:
                cover = data.get('cover_url') or ''
                media = {'cover2d_url': cover, 'cover2d': cover, 'image_url': cover}
                return make_provider_result('igdb', cover, data, media)
        return None

    if provider_name == 'thegamesdb':
        return fetch_thegamesdb_data(filename, game_name, console_key)

    if provider_name == 'hfsplay':
        return fetch_hfsplay_provider(filename, game_name, console_key)

    if provider_name == 'huggingface':
        return fetch_huggingface_media(filename, game_name, console_key)

    return None

# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def run(manifest_path, csv_path=None, limit=None, dry_run=False, reset=False,
    igdb_client_id='', igdb_client_secret='', fix_titles=False, fix_popularity=False,
    providers=None):

    state_file = manifest_path + '.progress.json'
    last_path = ''
    if not reset and os.path.exists(state_file):
        try:
            st = json.load(open(state_file))
            last_path = st.get('last_path', '')
            print(f"[State] Retomando após: {last_path}")
        except Exception:
            pass

    has_igdb = bool(igdb_client_id and igdb_client_secret)
    enabled_providers = parse_provider_order(providers)
    print(f"\n{'='*55}")
    print(f"Manifest   : {manifest_path}")
    print(f"CSV        : {csv_path or '(não fornecido)'}")
    print(f"Providers  : {', '.join(enabled_providers)}")
    print(f"IGDB       : {'OK' if has_igdb else 'NO (nao configurado)'}")
    print(f"Dry-run    : {'SIM' if dry_run else 'NÃO'}")
    print(f"Fix-titles : {'SIM' if fix_titles else 'NÃO'}")
    print(f"Fix-pop    : {'SIM' if fix_popularity else 'NÃO'}")
    print(f"{'='*55}\n")

    # Carrega manifest
    entries = load_manifest(manifest_path)

    def _needs_processing(e):
        if not e['path']:
            return False
        if not e['cover2d_url']:
            return True
        _, fn = parse_path(e['path'])
        if fix_titles and _is_bad_title(e.get('title', ''), fn):
            return True
        if fix_popularity and not e.get('popularity'):
            return True
        return False

    total_entries = len([e for e in entries if _needs_processing(e)])
    print(f"Entradas a processar: {total_entries}\n")

    # Carrega CSV (se fornecido)
    csv_fieldnames, csv_rows, csv_index = (CSV_FIELDNAMES[:], [], {})
    if csv_path:
        csv_fieldnames, csv_rows, csv_index = load_csv(csv_path)

    # Contadores
    stats = {
        'processed': 0,
        'providers': {name: 0 for name in AVAILABLE_PROVIDERS},
        'not_found': 0,
        'manifest_updated': 0,
        'title_updated': 0,
        'pop_updated': 0,
        'csv_updated': 0,
        'csv_created': 0,
    }

    skipping = bool(last_path)
    processed = 0

    for entry in entries:
        if not entry['path']:
            continue

        # Resume: pula até achar o último processado
        if skipping:
            if entry['path'] == last_path:
                skipping = False
            continue

        console_key, filename = parse_path(entry['path'])

        # Só processa entradas sem cover2d (ou com título errado se fix_titles)
        if not _needs_processing(entry):
            continue

        game_name = clean_name(filename)
        print(f"[{stats['processed']+1}] {entry['path']}")
        print(f"    Título atual: {entry.get('title','')!r}  Nome limpo: {game_name}")

        cover_url = None
        metadata = None
        media = {}
        source = None
        source_result = None
        csv_result = None

        for provider_name in enabled_providers:
            if not should_query_provider(
                provider_name, console_key, cover_url, entry, filename,
                fix_titles=fix_titles, fix_popularity=fix_popularity,
            ):
                continue

            result = fetch_provider_result(
                provider_name,
                filename,
                game_name,
                console_key,
                has_igdb=has_igdb,
                igdb_client_id=igdb_client_id,
                igdb_client_secret=igdb_client_secret,
            )
            if not result:
                continue

            result_cover = result.get('cover_url') or ''
            result_metadata = result.get('metadata') or {}
            result_media = result.get('media') or {}

            if metadata_has_value(result_metadata):
                metadata = merge_metadata(metadata, result_metadata)

            for media_key, media_value in result_media.items():
                if media_value and not media.get(media_key):
                    media[media_key] = media_value

            if result.get('csv_mode') == 'overwrite':
                csv_result = result
            elif csv_result is None and (result_cover or metadata_has_value(result_metadata) or any(result_media.values())):
                csv_result = result

            if result_cover and not cover_url:
                cover_url = result_cover
                source = result.get('source') or provider_name
                source_result = result
                stats['providers'][source] = stats['providers'].get(source, 0) + 1

            if cover_url and not metadata_still_needed(entry, filename, metadata, fix_popularity):
                break

        already_has_cover = bool(entry.get('cover2d_url'))
        if not cover_url and not already_has_cover:
            print(f"    ✗ Capa não encontrada")
            stats['not_found'] += 1
        elif cover_url and not already_has_cover:
            print(f"    OK Capa via {source}: {cover_url}")

        force_overwrite = bool(source_result and source_result.get('csv_mode') == 'overwrite')
        if cover_url and (force_overwrite or not entry['cover2d_url']):
            if not dry_run:
                entry['cover2d_url'] = cover_url
            stats['manifest_updated'] += 1

        if metadata and metadata.get('name') and (force_overwrite or _is_bad_title(entry.get('title', ''), filename)):
            old_title = entry.get('title', '')
            new_title = metadata['name']
            if not dry_run:
                entry['title'] = new_title
            print(f"    [Título] {old_title!r} → {new_title!r}")
            stats['title_updated'] += 1

        if metadata and metadata.get('popularity') and not entry.get('popularity'):
            if not dry_run:
                entry['popularity'] = metadata['popularity']
            print(f"    [Pop] {metadata['popularity']}")
            stats['pop_updated'] += 1

        if csv_path and (cover_url or metadata_has_value(metadata) or any(media.values())):
            if csv_result and csv_result.get('csv_mode') == 'overwrite' and csv_result.get('raw'):
                raw = csv_result['raw']
                arcade_data = raw.get('data')
                apply_csv = raw.get('apply_csv')
                make_csv_row = raw.get('make_csv_row')
                if filename in csv_index:
                    if not dry_run:
                        apply_csv(csv_rows[csv_index[filename]], arcade_data)
                    stats['csv_updated'] += 1
                    print(f"    [CSV] Linha atualizada")
                else:
                    if not dry_run:
                        new_row = make_csv_row(arcade_data, console_key, filename)
                        csv_rows.append(new_row)
                        csv_index[filename] = len(csv_rows) - 1
                    stats['csv_created'] += 1
                    print(f"    [CSV] Nova linha criada")
            else:
                if filename in csv_index:
                    idx = csv_index[filename]
                    changed = update_csv_row(csv_rows[idx], cover_url, metadata, console_key, filename, media)
                    if changed:
                        stats['csv_updated'] += 1
                        print(f"    [CSV] Linha atualizada")
                else:
                    new_row = make_new_csv_row(cover_url, metadata, console_key, filename, media)
                    if not dry_run:
                        csv_rows.append(new_row)
                        csv_index[filename] = len(csv_rows) - 1
                    stats['csv_created'] += 1
                    print(f"    [CSV] Nova linha criada")

        stats['processed'] += 1

        # Salva progresso
        if not dry_run:
            try:
                json.dump({'last_path': entry['path'], 'timestamp': time.time()},
                          open(state_file, 'w'))
            except Exception:
                pass

        processed += 1
        if limit and processed >= limit:
            print(f"\n[Limit] Atingido limite de {limit} registros.")
            break

    # Persiste arquivos
    if not dry_run:
        save_manifest(manifest_path, entries)
        print(f"\nOK Manifest salvo: {manifest_path}")

        if csv_path and (stats['csv_updated'] or stats['csv_created']):
            save_csv(csv_path, csv_fieldnames, csv_rows)
            print(f"OK CSV salvo: {csv_path}")

        # Remove state se terminou sem limite
        if not limit and os.path.exists(state_file):
            os.remove(state_file)

    # Sumário final
    now = datetime.now()
    lines = [
        '=' * 55,
        f"SUMARIO - {now.strftime('%d/%m/%Y %H:%M:%S')}",
        '=' * 55,
        f"Processados         : {stats['processed']}",
        f"Capas adicionadas   : {stats['manifest_updated']}" + (' (dry-run)' if dry_run else ''),
        f"Títulos corrigidos  : {stats['title_updated']}" + (' (dry-run)' if dry_run else ''),
        f"Popularidade salva  : {stats['pop_updated']}" + (' (dry-run)' if dry_run else ''),
        f"Não encontrados     : {stats['not_found']}",
        '-' * 55,
        'FONTES:',
    ]
    for provider_name in enabled_providers:
        lines.append(f"  {provider_name:<16}: {stats['providers'].get(provider_name, 0)}")
    lines.extend([
        '-' * 55,
        'CSV:',
        f"  Linhas atualizadas: {stats['csv_updated']}",
        f"  Linhas criadas    : {stats['csv_created']}",
        '=' * 55,
    ])
    summary = '\n'.join(lines)
    print('\n' + summary)

    fname = f"cover2d_run_{now.strftime('%Y%m%d_%H%M%S')}.txt"
    try:
        with open(fname, 'w', encoding='utf-8') as f:
            f.write(summary + '\n')
        print(f"\nSumário gravado em: {fname}")
    except Exception:
        pass


def main():
    parser = argparse.ArgumentParser(
        description='Preenche cover2d via providers configuráveis, atualiza manifest e CSV'
    )
    parser.add_argument('--manifest', default=DEFAULT_MANIFEST,
                        help=f'Caminho do catalog_manifest_*.txt (Padrão: {DEFAULT_MANIFEST})')
    parser.add_argument('--csv', default=DEFAULT_CSV,
                        help=f'Caminho do info_from_hfsplay_*.csv (Padrão: {DEFAULT_CSV})')
    parser.add_argument('--limit', type=int, default=None,
                        help='Máximo de registros a processar')
    parser.add_argument('--dry-run', action='store_true',
                        help='Simula sem gravar arquivos')
    parser.add_argument('--reset', action='store_true',
                        help='Ignora progresso salvo e começa do zero')
    parser.add_argument('--igdb-client-id', default=DEFAULT_IGDB_CLIENT_ID)
    parser.add_argument('--igdb-client-secret', default=DEFAULT_IGDB_CLIENT_SECRET)
    parser.add_argument('--providers', default=DEFAULT_PROVIDER_ORDER,
                        help=f'Ordem dos providers separados por vírgula (Padrão: {DEFAULT_PROVIDER_ORDER})')
    parser.add_argument('--fix-titles', action='store_true',
                        help='Corrige títulos tipo código ROM via IGDB (inclusive entradas com capa)')
    parser.add_argument('--fix-popularity', action='store_true',
                        help='Preenche popularidade=0 via IGDB para entradas que já têm capa/título')
    args = parser.parse_args()

    # Validação mínima
    if not args.manifest or not os.path.exists(args.manifest):
        print(f"ERRO: Arquivo manifest não encontrado: {args.manifest}")
        return

    run(
        manifest_path=args.manifest,
        csv_path=args.csv,
        limit=args.limit,
        dry_run=args.dry_run,
        reset=args.reset,
        igdb_client_id=args.igdb_client_id,
        igdb_client_secret=args.igdb_client_secret,
        fix_titles=args.fix_titles,
        fix_popularity=args.fix_popularity,
        providers=args.providers,
    )


if __name__ == '__main__':
    main()
