"""Update the MetroMan (metroman.cn) source tables: scrape the city, line and
station pages of the simplified-Chinese site and write the CSVs next to this
script's directory:

    ../cities.csv         one row per city
    ../lines.csv          one row per line
    ../line_stations.csv  ordered stations of every line (with transfers)
    ../stations.csv       one row per station

The site needs no key and serves plain HTML.

    python update.py
"""

import csv
import html
import re
import sys
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

OUT_DIR = Path(__file__).resolve().parent.parent
BASE_URL = 'https://www.metroman.cn'
USER_AGENT = ('Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 '
              '(KHTML, like Gecko) Chrome/142.0.0.0 Safari/537.36')
WORKERS = 4
FETCH_TRIES = 4

CITY_COLUMNS = ['slug', 'name', 'name_en', 'network', 'network_en', 'opened',
                'lines', 'stations', 'length_km']
LINE_COLUMNS = ['city', 'slug', 'name', 'name_en', 'color', 'stations',
                'length_km', 'opened']
LINE_STATION_COLUMNS = ['city', 'line', 'segment', 'sequence', 'station',
                        'station_name', 'station_name_en', 'note', 'transfers']
STATION_COLUMNS = ['city', 'slug', 'name', 'name_en', 'lines']


def fetch(path: str) -> str:
    """Return the decoded HTML page, retrying transient network failures."""
    request = urllib.request.Request(BASE_URL + path, headers={
        'User-Agent': USER_AGENT, 'Accept': 'text/html'})
    for attempt in range(FETCH_TRIES):
        try:
            with urllib.request.urlopen(request, timeout=30) as response:
                return response.read().decode('utf-8')
        except Exception as error:
            if attempt == FETCH_TRIES - 1:
                raise
            print(f'Retry {attempt + 1}/{FETCH_TRIES - 1} for {path}: {error}',
                  file=sys.stderr)
            time.sleep(1 + attempt)


def text(fragment: str) -> str:
    """Strip tags, collapse whitespace and unescape HTML entities."""
    return re.sub(r'\s+', ' ', html.unescape(re.sub(r'<[^>]+>', ' ', fragment))).strip()


def required(pattern, source: str, what: str, flags: int = re.S):
    match = re.search(pattern, source, flags)
    if not match:
        raise ValueError(f'cannot parse {what}')
    return match


def parse_number(value: str) -> str:
    """Normalise a source number such as '36.40' to its plain decimal form."""
    number = float(value)
    return str(int(number)) if number.is_integer() else str(number)


def parse_cities() -> list:
    page = fetch('/cities')
    cards = re.findall(
        r'<a aria-label="([^"]*)"[^>]*href="/cities/([^"]+)"[^>]*'
        r'title="([^"]*)"[^>]*>(.*?)</a>', page, re.S)
    cities = []
    seen = set()
    for _, slug, title, body in cards:
        if slug in seen:
            continue
        seen.add(slug)
        name = required(r'fw-semibold city-name">([^<]+)', body,
                        f'city name for {slug}')
        name_en = required(r'lang="en"[^>]*>([^<]+)', body,
                           f'city English name for {slug}')
        title = html.unescape(title)
        network, sep, network_en = title.partition(' / ')
        if not sep:
            network, network_en = network, ''
        cities.append({
            'slug': slug,
            'name': html.unescape(name.group(1)).strip(),
            'name_en': html.unescape(name_en.group(1)).strip(),
            'network': network.strip(),
            'network_en': network_en.strip(),
        })
    if not cities:
        raise ValueError('no cities found on /cities')
    return cities


def fill_city_facts(city: dict) -> None:
    page = fetch(f'/cities/{city["slug"]}')
    opened = required(r'<span class="opened"><a[^>]*>([^<]+)</a>', page,
                      f'opening date for {city["slug"]}')
    facts = dict(re.findall(
        r'<a href="/rankings/(\w+)"><strong>([\d,.]+)</strong>', page))
    city['opened'] = text(opened.group(1)).removesuffix('通车').strip()
    city['lines'] = parse_number(facts['lines'].replace(',', ''))
    city['stations'] = parse_number(facts['stations'].replace(',', ''))
    city['length_km'] = parse_number(facts['length'].replace(',', ''))


def parse_city_lines(city: dict) -> list:
    page = fetch(f'/cities/{city["slug"]}/lines')
    cards = re.findall(
        r'<a aria-label="([^"]*)"[^>]*href="/cities/([^/]+)/lines/([^"]+)"'
        r'[^>]*>(.*?)</a>', page, re.S)
    lines = []
    seen = set()
    for _, card_city, slug, body in cards:
        if card_city != city['slug'] or slug in seen:
            continue
        seen.add(slug)
        name = required(r'fw-semibold city-name">([^<]+)', body,
                        f'line name for {city["slug"]}/{slug}')
        name_en = required(r'lang="en"[^>]*>([^<]+)', body,
                           f'line English name for {city["slug"]}/{slug}')
        stats = re.findall(r'<span>\s*([^<]*?)\s*</span>', body)
        joined = ' '.join(stats)
        stations = required(r'(\d+)\s*座车站', joined,
                            f'station count for {city["slug"]}/{slug}')
        length = required(r'([\d.]+)\s*公里', joined,
                          f'line length for {city["slug"]}/{slug}')
        lines.append({
            'city': city['slug'],
            'slug': slug,
            'name': html.unescape(name.group(1)).strip(),
            'name_en': html.unescape(name_en.group(1)).strip(),
            'stations': parse_number(stations.group(1)),
            'length_km': parse_number(length.group(1)),
        })
    return lines


