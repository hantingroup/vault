#!/usr/bin/env python3
"""Run every post-processing builder, writing the repository tables to admin/dist/.

Inputs are the source tables under admin/dist/, one subdirectory per source; run the source fetchers in
admin/src/ first when their data needs refreshing. This script only relates and
formats what the sources produced:

    mainland.py          dist/dmfw.mca.gov.cn/divisions*.csv  -> dist/省市区县.csv, 乡镇街道.csv, 乡镇街道.revoked.csv
    macau.py             dist/dsec.gov.mo/districts.csv       -> dist/澳门.csv
    taiwan_hongkong.py   dist/citypopulation.de/*.csv         -> dist/台湾.csv, 香港.csv

Usage (from admin/build or anywhere):
    python build/build.py
    python build/build.py --only mainland macau
"""

import argparse
import subprocess
import sys
from pathlib import Path
from typing import List, Optional

ROOT = Path(__file__).resolve().parent          # build
BUILDERS = ['mainland', 'macau', 'taiwan_hongkong']


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description='Build every table in admin/dist/.')
    parser.add_argument('--only', nargs='+', choices=BUILDERS, metavar='BUILDER',
                        help=f'run only these builders ({", ".join(BUILDERS)})')
    args = parser.parse_args(argv)

    for name in args.only or BUILDERS:
        script = ROOT / f'{name}.py'
        print(f'== {name} ==', file=sys.stderr)
        result = subprocess.run([sys.executable, str(script)], cwd=ROOT)
        if result.returncode:
            return result.returncode
    return 0


if __name__ == '__main__':
    sys.exit(main())
