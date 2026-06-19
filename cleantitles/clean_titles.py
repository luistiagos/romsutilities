"""
Cleans catalog_manifest.txt titles by removing region/revision/disc/language tags
in () and [] brackets, then sorts entries alphabetically within each system.

Also computes a 5th field `isRepresentative` (1 or 0) that marks, for every group
of entries sharing the same (system, cleaned-title), the one chosen as the visible
representative in the Lemuroid catalog. The Android app uses this flag verbatim,
so no runtime grouping logic is needed.

Representative selection:
    - Highest popularityIndex wins
    - Tiebreaker: lexicographically smallest filename

Input format (pipe-delimited, 4 fields):
    system/filename.ext|title|image_url|popularityIndex

Output format (pipe-delimited, 5 fields):
    system/filename.ext|cleaned_title|image_url|popularityIndex|isRepresentative
"""

import re
from collections import defaultdict

INPUT_FILE  = r"E:\fetchimagers\cleantitles\catalog_manifest.txt"
OUTPUT_FILE = r"E:\fetchimagers\cleantitles\catalog_manifest_clean.txt"


def clean_title(title: str) -> str:
    # Remove stray file extensions that leaked into some titles (e.g. "Game (Proto).a26")
    title = re.sub(r'\.\w{2,5}$', '', title)

    # Iteratively strip (...) and [...] blocks (handles consecutive groups)
    prev = None
    while prev != title:
        prev = title
        title = re.sub(r'\([^()]*\)', '', title)
        title = re.sub(r'\[[^\[\]]*\]', '', title)

    # Collapse multiple spaces
    title = re.sub(r'  +', ' ', title)

    # Remove dangling separators left at the end: " - ", " -", ": ", ":"
    title = re.sub(r'[\s\-:]+$', '', title)

    return title.strip()


def main() -> None:
    with open(INPUT_FILE, encoding='utf-8') as f:
        raw_lines = f.readlines()

    # Parsed entries grouped by system. Each entry is a tuple:
    #   (filename, cleaned_title, image, popularity_int, popularity_raw)
    # popularity_raw is preserved so we round-trip the original textual value
    # (avoids surprising changes for entries that had no popularity).
    systems: dict[str, list[tuple[str, str, str, int, str]]] = defaultdict(list)
    malformed: list[str] = []

    for raw in raw_lines:
        line = raw.rstrip('\n')
        if not line:
            continue

        parts = line.split('|')
        if len(parts) < 4:
            malformed.append(line)
            continue

        filename = parts[0]
        title = parts[1]
        image = parts[2]
        popularity_raw = '|'.join(parts[3:])

        try:
            popularity_int = int(popularity_raw.strip())
        except ValueError:
            popularity_int = 0

        system = filename.split('/')[0] if '/' in filename else ''

        # If the title field is empty, derive it from the filename stem.
        # This handles systems whose catalog was imported without title metadata
        # (e.g. sg1000, pokemini, msx2): stripping region/revision tags from the
        # filename produces the same canonical title as a hand-curated one would.
        if not title.strip():
            stem = filename.split('/')[-1]           # drop "system/" prefix
            stem = re.sub(r'\.\w{2,10}$', '', stem)  # drop file extension
            title = stem

        cleaned = clean_title(title)

        systems[system].append((filename, cleaned, image, popularity_int, popularity_raw))

    # Compute the representative of each (system, cleaned_title) group.
    # Rule: highest popularityIndex wins; tiebreak by lexicographically smallest filename.
    representative_filename: dict[tuple[str, str], str] = {}
    for system, entries in systems.items():
        by_title: dict[str, list[tuple[str, str, str, int, str]]] = defaultdict(list)
        for entry in entries:
            by_title[entry[1]].append(entry)
        for title, variants in by_title.items():
            # Sort by (-popularity, filename) — first element is the winner.
            chosen = sorted(variants, key=lambda e: (-e[3], e[0]))[0]
            representative_filename[(system, title)] = chosen[0]

    total = 0
    with open(OUTPUT_FILE, 'w', encoding='utf-8') as f:
        # Emit malformed lines untouched at the top so they survive round-tripping.
        for line in malformed:
            f.write(line + '\n')
            total += 1

        for system in sorted(systems.keys()):
            # Sort entries alphabetically by cleaned title for human readability.
            entries = sorted(systems[system], key=lambda e: e[1].lower())
            for filename, cleaned, image, _popularity_int, popularity_raw in entries:
                is_rep = 1 if representative_filename.get((system, cleaned)) == filename else 0
                f.write(f"{filename}|{cleaned}|{image}|{popularity_raw}|{is_rep}\n")
                total += 1

    rep_count = sum(1 for _ in representative_filename)
    print(f"Done. {total} entries written to {OUTPUT_FILE} ({rep_count} representatives).")


if __name__ == '__main__':
    main()
