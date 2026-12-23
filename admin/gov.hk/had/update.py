"""Fetch the Home Affairs Department's 18 district boundary attributes.

HAD publishes the administrative district boundary as GeoJSON (and GML):

    https://www.had.gov.hk/psi/hong-kong-administrative-boundaries/hksar_18_district_boundary.json

Each of the 18 features carries 地區號碼 (the letter code used by the District
Council), the English name and the Chinese name. Only those attributes are
written to CSV; the geometry stays in the cached GeoJSON.

Writes admin/gov.hk/had/districts.csv with code,district_en,district_zh.

Usage (from repository root):
    python admin/gov.hk/had/update.py
    python admin/gov.hk/had/update.py --refresh
"""

import argparse
import json
import sys
from pathlib import Path
from typing import Dict, List, Optional

ADMIN_DIR = Path(__file__).resolve().parent
while not (ADMIN_DIR / 'lib' / 'paths.py').exists():
    ADMIN_DIR = ADMIN_DIR.parent
sys.path.insert(0, str(ADMIN_DIR))
from lib import paths, table
from lib.source import Source, retry_call

URL = ('https://www.had.gov.hk/psi/hong-kong-administrative-boundaries/'
       'hksar_18_district_boundary.json')
SOURCE = Source('had.gov.hk', timeout=120)
OUT_DIR = paths.source_dir('had.gov.hk')
FIELDS = ['code', 'district_en', 'district_zh']


def fetch(refresh: bool = False) -> Path:
    path = SOURCE.cache_dir / 'hksar_18_district_boundary.json'
    retry_call(lambda: SOURCE.cached_download(URL, path), attempts=3)
    return path


def districts(path: Path) -> List[Dict[str, str]]:
    data = json.loads(path.read_text(encoding='utf-8'))
    features = data['features']
    rows = []
    for feature in features:
        properties = feature['properties']
        rows.append({
            'code': str(properties['地區號碼']).strip(),
            'district_en': str(properties['District']).strip(),
            'district_zh': str(properties['地區']).strip(),
        })
    if len(rows) != 18:
        raise ValueError(f'expected 18 districts, got {len(rows)}')
    return sorted(rows, key=lambda row: row['code'])


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        description='Fetch the HAD 18 district boundary attributes.')
    parser.add_argument('--refresh', action='store_true',
                        help='redownload the GeoJSON')
    args = parser.parse_args(argv)

    SOURCE.refresh = args.refresh
    rows = districts(fetch(args.refresh))
    path = OUT_DIR / 'districts.csv'
    table.write_dicts(path, rows, FIELDS)
    print(f'{len(rows)} rows -> {path}', file=sys.stderr)
    return 0


if __name__ == '__main__':
    sys.exit(main())
