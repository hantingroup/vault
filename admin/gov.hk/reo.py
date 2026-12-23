"""Fetch the 2023 District Council Ordinary Election counting results.

The Registration and Electoral Office publishes one CSV per geographical
constituency through data.gov.hk (package hk-reo-reopsi01-election-result-dc-
2023dcoe). Each file has a title row followed by one row per counting station:

    constituency code, constituency zh, constituency en,
    station code, station zh, station en,
    candidate 1 votes, candidate 2 votes, ...

The candidate numbers are the ballot numbers; the published CSVs do not carry
candidate names. All 44 constituency files are concatenated.

Writes under admin/gov.hk/reo/:

    election_results_2023.csv   station-level votes
    constituencies_2023.csv     the 44 constituency codes and names
    stations_2023.csv           counting station codes and names
    resources.csv               the downloaded resource list

CSVs are cached in admin/gov.hk/reo/.cache/results/.

Usage (from repository root):
    python admin/gov.hk/reo.py
    python admin/gov.hk/reo.py --refresh
"""

import argparse
import csv
import io
import json
import re
import sys
import urllib.parse
from pathlib import Path
from typing import Dict, List, Optional

ADMIN_DIR = Path(__file__).resolve().parent
while not (ADMIN_DIR / 'lib' / 'paths.py').exists():
    ADMIN_DIR = ADMIN_DIR.parent
sys.path.insert(0, str(ADMIN_DIR))
from lib import paths, table
from lib.source import Source, retry_call

PACKAGE = 'hk-reo-reopsi01-election-result-dc-2023dcoe'
API = f'https://data.gov.hk/en-data/api/3/action/package_show?id={PACKAGE}'
SOURCE = Source('reo.gov.hk', timeout=180)
OUT_DIR = paths.source_dir('reo.gov.hk')
CACHE = SOURCE.cache_dir / 'results'
CODE_RE = re.compile(r'[A-Z]\d')


def resources(refresh: bool = False) -> List[Dict[str, str]]:
    path = SOURCE.cache_dir / 'package.json'
    if path.exists() and not refresh:
        data = json.loads(path.read_text(encoding='utf-8'))
    else:
        data = retry_call(lambda: SOURCE.get_json(API), attempts=3, backoff=2.0)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(data, ensure_ascii=False), encoding='utf-8')
    result = data['result']
    rows = []
    for resource in result.get('resources', []):
        if (resource.get('format') or '').upper() != 'CSV':
            continue
        url = resource['url']
        name = urllib.parse.urlparse(url).path.rsplit('/', 1)[-1]
        rows.append({'name': name, 'description': resource.get('name', ''),
                     'url': url})
    return sorted(rows, key=lambda row: row['name'])


def download(resource: Dict[str, str], refresh: bool = False) -> Path:
    path = CACHE / resource['name']
    retry_call(lambda: SOURCE.cached_download(resource['url'], path), attempts=3)
    return path


def parse(path: Path) -> List[List[str]]:
    raw = path.read_bytes()
    for encoding in ('utf-8-sig', 'big5', 'cp950'):
        try:
            text = raw.decode(encoding)
            break
        except UnicodeDecodeError:
            continue
    else:
        text = raw.decode('utf-8', errors='replace')
    rows = list(csv.reader(io.StringIO(text)))
    return [row for row in rows
            if len(row) >= 6 and CODE_RE.fullmatch(row[0].strip())]


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        description='Fetch the 2023 District Council election results.')
    parser.add_argument('--refresh', action='store_true',
                        help='redownload the package metadata and CSVs')
    args = parser.parse_args(argv)

    SOURCE.refresh = args.refresh
    items = resources(args.refresh)
    if not items:
        raise ValueError('No CSV resources in the package')

    parsed = []
    for item in items:
        rows = parse(download(item, args.refresh))
        if not rows:
            raise ValueError(f'No data rows in {item["name"]}')
        parsed.append((item, rows))

    candidate_count = max(len(row) - 6 for _, rows in parsed for row in rows)
    fields = ['constituency_code', 'constituency_zh', 'constituency_en',
              'station_code', 'station_zh', 'station_en']
    fields += [f'candidate_{i}_votes' for i in range(1, candidate_count + 1)]

    results = []
    constituencies = {}
    stations = {}
    for item, rows in parsed:
        for row in rows:
            values = [cell.strip() for cell in row]
            votes = (values[6:] + [''] * candidate_count)[:candidate_count]
            results.append(values[:6] + votes)
            code, zh, en = values[0], values[1], values[2]
            constituencies[(code, zh, en)] = True
            stations[(code, values[3], values[4], values[5])] = True

    results.sort(key=lambda row: (row[0], row[3]))
    table.write_dicts(OUT_DIR / 'election_results_2023.csv',
                      [dict(zip(fields, row)) for row in results], fields)

    constituency_rows = [
        {'code': code, 'name_zh': zh, 'name_en': en}
        for code, zh, en in sorted(constituencies)]
    table.write_dicts(OUT_DIR / 'constituencies_2023.csv', constituency_rows,
                      ['code', 'name_zh', 'name_en'])

    station_rows = [
        {'constituency_code': code, 'station_code': station_code,
         'station_zh': station_zh, 'station_en': station_en}
        for code, station_code, station_zh, station_en in sorted(stations)]
    table.write_dicts(OUT_DIR / 'stations_2023.csv', station_rows,
                      ['constituency_code', 'station_code',
                       'station_zh', 'station_en'])

    table.write_dicts(OUT_DIR / 'resources.csv', items,
                      ['name', 'description', 'url'])

    print(f'{len(results)} station rows, '
          f'{len(constituency_rows)} constituencies -> {OUT_DIR}',
          file=sys.stderr)
    return 0


if __name__ == '__main__':
    sys.exit(main())
