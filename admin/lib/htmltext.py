"""Turn an HTML fragment into plain text for the two HTML scrapers."""

import re
import unicodedata
from html import unescape

TAG_RE = re.compile(r'<[^>]+>')


def text(fragment: str) -> str:
    """Drop tags, strip entities and apply NFC.

    citypopulation.de writes 路環 with a compatibility ideograph (U+F937), which
    NFC folds onto the standard code point so the name matches other tables.
    """
    return unicodedata.normalize('NFC', unescape(TAG_RE.sub('', fragment))).strip()
