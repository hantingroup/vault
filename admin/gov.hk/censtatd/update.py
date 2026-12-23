"""Extract the 2021 Population Census geographic statistics published by C&SD.

The census thematic site distributes one ZIP per geography. Each ZIP holds a
single CSV whose first rows are bilingual headers, followed by a field-code row
and then the data. SSUG is Big5; the others are UTF-8 with a BOM.

Downloaded and written (all under admin/gov.hk/censtatd/):

    DC_21C.zip       dc.csv                 18 District Council districts
    DCCA_21C.zip     dcca.csv               452 Constituency Areas
    STPUG_21C.zip    stpug.csv              Small Tertiary Planning Unit Groups
    SSUG_21C.zip     ssug.csv               Small Subunit Groups
    LTPUG_21C.zip    ltpg.csv               Large Tertiary Planning Unit Groups
    LSUG_21C.zip     lsug.csv               Large Subunit Groups
    HMA_BG_21C.zip   hma.*.csv              building groups, DCD, HMA, LSUG,
                                            whole territory

Each data table uses the census file's own field codes as the header, so the
columns are stable and unique. columns.csv records, for every table and column,
the field code plus the Chinese/English group and subheader text. tables.csv
records the source ZIP/member, encoding and row/column counts.

The ZIPs are cached in admin/gov.hk/censtatd/.cache/.

Usage (from repository root):
    python admin/gov.hk/censtatd/update.py
    python admin/gov.hk/censtatd/update.py --refresh
"""

import argparse
import csv
import io
import re
import sys
import zipfile
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple

ADMIN_DIR = Path(__file__).resolve().parent
while not (ADMIN_DIR / 'lib' / 'paths.py').exists():
    ADMIN_DIR = ADMIN_DIR.parent
sys.path.insert(0, str(ADMIN_DIR))
from lib import paths, table
from lib.source import Source, retry_call

BASE = 'https://www.census2021.gov.hk/doc'
SOURCE = Source('censtatd.gov.hk', timeout=180)
OUT_DIR = paths.source_dir('censtatd.gov.hk')

# (ZIP name, member name, output table name)
ZIPS = [
    ('DC_21C', 'DC_21C.CSV', 'dc'),
    ('DCCA_21C', 'DCCA_21C.CSV', 'dcca'),
    ('STPUG_21C', 'STPUG_21C.CSV', 'stpug'),
    ('SSUG_21C', 'SSUG_21C.csv', 'ssug'),
    ('LTPUG_21C', 'LTPUG_21C.CSV', 'ltpg'),
    ('LSUG_21C', 'LSUG_21C.csv', 'lsug'),
]

HMA_MEMBERS = [
    ('BuildingGroup.CSV', 'hma.building_group'),
    ('DCD.CSV', 'hma.dcd'),
    ('HousingMarketArea.CSV', 'hma.housing_market_area'),
    ('LSUG.CSV', 'hma.lsug'),
    ('WholeTerritory.CSV', 'hma.whole_territory'),
]

FIELD_RE = re.compile(r'^[a-z][a-z0-9_]*$')
FOOTER_RE = re.compile(r'^(註解|註|Note|Notes|資料來源|Source)')


def download(name: str, refresh: bool = False) -> Path:
    path = SOURCE.cache_dir / f'{name}.zip'
    retry_call(lambda: SOURCE.cached_download(f'{BASE}/{name}.zip', path),
               attempts=3)
    return path


def member_text(path: Path, member: str) -> Tuple[str, str]:
    """Read one ZIP member, detecting SSUG's Big5 encoding."""
    with zipfile.ZipFile(path) as archive:
        names = {name.lower(): name for name in archive.namelist()}
        raw = archive.read(names[member.lower()])
    for encoding in ('utf-8-sig', 'big5', 'cp950'):
        try:
            return raw.decode(encoding), encoding
        except UnicodeDecodeError:
            continue
    return raw.decode('utf-8', errors='replace'), 'utf-8'


