"""Harvest Taiwan's open-data catalogue and the administrative place-name CSV.

data.gov.tw publishes a full catalogue export (about 52,600 dataset rows) at

    https://data.gov.tw/api/front/dataset/export

with title, description, fields, provider, format, download URL and dates. This
script keeps the rows related to administrative divisions, villages,
statistical areas, place names and boundaries, and writes them as
admin/gov.tw/data/datasets.csv with ASCII column names.

The per-dataset API

    https://data.gov.tw/api/v2/rest/dataset/<id>

is used for a short curated list of administrative datasets (NLSC code
services, place names, boundaries, statistical areas, village population).
Their metadata and distributions are written to curated_datasets.csv and
curated_resources.csv.

The one curated resource that is a real data table rather than API
documentation is dataset 40281 (臺灣地區地名資料_行政區域類); its CSV is saved
as admin/gov.tw/data/place_names.admin.csv.

The 68 MB catalogue export and API responses are cached in
admin/gov.tw/data/.cache/.

Usage (from repository root):
    python admin/gov.tw/data/update.py
    python admin/gov.tw/data/update.py --refresh
"""

import argparse
import csv
import io
import json
import sys
import time
from pathlib import Path
from typing import Dict, List, Optional

ADMIN_DIR = Path(__file__).resolve().parent
while not (ADMIN_DIR / 'lib' / 'paths.py').exists():
    ADMIN_DIR = ADMIN_DIR.parent
sys.path.insert(0, str(ADMIN_DIR))
from lib import paths, table
from lib.source import Source, retry_call

CATALOG_URL = 'https://data.gov.tw/api/front/dataset/export'
DATASET_API = 'https://data.gov.tw/api/v2/rest/dataset/{id}'
SOURCE = Source('data.gov.tw', timeout=300)
SOURCE.verify = False  # the site's certificate chain lacks a Subject Key Identifier
OUT_DIR = paths.source_dir('data.gov.tw')
CACHE = SOURCE.cache_dir

# The export's header has one typo (資資料集上架方式) which is kept as-is
COLUMNS = {
    '資料集識別碼': 'id',
    '資料集名稱': 'title',
    '資料提供屬性': 'attribute',
    '服務分類': 'service_category',
    '品質檢測': 'quality',
    '檔案格式': 'format',
    '資料下載網址': 'download_url',
    '編碼格式': 'encoding',
    '資資料集上架方式': 'publish_method',
    '資料集描述': 'description',
    '主要欄位說明': 'fields',
    '提供機關': 'provider',
    '更新頻率': 'frequency',
    '授權方式': 'license',
    '相關網址': 'related_url',
    '計費方式': 'cost',
    '提供機關聯絡人姓名': 'contact_name',
    '提供機關聯絡人電話': 'contact_phone',
    '上架日期': 'published',
    '詮釋資料更新時間': 'modified',
    '備註': 'notes',
    '資料量': 'amount',
}
FIELDS = list(COLUMNS.values())

KEYWORDS = ('行政區', '行政區域', '村里', '鄉鎮', '縣市', '直轄市', '統計區',
            '人口普查', '地名', '界線', '地段', '門牌', '戶政', '選區')

CURATED = [101905, 102011, 102013, 102017, 40281, 7442, 32157,
           18681, 77140, 32973, 101898, 152915]


def catalog(refresh: bool = False) -> Path:
    path = CACHE / 'catalog.csv'
    retry_call(lambda: SOURCE.cached_download(CATALOG_URL, path), attempts=3)
    return path


def matches(row: Dict[str, str]) -> bool:
    text = ' '.join(row.get(name, '') for name in
                    ('資料集名稱', '資料集描述', '主要欄位說明', '備註'))
    return any(keyword in text for keyword in KEYWORDS)


