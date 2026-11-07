#!/usr/bin/env python3
"""Build dist/省市区县.csv and dist/乡镇街道*.csv from the dmfw source table.

Inputs:
    ../../dist/dmfw.mca.gov.cn/divisions.csv          active divisions
    ../../dist/dmfw.mca.gov.cn/divisions.revoked.csv  divisions with a revocation marker
(code,level,type,name,revoked), the hierarchy exactly as fetched from dmfw.mca.gov.cn.

Outputs:
    dist/省市区县.csv              levels 1-3 (province, prefecture, county)
    dist/乡镇街道.csv              level 4 (township)
    dist/乡镇街道.revoked.csv      revoked township-level divisions

The steps that turn source data into repository data live here:
    - level and parent are derived from the code
    - names are marked 「专名:通名」 by mark.py
    - divisions.revoked.csv becomes 乡镇街道.revoked.csv, with the 「（撤销）」
      marker removed; a revoked marker left in divisions.csv is split out the
      same way

Names that cannot be marked are kept as-is and listed on stderr.
"""

import argparse
import sys
from pathlib import Path
from typing import Dict, List, Optional

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from lib import paths, table
from lib.divisions import REVOKED_PATTERN, is_revoked, parent_of
from lib.level import Level
import mark

SOURCE_PATH = paths.DMFW_DIVISIONS
REVOKED_SOURCE_PATH = paths.DMFW_DIVISIONS_REVOKED


def read_divisions(path: Path) -> List[Dict[str, str]]:
    return table.read_dicts(path, required={'code', 'type', 'name'})


def write_csv(path: Path, rows: List[List[str]]) -> None:
    table.write_table(path, rows, counts=False)


def build(divisions: List[Dict[str, str]], out_dir: Path,
          revoked_divisions: List[Dict[str, str]] = ()) -> None:
    warnings = mark.Warnings()
    rows, revoked_rows = [], []
    skipped = 0

    def convert(row: Dict[str, str], force_revoked: bool = False) -> None:
        nonlocal skipped
        code, type_, name = row['code'], row['type'], row['name']
        try:
            level = Level.from_code(code)
        except ValueError:
            skipped += 1
            return
        if level is Level.NATION:
            return
        revoked = force_revoked or is_revoked(row)
        if revoked:
            name = REVOKED_PATTERN.sub('', name)
        marked = mark.mark(name, type_)
        if marked is None:
            warnings.add(code, type_, name)
            marked = name
        out = [level.value, parent_of(code), code, type_, marked]
        (revoked_rows if revoked else rows).append(out)

    for row in divisions:
        convert(row)
    for row in revoked_divisions:
        convert(row, force_revoked=True)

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
        description='Build dist/省市区县.csv and dist/乡镇街道*.csv from the dmfw source tables.',
        epilog='Reads dist/dmfw.mca.gov.cn/divisions*.csv; writes to dist/.')
    parser.add_argument('--source', type=Path, default=SOURCE_PATH,
                        help='active divisions (default: dist/dmfw.mca.gov.cn/divisions.csv)')
    parser.add_argument('--revoked-source', type=Path, default=REVOKED_SOURCE_PATH,
                        help='revoked divisions (default: dist/dmfw.mca.gov.cn/divisions.revoked.csv)')
    parser.add_argument('--output-dir', type=Path, default=paths.DIST_DIR,
                        help='write tables here (default: dist/)')
    args = parser.parse_args(argv)

    revoked = []
    if args.revoked_source.exists():
        revoked = read_divisions(args.revoked_source)
    else:
        print(f'{args.revoked_source} not found; no revoked divisions', file=sys.stderr)
    build(read_divisions(args.source), args.output_dir, revoked)
    return 0


if __name__ == '__main__':
    sys.exit(main())
