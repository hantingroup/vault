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
import csv
import re
import sys
from pathlib import Path
from typing import Dict, List, Optional

BUILD_DIR = Path(__file__).resolve().parent     # build
ADMIN_DIR = BUILD_DIR.parent                    # admin
SOURCE_PATH = ADMIN_DIR / 'dist' / 'dmfw.mca.gov.cn' / 'divisions.csv'
REVOKED_SOURCE_PATH = ADMIN_DIR / 'dist' / 'dmfw.mca.gov.cn' / 'divisions.revoked.csv'
DIST_DIR = ADMIN_DIR / 'dist'

sys.path.insert(0, str(BUILD_DIR))
import mark
from level import Level

FIELDS = ['level', 'parent', 'code', 'type', 'name']

# Municipality codes
MUNICIPALITY_CODES = {'11', '12', '31', '50'}
# Revoked township-level divisions, e.g. 「北关街道（撤销）」 or 「岭上乡（2021年撤销）」
REVOKED_PATTERN = re.compile(r'（[^）]*撤[销分][^）]*）')


def parent_of(code: str) -> str:
    """Parent code derived from the code itself; municipalities and province-administered units are the special cases."""
    code_len = len(code)
    if code_len == 2:
        # Provinces report to a region, which the API does not provide; the
        # repository uses the first digit: 1 North, 2 Northeast, 3 East,
        # 4 Central-South, 5 Southwest, 6 Northwest, 7 Taiwan, 8 Hong Kong/Macau.
        return code[0]
    elif code_len == 4:
        return code[:2]
    elif code_len == 6:
        if code[:2] in MUNICIPALITY_CODES:
            return code[:2]
        # 90/00 in the prefecture digits mark a province-administered unit
        # (419001 济源, 429021 神农架, 4690xx 海南, 6590xx 兵团); the parent is
        # the province.
        if code[2:4] in ('90', '00'):
            return code[:2]
        # County digits 00: the code is itself a prefecture-level unit (133100 雄安新区)
        if code[4:6] == '00':
            return code[:2]
        return code[:4]
    elif code_len == 9:
        # Prefecture-level cities without districts (东莞, 中山, 儋州, 嘉峪关)
        # hang townships under the city node, with county digits 00 (441900003).
        if code[4:6] == '00':
            return code[:4]
        return code[:6]
    else:
        raise ValueError(f"Invalid code length: {code}")


def read_divisions(path: Path) -> List[Dict[str, str]]:
    with open(path, newline='', encoding='utf-8') as f:
        reader = csv.DictReader(f)
        missing = {'code', 'type', 'name'} - set(reader.fieldnames or [])
        if missing:
            raise ValueError(f'{path}: missing column(s): {", ".join(sorted(missing))}')
        return list(reader)


def is_revoked(row: Dict[str, str]) -> bool:
    """Revoked when the name carries the source marker, or when the export flagged the row."""
    flag = row.get('revoked', '').strip().lower()
    flagged = flag not in ('', '0', 'false', 'no')
    return flagged or bool(REVOKED_PATTERN.search(row['name']))


def write_csv(path: Path, rows: List[List[str]]) -> None:
    with open(path, 'w', newline='', encoding='utf-8') as f:
        writer = csv.writer(f, lineterminator='\n')
        writer.writerow(FIELDS)
        for row in sorted(rows, key=lambda r: r[2]):
            writer.writerow(row)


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
    out_dir.mkdir(parents=True, exist_ok=True)
    write_csv(out_dir / '省市区县.csv', upper)
    print(f"Exported 省市区县.csv with {len(upper)} records", file=sys.stderr)
    write_csv(out_dir / '乡镇街道.csv', townships)
    print(f"Exported 乡镇街道.csv with {len(townships)} records", file=sys.stderr)
    write_csv(out_dir / '乡镇街道.revoked.csv', revoked_rows)
    print(f"Exported 乡镇街道.revoked.csv with {len(revoked_rows)} records", file=sys.stderr)


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        description='Build dist/省市区县.csv and dist/乡镇街道*.csv from the dmfw source tables.',
        epilog='Reads dist/dmfw.mca.gov.cn/divisions*.csv; writes to dist/.')
    parser.add_argument('--source', type=Path, default=SOURCE_PATH,
                        help='active divisions (default: dist/dmfw.mca.gov.cn/divisions.csv)')
    parser.add_argument('--revoked-source', type=Path, default=REVOKED_SOURCE_PATH,
                        help='revoked divisions (default: dist/dmfw.mca.gov.cn/divisions.revoked.csv)')
    parser.add_argument('--output-dir', type=Path, default=DIST_DIR,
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
