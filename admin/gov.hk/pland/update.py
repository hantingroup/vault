"""Fetch the Planning Department's Tertiary Planning Unit boundaries.

Two CSDI datasets published by PlanD are used:

    pland_rcd_1637289585582_55577  csdi:TPU        292 TPUs
    pland_rcd_1634022783366_65050  csdi:TPUSU_2021 TPUs and their subunits

The WFS CSV carries the identifiers and the geometry; only the attributes are
written, as admin/gov.hk/pland/tpu.csv and tpusu_2021.csv. TPU fields are
CSDI_TPU_ID, TPU_NUMBER, SPU_NUMBER, PPU_NUMBER, DATA_OWNER and BEGIN_LIFESPAN;
the subunit table adds Subunit.

WFS pages are cached under admin/gov.hk/pland/.cache/.

Usage (from repository root):
    python admin/gov.hk/pland/update.py
    python admin/gov.hk/pland/update.py --refresh
"""

import argparse
import sys
from pathlib import Path
from typing import List, Optional

ADMIN_DIR = Path(__file__).resolve().parent
while not (ADMIN_DIR / 'lib' / 'paths.py').exists():
    ADMIN_DIR = ADMIN_DIR.parent
sys.path.insert(0, str(ADMIN_DIR))
from lib import paths, table
from lib.csdi import fetch_csv
from lib.source import Source

SOURCE = Source('pland.gov.hk', timeout=300)
OUT_DIR = paths.source_dir('pland.gov.hk')

TPU = {
    'dataset': 'pland_rcd_1637289585582_55577',
    'layer': 'csdi:TPU',
    'properties': ['CSDI_TPU_ID', 'TPU_NUMBER', 'SPU_NUMBER', 'PPU_NUMBER',
                   'DATA_OWNER', 'BEGIN_LIFESPAN',
                   'SHAPE_Length', 'SHAPE_Area'],
    'file': 'tpu.csv',
    'sort': 'TPU_NUMBER',
}
TPUSU = {
    'dataset': 'pland_rcd_1634022783366_65050',
    'layer': 'csdi:TPUSU_2021',
    'properties': ['PPU', 'SPU', 'TPU', 'Subunit',
                   'SHAPE_Length', 'SHAPE_Area'],
    'file': 'tpusu_2021.csv',
    'sort': 'Subunit',
}
TABLES = [TPU, TPUSU]


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        description='Fetch PlanD TPU/subunit boundaries from CSDI WFS.')
    parser.add_argument('--refresh', action='store_true',
                        help='redownload the WFS pages')
    args = parser.parse_args(argv)

    for spec in TABLES:
        fields, rows = fetch_csv(SOURCE, spec['dataset'], spec['layer'],
                                 properties=spec['properties'],
                                 refresh=args.refresh)
        if not rows:
            raise ValueError(f'{spec["layer"]} returned no features')
        rows.sort(key=lambda row: (row.get(spec['sort'], ''),
                                   row.get('TPU_NUMBER', '')))
        path = OUT_DIR / spec['file']
        table.write_dicts(path, rows, fields)
        print(f'{len(rows)} rows -> {path}', file=sys.stderr)
    return 0


if __name__ == '__main__':
    sys.exit(main())
