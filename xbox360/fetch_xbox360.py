"""
fetch_xbox360.py
================
Processa o xbox360.html, deduplica jogos por nome limpo,
busca metadados/capas no IGDB, Libretro (Xbox 360) e HFSPlay (filtrado para xbox 360),
salva info_xbox360.csv e gera catalog_xbox360.html moderno.
"""

import os, re, csv, sys, time, json, requests, concurrent.futures
from datetime import datetime
from threading import Lock
from dotenv import load_dotenv
from urllib.parse import quote

sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

load_dotenv(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), '.env'))

# Importa módulo HFSPlay do projeto
try:
    import build_info_csv_from_missing_media_hfsplay as hfs
    HAS_HFS = True
except ImportError:
    HAS_HFS = False

# Paths
BASE_DIR    = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HTML_SRC    = os.path.join(BASE_DIR, 'xbox360.html')
OUTPUT_DIR  = os.path.dirname(os.path.abspath(__file__))
CSV_OUT     = os.path.join(OUTPUT_DIR, 'info_xbox360.csv')
HTML_OUT    = os.path.join(OUTPUT_DIR, 'catalog_xbox360.html')

# IGDB
IGDB_ID     = os.environ.get('IGDB_CLIENT_ID',     'o5a9ol295axc9x3ypipr4h7smioeo5')
IGDB_SECRET = os.environ.get('IGDB_CLIENT_SECRET', 'uxq4nt4q89d973frzfl3lo6nhczmj7')
XBOX360_PID = 12   # platform id Xbox 360 no IGDB

# Libretro Xbox 360 repo
LIBRETRO_BASE = "https://raw.githubusercontent.com/libretro-thumbnails/Microsoft_-_Xbox_360/master/Named_Boxarts"

CSV_FIELDS = ['mnemonico','path','name','publisher','developer','description',
              'releasedate','genre','players','cover_url','popularity']

# ─── HTTP Session ────────────────────────────────────────────────────────────
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

def _session():
    s = requests.Session()
    r = Retry(total=3, backoff_factor=0.5, status_forcelist=[429,500,502,503,504])
    s.mount('http://', HTTPAdapter(max_retries=r))
    s.mount('https://', HTTPAdapter(max_retries=r))
    return s

HTTP = _session()

# ─── Nome helpers ─────────────────────────────────────────────────────────────
def clean_name(filename, aggressive=False):
    name = filename or ''
    name = re.sub(r'\.[a-zA-Z0-9]{2,5}$', '', name)  # remove extensão
    while '(' in name:
        name = re.sub(r'\([^)]*\)', '', name)
    while '[' in name:
        name = re.sub(r'\[[^\]]*\]', '', name)
    if aggressive:
        name = re.sub(r"[:\-\'\.!\&]", ' ', name)
        name = re.sub(r'\s+\d+$', '', name)
        name = re.sub(r'^the\s+', '', name, flags=re.IGNORECASE)
    return re.sub(r'\s+', ' ', name).strip().strip('-_ ')

def name_key(raw):
    """Chave de deduplicação: nome limpo em lowercase."""
    return clean_name(raw).lower()

def name_variations(name):
    vs = [name]
    ar = {' 1':' I',' 2':' II',' 3':' III',' 4':' IV',' 5':' V'}
    for a, r in ar.items():
        if a in name: vs.append(name.replace(a, r))
    for r, a in {v:k for k,v in ar.items()}.items():
        if r in name: vs.append(name.replace(r, a))
    for o, n in [(' and ',' & '),(' & ',' and ')]:
        if o.lower() in name.lower():
            vs.append(re.sub(re.escape(o), n, name, flags=re.IGNORECASE))
    return list(dict.fromkeys(vs))

# ─── IGDB ─────────────────────────────────────────────────────────────────────
_TOKEN = {'access_token': None, 'expires_at': 0}