def parse_line(line: dict) -> tuple:
    """Fetch a line page and return its updated metadata and station rows."""
    city, slug = line['city'], line['slug']
    page = fetch(f'/cities/{city}/lines/{slug}')
    color = required(r'--line-color:\s*(#[0-9A-Fa-f]{3,8})', page,
                     f'line color for {city}/{slug}')
    facts = required(r'class="city-facts[^"]*">(.*?)</div>', page,
                     f'line facts for {city}/{slug}')
    fact_text = text(facts.group(1))
    opened = required(r'(\d{4}年\d{1,2}月(?:\d{1,2}日)?)', fact_text,
                      f'opening date for {city}/{slug}')
    line['color'] = color.group(1).upper()
    line['opened'] = opened.group(1)

    rows = re.findall(
        r'<tr data-station-name="([^"]*)" data-segment="([^"]*)" '
        r'data-sequence="([^"]*)"[^>]*>(.*?)</tr>', page, re.S)
    stations = []
    for _, segment, sequence, body in rows:
        station = required(
            r'city-path-station" href="/cities/([^/]+)/stations/([^"]+)">'
            r'([^<]+)</a>', body, f'station for {city}/{slug}')
        station_en = required(r'city-path-subname">([^<]*)</span>', body,
                              f'station English name for {city}/{slug}')
        transfer_badges = re.findall(
            r'href="/cities/([^/]+)/lines/([^"]+)"', body)
        note = re.search(r'city-path-note">([^<]*)</span>', body)
        stations.append({
            'city': city,
            'line': slug,
            'segment': segment,
            'sequence': sequence,
            'station': station.group(2),
            'station_name': html.unescape(station.group(3)).strip(),
            'station_name_en': html.unescape(station_en.group(1)).strip(),
            'note': html.unescape(note.group(1)).strip() if note else '',
            'transfers': [transfer_slug for transfer_city, transfer_slug
                          in transfer_badges if transfer_city == city],
        })
    if not stations:
        raise ValueError(f'no stations parsed for {city}/{slug}')
    return line, stations


def write_csv(path: Path, columns: list, rows: list) -> None:
    with path.open('w', encoding='utf-8', newline='') as handle:
        writer = csv.writer(handle, lineterminator='\n')
        writer.writerow(columns)
        writer.writerows(rows)
    print(f'wrote {path.relative_to(OUT_DIR)} ({len(rows)} rows)')


def main() -> None:
    cities = parse_cities()
    with ThreadPoolExecutor(max_workers=WORKERS) as pool:
        for city in pool.map(fill_city_facts, cities):
            pass
        city_lines = list(pool.map(parse_city_lines, cities))
        lines = [line for city_list in city_lines for line in city_list]
        results = list(pool.map(parse_line, lines))

    # Keep city and line order as listed by the site.
    line_order = {}
    for index, line in enumerate(lines):
        line_order[(line['city'], line['slug'])] = index
    line_rows = {}
    station_rows = []
    stations_by_city = {}
    for line, rows in results:
        line_rows[(line['city'], line['slug'])] = rows
        for row in rows:
            if row['city'] not in stations_by_city:
                stations_by_city[row['city']] = {}
            stations = stations_by_city[row['city']]
            entry = stations.setdefault(row['station'], {
                'slug': row['station'],
                'name': row['station_name'],
                'name_en': row['station_name_en'],
                'lines': set(),
            })
            if (entry['name'], entry['name_en']) != (
                    row['station_name'], row['station_name_en']):
                raise ValueError(
                    f'station {row["city"]}/{row["station"]} has conflicting '
                    f'names: {entry["name"]} vs {row["station_name"]}')
            entry['lines'].add((row['city'], row['line']))
            for transfer in row['transfers']:
                key = (row['city'], transfer)
                if key not in line_order:
                    raise ValueError(
                        f'transfer {row["city"]}/{transfer} at '
                        f'{row["city"]}/{row["station"]} is not a listed line')
                entry['lines'].add(key)
        for row in rows:
            station_rows.append({
                **row,
                'transfers': ';'.join(row['transfers']),
            })

    station_rows.sort(key=lambda row: (
        line_order[(row['city'], row['line'])],
        int(row['segment']), int(row['sequence'])))

    for city in cities:
        for slug, station in stations_by_city.get(city['slug'], {}).items():
            ordered = sorted(station['lines'], key=line_order.__getitem__)
            stations_by_city[city['slug']][slug] = {
                **station,
                'lines': ';'.join(line_slug for _, line_slug in ordered),
            }

    city_rows = [[city[column] for column in CITY_COLUMNS]
                 for city in cities]
    line_table = [[line[column] for column in LINE_COLUMNS] for line in lines]

    station_table = []
    for city in cities:
        stations = stations_by_city.get(city['slug'], {})
        for station in stations.values():
            station_table.append([
                city['slug'], station['slug'], station['name'],
                station['name_en'], station['lines']])

    line_station_table = [[row[column] for column in LINE_STATION_COLUMNS]
                          for row in station_rows]

    write_csv(OUT_DIR / 'cities.csv', CITY_COLUMNS, city_rows)
    write_csv(OUT_DIR / 'lines.csv', LINE_COLUMNS, line_table)
    write_csv(OUT_DIR / 'line_stations.csv', LINE_STATION_COLUMNS,
              line_station_table)
    write_csv(OUT_DIR / 'stations.csv', STATION_COLUMNS, station_table)


if __name__ == '__main__':
    main()
