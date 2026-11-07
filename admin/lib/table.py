"""CSV table I/O shared by the fetchers, builders and merge/split tools.

Repository tables use the five columns in FIELDS; source tables (dmfw's
divisions, DSEC's districts, citypopulation's page rows) have their own columns
and use the lower-level write_rows/read_dicts.
"""

import csv
import sys
from pathlib import Path
from typing import Iterable, List, Optional, Sequence, Union

FIELDS = ['level', 'parent', 'code', 'type', 'name']

Target = Union[str, Path, object]


def read_dicts(path: Path, required: Iterable[str] = ()) -> List[dict]:
    """Read a CSV into dicts, raising when a required column is missing.

    Uses the header rather than the first row, so an empty table is checked
    the same way as a populated one.
    """
    with open(path, newline='', encoding='utf-8') as f:
        reader = csv.DictReader(f)
        missing = set(required) - set(reader.fieldnames or [])
        if missing:
            raise ValueError(f'{path}: missing column(s): {", ".join(sorted(missing))}')
        return list(reader)


def write_rows(target: Target, fields: Sequence[str], rows: Iterable[Sequence],
               *, sort_key: Optional[int] = None) -> None:
    """Write rows to a path or an open text stream.

    sort_key sorts by that column index (used for codes). Paths get their parent
    directory created; streams are left open for the caller.
    """
    close = False
    if isinstance(target, (str, Path)):
        target = Path(target)
        target.parent.mkdir(parents=True, exist_ok=True)
        target = open(target, 'w', newline='', encoding='utf-8')
        close = True
    try:
        writer = csv.writer(target, lineterminator='\n')
        writer.writerow(fields)
        if sort_key is not None:
            rows = sorted(rows, key=lambda row: row[sort_key])
        writer.writerows(rows)
    finally:
        if close:
            target.close()


def write_table(path: Path, rows: List[List[str]], *,
                unique: bool = True, counts: bool = True) -> None:
    """Write one repository table, sorted by code.

    unique raises on a repeated code rather than silently keeping both rows.
    counts prints the level/type breakdown to stderr.
    """
    if unique:
        seen = {}
        for _, _, code, _, name in rows:
            if code in seen:
                raise ValueError(f'{Path(path).name}: duplicate code {code}: '
                                 f'{seen[code]} / {name}')
            seen[code] = name

    write_rows(path, FIELDS, rows, sort_key=FIELDS.index('code'))
    print(f'{len(rows)} rows -> {path}', file=sys.stderr)
    if counts:
        tally = {}
        for level, _, _, type_, _ in rows:
            tally[(level, type_)] = tally.get((level, type_), 0) + 1
        for (level, type_), n in sorted(tally.items()):
            print(f'  level {level} {type_ or "(none)"}: {n}', file=sys.stderr)
