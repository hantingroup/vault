"""Fetch and parse huiruisoft district pages (https://www.huiruisoft.com/district/).

The site has one table per administrative level: 110000.html lists Beijing's
children, 11/110101.html lists Dongcheng's, 710000.html lists Taiwan's.
Columns: 区划代码, 中文名称, 电话区号, 邮政编码, 面积(km²), 政府驻地.
The national summary page 2022.html is a two-column table (行政区划代码,
行政区划名称) covering county level and above, including Taiwan, Hong Kong and
Macau. Both kinds are recognized by their headers rather than by page name.

This module only fetches pages and splits rows into dicts; alignment to the
repository format (Taiwan/Hong Kong code values and ordering) is in
build/taiwan_hongkong.py.

Cache: parsed pages live in admin/.cache/huiruisoft.com/pages.jsonl, one JSON
object per line:

    {"page": "11/110101", "ok": true, "rows": [...], "links": [...]}
    {"page": "...", "ok": false, "error": "..."}

`rows` is the page's table as {header: value} dicts, `links` are the child page
paths still to visit. HTML is not kept. A page fetched successfully is never
fetched again (unless --refresh); a failed one stays recorded until a later run
succeeds, so a long crawl can resume without losing what it already read.

    cd admin
    python src/huiruisoft.com.py                        # 2022 national summary, county level and above
    python src/huiruisoft.com.py 710000                 # Taiwan province
    python src/huiruisoft.com.py 110000 -o beijing.csv  # Beijing's districts
    python src/huiruisoft.com.py 71/710100              # children of Taipei
    python src/huiruisoft.com.py 110000 -r              # Beijing and everything below it
    python src/huiruisoft.com.py -r -o all.csv          # the whole country, every level (~40k pages)
    python src/huiruisoft.com.py -r --cached            # rebuild from the cache without network
    python src/huiruisoft.com.py 710000 --refresh       # refetch instead of using the cache

Without --recursive the page's own table is written with its own headers. With
--recursive the linked child pages are followed to the bottom (village and
community pages have no child links), and rows from every level are merged by
code into one table with the district page's columns.
"""

import argparse
import csv
import json
import posixpath
import re
import sys
import time
import unicodedata
import urllib.request
from collections import deque
from html import unescape
from pathlib import Path
from typing import Dict, List, Optional, Tuple

SRC_DIR = Path(__file__).resolve().parent       # src
ADMIN_DIR = SRC_DIR.parent                      # admin
CACHE_DIR = ADMIN_DIR / '.cache' / 'huiruisoft.com'
CACHE_PATH = CACHE_DIR / 'pages.jsonl'
BASE = 'https://www.huiruisoft.com/district/'
HEADERS = {'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64)'}

TABLE_RE = re.compile(r'<table[^>]*>(.*?)</table>', re.S)
ROW_RE = re.compile(r'<tr[^>]*>(.*?)</tr>', re.S)
CELL_RE = re.compile(r'<t[dh][^>]*>(.*?)</t[dh]>', re.S)
TAG_RE = re.compile(r'<[^>]+>')
HREF_RE = re.compile(r'href="([^"]+)"')
# Child pages are relative numeric paths (110000.html, 11/110101.html); the
# summary page also links a download (/data/...) and the layout links out
CHILD_RE = re.compile(r'[0-9/]+\.html')

# The two page kinds use different headers: 区划代码/中文名称 on district pages,
# 行政区划代码/行政区划名称 on the national summary
CODE_FIELDS = ('区划代码', '行政区划代码')
NAME_FIELDS = ('中文名称', '行政区划名称')

# Rows from the national summary page use these headers for the same columns
ALIASES = {'行政区划代码': '区划代码', '行政区划名称': '中文名称'}
FIELDS = ['区划代码', '中文名称', '电话区号', '邮政编码', '面积(km²)', '政府驻地']

# page -> cached entry, last line wins
PAGES: Dict[str, dict] = {}


