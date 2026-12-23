"""Update character tables from game wikis on wiki.biligame.com (BWIKI).

Each game wiki is a MediaWiki site; character pages sit in one category and
carry a character template (for example 角色图鉴 or 舰娘图鉴).  For every game
below the script reads the pages of that category together with their wikitext
and writes ../<wiki>/characters.csv.

    python update.py                 # update every game
    python update.py sr zzz          # update only the named wikis
    python update.py --list          # list configured wikis

Only the Python standard library is used; requests are sent with curl when it
is available (falling back to urllib).  Requests are deliberately slow and are
retried with backoff because the site's edge protection blocks clients that
send requests too quickly.
"""

import argparse
import csv
import html
import json
import re
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

DATA_DIR = Path(__file__).resolve().parent.parent
API_URL = 'https://wiki.biligame.com/{wiki}/api.php'
USER_AGENT = ('Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 '
              '(KHTML, like Gecko) Chrome/142.0.0.0 Safari/537.36')
ACCEPT = 'application/json'
# Seconds between requests and retry backoff after a failed or blocked request
REQUEST_DELAY = 2.0
FETCH_TRIES = 6

# A column spec is one of:
#   '参数名'                 template parameter
#   '@title'                 page title
#   ['参数1', '参数2', ...]   first non-empty parameter
#   {'join': ['参数1', ...]}  non-empty parameters joined by '、'
#   {'from_template': {...}}  value picked by the matched template name
#
# Games are keyed by their path on wiki.biligame.com.  The template name is
# matched after stripping HTML comments and surrounding whitespace.
GAMES = {
    'sr': {
        'name': '崩坏：星穹铁道',
        'category': '角色',
        'templates': ['角色图鉴'],
        'columns': [
            ('角色', '名称'),
            ('外文名', '外文名'),
            ('称号', '称号'),
            ('全名', '全名'),
            ('性别', '性别'),
            ('稀有度', '稀有度'),
            ('限定', '限定'),
            ('阵营', '阵营'),
            ('命途', '命途'),
            ('元素属性', '元素属性'),
            ('体型', '体型'),
            ('种族', '种族'),
            ('中文CV', '中文CV'),
            ('日文CV', '日文CV'),
            ('英文CV', '英文CV'),
            ('韩文CV', '韩文CV'),
            ('实装日期', '实装日期'),
            ('实装版本', '实装版本'),
        ],
    },
    'zzz': {
        'name': '绝区零',
        'category': '角色',
        'templates': ['角色图鉴'],
        'columns': [
            ('角色', ['名称', '全名', '@title']),
            ('全名', '全名'),
            ('英文名', '英文名称'),
            ('阵营', '阵营'),
            ('种族', '种族'),
            ('性别', '性别'),
            ('稀有度', '稀有度'),
            ('限定', '限定'),
            ('属性', '属性'),
            ('特性', '特性'),
            ('伤害类型', '伤害类型'),
            ('中文CV', '中文CV'),
            ('日文CV', '日文CV'),
            ('英文CV', '英文CV'),
            ('韩文CV', '韩文CV'),
            ('生日', '生日'),
            ('体型', '体型'),
            ('身高', '身高'),
            ('实装日期', '实装日期'),
            ('实装版本', '实装版本'),
        ],
    },
    'blhx': {
        'name': '碧蓝航线',
        'category': '舰娘',
        'templates': ['舰娘图鉴'],
        'columns': [
            ('名称', '名称'),
            ('和谐名', '和谐名'),
            ('英文名', '英文名'),
            ('日文名', '日文名'),
            ('编号', '编号'),
            ('类型', '类型'),
            ('稀有度', '稀有度'),
            ('阵营', '阵营'),
            ('型号', '型号'),
        ],
    },
    'bh3': {
        'name': '崩坏3rd',
        'category': '角色',
        'templates': ['角色'],
        'skip_titles': ['角色需要内容'],
        'columns': [
            ('角色', ['中文名', '@title']),
            ('日文名', '日文名'),
            ('英文名', '英文名'),
            ('昵称', '昵称'),
            ('CV', 'CV'),
            ('生日', '生日'),
            ('年龄', '年龄'),
            ('身高', '身高'),
            ('体重', '体重'),
            ('三围', '三围'),
            ('出身地区', '出身地区'),
            ('所属', '所属'),
            ('萌点', '萌点'),
        ],
    },
    'zspms': {
        'name': '战双帕弥什',
        'category': '机体',
        'templates': ['机体'],
        'columns': [
            ('角色', '角色名'),
            ('机体', '机体名称'),
            ('编号', '机体编号'),
            ('类别', '构造体/授格者'),
            ('品质', '初始品质'),
            ('类型', '机体类型'),
            ('武器', '武器'),
            ('专属武器', '专属武器'),
            ('攻击类型', '攻击类型'),
            ('所属', '所属'),
            ('属性1', '属性1'),
            ('属性2', '属性2'),
            ('发布日期', '发布日期'),
        ],
    },
    'sonw': {
        'name': '尘白禁区',
        'category': '角色',
        'templates': ['新角色', '限定角色'],
        'columns': [
            ('角色', '名称'),
            ('称号', '称号'),
            ('全名', '全名'),
            ('稀有度', '稀有度'),
            ('元素属性', '元素属性'),
            ('武器类型', '武器类型'),
            ('神格', '神格'),
            ('生日', '生日'),
            ('身高', '身高'),
            ('中文CV', '中文CV'),
            ('日文CV', '日文CV'),
            ('英文CV', '英文CV'),
            ('限定', '限定'),
            ('实装日期', '实装日期'),
        ],
    },
    'wutheringwaves': {
        'name': '鸣潮',
        'category': '共鸣者',
        'templates': ['共鸣者/基本资料'],
        'columns': [
            ('角色', '名称'),
            ('英文名', '英文名'),
            ('属性', '属性'),
            ('武器', '武器'),
            ('品质', '品质'),
            ('出生', '出生'),
            ('势力', '势力'),
            ('共鸣能力', '共鸣能力'),
            ('实装日期', '实装日期'),
        ],
    },
    'reverse1999': {
        'name': '重返未来：1999',
        'category': '神秘学家',
        'templates': ['神秘学家'],
        'columns': [
            ('角色', '角色名'),
            ('英文名', '英文名'),
            ('属性', '属性'),
            ('稀有度', '稀有度'),
            ('创伤类型', '创伤类型'),
            ('定位标签', '定位标签'),
            ('种族', '种族'),
            ('生日', '生日'),
            ('介质', '介质'),
            ('灵感', '灵感'),
            ('香调', '香调'),
            ('实装版本', '实装版本'),
            ('所属', ['所属征集中文', '所属征集']),
        ],
    },
    'umamusume': {
        'name': '赛马娘',
        'category': '赛马娘',
        'templates': ['赛马娘'],
        'columns': [
            ('角色', ['中文名', '@title']),
            ('日文名', '日文名'),
            ('昵称', '昵称'),
            ('CV', 'CV'),
            ('生日', '生日'),
            ('身高', '身高'),
            ('体重', '体重'),
            ('三围', '三围'),
            ('角色ID', '角色ID'),
        ],
    },
    'dwrg': {
        'name': '第五人格',
        'category': '角色',
        'templates': ['求生者角色/内容', '监管者角色/内容'],
        'columns': [
            ('角色', ['职业名', '@title']),
            ('阵营', {'from_template': {
                '求生者角色/内容': '求生者',
                '监管者角色/内容': '监管者',
            }}),
            ('全名', '全名'),
            ('性别', '性别'),
            ('角色难度', '角色难度'),
            ('角色定位', {'join': ['角色定位1', '角色定位2']}),
            ('上线时间', '上线时间'),
            ('纪念日', ['纪念日', '生日']),
        ],
    },
    'pcr': {
        'name': '公主连结Re:Dive',
        'category': '角色',
        'templates': ['角色'],
        'columns': [
            ('角色', ['角色名', '翻译名', '@title']),
            ('日文名', '日文名'),
            ('翻译名', '翻译名'),
            ('外号', '外号'),
            ('CV', 'CV'),
            ('初始星级', '初始星级'),
            ('限定', '限定'),
            ('节日', '节日'),
            ('类型', '类型'),
            ('属性', '属性'),
            ('所属', '所属'),
            ('生日', '生日'),
            ('年龄', '年龄'),
            ('身高', '身高'),
            ('体重', '体重'),
            ('种族', '种族'),
            ('是否实装', '是否实装'),
        ],
    },
    'wqmt': {
        'name': '无期迷途',
        'category': '禁闭者',
        'templates': ['禁闭者图鉴'],
        'columns': [
            ('角色', '姓名'),
            ('编号', '编号'),
            ('职业', '职业'),
            ('稀有度', '稀有度'),
            ('伤害类型', '伤害类型'),
            ('头衔', '头衔'),
            ('角色TAG', '角色TAG'),
            ('体系', '体系'),
            ('实装日期', '实装日期'),
        ],
    },
    'whmx': {
        'name': '物华弥新',
        'category': '器者',
        'templates': ['器者图鉴', '器者', '器者2'],
        'columns': [
            ('序号', '序号'),
            ('角色', ['器者名称', '@title']),
            ('文物名称', '文物名称'),
            ('稀有度', '稀有度'),
            ('职业', '职业'),
            ('所属', '所属'),
            ('现藏', ['现藏地', '本体现藏']),
            ('登记状态', '基金会登记状态'),
            ('身份', '基金会身份'),
            ('档案编号', '档案编号'),
            ('实装日期', '实装日期'),
            ('CV', 'CV'),
            ('获取方法', '获取方法'),
        ],
    },
    'mist': {
        'name': '雾境序列',
        'category': '角色',
        'templates': ['角色'],
        'columns': [
            ('角色', '@title'),
            ('别称', '别称'),
            ('性别', '性别'),
            ('星级', '星级'),
            ('职业', '职业'),
            ('分支', '分支'),
            ('派系', '派系'),
            ('部门', '部门'),
            ('身高', '身高'),
            ('生日', '生日'),
            ('CV普通话', 'CV普通话'),
            ('CV日语', 'CV日语'),
            ('实装日期', '实装日期'),
        ],
    },
    'byjg': {
        'name': '白夜极光',
        'category': '光灵',
        'templates': ['角色'],
        'columns': [
            ('角色', '姓名'),
            ('称号', '称号'),
            ('英文名', '英文名'),
            ('稀有度', '稀有度'),
            ('主属性', '主属性'),
            ('副属性', '副属性'),
            ('职业', '职业'),
            ('阵营', '阵营'),
            ('中CV', '中CV'),
            ('日CV', '日CV'),
            ('性别', '性别'),
            ('年龄', '年龄'),
            ('身高', '身高'),
            ('生日', '生日'),
            ('出生地', '出生地'),
        ],
    },
    'lol': {
        'name': '英雄联盟',
        'category': '英雄',
        'templates': ['英雄图鉴'],
        'columns': [
            ('角色', '名称'),
            ('称号', '英雄称号'),
            ('序号', '英雄序号'),
            ('昵称', '昵称'),
            ('位置', '位置'),
        ],
    },
    'sgs': {
        'name': '三国杀',
        'category': '武将',
        'templates': ['武将'],
        'columns': [
            ('角色', '武将名'),
            ('势力', '势力'),
            ('性别', '性别'),
            ('称号', '称号'),
            ('别称', '别称'),
            ('武将包', '武将包'),
            ('体力', '经典体力'),
            ('品质', '经典品质'),
            ('定位', '经典定位'),
            ('上线时间', '经典上线时间'),
        ],
    },
    'sgsol': {
        'name': '三国杀OL',
        'category': '武将',
        'templates': ['武将'],
        'columns': [
            ('角色', '武将名'),
            ('势力', '势力'),
            ('性别', '性别'),
            ('称号', '称号'),
            ('别称', '别称'),
            ('武将包', '武将包'),
            ('体力', '经典体力'),
            ('品质', '经典品质'),
            ('定位', '经典定位'),
            ('上线时间', '经典上线时间'),
        ],
    },
    'ys': {
        'name': '原神',
        'category': '角色',
        'templates': ['角色'],
        'columns': [
            ('角色', '名称'),
            ('称号', '称号'),
            ('全名', '全名'),
            ('英文名', '英文名称'),
            ('稀有度', '稀有度'),
            ('所属', '所属'),
            ('出身', '出身'),
            ('种族', '种族'),
            ('元素属性', '元素属性'),
            ('武器类型', '武器类型'),
            ('命之座', '命之座'),
            ('性别', '性别'),
            ('限定', '限定'),
            ('实装日期', '实装日期'),
            ('实装版本', '实装版本'),
        ],
    },
    'arknights': {
        'name': '明日方舟',
        'category': '干员',
        'templates': ['干员'],
        'columns': [
            ('干员', ['干员代号', '@title']),
            ('英文名', '英文名'),
            ('职业', '职业'),
            ('星级', '星级'),
            ('分支', '分支'),
            ('标签', '标签'),
            ('阵营', '阵营'),
            ('副阵营', '副阵营'),
            ('出身', '出身'),
            ('种族', '种族'),
            ('性别', '性别'),
            ('生日', '生日'),
            ('实装日期', '实装日期'),
            ('画师', '画师'),
            ('干员编号', '干员编号'),
            ('日文CV', 'CV'),
            ('中文CV', 'CV中'),
            ('英文CV', 'CV英'),
            ('韩文CV', 'CV韩'),
        ],
    },
    'yys': {
        'name': '阴阳师',
        'category': '式神档册',
        'templates': ['式神资料页面'],
        'columns': [
            ('角色', ['式神名', '@title']),
            ('稀有度', '稀有度'),
            ('性别', '性别'),
            ('上线日期', '上线日期'),
            ('降临世界', '降临世界'),
            ('本家/联动', '本家/联动'),
        ],
    },
}