def igdb_token():
    global _TOKEN
    if _TOKEN['access_token'] and time.time() < _TOKEN['expires_at'] - 60:
        return _TOKEN['access_token']
    try:
        r = HTTP.post('https://id.twitch.tv/oauth2/token', timeout=15,
                      params={'client_id': IGDB_ID, 'client_secret': IGDB_SECRET,
                              'grant_type': 'client_credentials'})
        r.raise_for_status()
        d = r.json()
        _TOKEN['access_token'] = d['access_token']
        _TOKEN['expires_at']   = time.time() + d.get('expires_in', 3600)
        return _TOKEN['access_token']
    except Exception as e:
        print(f"[IGDB] Auth error: {e}")
        return None

def fetch_igdb(raw_title):
    token = igdb_token()
    if not token: return None
    headers = {'Client-ID': IGDB_ID, 'Authorization': f'Bearer {token}', 'Accept': 'application/json'}
    base   = clean_name(raw_title)
    tries  = [base] + name_variations(base)
    agg    = clean_name(raw_title, aggressive=True)
    if agg not in tries: tries.append(agg)

    for variant in tries:
        if not variant: continue
        try:
            q = (f'fields id,name,cover,first_release_date,genres.name,popularity,'
                 f'involved_companies.company.name,involved_companies.developer,summary,platforms;'
                 f' search "{variant.replace(chr(34),"")}"; where platforms = ({XBOX360_PID}); limit 1;')
            r = HTTP.post('https://api.igdb.com/v4/games', headers=headers, data=q, timeout=15)
            if not r.ok or not r.json(): continue
            g = r.json()[0]
            # Validate platform
            if g.get('platforms') and XBOX360_PID not in g['platforms']:
                continue

            cover_url = None
            if g.get('cover'):
                cr = HTTP.post('https://api.igdb.com/v4/covers', headers=headers,
                               data=f'fields image_id; where id = {g["cover"]};', timeout=15)
                if cr.ok and cr.json():
                    cover_url = f'https://images.igdb.com/igdb/image/upload/t_cover_big/{cr.json()[0]["image_id"]}.jpg'

            pub, dev = '', ''
            for ic in g.get('involved_companies', []):
                if not isinstance(ic, dict): continue
                cname = ic.get('company', {}).get('name', '') if isinstance(ic.get('company'), dict) else ''
                if ic.get('developer') and not dev: dev = cname
                elif not ic.get('developer') and not pub: pub = cname

            releasedate = ''
            if g.get('first_release_date'):
                releasedate = datetime.utcfromtimestamp(g['first_release_date']).strftime('%Y-%m-%d')

            return {
                'cover_url':   cover_url,
                'name':        g.get('name',''),
                'publisher':   pub,
                'developer':   dev,
                'description': g.get('summary',''),
                'releasedate': releasedate,
                'genre':       ', '.join(x['name'] for x in g.get('genres',[]) if isinstance(x,dict)),
                'popularity':  g.get('popularity', 0.0),
            }
        except Exception:
            continue
    return None

# ─── Libretro (Xbox 360 somente) ──────────────────────────────────────────────
def fetch_libretro(raw_title):
    base   = clean_name(raw_title)
    tries  = name_variations(base) + [clean_name(raw_title, aggressive=True)]
    for var in tries:
        if not var: continue
        for ext in ('.png', '.jpg'):
            url = f"{LIBRETRO_BASE}/{quote(var)}{ext}"
            try:
                if HTTP.head(url, timeout=5).status_code == 200:
                    return url
            except Exception:
                pass
    return None

# ─── HFSPlay (filtrado Xbox 360) ─────────────────────────────────────────────
HFS_AUTH = None

def get_hfs_auth():
    global HFS_AUTH
    if HFS_AUTH is None and HAS_HFS:
        try: HFS_AUTH = hfs.load_hfsplay_auth()
        except Exception: pass
    return HFS_AUTH

