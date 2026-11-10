"""Common fetch/cache machinery for the admin/src/ source scripts.

A Source owns one site's cache directory and makes requests with the shared
User-Agent and timeout:

    src = Source('dsec.gov.mo', timeout=300)
    src.download(url, path)
    src.cached_download(url, path)
    page = src.get(url, quote=True)
    data = src.get_json(url, params={'code': '11'})

retry_call wraps a fetch+parse step with exponential backoff when a site needs
more than one attempt.

ParsedSource is for sites crawled one page at a time, where each page's parsed
result is cached as one JSONL record. Subclasses implement fetch(key) and
parse(key, raw); entry(key) handles cache lookup, retries, offline mode and
failure recording, so an interrupted crawl resumes from what it already read.
"""

import json
import ssl
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any, Dict, Optional, Tuple, Type

from lib import paths
from lib.jsonfile import JsonlCache

HEADERS = {'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64)'}


def retry_call(func, *, attempts: int = 3, backoff: float = 1.0,
               max_backoff: float = 10.0,
               retry_on: Tuple[Type[BaseException], ...] = (Exception,)):
    """Call func, retrying retry_on with exponential backoff.

    The last failure is re-raised, so the caller sees the original exception.
    """
    for attempt in range(1, attempts + 1):
        try:
            return func()
        except retry_on:
            if attempt == attempts:
                raise
            time.sleep(min(backoff * 2 ** (attempt - 1), max_backoff))


class Source:
    name = ''
    timeout = 30
    headers = HEADERS
    # Some government sites serve a chain Python's OpenSSL rejects but browsers
    # accept; a source can opt out of verification explicitly.
    verify = True

    def __init__(self, name: str = '', refresh: bool = False,
                 timeout: Optional[float] = None):
        if name:
            self.name = name
        self.refresh = refresh
        if timeout is not None:
            self.timeout = timeout

    @property
    def cache_dir(self) -> Path:
        return paths.CACHE_DIR / self.name

    def _context(self):
        """SSL context used by urllib; None keeps normal verification."""
        if self.verify:
            return None
        context = ssl.create_default_context()
        context.check_hostname = False
        context.verify_mode = ssl.CERT_NONE
        return context

    def get(self, url: str, *, quote: bool = False, params: Optional[dict] = None,
            timeout: Optional[float] = None) -> str:
        """Download a text page."""
        if params:
            url = f'{url}?{urllib.parse.urlencode(params)}'
        if quote:
            # Some pages link non-ASCII paths (ānhuī_shĕng); urllib needs them quoted
            url = urllib.parse.quote(url, safe=':/?=&%')
        print(f'Fetching {url}', file=sys.stderr)
        request = urllib.request.Request(url, headers=self.headers)
        with urllib.request.urlopen(request, timeout=timeout or self.timeout,
                                    context=self._context()) as response:
            return response.read().decode('utf-8')

    def get_json(self, url: str, *, params: Optional[dict] = None,
                 timeout: Optional[float] = None) -> Any:
        """Download and decode a JSON document."""
        return json.loads(self.get(url, params=params, timeout=timeout))

    def download(self, url: str, path: Path, *, timeout: Optional[float] = None) -> None:
        """Download a binary file to path."""
        print(f'Downloading {url}', file=sys.stderr)
        path.parent.mkdir(parents=True, exist_ok=True)
        request = urllib.request.Request(url, headers=self.headers)
        with urllib.request.urlopen(request, timeout=timeout or self.timeout,
                                    context=self._context()) as response:
            path.write_bytes(response.read())

    def cached_text(self, url: str, path: Path) -> str:
        """Return a cached page, downloading and caching it when missing or refreshing."""
        if path.exists() and not self.refresh:
            return path.read_text(encoding='utf-8')
        page = self.get(url, quote=True)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(page, encoding='utf-8', newline='\n')
        return page

    def cached_download(self, url: str, path: Path, *,
                        timeout: Optional[float] = None) -> Path:
        """Download a binary file when missing or refreshing, and return its path."""
        path = Path(path)
        if not path.exists() or self.refresh:
            self.download(url, path, timeout=timeout)
        return path


class ParsedSource(Source):
    """A Source whose parsed page records are cached in one JSONL file."""

    key_field = 'page'
    cache_file = 'pages.jsonl'
    retries = 3

    def __init__(self, name: str = '', refresh: bool = False):
        super().__init__(name, refresh)
        self.cache = JsonlCache(self.cache_dir / self.cache_file)
        self.entries: Dict[str, dict] = {}

    def load(self) -> None:
        """Load cached records, last line per key winning."""
        self.entries.clear()
        for entry in self.cache.records():
            try:
                key = entry[self.key_field]
            except (KeyError, TypeError):
                self.cache.skipped += 1
                continue
            self.entries[key] = entry
        self.cache.report(f'{len(self.entries)} {self.key_field}(s)')

    def fetch(self, key: str) -> str:
        """Download the raw page for key."""
        raise NotImplementedError

    def parse(self, key: str, raw: str) -> dict:
        """Turn the raw page into the record to cache; must carry key_field."""
        raise NotImplementedError

    def entry(self, key: str, offline: bool = False) -> dict:
        """Return the cached record for key, fetching it when needed.

        A successful page is not fetched again unless refresh is set. A failed
        one stays cached as ok=false and is retried on the next run. With
        offline, a missing page is reported, not fetched, and not written, so a
        cache-only rebuild leaves no false failures.
        """
        entry = self.entries.get(key)
        if entry and entry.get('ok') and not self.refresh:
            return entry
        if offline:
            return entry or {self.key_field: key, 'ok': False, 'error': 'not cached'}

        # A long crawl hits transient timeouts; retry briefly before giving up
        try:
            entry = retry_call(lambda: dict(self.parse(key, self.fetch(key)), ok=True),
                               attempts=self.retries)
        except Exception as exc:
            entry = {self.key_field: key, 'ok': False,
                     'error': f'{type(exc).__name__}: {exc}'}
        entry.setdefault(self.key_field, key)
        self.entries[key] = entry
        self.cache.append(entry)
        return entry