def load_cache() -> None:
    """Load parsed pages, skipping malformed lines."""
    if not CACHE_PATH.exists():
        return
    skipped = 0
    with open(CACHE_PATH, encoding='utf-8') as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                entry = json.loads(line)
                PAGES[entry['page']] = entry
            except (ValueError, KeyError, TypeError):
                skipped += 1
    message = f'Cache: {len(PAGES)} page(s)'
    if skipped:
        message += f', {skipped} malformed line(s) skipped'
    print(message, file=sys.stderr)


def save_entry(entry: dict) -> None:
    """Append one entry; the loader keeps the last line per page."""
    CACHE_PATH.parent.mkdir(parents=True, exist_ok=True)
    with open(CACHE_PATH, 'a', encoding='utf-8') as f:
        f.write(json.dumps(entry, ensure_ascii=False) + '\n')


def _download(page: str) -> str:
    url = f'{BASE}{page}.html'
    print(f'Fetching {url}', file=sys.stderr)
    request = urllib.request.Request(url, headers=HEADERS)
    with urllib.request.urlopen(request, timeout=30) as response:
        return response.read().decode('utf-8')


def fetch(page: str, refresh: bool = False) -> str:
    """Download one page's HTML.

    Kept for build/taiwan_hongkong.py's --refresh-order, which parses a handful
    of pages; the crawl uses the parsed cache instead. `refresh` is accepted
    for compatibility and has no effect (nothing HTML is cached).
    """
    return _download(page)


def page_entry(page: str, refresh: bool = False, offline: bool = False) -> dict:
    """Return the cached entry for page, fetching and recording it when needed."""
    entry = PAGES.get(page)
    if entry and entry.get('ok') and not refresh:
        return entry
    if offline:
        return entry or {'page': page, 'ok': False, 'error': 'not cached'}
    entry = None
    error: Optional[Exception] = None
    # A long crawl hits transient timeouts; retry briefly before recording a failure
    for attempt in range(3):
        try:
            rows = parse_with_links(_download(page))
            entry = {
                'page': page,
                'ok': True,
                'rows': [row for row, _ in rows],
                'links': [child_page(page, href) for _, href in rows if href],
            }
            break
        except Exception as exc:
            error = exc
            if attempt < 2:
                time.sleep(1 + attempt)
    if entry is None:
        entry = {'page': page, 'ok': False, 'error': f'{type(error).__name__}: {error}'}
    PAGES[page] = entry
    save_entry(entry)
    return entry


def parse(html: str) -> List[Dict[str, str]]:
    """Turn the page's code+name table into [{header: value}], keeping page order.

    A page may contain several tables (summary, map); the district table is the
    one whose header row starts with a code column and a name column.
    """
    header, rows = _code_table(html)
    return [dict(zip(header, cells)) for cells, _ in rows
            if cells and cells[0].isdigit()]


def parse_with_links(html: str) -> List[Tuple[Dict[str, str], Optional[str]]]:
    """parse(), plus each row's child-page href (None when the row has none).

    The href is relative to the page it was found on; child_page() resolves it.
    """
    header, rows = _code_table(html)
    return [(dict(zip(header, cells)),
             next((h for h in hrefs if CHILD_RE.fullmatch(h)), None))
            for cells, hrefs in rows if cells and cells[0].isdigit()]


def child_page(page: str, href: str) -> str:
    """Resolve a row's href against its page: '110000' + '11/110101.html' -> '11/110101'."""
    return posixpath.normpath(posixpath.join(posixpath.dirname(page), href[:-len('.html')]))


def _code_table(html: str):
    """(header cells, [(data cells, hrefs)]) for the page's code+name table."""
    for table in TABLE_RE.findall(html):
        rows = []
        for tr in ROW_RE.findall(table):
            rows.append(([_text(cell) for cell in CELL_RE.findall(tr)],
                         HREF_RE.findall(tr)))
        for i, (cells, _) in enumerate(rows):
            if len(cells) >= 2 and cells[0] in CODE_FIELDS and cells[1] in NAME_FIELDS:
                return cells, rows[i + 1:]
    return [], []


