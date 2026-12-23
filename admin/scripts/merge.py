#!/usr/bin/env python3
"""Merge level,parent,code,type,name CSVs into one table on stdout.

    python admin/scripts/merge.py admin/dmfw.mca.gov.cn/省市区县.csv admin/dmfw.mca.gov.cn/乡镇街道.csv admin/citypopulation.de/台湾.csv > .merged.csv

A file given as FILE@LEVEL gets its level column filled with LEVEL, for files
that do not carry one. split.py is the inverse.
"""

import argparse
import sys
from pathlib import Path
from typing import List, Optional

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from lib.table import FIELDS, read_dicts, write_rows


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        description='Merge administrative division CSVs into one table on stdout.',
        epilog='The inverse is split.py.')
    parser.add_argument('files', nargs='+', metavar='FILE[@LEVEL]',
                        help='CSV to merge; @LEVEL fills the level column for files without one')
    args = parser.parse_args(argv)

    rows = []
    for arg in args.files:
        filename, level = arg.split('@') if '@' in arg else (arg, None)
        # A file given @LEVEL may omit the level column
        required = {'parent', 'code', 'type', 'name'}
        if level is None:
            required.add('level')
        for row in read_dicts(Path(filename), required):
            if level is not None:
                row['level'] = level
            rows.append([row[field] for field in FIELDS])

    write_rows(sys.stdout, FIELDS, rows, sort_key=FIELDS.index('code'))
    return 0


if __name__ == '__main__':
    sys.exit(main())