def fetch_url(wiki: str, url: str) -> bytes:
    """Download a URL; prefer curl because the site's edge protection rejects
    urllib's client fingerprint after a few requests."""
    referer = f'https://wiki.biligame.com/{wiki}/'
    curl = shutil.which('curl')
    if curl:
        command = [curl, '-sS', '-L', '--max-time', '40',
                   '-H', f'User-Agent: {USER_AGENT}',
                   '-H', f'Accept: {ACCEPT}',
                   '-H', 'Accept-Language: zh-CN,zh;q=0.9',
                   '-H', f'Referer: {referer}', url]
        result = subprocess.run(command, capture_output=True)
        if result.returncode != 0:
            stderr = result.stderr.decode('utf-8', 'replace').strip()
            raise RuntimeError(stderr or f'curl exited {result.returncode}')
        return result.stdout
    request = urllib.request.Request(url, headers={
        'User-Agent': USER_AGENT, 'Accept': ACCEPT,
        'Accept-Language': 'zh-CN,zh;q=0.9', 'Referer': referer,
    })
    with urllib.request.urlopen(request, timeout=40) as response:
        return response.read()


def api(wiki: str, params: dict) -> dict:
    """Call the MediaWiki API with retries; return the decoded response."""
    query = {**params, 'format': 'json', 'formatversion': '2'}
    url = API_URL.format(wiki=wiki) + '?' + urllib.parse.urlencode(query)
    for attempt in range(FETCH_TRIES):
        try:
            raw = fetch_url(wiki, url)
            # EdgeOne's block page is HTML with status 567
            if raw.lstrip().startswith(b'<'):
                raise RuntimeError('blocked by site protection (HTML response)')
            payload = json.loads(raw.decode('utf-8'))
            if 'error' in payload:
                raise RuntimeError(payload['error'].get('info', payload['error']))
            return payload
        except (OSError, urllib.error.HTTPError, RuntimeError, ValueError) as error:
            if attempt == FETCH_TRIES - 1:
                raise
            delay = min(120, 15 * (2 ** attempt))
            print(f'Retry {attempt + 1}/{FETCH_TRIES - 1} for {wiki} '
                  f'({error}); waiting {delay}s', file=sys.stderr)
            time.sleep(delay)
    raise AssertionError('unreachable')


