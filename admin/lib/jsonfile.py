"""JSON I/O: whole documents for reference JSONs and append-only records for the caches.

read_json takes an encoding because the DSEC release list is served with a BOM
(utf-8-sig); write_json always writes UTF-8 without BOM, non-ASCII characters
unescaped, and one trailing newline.

JsonlCache is the append-only cache used by the source fetchers: one JSON object
per line, loading skips blank and malformed lines (counting the latter), and
appending is last-line-wins so the caller decides how to merge records.
"""

import json
import sys
from contextlib import nullcontext
from pathlib import Path
from typing import Any, Iterator, Union


def read_json(path: Union[str, Path], *, encoding: str = 'utf-8') -> Any:
    return json.loads(Path(path).read_text(encoding=encoding))


def write_json(path: Union[str, Path], value: Any) -> Path:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False) + '\n',
                    encoding='utf-8', newline='\n')
    return path


class JsonlCache:
    def __init__(self, path: Path, lock=None):
        self.path = path
        self.lock = lock
        self.skipped = 0

    def records(self) -> Iterator[dict]:
        """Yield each parsed object, counting lines that are not valid JSON."""
        if not self.path.exists():
            return
        with open(self.path, encoding='utf-8') as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                try:
                    yield json.loads(line)
                except ValueError:
                    self.skipped += 1

    def append(self, record: dict) -> None:
        """Append one record; callers that write concurrently pass a lock."""
        with (self.lock or nullcontext()):
            self.path.parent.mkdir(parents=True, exist_ok=True)
            with open(self.path, 'a', encoding='utf-8') as f:
                f.write(json.dumps(record, ensure_ascii=False) + '\n')

    def report(self, counted: str) -> None:
        """Print ``Cache: <counted>``, plus the skipped-line count when nonzero."""
        message = f'Cache: {counted}'
        if self.skipped:
            message += f', {self.skipped} malformed line(s) skipped'
        print(message, file=sys.stderr)
