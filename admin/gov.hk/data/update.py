"""Harvest the data.gov.hk catalogue for Hong Kong's administrative statistics.

data.gov.hk runs a CKAN API. package_search returns full package records,
including every resource, so one pass per organisation yields both the dataset
and resource lists. The organisations below are the ones publishing
administrative boundaries, census statistics, planning units and election
results; the script keeps all of their datasets rather than filtering by title.

Writes under admin/gov.hk/data/:

    datasets.csv    one row per package
    resources.csv   one row per package resource

Both are cached per organisation/page in admin/gov.hk/data/.cache/.

Usage (from repository root):
    python admin/gov.hk/data/update.py
    python admin/gov.hk/data/update.py --org hk-censtatd --org hk-reo
    python admin/gov.hk/data/update.py --refresh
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

API = 'https://data.gov.hk/en-data/api/3/action/package_search'
SOURCE = Source('data.gov.hk', timeout=300)
OUT_DIR = paths.source_dir('data.gov.hk')
CACHE = SOURCE.cache_dir

ORGS = {
    'hk-censtatd': 'Census and Statistics Department',
    'hk-had': 'Home Affairs Department',
    'hk-landsd': 'Lands Department',
    'hk-pland': 'Planning Department',
    'hk-reo': 'Registration and Electoral Office',
    'eac': 'Electoral Affairs Commission',
    'dc': 'District Councils',
    'tpd': 'Town Planning Board',
}

DATASET_FIELDS = ['organization', 'organization_title', 'dataset', 'title',
                  'metadata_modified', 'license', 'formats', 'url']
RESOURCE_FIELDS = ['organization', 'dataset', 'resource_name', 'format', 'url',
                   'last_modified', 'size']


def search(org: str, start: int, refresh: bool = False) -> Dict:
    path = CACHE / f'{org}_{start}.json'
    if path.exists() and not refresh:
        return json.loads(path.read_text(encoding='utf-8'))
    params = {'fq': f'organization:{org}', 'rows': '1000', 'start': str(start)}
    data = retry_call(lambda: SOURCE.get_json(API, params=params),
                      attempts=3, backoff=2.0)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False), encoding='utf-8')
    return data


def harvest(org: str, refresh: bool = False) -> tuple[List[dict], List[dict]]:
    datasets, resources = [], []
    start = 0
    while True:
        data = search(org, start, refresh)
        result = data['result']
        packages = result['results']
        for package in packages:
            organization = package.get('organization') or {}
            if isinstance(organization, str):
                organization = {'name': organization, 'title': organization}
            formats = sorted({(resource.get('format') or '').strip()
                              for resource in package.get('resources', [])
                              if (resource.get('format') or '').strip()})
            datasets.append({
                'organization': org,
                'organization_title': organization.get('title', ORGS.get(org, '')),
                'dataset': package.get('name', ''),
                'title': package.get('title', ''),
                'metadata_modified': package.get('metadata_modified', ''),
                'license': package.get('license_title')
                           or package.get('license_id') or '',
                'formats': '|'.join(formats),
                'url': f'https://data.gov.hk/en-data/dataset/{package.get("name", "")}',
            })
            for resource in package.get('resources', []):
                resources.append({
                    'organization': org,
                    'dataset': package.get('name', ''),
                    'resource_name': resource.get('name', ''),
                    'format': resource.get('format', ''),
                    'url': resource.get('url', ''),
                    'last_modified': resource.get('last_modified', '') or '',
                    'size': str(resource.get('size', '') or ''),
                })
        start += len(packages)
        if not packages or start >= result.get('count', 0):
            break
    return datasets, resources


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        description='Harvest the data.gov.hk catalogue through the CKAN API.')
    parser.add_argument('--org', action='append', choices=sorted(ORGS),
                        help='organisation to harvest (default: all)')
    parser.add_argument('--refresh', action='store_true',
                        help='redownload cached API pages')
    args = parser.parse_args(argv)

    SOURCE.refresh = args.refresh
    orgs = args.org or list(ORGS)
    datasets, resources = [], []
    for org in orgs:
        org_datasets, org_resources = harvest(org, args.refresh)
        datasets.extend(org_datasets)
        resources.extend(org_resources)
        print(f'{org}: {len(org_datasets)} datasets, '
              f'{len(org_resources)} resources', file=sys.stderr)

    datasets.sort(key=lambda row: (row['organization'], row['dataset']))
    resources.sort(key=lambda row: (row['organization'], row['dataset'],
                                    row['resource_name']))
    table.write_dicts(OUT_DIR / 'datasets.csv', datasets, DATASET_FIELDS)
    table.write_dicts(OUT_DIR / 'resources.csv', resources, RESOURCE_FIELDS)
    print(f'{len(datasets)} datasets, {len(resources)} resources -> {OUT_DIR}',
          file=sys.stderr)
    return 0


if __name__ == '__main__':
    sys.exit(main())