def fetch_category(wiki: str, category: str):
    """Yield (title, wikitext) for every page in a category."""
    params = {
        'action': 'query',
        'generator': 'categorymembers',
        'gcmtitle': '分类:' + category,
        'gcmnamespace': '0',
        'gcmlimit': '50',
        'prop': 'revisions',
        'rvprop': 'content',
        'rvslots': 'main',
    }
    while True:
        payload = api(wiki, params)
        for page in payload.get('query', {}).get('pages', []):
            revisions = page.get('revisions') or []
            if not revisions:
                continue
            slot = revisions[0].get('slots', {}).get('main', {})
            text = slot.get('content', slot.get('*', ''))
            yield page['title'], text
        cont = payload.get('continue')
        time.sleep(REQUEST_DELAY)
        if not cont:
            break
        params = {**params, **cont}


# ---------------------------------------------------------------------------
# Wikitext template parsing
# ---------------------------------------------------------------------------

COMMENT_RE = re.compile(r'<!--.*?-->', re.S)
REF_RE = re.compile(r'<ref\b[^>]*>.*?</ref>|<ref\b[^>]*/>', re.S | re.I)
FILE_LINK_RE = re.compile(r'\[\[\s*(?:File|文件|Image|图像)\s*:[^\]]*\]\]', re.I)
LINK_RE = re.compile(r'\[\[([^\]|]+)\|([^\]]+)\]\]|\[\[([^\]]+)\]\]')
EXT_LINK_RE = re.compile(r'\[(?:https?:)?//[^\s\]]+\s+([^\]]+)\]')
HTML_TAG_RE = re.compile(r'<[^>]+>')


