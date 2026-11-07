"""Fetch the mainland administrative division hierarchy from dmfw.mca.gov.cn.

Writes two source-faithful tables with the same columns:

    dist/dmfw.mca.gov.cn/divisions.csv          active divisions
    dist/dmfw.mca.gov.cn/divisions.revoked.csv  divisions with a revocation marker

    code,level,type,name,revoked

`level` is the level the API reports, `name` is the name exactly as fetched
(revoked divisions keep their 「（撤销）」 marker), and `revoked` is 1 when the
name carries that marker. Rows whose name is marked revoked go only to the
.revoked table. When the API returns several names for one code (a town and a
farm merged into one code), only the first is written: the others repeat the
same code rather than being divisions of their own.

Cache: parsed nodes live in admin/.cache/dmfw.mca.gov.cn/cache.jsonl, one JSON
object per line:

    {"kind": "node", "code": "130102", "names": ["长安区"], "level": 3,
     "type": "市辖区", "children": ["130102001", ...], "fetched": 1}
    {"kind": "fetch", "code": "1301", "max_level": 2, "ok": true}

Each node is stored once, with its own metadata, its child codes and the number
of levels below it that have been fetched successfully (`fetched`); a fetch
record says which (code, maxLevel) request succeeded or failed. Responses are
not stored, so resuming a crawl knows exactly what is done and what still has
to be requested. A failed request stays recorded as ok=false and is retried on
the next run.

Level/parent derivation, name marking, and splitting revoked divisions into a
separate table belong to admin/build/, not here. --fresh clears the cache and
refetches everything.
"""

import csv
import argparse
import json
import re
import sys
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import requests
from pydantic import BaseModel, model_validator
from tenacity import retry, stop_after_attempt, wait_exponential, retry_if_exception_type

SRC_DIR = Path(__file__).resolve().parent       # src
ADMIN_DIR = SRC_DIR.parent                      # admin

API_URL = 'https://dmfw.mca.gov.cn/9095/xzqh/getList'
HEADERS = {
    'User-Agent': ('Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 '
                   '(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36'),
    'Referer': 'https://dmfw.mca.gov.cn/',
}
MAX_WORKERS = 6
OUTPUT_PATH = ADMIN_DIR / 'dist' / 'dmfw.mca.gov.cn' / 'divisions.csv'
CACHE_DIR = ADMIN_DIR / '.cache' / 'dmfw.mca.gov.cn'
CACHE_PATH = CACHE_DIR / 'cache.jsonl'
# Revoked township-level divisions, e.g. 「北关街道（撤销）」 or 「岭上乡（2021年撤销）」
REVOKED_PATTERN = re.compile(r'（[^）]*撤[销分][^）]*）')
# Municipalities have no prefecture level; they are expanded by province code
MUNICIPALITY_CODES = {'11', '12', '31', '50'}

# Every name seen for a code, primary name first; some codes merge a town and a
# farm and come back with several names (659001100: 北泉镇 / 石北泉镇 /
# 石总场北泉镇) and the API has no field that tells them apart.
ALIASES: Dict[str, List[str]] = {}
# code -> parsed node record
NODES: Dict[str, dict] = {}
# code -> highest maxLevel fetched successfully
FETCHED: Dict[str, int] = {}
CACHE_LOCK = threading.RLock()
BAR_WIDTH = 30
NOTE_WIDTH = 26


class Node(BaseModel):
    code: str
    name: str
    level: int          # from the API; unused by the main logic
    type: str
    children: List['Node'] = []

    @model_validator(mode='before')
    @classmethod
    def preprocess(cls, data):
        if isinstance(data, dict):
            if data.get('code') == '00':
                data['name'] = '全国'
            # Taiwan province comes back as a placeholder without a code
            if data.get('name') == '台湾省':
                data['code'] = '71'
                data['children'] = []
            if not isinstance(data.get('children'), list):
                data['children'] = []
        return data


def load_cache() -> None:
    """Load parsed nodes and fetch status, skipping malformed lines."""
    if not CACHE_PATH.exists():
        return
    skipped = 0
    with open(CACHE_PATH, encoding='utf-8') as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                record = json.loads(line)
            except ValueError:
                skipped += 1
                continue
            kind = record.get('kind')
            try:
                if kind == 'node':
                    merge_node(record)
                elif kind == 'fetch' and record.get('ok'):
                    code = record['code']
                    FETCHED[code] = max(FETCHED.get(code, -1), int(record['max_level']))
            except (KeyError, TypeError, ValueError):
                skipped += 1
    message = f'Cache: {len(NODES)} node(s), {len(FETCHED)} fetched request(s)'
    if skipped:
        message += f', {skipped} malformed line(s) skipped'
    print(message, file=sys.stderr)


def save_record(record: dict) -> None:
    """Append one record; the loader keeps the last line per node."""
    with CACHE_LOCK:
        CACHE_PATH.parent.mkdir(parents=True, exist_ok=True)
        with open(CACHE_PATH, 'a', encoding='utf-8') as f:
            f.write(json.dumps(record, ensure_ascii=False) + '\n')


