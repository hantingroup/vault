"""Fetch the NLSC code service (國土測繪中心 代碼服務).

The service covers Taiwan's whole administrative hierarchy and returns XML:

    ListCounty                      county letter code, Chinese name, 5-digit code
    ListTown1/<county>              township 8-digit code, 2-digit code, name (戶政)
    ListTown/<county>               township 2-digit code, name (地政)
    ListVillage/<county>/<town01>   village 11-digit code, name

Codes are the official ones: county 5 digits (63000), township 8 digits
(63000010), village 11 digits (63000010001). They differ from the synthetic
4/6-digit codes used by the repository's Taiwan product.

Writes four source tables under admin/gov.tw/nlsc/, one row per unit, keeping
the service's fields:

    counties.csv    countycode,countyname,countycode01
    towns.csv       countycode,countyname,countycode01,towncode,towncode01,townname
    towns.land.csv  countycode,countyname,countycode01,towncode01,townname
    villages.csv    countycode,countyname,countycode01,towncode,towncode01,
                    townname,villageid,villagename

The village call takes the county letter and the township's towncode01 (B01),
not the 8-digit towncode.

XML pages are cached in admin/gov.tw/nlsc/.cache/pages/; a cached page is reused
unless --refresh is given. --offline rebuilds only from cached pages.

Usage (from repository root):
    python admin/gov.tw/nlsc/update.py
    python admin/gov.tw/nlsc/update.py --refresh
    python admin/gov.tw/nlsc/update.py --offline
"""

import argparse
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

BASE = 'https://api.nlsc.gov.tw/other'
SOURCE = Source('nlsc.gov.tw', timeout=60)
SOURCE.verify = False  # the API's certificate chain lacks a Subject Key Identifier
OUT_DIR = paths.source_dir('nlsc.gov.tw')
PAGES = SOURCE.cache_dir / 'pages'

COUNTY_FIELDS = ['countycode', 'countyname', 'countycode01']
TOWN_FIELDS = ['countycode', 'countyname', 'countycode01',
               'towncode', 'towncode01', 'townname']
LAND_TOWN_FIELDS = ['countycode', 'countyname', 'countycode01',
                    'towncode01', 'townname']
VILLAGE_FIELDS = ['countycode', 'countyname', 'countycode01',
                  'towncode', 'towncode01', 'townname',
                  'villageid', 'villagename']


def xml_page(url: str, name: str, offline: bool = False) -> str:
    """Return a cached XML page, downloading it when allowed."""
    path = PAGES / name
    if offline:
        if not path.exists():
            raise FileNotFoundError(f'not cached: {path}')
        return path.read_text(encoding='utf-8')
    return retry_call(lambda: SOURCE.cached_text(url, path), attempts=3)


def items(xml_text: str, tag: str) -> List[Dict[str, str]]:
    """Parse one XML list into dicts of its child fields."""
    root = ET.fromstring(xml_text.lstrip('﻿'))
    return [{child.tag: (child.text or '').strip() for child in item}
            for item in root.findall(tag)]


def fetch(offline: bool = False) -> None:
    counties = items(xml_page(f'{BASE}/ListCounty', 'ListCounty.xml', offline),
                     'countyItem')
    if not counties:
        raise ValueError('ListCounty returned no counties')
    print(f'{len(counties)} counties', file=sys.stderr)

    towns: List[Dict[str, str]] = []
    land_towns: List[Dict[str, str]] = []
    villages: List[Dict[str, str]] = []

    for i, county in enumerate(counties, 1):
        code = county['countycode']
        name = county['countyname']
        code01 = county['countycode01']
        print(f'[{i}/{len(counties)}] {code} {name}', file=sys.stderr)

        county_towns = items(
            xml_page(f'{BASE}/ListTown1/{code}', f'ListTown1_{code}.xml', offline),
            'townItem')
        for town in county_towns:
            town.update(countycode=code, countyname=name, countycode01=code01)
            towns.append(town)

        for town in items(
                xml_page(f'{BASE}/ListTown/{code}', f'ListTown_{code}.xml', offline),
                'townItem'):
            land_towns.append({
                'countycode': code, 'countyname': name, 'countycode01': code01,
                'towncode01': town['towncode'], 'townname': town['townname'],
            })

        for town in county_towns:
            town01 = town['towncode01']
            page = xml_page(f'{BASE}/ListVillage/{code}/{town01}',
                            f'ListVillage_{code}_{town01}.xml', offline)
            for village in items(page, 'village'):
                # A few calls also return unnamed neighbourhood (鄰) records;
                # they are not villages and do not appear in the household data.
                if not village['villageName'].strip():
                    continue
                villages.append({
                    'countycode': code, 'countyname': name,
                    'countycode01': code01,
                    'towncode': town['towncode'], 'towncode01': town01,
                    'townname': town['townname'],
                    'villageid': village['villageId'],
                    'villagename': village['villageName'],
                })

    write(OUT_DIR / 'counties.csv', COUNTY_FIELDS, counties)
    write(OUT_DIR / 'towns.csv', TOWN_FIELDS, towns)
    write(OUT_DIR / 'towns.land.csv', LAND_TOWN_FIELDS, land_towns)
    write(OUT_DIR / 'villages.csv', VILLAGE_FIELDS, villages)


def write(path: Path, fields: List[str], rows: List[Dict[str, str]]) -> None:
    """Write rows sorted by code, keeping the source field order."""
    rows = sorted(rows, key=lambda row: tuple(row.get(f, '') for f in fields))
    table.write_dicts(path, rows, fields)
    print(f'{len(rows)} rows -> {path}', file=sys.stderr)


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        description='Fetch the NLSC county/town/village code service.')
    parser.add_argument('--refresh', action='store_true',
                        help='redownload cached XML pages')
    parser.add_argument('--offline', action='store_true',
                        help='use only cached pages; fail when one is missing')
    args = parser.parse_args(argv)

    SOURCE.refresh = args.refresh
    fetch(offline=args.offline)
    return 0


if __name__ == '__main__':
    sys.exit(main())