def find_template_end(text: str, start: int) -> int:
    """Return the index just past the matching }} of the template at start."""
    depth = 0
    i = start
    length = len(text)
    while i < length - 1:
        if text.startswith('{{', i):
            depth += 1
            i += 2
        elif text.startswith('}}', i):
            depth -= 1
            i += 2
            if depth == 0:
                return i
        else:
            i += 1
    return -1


def split_top_level(text: str, separator: str) -> list[str]:
    """Split on separator, ignoring separators inside {{...}} or [[...]]."""
    parts = []
    start = 0
    i = 0
    brace = link = 0
    length = len(text)
    while i < length:
        if text.startswith('{{', i):
            brace += 1
            i += 2
        elif text.startswith('}}', i):
            brace = max(0, brace - 1)
            i += 2
        elif text.startswith('[[', i):
            link += 1
            i += 2
        elif text.startswith(']]', i):
            link = max(0, link - 1)
            i += 2
        elif text[i] == separator and brace == 0 and link == 0:
            parts.append(text[start:i])
            start = i + 1
            i += 1
        else:
            i += 1
    parts.append(text[start:])
    return parts


def parse_template(segment: str) -> tuple[str, dict[str, str]]:
    """Parse the inside of a {{...}} into (name, parameters)."""
    parts = split_top_level(segment, '|')
    name = re.sub(r'\s+', ' ', parts[0]).strip()
    params: dict[str, str] = {}
    for part in parts[1:]:
        key, sep, value = part.partition('=')
        if not sep:
            continue
        key = re.sub(r'\s+', ' ', key).strip()
        if key and key not in params:
            params[key] = value
    return name, params


