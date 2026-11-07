"""HTML regexes and text extraction shared by the two HTML scrapers."""

import re
import unicodedata
from html import unescape

TAG_RE = re.compile(r'<[^>]+>')
TABLE_RE = re.compile(r'<table[^>]*>(.*?)</table>', re.S)
ROW_RE = re.compile(r'<tr([^>]*)>(.*?)</tr>', re.S)
CELL_RE = re.compile(r'<t([dh])([^>]*)>(.*?)</t[dh]>', re.S)
ATTR_RE = re.compile(r'([\w-]+)="([^"]*)"')
CLASS_RE = re.compile(r'class="([^"]*)"')
HREF_RE = re.compile(r'href="([^"]+)"')


def text(fragment: str) -> str:
    """Drop tags, strip entities and apply NFC.

    citypopulation.de writes 路環 with a compatibility ideograph (U+F937), which
    NFC folds onto the standard code point so the name matches other tables.
    """
    return unicodedata.normalize('NFC', unescape(TAG_RE.sub('', fragment))).strip()