def code_row(rows: Sequence[Sequence[str]]) -> int:
    """Index of the row made only of lower-case field codes."""
    for index, row in enumerate(rows):
        cells = [cell.strip() for cell in row if cell.strip()]
        if len(cells) >= 2 and all(FIELD_RE.match(cell) for cell in cells):
            return index
    raise ValueError('field-code row not found')


def footer_index(rows: List[List[str]], start: int) -> int:
    """First note/source row after the data, or the end of the file."""
    for index in range(start, len(rows)):
        first = rows[index][0].strip() if rows[index] else ''
        if FOOTER_RE.match(first):
            return index
    return len(rows)


def extract(rows: List[List[str]], name: str) -> Tuple[List[str], List[Dict[str, str]],
                                                       List[List[str]]]:
    """Split rows into field names, column metadata and data."""
    codes = code_row(rows)
    header_rows = rows[:codes]
    fields: List[str] = []
    columns: List[Dict[str, str]] = []
    for index, raw in enumerate(rows[codes]):
        field = raw.strip() or f'column_{index}'
        if field in fields:
            field = f'{field}_{index}'
        fields.append(field)

        def cell(row_index: int) -> str:
            return (header_rows[row_index][index].strip()
                    if row_index < len(header_rows)
                    and index < len(header_rows[row_index]) else '')

        columns.append({
            'table': name, 'column': str(index), 'field': field,
            'zh': cell(0), 'en': cell(1), 'zh_sub': cell(2), 'en_sub': cell(3),
        })

    data = []
    for row in rows[codes + 1:footer_index(rows, codes + 1)]:
        if not any(cell.strip() for cell in row):
            continue
        data.append((list(row) + [''] * len(fields))[:len(fields)])
    return fields, columns, data


def write_table(name: str, rows: List[List[str]], source_zip: str,
                source_member: str, encoding: str,
                columns_out: List[Dict[str, str]],
                index_out: List[Dict[str, str]]) -> None:
    fields, columns, data = extract(rows, name)
    path = OUT_DIR / f'{name}.csv'
    table.write_rows(path, fields, data)
    columns_out.extend(columns)
    index_out.append({
        'table': name, 'source_zip': source_zip,
        'source_member': source_member, 'encoding': encoding,
        'rows': str(len(data)), 'columns': str(len(fields)),
    })
    print(f'{len(data)} rows x {len(fields)} columns -> {path}', file=sys.stderr)


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        description='Extract C&SD 2021 census geographic statistics.')
    parser.add_argument('--refresh', action='store_true',
                        help='redownload the census ZIPs')
    args = parser.parse_args(argv)

    SOURCE.refresh = args.refresh
    columns_out: List[Dict[str, str]] = []
    index_out: List[Dict[str, str]] = []

    for zip_name, member, name in ZIPS:
        text, encoding = member_text(download(zip_name, args.refresh), member)
        rows = list(csv.reader(io.StringIO(text)))
        write_table(name, rows, f'{zip_name}.zip', member, encoding,
                    columns_out, index_out)

    hma = download('HMA_BG_21C', args.refresh)
    for member, name in HMA_MEMBERS:
        text, encoding = member_text(hma, member)
        rows = list(csv.reader(io.StringIO(text)))
        write_table(name, rows, 'HMA_BG_21C.zip', member, encoding,
                    columns_out, index_out)

    table.write_dicts(OUT_DIR / 'columns.csv', columns_out,
                      ['table', 'column', 'field', 'zh', 'en', 'zh_sub', 'en_sub'])
    table.write_dicts(OUT_DIR / 'tables.csv', index_out,
                      ['table', 'source_zip', 'source_member', 'encoding',
                       'rows', 'columns'])
    print(f'{len(index_out)} tables -> {OUT_DIR}', file=sys.stderr)
    return 0


if __name__ == '__main__':
    sys.exit(main())
