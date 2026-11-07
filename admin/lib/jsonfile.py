"""Read and write the JSON files under admin/refs and the caches.

read_json takes an encoding because the DSEC release list is served with a BOM
(utf-8-sig); write_json always writes UTF-8 without BOM, non-ASCII characters
unescaped, and one trailing newline.
"""

import json
from pathlib import Path
from typing import Any, Union


def read_json(path: Union[str, Path], *, encoding: str = 'utf-8') -> Any:
    return json.loads(Path(path).read_text(encoding=encoding))


def write_json(path: Union[str, Path], value: Any) -> Path:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False) + '\n',
                    encoding='utf-8', newline='\n')
    return path