def iter_templates(text: str):
    """Yield (name, params) for every template in the wikitext, outer first."""
    i = 0
    length = len(text)
    while True:
        start = text.find('{{', i)
        if start < 0:
            return
        end = find_template_end(text, start)
        if end < 0:
            return
        segment = text[start + 2:end - 2]
        name, params = parse_template(segment)
        yield name, params
        # Nested templates (for example 新角色 inside a Tab wrapper)
        inner = text[start + 2:end - 2]
        if '{{' in inner:
            yield from iter_templates(inner)
        i = end


def template_text(inner: str) -> str:
    """Replacement text for a simple template: keep its last positional arg."""
    parts = split_top_level(inner, '|')
    name = parts[0].strip()
    if not name or name.startswith('#') or '黑幕' in name:
        return ''
    positional = [p.strip() for p in parts[1:] if '=' not in p and p.strip()]
    return positional[-1] if positional else ''


def strip_templates(value: str) -> str:
    while '{{' in value:
        new = re.sub(r'\{\{([^{}]*)\}\}', lambda m: template_text(m.group(1)), value)
        if new == value:
            break
        value = new
    return value


def clean_value(value: str, title: str = '') -> str:
    value = re.sub(r'\{\{\s*(?:PAGENAME|FULLPAGENAME)\s*\}\}', lambda _: title, value,
                   flags=re.I)
    value = COMMENT_RE.sub('', value)
    value = REF_RE.sub('', value)
    value = re.sub(r'<br\s*/?>', '、', value, flags=re.I)
    value = strip_templates(value)
    value = FILE_LINK_RE.sub('', value)
    value = LINK_RE.sub(lambda m: m.group(2) or m.group(3), value)
    value = EXT_LINK_RE.sub(r'\1', value)
    value = HTML_TAG_RE.sub('', value)
    value = value.replace("''", '')
    value = html.unescape(value).replace('\xa0', ' ')
    value = re.sub(r'[ \t\r\f\v]+', ' ', value)
    value = re.sub(r'\s*\n\s*', ' ', value)
    return value.strip(' 、')


