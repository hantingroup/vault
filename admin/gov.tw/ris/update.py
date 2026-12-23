"""Fetch village-level datasets from the Taiwan household registration API.

The Ministry of the Interior's 戶政司 Open API publishes monthly statistics at

    https://www.ris.gov.tw/rs-opendata/api/v1/datastore/<DATASET>/<yyymm>

with 2,000 records per page. The two datasets used here both carry the new
11-digit village code:

    ODRP010  各村（里）戶籍人口統計月報表（新增區域代碼）
             births, deaths, marriages and divorces per village
    ODRP014  村里戶數、單一年齡人口（新增區域代碼）
             households, population by sex and every single year of age

The latest published month is found by walking back from last month; a missing
month answers OD-0102-S with an empty responseData. All pages of the chosen
month are fetched, so the tables cover every village (about 7,781 rows).

Writes one merged table admin/gov.tw/ris/villages.csv: the two datasets share
statistic_yyymm, district_code, site_id and village, so their fields are joined
on those keys. JSON pages are cached in admin/gov.tw/ris/.cache/.

Usage (from repository root):
    python admin/gov.tw/ris/update.py
    python admin/gov.tw/ris/update.py --month 11509
    python admin/gov.tw/ris/update.py --refresh
"""

import argparse
import json
import sys
from datetime import date
from pathlib import Path
from typing import Any, Dict, List, Optional

ADMIN_DIR = Path(__file__).resolve().parent
while not (ADMIN_DIR / 'lib' / 'paths.py').exists():
    ADMIN_DIR = ADMIN_DIR.parent
sys.path.insert(0, str(ADMIN_DIR))
from lib import paths, table
from lib.source import Source, retry_call

BASE = 'https://www.ris.gov.tw/rs-opendata/api/v1/datastore'
SOURCE = Source('ris.gov.tw', timeout=300)
OUT_DIR = paths.source_dir('ris.gov.tw')
CACHE = SOURCE.cache_dir

DATASETS = ['ODRP010', 'ODRP014']
KEY_FIELDS = ['statistic_yyymm', 'district_code', 'site_id', 'village']
OUT_PATH = OUT_DIR / 'villages.csv'


def fetch_json(url: str, path: Path, refresh: bool = False,
               params: Optional[Dict[str, str]] = None) -> Dict[str, Any]:
    """Return a cached API response, downloading it when needed."""
    if path.exists() and not refresh:
        return json.loads(path.read_text(encoding='utf-8'))
    data = retry_call(lambda: SOURCE.get_json(url, params=params),
                      attempts=3, backoff=2.0)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False), encoding='utf-8')
    return data


def page(dataset: str, month: str, number: int, refresh: bool = False) -> Dict[str, Any]:
    """Fetch one 2,000-row page of a dataset (the API pages by PAGE)."""
    path = CACHE / f'{dataset}_{month}_p{number}.json'
    return fetch_json(f'{BASE}/{dataset}/{month}', path, refresh,
                      params={'PAGE': str(number)})


def has_data(response: Dict[str, Any]) -> bool:
    """True when the response carries records rather than OD-0102-S."""
    return bool(response.get('responseData'))


def latest_month(dataset: str) -> str:
    """Find the newest month with data, starting from last month."""
    today = date.today()
    year, month = today.year - 1911, today.month
    for _ in range(36):
        month -= 1
        if month == 0:
            year, month = year - 1, 12
        yyyymm = f'{year}{month:02d}'
        response = retry_call(
            lambda: SOURCE.get_json(f'{BASE}/{dataset}/{yyyymm}'),
            attempts=3, backoff=2.0)
        print(f'  {dataset}/{yyyymm}: '
              f'{response.get("responseCode")} {response.get("responseMessage", "")}',
              file=sys.stderr)
        if has_data(response):
            # Keep the probe response so page 1 is not fetched twice
            path = CACHE / f'{dataset}_{yyyymm}_p1.json'
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps(response, ensure_ascii=False),
                            encoding='utf-8')
            return yyyymm
    raise ValueError(f'No data found for {dataset} in the last 36 months')


def fetch_dataset(dataset: str, month: str, refresh: bool = False) -> List[Dict[str, str]]:
    """Fetch every page of one dataset/month."""
    first = page(dataset, month, 1, refresh)
    if not has_data(first):
        raise ValueError(f'{dataset}/{month} has no data')
    total_pages = int(first['totalPage'])
    records = list(first['responseData'])
    print(f'{dataset}/{month}: {first["totalDataSize"]} rows, '
          f'{total_pages} page(s)', file=sys.stderr)
    for number in range(2, total_pages + 1):
        response = page(dataset, month, number, refresh)
        records.extend(response['responseData'])
    expected = int(first['totalDataSize'])
    if len(records) != expected:
        raise ValueError(f'{dataset}/{month}: got {len(records)} rows, '
                         f'expected {expected}')
    return records


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        description='Fetch Taiwan village-level household registration data.')
    parser.add_argument('--month', help='ROC year+month, e.g. 11509 '
                                       '(default: newest published month)')
    parser.add_argument('--refresh', action='store_true',
                        help='redownload cached pages')
    args = parser.parse_args(argv)

    SOURCE.refresh = args.refresh
    merged: Dict[tuple, Dict[str, str]] = {}
    fields: List[str] = []
    key_sets = []
    for dataset in DATASETS:
        month = args.month or latest_month(dataset)
        records = fetch_dataset(dataset, month, args.refresh)
        if not records:
            raise ValueError(f'{dataset}/{month} returned no records')
        present = list(records[0])
        missing = [key for key in KEY_FIELDS if key not in present]
        if missing:
            raise ValueError(f'{dataset}/{month} missing key field(s): {missing}')
        extra = [field for field in present if field not in KEY_FIELDS]
        fields.extend(extra)
        keys = set()
        first_dataset = dataset == DATASETS[0]
        for record in records:
            key = tuple(record.get(field, '') for field in KEY_FIELDS)
            keys.add(key)
            if first_dataset:
                if key in merged:
                    raise ValueError(f'{dataset}/{month} returned a duplicate key {key}')
                merged[key] = {field: record.get(field, '') for field in KEY_FIELDS}
            elif key not in merged:
                raise ValueError(f'{dataset}/{month} returned an unexpected key {key}')
            for field in extra:
                merged[key][field] = record.get(field, '')
        key_sets.append(keys)
    if len(key_sets) == 2 and key_sets[0] != key_sets[1]:
        raise ValueError('ODRP010 and ODRP014 returned different village keys')
    rows = list(merged.values())
    path = OUT_PATH
    table.write_dicts(path, rows, KEY_FIELDS + fields)
    print(f'{len(rows)} rows -> {path}', file=sys.stderr)
    return 0


if __name__ == '__main__':
    sys.exit(main())