def fetch_hfsplay(raw_title):
    if not HAS_HFS: return None
    auth = get_hfs_auth()
    if not auth: return None
    try:
        query = hfs.clean_rom_name(raw_title) if hasattr(hfs, 'clean_rom_name') else clean_name(raw_title)
        # IMPORTANTE: passa 'xbox 360' como sistema para filtrar plataforma
        target = 'xbox 360'
        game_data = None
        try:
            game_data = hfs.fetch_hfsplay_game(HTTP, auth, query, target)
        except Exception: pass
        if not game_data:
            try:
                game_data = hfs.fetch_hfsplay_game_by_title(HTTP, auth, query, target)
            except Exception: pass
        if not game_data:
            return None

        medias    = hfs.media_map_from_hfs(game_data) if hasattr(hfs, 'media_map_from_hfs') else {}
        cover_url = (medias.get('cover2d_url') or medias.get('image_url')
                     or medias.get('cover2d') or medias.get('cover3d_url') or '')

        # Valida plataforma: sys_field pode ser dict {"name_en": "Xbox 360"} ou string
        if isinstance(game_data, dict):
            sys_field = game_data.get('system') or game_data.get('platform') or game_data.get('console') or {}
            if isinstance(sys_field, dict):
                sys_name = str(sys_field.get('name') or sys_field.get('name_en') or sys_field.get('name_fr') or '').lower()
            else:
                sys_name = str(sys_field).lower()
            # Se a plataforma não contiver 'xbox' nem '360', descarta o jogo inteiro rigidamente
            if 'xbox' not in sys_name and '360' not in sys_name:
                return None

        return {
            'cover_url':   cover_url,
            'name':        (game_data.get('title') or '') if isinstance(game_data, dict) else '',
            'publisher':   game_data.get('publisher','') if isinstance(game_data, dict) else '',
            'developer':   game_data.get('developer','') if isinstance(game_data, dict) else '',
            'description': game_data.get('description','') if isinstance(game_data, dict) else '',
            'releasedate': game_data.get('releasedate','') if isinstance(game_data, dict) else '',
            'genre':       game_data.get('genre','') if isinstance(game_data, dict) else '',
        }
    except Exception as e:
        print(f"  [HFSPlay] Error: {e}")
        return None

# ─── Parse HTML ───────────────────────────────────────────────────────────────
def extract_games(path):
    with open(path, 'r', encoding='utf-8') as f:
        content = f.read()
    # Pega conteúdo de cada <td>
    raw = re.findall(r'<td[^>]*>([^<]+)</td>', content, re.IGNORECASE)
    games = []
    for item in raw:
        item = item.strip()
        if item and 'Game Title' not in item and 'Nome' not in item:
            games.append(item)
    return games

def deduplicate(games):
    """Retorna lista deduplicada: um representante por nome limpo.
    Prefere versão USA > Europe > outras."""
    groups = {}  # key → list of raw titles
    for g in games:
        k = name_key(g)
        if k not in groups:
            groups[k] = []
        groups[k].append(g)

    result = []
    for k, variants in groups.items():
        # Prefere USA, depois Europe, depois o primeiro
        chosen = next((v for v in variants if '(USA)' in v or 'USA,' in v), None)
        if not chosen:
            chosen = next((v for v in variants if 'Europe' in v), None)
        if not chosen:
            chosen = variants[0]
        result.append(chosen)
    return result

# ─── Processar jogo ───────────────────────────────────────────────────────────
def process_game(raw_title):
    row = {f: '' for f in CSV_FIELDS}
    row['mnemonico'] = 'xbox360'
    row['path']      = raw_title

    igdb_data = fetch_igdb(raw_title)
    cover_url = None

    if igdb_data:
        row.update({k: igdb_data.get(k,'') for k in
                    ['name','publisher','developer','description','releasedate','genre']})
        row['popularity'] = igdb_data.get('popularity', 0.0)
        cover_url = igdb_data.get('cover_url')

    if not cover_url:
        cover_url = fetch_libretro(raw_title)

    if not cover_url or not igdb_data:
        hfs_data = fetch_hfsplay(raw_title)
        if hfs_data:
            if not cover_url and hfs_data.get('cover_url'):
                cover_url = hfs_data['cover_url']
            if not igdb_data:
                for k in ['name','publisher','developer','description','releasedate','genre']:
                    if hfs_data.get(k) and not row.get(k):
                        row[k] = hfs_data[k]

    # Nome de exibição: usa nome limpo se APIs não retornaram nada
    if not row['name']:
        row['name'] = clean_name(raw_title)

    row['cover_url'] = cover_url or ''
    return row

