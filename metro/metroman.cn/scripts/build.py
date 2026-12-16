"""Build per-city metro JSON files from the MetroMan source tables
(cities.csv, lines.csv, line_stations.csv) into ../dist/<城市名>.json.

The output follows the repository's city-file format: an object mapping line
names to ordered station lists. Lines with branches become
{"主线": [...], "支线": [<junction>, ...]}; separately operated sections
("分段起点") become {"第一段": [...], "第二段": [...]}. Repeated loop terminal
stations are listed once.

    python build.py
"""

import csv
import json
from collections import defaultdict
from pathlib import Path

OUT_DIR = Path(__file__).resolve().parent.parent
DIST_DIR = OUT_DIR / 'dist'

SEGMENT_LABELS = ['第一段', '第二段', '第三段', '第四段']


def read_csv(name: str) -> list:
    with (OUT_DIR / name).open(encoding='utf-8', newline='') as handle:
        return list(csv.DictReader(handle))


def dedupe(stations: list) -> list:
    seen = set()
    result = []
    for station in stations:
        if station not in seen:
            seen.add(station)
            result.append(station)
    return result


def segment_value(rows_by_segment: dict) -> object:
    """Turn a line's per-segment station rows into its JSON value."""
    segments = sorted(rows_by_segment, key=int)
    stations = {
        segment: dedupe([row['station_name']
                         for row in sorted(rows_by_segment[segment],
                                           key=lambda row: int(row['sequence']))])
        for segment in segments
    }
    if len(segments) == 1:
        return stations[segments[0]]

    notes = [row['note'] for segment in segments
             for row in rows_by_segment[segment] if row['note']]
    branch_note = next((note for note in notes
                        if note.startswith('支线接自')), None)
    if branch_note:
        junction = branch_note.removeprefix('支线接自')
        value = {'主线': stations[segments[0]]}
        branch_segments = segments[1:]
        for index, segment in enumerate(branch_segments, start=1):
            branch = stations[segment]
            if junction and (not branch or branch[0] != junction):
                branch = [junction] + branch
            key = '支线' if len(branch_segments) == 1 else f'支线{index}'
            value[key] = branch
        return value

    if len(segments) > len(SEGMENT_LABELS):
        raise ValueError(f'too many segments: {len(segments)}')
    return {SEGMENT_LABELS[index]: stations[segment]
            for index, segment in enumerate(segments)}


def dump_string(value: str) -> str:
    return json.dumps(value, ensure_ascii=False)


def dump_array(stations: list) -> str:
    if not stations:
        return '[ ]'
    return '[ ' + ', '.join(dump_string(station) for station in stations) + ' ]'


def dump_line(name: str, value, indent: str) -> str:
    if isinstance(value, list):
        return f'{indent}{dump_string(name)}: {dump_array(value)}'
    parts = []
    for key, stations in value.items():
        parts.append(f'{indent}\t{dump_string(key)}: {dump_array(stations)}')
    body = ',\n'.join(parts)
    return f'{indent}{dump_string(name)}: {{\n{body}\n{indent}}}'


def dump_city(lines: dict) -> str:
    if not lines:
        return '{}\n'
    body = ',\n'.join(dump_line(name, value, '\t')
                      for name, value in lines.items())
    return '{\n' + body + '\n}\n'


def main() -> None:
    cities = read_csv('cities.csv')
    lines = read_csv('lines.csv')
    station_rows = read_csv('line_stations.csv')

    rows_by_line = defaultdict(lambda: defaultdict(list))
    for row in station_rows:
        rows_by_line[(row['city'], row['line'])][row['segment']].append(row)

    lines_by_city = defaultdict(list)
    for line in lines:
        lines_by_city[line['city']].append(line)

    DIST_DIR.mkdir(exist_ok=True)
    for city in cities:
        output = {}
        for line in lines_by_city[city['slug']]:
            segments = rows_by_line[(city['slug'], line['slug'])]
            if not segments:
                raise ValueError(
                    f'no stations for {city["slug"]}/{line["slug"]}')
            output[line['name']] = segment_value(segments)
        path = DIST_DIR / f'{city["name"]}.json'
        path.write_text(dump_city(output), encoding='utf-8', newline='\n')
        print(f'wrote {path.relative_to(OUT_DIR)} ({len(output)} lines)')


if __name__ == '__main__':
    main()