def _text(fragment: str) -> str:
    """Strip tags and entities and apply NFC normalization."""
    return unicodedata.normalize('NFC', unescape(TAG_RE.sub('', fragment))).strip()


def walk(page: str, refresh: bool, offline: bool) -> Tuple[List[Dict[str, str]], int, int]:
    """Collect the page's rows and those of every linked page below it.

    Rows are merged by code: levels reached both from a summary page and from
    their own page keep the fields either one supplies. Pages that are already
    cached are not fetched again; a page that fails stays in the cache as
    ok=false and is retried on the next run. With offline, missing pages are
    skipped and never written, so a cache-only rebuild leaves no false failures.

    Returns (rows, failed, skipped).
    """
    merged: Dict[str, Dict[str, str]] = {}
    seen = set()
    queue = deque([page])
    failed = skipped = 0
    while queue:
        current = queue.popleft()
        if current in seen:
            continue
        seen.add(current)
        entry = page_entry(current, refresh, offline)
        if not entry.get('ok'):
            if offline and entry.get('error') == 'not cached':
                skipped += 1
            else:
                failed += 1
                print(f'{current}: {entry.get("error")}', file=sys.stderr)
            continue
        print(f'{current}: {len(entry["rows"])} rows', file=sys.stderr)
        for row in entry['rows']:
            row = {ALIASES.get(key, key): value for key, value in row.items()}
            code = row.get('区划代码', '')
            target = merged.setdefault(code, {})
            for key, value in row.items():
                if value:
                    target[key] = value
        for link in entry['links']:
            if link not in seen:
                queue.append(link)
    print(f'{len(merged)} division(s), {failed} failed page(s), '
          f'{skipped} not fetched', file=sys.stderr)
    return [merged[code] for code in sorted(merged)], failed, skipped


def write_csv(path: Optional[Path], fields: List[str], rows: List[Dict[str, str]]) -> None:
    """Write the rows to path, or to stdout when path is None."""
    if path:
        with open(path, 'w', newline='', encoding='utf-8') as f:
            writer = csv.DictWriter(f, fieldnames=fields, lineterminator='\n')
            writer.writeheader()
            writer.writerows(rows)
        print(f'{len(rows)} rows -> {path}', file=sys.stderr)
    else:
        sys.stdout.reconfigure(encoding='utf-8')
        writer = csv.DictWriter(sys.stdout, fieldnames=fields, lineterminator='\n')
        writer.writeheader()
        writer.writerows(rows)


def main(argv: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser(description='Fetch huiruisoft district pages')
    ap.add_argument('page', nargs='?', default='2022',
                    help='page path on the site, e.g. 2022 (default), 710000 or 71/710100')
    ap.add_argument('-r', '--recursive', action='store_true',
                    help='follow the linked child pages and merge every level by code')
    ap.add_argument('-o', '--output', type=Path, help='write CSV here; defaults to stdout')
    ap.add_argument('--refresh', action='store_true', help='refetch pages instead of using the cache')
    ap.add_argument('--cached', action='store_true',
                    help='use only the cache; never download a missing page')
    args = ap.parse_args(argv)

    load_cache()
    failed = 0
    if args.recursive:
        rows, failed, _ = walk(args.page, args.refresh, args.cached)
        fields = FIELDS
    else:
        entry = page_entry(args.page, args.refresh, args.cached)
        if not entry.get('ok'):
            print(f'{args.page}: {entry.get("error")}', file=sys.stderr)
            return 1
        rows = entry['rows']
        fields = list(rows[0]) if rows else []
    if not rows:
        print('No divisions parsed from the page; check the page path or the page layout.',
              file=sys.stderr)
        return 1
    write_csv(args.output, fields, rows)
    return 1 if failed else 0


if __name__ == '__main__':
    sys.exit(main())
