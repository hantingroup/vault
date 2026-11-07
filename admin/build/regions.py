"""Prefecture-level group rows shared by the Macau and Taiwan/Hong Kong builders.

Hong Kong's 香港島/九龍/新界 and Macau's 澳門半島/氹仔/路環/路氹城 are geographic
groups in the code table, not administrative units. They sit at prefecture level
under the SAR's province-level code and take a type (區域 by default); the marked
name follows that type.
"""

import sys
from pathlib import Path
from typing import List, Sequence, Tuple

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from lib.level import Level

from mark import suffix_of


def region_rows(regions: Sequence[Tuple[str, str]], parent: str, type_) -> List[List[str]]:
    """Rows for [(code, name)] group units under parent; an empty type leaves names unmarked."""
    suffix = suffix_of(type_)
    return [[Level.PREFECTURE, parent, code, type_,
             f'{name}:{suffix}' if type_ else name]
            for code, name in regions]