# ─── Gera HTML ────────────────────────────────────────────────────────────────
def build_html(games_data, out_path):
    sorted_games = sorted(games_data, key=lambda x: (
        0 if x['cover_url'] else 1,
        -float(x.get('popularity') or 0.0)
    ))

    cards = []
    for g in sorted_games:
        cover = g['cover_url'] if g['cover_url'] else ''
        name  = (g['name'] or g['path']).replace('"', '&quot;').replace('<','&lt;')
        desc  = g.get('description','')
        desc  = (desc[:150] + '…') if len(desc) > 150 else desc
        desc  = desc.replace('<','&lt;').replace('>','&gt;')
        genre = g.get('genre','')
        year  = g.get('releasedate','')[:4] if g.get('releasedate') else ''
        has_cover = 'has-cover' if cover else 'no-cover'

        img_tag = (f'<img src="{cover}" alt="{name}" loading="lazy">'
                   if cover else
                   f'<div class="no-img"><span>XBOX 360</span></div>')

        cards.append(f'''
        <div class="card {has_cover}">
            <div class="card-img">{img_tag}</div>
            <div class="card-info">
                <p class="card-title">{name}</p>
                <p class="card-meta">{genre}{" · " + year if year else ""}</p>
            </div>
            <div class="card-hover">
                <p class="hover-title">{name}</p>
                {f'<p class="hover-desc">{desc}</p>' if desc else ''}
            </div>
        </div>''')

    cards_html = '\n'.join(cards)
    total      = len(sorted_games)
    with_cover = sum(1 for g in sorted_games if g['cover_url'])

    html = f'''<!DOCTYPE html>
<html lang="pt-BR">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Xbox 360 — Catálogo Premium</title>
    <meta name="description" content="Catálogo completo de jogos Xbox 360 com capas e metadados.">
    <link rel="preconnect" href="https://fonts.googleapis.com">
    <link href="https://fonts.googleapis.com/css2?family=Inter:wght@300;400;600;700;900&display=swap" rel="stylesheet">
    <style>
        :root {{
            --green:       #107C10;
            --green-lite:  #52b043;
            --green-glow:  rgba(16,124,16,0.35);
            --bg:          #0d0d0d;
            --surface:     #181818;
            --border:      rgba(255,255,255,0.07);
            --text:        #f0f0f0;
            --muted:       #888;
        }}
        *{{ margin:0; padding:0; box-sizing:border-box; }}
        html{{ scroll-behavior:smooth; }}
        body{{
            font-family:'Inter',sans-serif;
            background:var(--bg);
            color:var(--text);
            min-height:100vh;
        }}

        /* ── Header ── */
        header{{
            position:sticky; top:0; z-index:100;
            background:linear-gradient(135deg, #0a3d0a 0%, #072007 100%);
            border-bottom:1px solid var(--green);
            box-shadow:0 4px 30px rgba(0,0,0,.6);
            padding:0 2rem;
            display:flex; align-items:center; justify-content:space-between;
            height:70px;
        }}
        .header-logo{{
            display:flex; align-items:center; gap:.75rem;
        }}
        .xbox-circle{{
            width:36px; height:36px; border-radius:50%;
            background:var(--green);
            display:flex; align-items:center; justify-content:center;
            font-size:1.1rem; font-weight:900; color:#fff;
            box-shadow:0 0 12px var(--green-glow);
        }}
        header h1{{
            font-size:1.3rem; font-weight:700;
            letter-spacing:1.5px; text-transform:uppercase;
            background:linear-gradient(90deg,#fff,var(--green-lite));
            -webkit-background-clip:text; -webkit-text-fill-color:transparent;
        }}
        .header-stats{{
            font-size:.8rem; color:var(--muted);
        }}
        .header-stats span{{ color:var(--green-lite); font-weight:600; }}

        /* ── Search ── */
        .search-bar{{
            padding:1.5rem 2rem .5rem;
            display:flex; justify-content:center;
        }}
        #search{{
            width:min(600px,100%);
            background:var(--surface);
            border:1px solid var(--border);
            border-radius:50px;
            padding:.7rem 1.4rem;
            color:var(--text);
            font-size:.95rem;
            outline:none;
            transition:border-color .2s;
        }}
        #search:focus{{ border-color:var(--green); }}

        /* ── Grid ── */
        .grid{{
            display:grid;
            grid-template-columns:repeat(auto-fill,minmax(180px,1fr));
            gap:1.2rem;
            padding:1.5rem 2rem 3rem;
            max-width:1600px;
            margin:0 auto;
        }}

        /* ── Card ── */
        .card{{
            position:relative;
            background:var(--surface);
            border-radius:10px;
            overflow:hidden;
            border:1px solid var(--border);
            cursor:pointer;
            transition:transform .25s ease, box-shadow .25s ease, border-color .25s ease;
            display:flex; flex-direction:column;
        }}
        .card:hover{{
            transform:translateY(-8px) scale(1.02);
            box-shadow:0 12px 36px rgba(16,124,16,.4);
            border-color:var(--green);
        }}
        .card-img{{
            width:100%;
            aspect-ratio:3/4;
            overflow:hidden;
            background:#111;
            flex-shrink:0;
        }}
        .card-img img{{
            width:100%; height:100%;
            object-fit:cover;
            display:block;
            transition:transform .4s ease;
        }}
        .card:hover .card-img img{{ transform:scale(1.08); }}
        .no-img{{
            width:100%; height:100%;
            display:flex; align-items:center; justify-content:center;
            background:linear-gradient(135deg,#0a2a0a,#1a1a1a);
        }}
        .no-img span{{
            font-size:.9rem; font-weight:700; color:var(--green-lite);
            letter-spacing:2px; opacity:.6;
        }}

        /* ── Card info (sempre visível) ── */
        .card-info{{
            padding:.55rem .7rem;
            flex:1;
        }}
        .card-title{{
            font-size:.78rem;
            font-weight:600;
            line-height:1.3;
            color:var(--text);
            /* Permite até 2 linhas antes de truncar */
            display:-webkit-box;
            -webkit-line-clamp:2;
            -webkit-box-orient:vertical;
            overflow:hidden;
        }}
        .card-meta{{
            font-size:.68rem;
            color:var(--green-lite);
            margin-top:.2rem;
            white-space:nowrap;
            overflow:hidden;
            text-overflow:ellipsis;
        }}

        /* ── Hover overlay (só a imagem) ── */
        .card-hover{{
            position:absolute;
            top:0; left:0;
            width:100%;
            /* só cobre a área da imagem */
            aspect-ratio:3/4;
            background:rgba(5,30,5,.88);
            backdrop-filter:blur(4px);
            display:flex; flex-direction:column;
            align-items:center; justify-content:center;
            padding:1rem;
            opacity:0;
            transition:opacity .25s ease;
            pointer-events:none;
        }}
        .card:hover .card-hover{{ opacity:1; }}
        .hover-title{{
            font-size:.85rem;
            font-weight:700;
            color:#fff;
            text-align:center;
            margin-bottom:.5rem;
            line-height:1.3;
        }}
        .hover-desc{{
            font-size:.72rem;
            color:#ccc;
            text-align:center;
            line-height:1.4;
        }}

        /* No cover badge */
        .no-cover .card-img::after{{
            content:'Sem capa';
            position:absolute; top:8px; right:8px;
            background:rgba(0,0,0,.7);
            color:var(--muted);
            font-size:.6rem; padding:2px 6px;
            border-radius:4px;
        }}

        /* ── Scrollbar ── */
        ::-webkit-scrollbar{{ width:8px; }}
        ::-webkit-scrollbar-track{{ background:var(--bg); }}
        ::-webkit-scrollbar-thumb{{ background:var(--green); border-radius:4px; }}

        /* ── Hidden ── */
        .card.hidden{{ display:none; }}
    </style>
</head>
<body>
    <header>
        <div class="header-logo">
            <div class="xbox-circle">X</div>
            <h1>Xbox 360 Catalog</h1>
        </div>
        <div class="header-stats">
            <span>{with_cover}</span> com capa &nbsp;|&nbsp; <span>{total}</span> jogos únicos
        </div>
    </header>

    <div class="search-bar">
        <input id="search" type="search" placeholder="Pesquisar jogo..." autocomplete="off">
    </div>

    <div class="grid" id="grid">
{cards_html}
    </div>

    <script>
        const input = document.getElementById('search');
        const cards = document.querySelectorAll('.card');
        input.addEventListener('input', () => {{
            const q = input.value.toLowerCase();
            cards.forEach(c => {{
                const title = c.querySelector('.card-title').textContent.toLowerCase();
                c.classList.toggle('hidden', q && !title.includes(q));
            }});
        }});
    </script>
</body>
</html>'''

    with open(out_path, 'w', encoding='utf-8') as f:
        f.write(html)
    print(f"\n[HTML] Gerado: {out_path}")