def write_catalog(path: Path) -> int:
    rows = []
    with open(path, encoding='utf-8-sig', newline='') as stream:
        for raw in csv.DictReader(stream):
            if matches(raw):
                rows.append({COLUMNS[key]: raw.get(key, '')
                             for key in COLUMNS if key in raw})
    rows.sort(key=lambda row: row['id'])
    table.write_dicts(OUT_DIR / 'datasets.csv', rows, FIELDS)
    print(f'{len(rows)} matching catalogue rows -> {OUT_DIR / "datasets.csv"}',
          file=sys.stderr)
    return len(rows)


def dataset_metadata(dataset_id: int, refresh: bool = False) -> Dict:
    path = CACHE / f'dataset_{dataset_id}.json'
    if path.exists() and not refresh:
        return json.loads(path.read_text(encoding='utf-8'))
    data = retry_call(lambda: SOURCE.get_json(DATASET_API.format(id=dataset_id)),
                      attempts=3, backoff=3.0)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False), encoding='utf-8')
    time.sleep(0.5)
    return data


def write_curated(refresh: bool = False) -> None:
    datasets, resources = [], []
    for dataset_id in CURATED:
        result = dataset_metadata(dataset_id, refresh).get('result', {})
        if not result:
            print(f'{dataset_id}: no metadata', file=sys.stderr)
            continue
        frequency = result.get('updateFrequency') or {}
        datasets.append({
            'id': str(dataset_id),
            'title': result.get('title', ''),
            'type': result.get('type', ''),
            'provider': result.get('dataProvider', ''),
            'publisher_oid': result.get('publisherOID', ''),
            'published': result.get('publishedDate', ''),
            'modified': result.get('modifiedDate', ''),
            'frequency': frequency.get('regularupdate', '')
                         if isinstance(frequency, dict) else str(frequency),
            'license': result.get('license', ''),
            'description': result.get('description', ''),
            'notes': result.get('notes', ''),
        })
        for resource in result.get('distribution') or []:
            resources.append({
                'id': str(dataset_id),
                'title': result.get('title', ''),
                'resource_description': resource.get('resourceDescription', ''),
                'format': resource.get('resourceFormat', ''),
                'encoding': resource.get('resourceCharacterEncoding', ''),
                'download_url': resource.get('resourceDownloadUrl', ''),
                'amount': str(resource.get('resourceAmount', '') or ''),
                'notes': resource.get('resourceNotes', ''),
            })
    table.write_dicts(OUT_DIR / 'curated_datasets.csv', datasets,
                      ['id', 'title', 'type', 'provider', 'publisher_oid',
                       'published', 'modified', 'frequency', 'license',
                       'description', 'notes'])
    table.write_dicts(OUT_DIR / 'curated_resources.csv', resources,
                      ['id', 'title', 'resource_description', 'format',
                       'encoding', 'download_url', 'amount', 'notes'])
    print(f'{len(datasets)} curated datasets, {len(resources)} resources',
          file=sys.stderr)


def download_place_names(refresh: bool = False) -> None:
    result = dataset_metadata(40281, refresh).get('result', {})
    resource = next((item for item in result.get('distribution') or []
                     if (item.get('resourceFormat') or '').upper() == 'CSV'
                     and item.get('resourceDownloadUrl')), None)
    if resource is None:
        raise ValueError('40281 has no downloadable CSV resource')
    cache = CACHE / '40281.csv'
    retry_call(lambda: SOURCE.cached_download(resource['resourceDownloadUrl'],
                                              cache), attempts=3)
    target = OUT_DIR / 'place_names.admin.csv'
    target.write_bytes(cache.read_bytes())
    with open(cache, encoding='utf-8-sig', newline='') as stream:
        count = sum(1 for _ in csv.reader(stream)) - 1
    print(f'{count} place names -> {target}', file=sys.stderr)


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        description='Harvest the data.gov.tw catalogue and administrative CSVs.')
    parser.add_argument('--refresh', action='store_true',
                        help='redownload the catalogue and API responses')
    args = parser.parse_args(argv)

    SOURCE.refresh = args.refresh
    write_catalog(catalog(args.refresh))
    write_curated(args.refresh)
    download_place_names(args.refresh)
    return 0


if __name__ == '__main__':
    sys.exit(main())