def merge_node(record: dict) -> None:
    """Merge a node record into the cache; deeper expansions win."""
    code = record['code']
    names = [name for name in record.get('names') or [] if name]
    current = NODES.get(code)
    if current is None:
        NODES[code] = {
            'code': code,
            'names': names,
            'level': record.get('level'),
            'type': record.get('type') or '',
            'children': list(record.get('children') or []),
            'fetched': int(record.get('fetched') or 0),
        }
    else:
        for name in names:
            if name not in current['names']:
                current['names'].append(name)
        fetched = int(record.get('fetched') or 0)
        if fetched >= current['fetched']:
            current['children'] = list(record.get('children') or [])
            current['fetched'] = fetched
        if record.get('level') is not None:
            current['level'] = record['level']
        if record.get('type'):
            current['type'] = record['type']
    aliases = ALIASES.setdefault(code, [])
    for name in names:
        if name not in aliases:
            aliases.append(name)


def flatten(node: Node, max_level: int) -> List[dict]:
    """Turn a response into one record per node, marking what the response revealed.

    A node at depth d has fetched (max_level - d) levels below it; a node at the
    response's bottom (depth == max_level) only appears as a leaf, so its
    children are not overwritten in the cache.
    """
    records: List[dict] = []

    def visit(current: Node, depth: int) -> None:
        revealed = depth < max_level
        records.append({
            'kind': 'node',
            'code': current.code,
            'names': [current.name] if current.name else [],
            'level': current.level,
            'type': current.type,
            'children': [child.code for child in current.children] if revealed else [],
            'fetched': max_level - depth if revealed else 0,
        })
        for child in current.children:
            visit(child, depth + 1)

    visit(node, 0)
    return records


def rebuild(code: str, path: Optional[set] = None) -> Node:
    """Rebuild a Node subtree from the parsed cache."""
    record = NODES[code]
    path = (path or set()) | {code}
    children = [rebuild(child, path) for child in record['children']
                if child in NODES and child not in path]
    return Node(code=record['code'],
                name=record['names'][0] if record['names'] else '',
                level=int(record.get('level') or 0),
                type=record.get('type') or '',
                children=children)


@retry(
    stop=stop_after_attempt(5),
    wait=wait_exponential(multiplier=1, min=1, max=10),
    retry=retry_if_exception_type((requests.exceptions.RequestException, ValueError)),
    reraise=True
)
def request_node(code: str, max_level: int) -> dict:
    resp = requests.get(API_URL, params={'code': code, 'trimCode': True, 'maxLevel': max_level},
                        headers=HEADERS, timeout=30)
    resp.raise_for_status()
    payload = resp.json()
    if not payload.get('data'):
        raise ValueError(f"Unexpected response for {code}: {payload}")
    return payload['data']


def fetch_node(code: str, max_level: int, refresh: bool = False) -> Node:
    """Return a node, rebuilt from the cache when that level was already fetched.

    maxLevel is the number of levels below the requested node, capped by the
    server at 3:
        getList('00',     3) -> provinces, prefectures and counties (245 KB, all of them)
        getList('1301',   2) -> 石家庄's counties and townships
        getList('110102', 1) -> 西城区's townships
    Requests above prefecture level stop at counties, so townships are fetched
    per prefecture or county; a single prefecture returns all of its counties
    and townships at once.
    """
    if not refresh and FETCHED.get(code, -1) >= max_level:
        return rebuild(code)
    try:
        data = request_node(code, max_level)
    except Exception as exc:
        save_record({'kind': 'fetch', 'code': code, 'max_level': max_level,
                     'ok': False, 'error': f'{type(exc).__name__}: {exc}'})
        raise
    node = Node.model_validate(data)
    with CACHE_LOCK:
        for record in flatten(node, max_level):
            merge_node(record)
            save_record(record)
        save_record({'kind': 'fetch', 'code': code, 'max_level': max_level, 'ok': True})
        FETCHED[code] = max(FETCHED.get(code, -1), max_level)
    return node


def collect(nodes: Dict[str, Node], node: Node) -> None:
    """Add a node and its descendants to nodes, recording every name seen."""
    names = ALIASES.setdefault(node.code, [])
    if node.name not in names:
        names.append(node.name)
    nodes[node.code] = node
    for child in node.children:
        collect(nodes, child)


def render_progress(done: int, total: int, note: str = '') -> None:
    if total:
        filled = BAR_WIDTH * done // total
        percent = done * 100 // total
    else:
        filled, percent = BAR_WIDTH, 100
    bar = '█' * filled + '░' * (BAR_WIDTH - filled)
    print(f'\r{bar} {done}/{total} ({percent:3d}%) {note[:NOTE_WIDTH]:<{NOTE_WIDTH}}',
          end='', file=sys.stderr, flush=True)
    if done == total:
        print(file=sys.stderr)