# ─── Main ─────────────────────────────────────────────────────────────────────
def main():
    os.makedirs(OUTPUT_DIR, exist_ok=True)

    # Extrai e deduplica jogos
    all_games = extract_games(HTML_SRC)
    unique    = deduplicate(all_games)
    print(f"Total extraídos: {len(all_games)} → Únicos após deduplicação: {len(unique)}")

    # Carrega CSV existente
    existing, done_paths = [], set()
    if os.path.exists(CSV_OUT):
        with open(CSV_OUT, encoding='utf-8') as f:
            for row in csv.DictReader(f):
                existing.append(row)
                done_paths.add(row['path'])
        print(f"CSV existente: {len(existing)} registros")

    to_process = [g for g in unique if g not in done_paths]
    print(f"Jogos a processar: {len(to_process)}")

    new_rows = []
    lock     = Lock()
    count    = 0

    try:
        with concurrent.futures.ThreadPoolExecutor(max_workers=8) as ex:
            futures = {ex.submit(process_game, g): g for g in to_process}
            for fut in concurrent.futures.as_completed(futures):
                game = futures[fut]
                try:
                    row = fut.result()
                    with lock:
                        new_rows.append(row)
                        count += 1
                        src = "[IMG]" if row['cover_url'] else "[ - ]"
                        print(f"{src} [{count}/{len(to_process)}] {row['name'] or game}")
                        if count % 100 == 0:
                            _save_csv(existing + new_rows)
                except Exception as e:
                    print(f"  ERR {game}: {e}")
    except KeyboardInterrupt:
        print("\nInterrompido — salvando progresso...")
    finally:
        all_data = existing + new_rows
        if new_rows:
            _save_csv(all_data)
            print(f"\n[CSV] Salvo: {len(all_data)} registros → {CSV_OUT}")
        if all_data:
            build_html(all_data, HTML_OUT)

def _save_csv(rows):
    with open(CSV_OUT, 'w', encoding='utf-8', newline='') as f:
        w = csv.DictWriter(f, fieldnames=CSV_FIELDS)
        w.writeheader()
        for r in rows:
            w.writerow({k: r.get(k,'') for k in CSV_FIELDS})

if __name__ == '__main__':
    main()
