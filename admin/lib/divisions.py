"""Administrative division levels, code rules and constants.

Shared by the dmfw source script (which splits revoked divisions into their own
table), the mainland builder (which derives level and parent from the code) and
every script that writes a level column.

The values are the strings written to the level column: 0 country, 1 province,
2 prefecture, 3 county, 4 township.
"""

import re
from enum import StrEnum
from typing import Dict

# Municipalities have no prefecture level; they are expanded by province code
MUNICIPALITY_CODES = {'11', '12', '31', '50'}

# Revoked township-level divisions, e.g. 「北关街道（撤销）」 or 「岭上乡（2021年撤销）」
REVOKED_PATTERN = re.compile(r'（[^）]*撤[销分][^）]*）')


class Level(StrEnum):
    NATION = '0'
    PROVINCE = '1'
    PREFECTURE = '2'
    COUNTY = '3'
    TOWNSHIP = '4'

    @classmethod
    def from_code(cls, code: str) -> 'Level':
        """Return the level for an administrative code.

        Province-administered county-level units use six digits and stay COUNTY.
        """
        if code == '00':
            return cls.NATION
        if len(code) == 2:
            return cls.PROVINCE
        if len(code) == 4:
            return cls.PREFECTURE
        if len(code) == 6:
            return cls.COUNTY
        if len(code) == 9:
            return cls.TOWNSHIP
        raise ValueError(f'Invalid code length: {len(code)}')


def is_revoked(row: Dict[str, str]) -> bool:
    """Revoked when the name carries the source marker, or when the export flagged the row."""
    flag = row.get('revoked', '').strip().lower()
    flagged = flag not in ('', '0', 'false', 'no')
    return flagged or bool(REVOKED_PATTERN.search(row['name']))


def parent_of(code: str) -> str:
    """Parent code derived from the code itself; municipalities and province-administered units are the special cases."""
    code_len = len(code)
    if code_len == 2:
        # Provinces report to a region, which the API does not provide; the
        # repository uses the first digit: 1 North, 2 Northeast, 3 East,
        # 4 Central-South, 5 Southwest, 6 Northwest, 7 Taiwan, 8 Hong Kong/Macau.
        return code[0]
    elif code_len == 4:
        return code[:2]
    elif code_len == 6:
        if code[:2] in MUNICIPALITY_CODES:
            return code[:2]
        # 90/00 in the prefecture digits mark a province-administered unit
        # (419001 济源, 429021 神农架, 4690xx 海南, 6590xx 兵团); the parent is
        # the province.
        if code[2:4] in ('90', '00'):
            return code[:2]
        # County digits 00: the code is itself a prefecture-level unit (133100 雄安新区)
        if code[4:6] == '00':
            return code[:2]
        return code[:4]
    elif code_len == 9:
        # Prefecture-level cities without districts (东莞, 中山, 儋州, 嘉峪关)
        # hang townships under the city node, with county digits 00 (441900003).
        if code[4:6] == '00':
            return code[:4]
        return code[:6]
    else:
        raise ValueError(f"Invalid code length: {code}")
