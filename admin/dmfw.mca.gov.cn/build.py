#!/usr/bin/env python3
"""Build admin/dmfw.mca.gov.cn/省市区县.csv and admin/dmfw.mca.gov.cn/乡镇街道*.csv
from the dmfw source table.

Input:
    admin/dmfw.mca.gov.cn/divisions.csv  source divisions with removed markers
(code,level,type,name,revoked), the hierarchy exactly as fetched from dmfw.mca.gov.cn.

Outputs:
    admin/dmfw.mca.gov.cn/省市区县.csv              levels 1-3 (province, prefecture, county)
    admin/dmfw.mca.gov.cn/乡镇街道.csv              level 4 (township)
    admin/dmfw.mca.gov.cn/乡镇街道.revoked.csv      revoked township-level divisions

The steps that turn source data into repository data live here:
    - level and parent are derived from the code
    - names are marked 「专名:通名」 by mark.py
    - rows with a non-empty revoked marker become 乡镇街道.revoked.csv, with the
      「（撤销）」 marker removed

Names that cannot be marked are kept as-is and listed on stderr.
"""

import argparse
import sys
from pathlib import Path
from typing import Dict, List, Optional

ADMIN_DIR = Path(__file__).resolve().parent
while not (ADMIN_DIR / 'lib' / 'paths.py').exists():
    ADMIN_DIR = ADMIN_DIR.parent
sys.path.insert(0, str(ADMIN_DIR))
from lib import mark, paths, table
from lib.divisions import Level, REVOKED_PATTERN, is_revoked, parent_of

SOURCE_PATH = paths.DMFW_DIVISIONS


def read_divisions(path: Path) -> List[Dict[str, str]]:
    return table.read_dicts(path, required={'code', 'type', 'name'})


def write_csv(path: Path, rows: List[List[str]]) -> None:
    table.write_table(path, rows, counts=False)


def build(divisions: List[Dict[str, str]], out_dir: Path) -> None:
    warnings = mark.Warnings()
    rows, revoked_rows = [], []
    skipped = 0

    for row in divisions:
        code, type_, name = row['code'], row['type'], row['name']
        try:
            level = Level.from_code(code)
        except ValueError:
            skipped += 1
            continue
        if level is Level.NATION:
            continue
        revoked = is_revoked(row)
        if revoked:
            name = REVOKED_PATTERN.sub('', name)
        marked = mark.mark(name, type_)
        if marked is None:
            warnings.add(code, type_, name)
            marked = name
        out = [level.value, parent_of(code), code, type_, marked]
        (revoked_rows if revoked else rows).append(out)

    warnings.dump()
    if skipped:
        print(f'{skipped} row(s) with an invalid code length skipped', file=sys.stderr)
    upper = [row for row in rows if row[0] != Level.TOWNSHIP]
    townships = [row for row in rows if row[0] == Level.TOWNSHIP]
    write_csv(out_dir / '省市区县.csv', upper)
    write_csv(out_dir / '乡镇街道.csv', townships)
    write_csv(out_dir / '乡镇街道.revoked.csv', revoked_rows)


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        description='Build admin/dmfw.mca.gov.cn/省市区县.csv and 乡镇街道*.csv from the dmfw source table.',
        epilog='Reads admin/dmfw.mca.gov.cn/divisions.csv; writes to admin/dmfw.mca.gov.cn/.')
    parser.add_argument('--source', type=Path, default=SOURCE_PATH,
                        help='source divisions (default: admin/dmfw.mca.gov.cn/divisions.csv)')
    parser.add_argument('--output-dir', type=Path, default=paths.source_dir('dmfw.mca.gov.cn'),
                        help='write tables here (default: admin/dmfw.mca.gov.cn/)')
    args = parser.parse_args(argv)

    build(read_divisions(args.source), args.output_dir)
    return 0


if __name__ == '__main__':
    sys.exit(main())
