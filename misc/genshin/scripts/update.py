"""Update the Genshin Impact character table: download character data from
Project Amber (gi.yatta.moe) and write ../characters.csv.

Names in Chinese, English and Japanese come from the three localized avatar
lists; titles, constellations, affiliations and voice actors come from the
Chinese detail endpoint. The API needs no key.

    python update.py
"""

import csv
import datetime
import http.client
import json
import sys
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

CSV_PATH = Path(__file__).resolve().parent.parent / 'characters.csv'
BASE_URL = 'https://gi.yatta.moe/api/v2'
USER_AGENT = ('Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 '
              '(KHTML, like Gecko) Chrome/142.0.0.0 Safari/537.36')
# Name lists to fetch; the keys are the language codes used by the API
LANGUAGES = ('CHS', 'EN', 'JP')
# Columns of the output table
COLUMNS = ['角色', '英文名', '日文名', '稀有度', '元素', '武器', '地区', '所属',
           '称号', '命之座', '生日', '体型', '中文CV', '日文CV', '实装日期']
# API codes to Chinese labels
ELEMENT_CN = {
    'Fire': '火', 'Water': '水', 'Wind': '风', 'Electric': '雷',
    'Ice': '冰', 'Rock': '岩', 'Grass': '草',
}
BODY_TYPE_CN = {
    'MALE': '成男', 'FEMALE': '成女', 'BOY': '少男',
    'GIRL': '少女', 'LADY': '成女', 'LOLI': '萝莉',
}
# Project Amber groups characters by nation or faction; the labels are its
# own, not the game's in-game affiliation field (which is the 所属 column)
REGION_CN = {
    'MONDSTADT': '蒙德', 'LIYUE': '璃月', 'INAZUMA': '稻妻', 'SUMERU': '须弥',
    'FONTAINE': '枫丹', 'NATLAN': '纳塔', 'SNEZHNAYA': '至冬',
    'FATUI': '愚人众', 'RANGER': '其他', 'OMNI_SCOURGE': '寰宇劫灭',
    'MAINACTOR': '主角', 'NODKRAI': '挪德卡莱', 'NODKRAI_ZIBAI': '兹白',
    'HVISION': '魔女会', 'SNEZHNAYA_STAR': '至冬',
}
# Placeholder used by Project Amber for an unknown value
PLACEHOLDER = '——'
# Concurrent detail requests and their retry policy
DETAIL_WORKERS = 4
FETCH_TRIES = 5
# Release timestamps are in UTC; the game's calendar follows UTC+8
CHINA_TZ = datetime.timezone(datetime.timedelta(hours=8))


def fetch_json(url: str):
    """Return the decoded JSON body, retrying transient network failures."""
    request = urllib.request.Request(url, headers={
        'User-Agent': USER_AGENT, 'Accept': 'application/json'})
    for attempt in range(FETCH_TRIES):
        try:
            with urllib.request.urlopen(request, timeout=30) as response:
                payload = json.load(response)
            if payload.get('response') != 200:
                raise RuntimeError(f'API returned {payload.get("response")}: {url}')
            return payload['data']
        except (OSError, http.client.HTTPException, RuntimeError,
                ValueError) as error:
            if attempt == FETCH_TRIES - 1:
                raise
            print(f'Retry {attempt + 1}/{FETCH_TRIES - 1} for {url}: {error}',
                  file=sys.stderr)
            time.sleep(1 + attempt)


def fetch_lists():
    """Return the avatar lists of every language, keyed by language code."""
    return {lang: fetch_json(f'{BASE_URL}/{lang}/avatar') for lang in LANGUAGES}


def fetch_details(ids):
    """Return the Chinese detail of every avatar, keyed by id."""
    def get(avatar_id):
        return avatar_id, fetch_json(f'{BASE_URL}/CHS/avatar/{avatar_id}')
    with ThreadPoolExecutor(max_workers=DETAIL_WORKERS) as pool:
        return dict(pool.map(get, ids))


def clean(value) -> str:
    """Turn a missing value or Project Amber's placeholder into an empty string."""
    if value is None or value == PLACEHOLDER:
        return ''
    return str(value).strip()


def format_birthday(birthday) -> str:
    month, day = birthday
    return f'{month}月{day}日' if month and day else ''


def format_release(timestamp) -> str:
    if not timestamp:
        return ''
    return datetime.datetime.fromtimestamp(timestamp, CHINA_TZ).date().isoformat()


def build_rows(lists, details):
    """Merge the lists and details into one row per avatar."""
    chs = lists['CHS']['items']
    weapons = lists['CHS']['types']
    rows = []
    for key, avatar in chs.items():
        detail = details[str(avatar['id'])]
        fetter = detail.get('fetter') or {}
        voice = fetter.get('cv') or {}
        names = {}
        for lang in LANGUAGES:
            other = lists[lang]['items'].get(key)
            if other is None:
                print(f'Warning: {key} has no {lang} name', file=sys.stderr)
            names[lang] = clean(other['name']) if other else ''

        region = avatar['region']
        if region and region not in REGION_CN:
            print(f'Warning: unmapped region {region!r} for {avatar["name"]}',
                  file=sys.stderr)

        row = [
            clean(avatar['name']),
            names['EN'],
            names['JP'],
            avatar['rank'],
            ELEMENT_CN.get(avatar['element'], ''),
            weapons.get(avatar['weaponType'], ''),
            REGION_CN.get(region, ''),
            clean(fetter.get('native')),
            clean(fetter.get('title')),
            clean(fetter.get('constellation')),
            format_birthday(avatar['birthday']),
            BODY_TYPE_CN.get(avatar['bodyType'], ''),
            clean(voice.get('CHS')),
            clean(voice.get('JP')),
            format_release(avatar['release']),
        ]
        rows.append(((avatar['release'] or 0, str(avatar['id']), key), row))

    # Release order; the tuple is a temporary sort key
    return [row for _, row in sorted(rows)]


def main() -> None:
    print('Fetching avatar lists (CHS, EN, JP)')
    lists = fetch_lists()
    chs = lists['CHS']['items']
    print(f'Fetching details for {len(chs)} avatars')
    details = fetch_details(sorted({str(avatar['id']) for avatar in chs.values()}))

    rows = build_rows(lists, details)
    with CSV_PATH.open('w', encoding='utf-8', newline='') as file:
        writer = csv.writer(file, lineterminator='\n')
        writer.writerow(COLUMNS)
        writer.writerows(rows)
    print(f'Wrote {CSV_PATH} ({len(rows)} rows)')


if __name__ == '__main__':
    main()
