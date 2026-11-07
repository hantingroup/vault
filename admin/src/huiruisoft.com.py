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
import posixpath
import re
import sys
from collections import deque
from pathlib import Path
from typing import Dict, List, Optional, Tuple

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from lib.htmltext import text as _text
from lib.source import ParsedSource

BASE = 'https://www.huiruisoft.com/district/'

TABLE_RE = re.compile(r'<table[^>]*>(.*?)</table>', re.S)
ROW_RE = re.compile(r'<tr[^>]*>(.*?)</tr>', re.S)
CELL_RE = re.compile(r'<t[dh][^>]*>(.*?)</t[dh]>', re.S)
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

class Huiruisoft(ParsedSource):
    """Fetch one page and cache its rows and child links."""

    name = 'huiruisoft.com'

    def fetch(self, page: str) -> str:
        return self.get(f'{BASE}{page}.html')

    def parse(self, page: str, html: str) -> dict:
        rows = parse_with_links(html)
        return {'page': page,
                'rows': [row for row, _ in rows],
                'links': [child_page(page, href) for _, href in rows if href]}


SOURCE = Huiruisoft()
# page -> cached entry, last line wins
PAGES: Dict[str, dict] = SOURCE.entries
CACHE_PATH = SOURCE.cache.path


def load_cache() -> None:
    """Load parsed pages, skipping malformed lines."""
    SOURCE.load()


def fetch(page: str, refresh: bool = False) -> str:
    """Download one page's HTML.

    Kept for build/taiwan_hongkong.py's --refresh-order, which parses a handful
    of pages; the crawl uses the parsed cache instead. `refresh` is accepted
    for compatibility and has no effect (nothing HTML is cached).
    """
    return SOURCE.fetch(page)


def page_entry(page: str, refresh: bool = False, offline: bool = False) -> dict:
    """Return the cached entry for page, fetching and recording it when needed."""
    SOURCE.refresh = refresh
    return SOURCE.entry(page, offline)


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