def resolve(spec, params: dict[str, str], title: str, template: str) -> str:
    if isinstance(spec, str):
        if spec == '@title':
            return title
        return params.get(spec, '')
    if isinstance(spec, list):
        for name in spec:
            value = resolve(name, params, title, template)
            if value.strip():
                return value
        return ''
    if isinstance(spec, dict):
        if 'from_template' in spec:
            return spec['from_template'].get(template, '')
        if 'join' in spec:
            values = [clean_value(params.get(k, '')) for k in spec['join']]
            return '、'.join(v for v in values if v)
        raise ValueError(f'unknown spec: {spec}')
    raise TypeError(f'unknown spec: {spec!r}')


def parse_page(title: str, text: str, templates: list[str]):
    """Return (matched_template, params) for the first matching character template."""
    text = COMMENT_RE.sub('', text)
    for name, params in iter_templates(text):
        name = re.sub(r'\s+', ' ', name).strip()
        if name in templates:
            return name, params
    return None, None


def build_rows(wiki: str, game: dict):
    columns = game['columns']
    templates = game['templates']
    rows = []
    skipped = []
    skip_titles = set(game.get('skip_titles', []))
    for title, text in fetch_category(wiki, game['category']):
        if title in skip_titles:
            continue
        template, params = parse_page(title, text, templates)
        if template is None:
            skipped.append(title)
            continue
        row = [clean_value(resolve(spec, params, title, template), title)
               for _, spec in columns]
        rows.append(row)
    if skipped:
        print(f'{wiki}: skipped {len(skipped)} page(s) without '
              f'{"/".join(templates)}: {", ".join(skipped[:5])}', file=sys.stderr)
    return [name for name, _ in columns], rows


def write_csv(path: Path, header: list[str], rows: list[list[str]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open('w', encoding='utf-8', newline='') as f:
        writer = csv.writer(f, lineterminator='\n')
        writer.writerow(header)
        writer.writerows(rows)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('wikis', nargs='*',
                        help='wiki paths to update (default: all configured)')
    parser.add_argument('--list', action='store_true',
                        help='list configured wikis and exit')
    args = parser.parse_args()

    if args.list:
        for wiki, game in GAMES.items():
            print(f'{wiki:16} {game["name"]}  分类:{game["category"]}')
        return

    unknown = [w for w in args.wikis if w not in GAMES]
    if unknown:
        parser.error(f'unknown wiki(s): {", ".join(unknown)}')

    selected = args.wikis or list(GAMES)
    for wiki in selected:
        game = GAMES[wiki]
        print(f'Fetching {wiki} ({game["name"]})...', flush=True)
        header, rows = build_rows(wiki, game)
        write_csv(DATA_DIR / wiki / 'characters.csv', header, rows)
        print(f'  {len(rows)} rows -> {wiki}/characters.csv', flush=True)
        time.sleep(REQUEST_DELAY)


if __name__ == '__main__':
    main()
