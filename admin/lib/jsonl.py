"""Append-only JSONL cache shared by the source fetchers.

Records are one JSON object per line. Loading skips blank and malformed lines
and counts the malformed ones so the caller can report them. Appending is
append-only and last-line-wins; the caller decides how to merge records.
"""

import json
import sys
from contextlib import nullcontext
from pathlib import Path
from typing import Iterator, Optional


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