def expand(codes: List[str], max_level: int) -> Tuple[Dict[str, Node], List[str]]:
    """Expand codes concurrently; failing codes are returned rather than raised."""
    result: Dict[str, Node] = {}
    errors: List[Tuple[str, Exception]] = []

    def work(code: str):
        try:
            return code, fetch_node(code, max_level), None
        except Exception as exc:
            return code, None, exc

    total = len(codes)
    with ThreadPoolExecutor(MAX_WORKERS) as pool:
        for index, (code, node, exc) in enumerate(pool.map(work, codes), start=1):
            if exc is not None:
                errors.append((code, exc))
                render_progress(index, total, f'{code} FAILED')
            else:
                result[code] = node
                render_progress(index, total, f'{code} {node.name}')

    if errors:
        print(f"{len(errors)} node(s) failed:", file=sys.stderr)
        for code, exc in errors:
            print(f"  {code}: {exc}", file=sys.stderr)
    return result, [code for code, _ in errors]


FIELDS = ['code', 'level', 'type', 'name', 'revoked']


def write_csv(path: Path, fields: List[str], rows: List[tuple]) -> None:
    code_index = fields.index('code')
    with open(path, 'w', newline='', encoding='utf-8') as f:
        writer = csv.writer(f, lineterminator='\n')
        writer.writerow(fields)
        for row in sorted(rows, key=lambda r: r[code_index]):
            writer.writerow(row)


def revoked_path(path: Path) -> Path:
    """Sibling table for revoked rows: divisions.csv -> divisions.revoked.csv."""
    return path.with_name(f'{path.stem}.revoked{path.suffix}')


def export_csv(nodes: Dict[str, Node], path: Path = OUTPUT_PATH) -> None:
    """Write divisions.csv and divisions.revoked.csv, splitting by the revocation marker.

    A code returned with several names keeps only its first name; the others
    are repeats of the same code and are dropped.
    """
    active, revoked = [], []
    for node in nodes.values():
        names = ALIASES.get(node.code) or [node.name]
        name = names[0]
        row = [node.code, str(node.level), node.type, name,
               '1' if REVOKED_PATTERN.search(name) else '']
        (revoked if row[-1] else active).append(row)
    write_csv(path, FIELDS, active)
    print(f"Exported {len(active)} records -> {path}", file=sys.stderr)
    path = revoked_path(path)
    write_csv(path, FIELDS, revoked)
    print(f"Exported {len(revoked)} revoked records -> {path}", file=sys.stderr)


def report_aliases() -> None:
    """List codes the API returned with several names; only the first is written."""
    duplicates = {code: names for code, names in ALIASES.items() if len(names) > 1}
    if duplicates:
        print("Codes returned with several names (only the first is written):",
              file=sys.stderr)
    for code in sorted(duplicates):
        print(f"  {code}: {' | '.join(duplicates[code])}", file=sys.stderr)


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        description='Fetch the mainland administrative division hierarchy from dmfw.mca.gov.cn.',
        epilog='Writes divisions.csv and divisions.revoked.csv '
               '(code,level,type,name,revoked).')
    parser.add_argument('--fresh', action='store_true',
                        help='delete the parsed cache and refetch every node')
    parser.add_argument('-o', '--output', type=Path, default=OUTPUT_PATH,
                        help='write CSV here (default: dist/dmfw.mca.gov.cn/divisions.csv)')
    args = parser.parse_args(argv)

    if args.fresh:
        CACHE_PATH.unlink(missing_ok=True)
        print(f"Removed cache: {CACHE_PATH}", file=sys.stderr)

    args.output.parent.mkdir(parents=True, exist_ok=True)
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    load_cache()

    nodes: Dict[str, Node] = {}
    failures: List[str] = []

    print("Step 1: Fetch provinces, prefectures and counties (maxLevel=3)", file=sys.stderr)
    collect(nodes, fetch_node('00', 3))

    # Municipalities have no prefecture level and are requested by province code
    expand_codes = sorted(
        code for code in nodes
        if len(code) == 4 or (len(code) == 2 and code in MUNICIPALITY_CODES)
    )
    print(f"Step 2: Expand {len(expand_codes)} prefecture-level nodes (maxLevel=2)", file=sys.stderr)
    expanded, failed = expand(expand_codes, 2)
    failures += failed
    covered = set()
    for node in expanded.values():
        collect(nodes, node)
        covered.update(child.code for child in node.children)
        # Counties with no townships below them are retried individually in step 3
        counties = [c for c in node.children if len(c.code) == 6]
        if counties and not any(c.children for c in counties):
            covered.difference_update(c.code for c in counties)

    county_codes = sorted(code for code in nodes if len(code) == 6 and code not in covered)
    print(f"Step 3: Expand {len(county_codes)} remaining county-level nodes (maxLevel=1)", file=sys.stderr)
    expanded, failed = expand(county_codes, 1)
    failures += failed
    for node in expanded.values():
        collect(nodes, node)

    export_csv(nodes, args.output)
    report_aliases()

    if failures:
        print(f"{len(failures)} node(s) missing; rerun to retry only these "
              f"(cache: {CACHE_PATH}).", file=sys.stderr)
        return 1
    print("All done.", file=sys.stderr)
    return 0


if __name__ == '__main__':
    sys.exit(main())
