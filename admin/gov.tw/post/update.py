"""Fetch Chunghwa Post's administrative-area postal reference files.

The download area (下載專區) publishes two first-hand reference files that
describe every township/city district:

    8.1  3碼郵遞區號與行政區中心點經緯度對照表 (XML)
         one record per 鄉鎮市區: full name, 3-digit postal code, centroid
    6.4  村里文字巷中英對照文字檔 (TXT, Big5/cp950)
         one line per 里/村/文字巷 name with its English romanisation

The full 3+3 postal-code address file is no longer public; these two files
remain freely downloadable.

Writes under admin/gov.tw/post/:

    zip3.centroids.csv   district, zip3, longitude, latitude, tgos_url
    village_names.csv    name_zh, name_en (里/村/巷 names)
    resources.csv        the downloaded reference files

Files are cached in admin/gov.tw/post/.cache/.

Usage (from repository root):
    python admin/gov.tw/post/update.py
    python admin/gov.tw/post/update.py --refresh
"""

import argparse
import re
import sys
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Dict, List, Optional

ADMIN_DIR = Path(__file__).resolve().parent
while not (ADMIN_DIR / 'lib' / 'paths.py').exists():
    ADMIN_DIR = ADMIN_DIR.parent
sys.path.insert(0, str(ADMIN_DIR))
from lib import paths, table
from lib.source import Source, retry_call

BASE = 'https://www.post.gov.tw/post/download'
SOURCE = Source('post.gov.tw', timeout=180)
SOURCE.verify = False  # the site's certificate chain lacks a Subject Key Identifier
OUT_DIR = paths.source_dir('post.gov.tw')
CACHE = SOURCE.cache_dir

RESOURCES = [
    {
        'name': 'zip3.centroids.xml',
        'description': '3碼郵遞區號與行政區中心點經緯度對照表',
        'url': f'{BASE}/1050812_%E8%A1%8C%E6%94%BF%E5%8D%80%E7%B6%93'
               '%E7%B7%AF%E5%BA%A6%28toPost%29.xml',
    },
    {
        'name': 'village_names.txt',
        'description': '村里文字巷中英對照文字檔',
        'url': f'{BASE}/%E6%9D%91%E9%87%8C%E6%96%87%E5%AD%97%E5%B7%B7'
               '%E4%B8%AD%E8%8B%B1%E5%B0%8D%E7%85%A7.TXT',
    },
]

# Each line is "一心里,""Yixin Vil.""" — quoted Chinese name, doubled quotes
# around the English name.
NAME_LINE = re.compile(r'^"(?P<zh>.*?),""(?P<en>.*)"""$')


def download(resource: Dict[str, str], refresh: bool = False) -> Path:
    path = CACHE / resource['name']
    retry_call(lambda: SOURCE.cached_download(resource['url'], path), attempts=3)
    return path


def centroids(path: Path) -> List[Dict[str, str]]:
    """Read the 8.1 XML, one row per township/city district."""
    root = ET.parse(path).getroot()
    rows = []
    for record in root:
        fields = {child.tag: (child.text or '').strip() for child in record}
        rows.append({
            'district': fields.get('行政區名', ''),
            'zip3': fields.get('_x0033_碼郵遞區號', ''),
            'longitude': fields.get('中心點經度', ''),
            'latitude': fields.get('中心點緯度', ''),
            'tgos_url': fields.get('TGOS_URL', ''),
        })
    rows.sort(key=lambda row: (row['zip3'], row['district']))
    return rows


def village_names(path: Path) -> List[Dict[str, str]]:
    """Read the 6.4 TXT (cp950), one row per 里/村/文字巷 name."""
    text = path.read_bytes().decode('cp950')
    rows, skipped = [], 0
    for line in text.splitlines():
        match = NAME_LINE.match(line.strip())
        if match:
            rows.append({'name_zh': match['zh'], 'name_en': match['en']})
        elif line.strip():
            skipped += 1
    if skipped:
        print(f'  skipped {skipped} unrecognised lines', file=sys.stderr)
    rows.sort(key=lambda row: (row['name_zh'], row['name_en']))
    return rows


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        description='Fetch Chunghwa Post administrative reference files.')
    parser.add_argument('--refresh', action='store_true',
                        help='redownload the reference files')
    args = parser.parse_args(argv)

    SOURCE.refresh = args.refresh

    centroid_rows = centroids(download(RESOURCES[0], args.refresh))
    if not centroid_rows:
        raise ValueError('centroid XML has no records')
    table.write_dicts(OUT_DIR / 'zip3.centroids.csv', centroid_rows,
                      ['district', 'zip3', 'longitude', 'latitude', 'tgos_url'])
    print(f'{len(centroid_rows)} districts -> {OUT_DIR / "zip3.centroids.csv"}',
          file=sys.stderr)

    name_rows = village_names(download(RESOURCES[1], args.refresh))
    if not name_rows:
        raise ValueError('village name file has no records')
    table.write_dicts(OUT_DIR / 'village_names.csv', name_rows,
                      ['name_zh', 'name_en'])
    print(f'{len(name_rows)} names -> {OUT_DIR / "village_names.csv"}',
          file=sys.stderr)

    table.write_dicts(OUT_DIR / 'resources.csv', RESOURCES,
                      ['name', 'description', 'url'])
    return 0


if __name__ == '__main__':
    sys.exit(main())
