"""Fetch the 2023 District Council geographical constituency boundaries.

The Electoral Affairs Commission publishes the 2023 DCGC boundaries through
CSDI. The CSDI dataset reo_rcd_1634528082461_24797 exposes one WFS layer,
csdi:DCGC_2023, with 44 constituencies (the 2023 District Council election's
44 geographical constituencies).

Attributes kept (geometry is dropped):

    DCGCCODE, ENAME, CNAME, DISTRICT_CODE, DISTRICT_ENAME, DISTRICT_CNAME

Writes admin/gov.hk/eac/dcgc_2023.csv. The WFS CSV is cached under
admin/gov.hk/eac/.cache/.

Usage (from repository root):
    python admin/gov.hk/eac/update.py
    python admin/gov.hk/eac/update.py --refresh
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

DATASET = 'reo_rcd_1634528082461_24797'
LAYER = 'csdi:DCGC_2023'
PROPERTIES = ['DCGCCODE', 'ENAME', 'CNAME',
              'DISTRICT_CODE', 'DISTRICT_ENAME', 'DISTRICT_CNAME']
SOURCE = Source('eac.gov.hk', timeout=180)
OUT_DIR = paths.source_dir('eac.gov.hk')


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        description='Fetch the 2023 DCGC boundaries from CSDI WFS.')
    parser.add_argument('--refresh', action='store_true',
                        help='redownload the WFS pages')
    args = parser.parse_args(argv)

    fields, rows = fetch_csv(SOURCE, DATASET, LAYER, properties=PROPERTIES,
                             refresh=args.refresh)
    if not rows:
        raise ValueError('WFS returned no DCGC features')
    rows.sort(key=lambda row: row['DCGCCODE'])
    path = OUT_DIR / 'dcgc_2023.csv'
    table.write_dicts(path, rows, fields)
    print(f'{len(rows)} rows -> {path}', file=sys.stderr)
    return 0


if __name__ == '__main__':
    sys.exit(main())
