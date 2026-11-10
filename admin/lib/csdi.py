"""OGC WFS helper for datasets published through Hong Kong's CSDI portal.

CSDI exposes each dataset as an ArcGIS MapServer with a WFS endpoint:

    https://portal.csdi.gov.hk/server/services/common/<dataset>/MapServer/WFSServer

The endpoint can return CSV, one row per feature, which is what the Hong Kong
source scripts write. Geometry is requested only implicitly, so the CSV carries
a huge WKT `Shape` column; fetch_csv drops it and keeps the attributes.

Pages are fetched with startIndex/count. A page smaller than the requested size
ends the loop, so a server that ignores either parameter still terminates.
Responses are cached as raw CSV under the Source's cache directory.
"""

import csv
import html
import io
import urllib.parse
from typing import Dict, List, Optional, Sequence, Tuple

from lib.source import Source, retry_call

WFS_URL = ('https://portal.csdi.gov.hk/server/services/common/'
           '{dataset}/MapServer/WFSServer')


def fetch_csv(source: Source, dataset: str, type_name: str, *,
              properties: Optional[Sequence[str]] = None,
              page_size: int = 1000, max_pages: int = 100,
              refresh: bool = False) -> Tuple[List[str], List[Dict[str, str]]]:
    """Fetch every feature of one layer as attribute rows.

    properties limits the returned columns (geometry is left out); the service
    still returns GmlId/OBJECTID and an empty Shape column, which is dropped.
    Returns (fields, rows) with fields in the service's order.
    """
    source.refresh = refresh
    fields: List[str] = []
    rows: List[Dict[str, str]] = []

    for page in range(max_pages):
        params = {
            'service': 'WFS',
            'version': '2.0.0',
            'request': 'GetFeature',
            'typeNames': type_name,
            'outputFormat': 'CSV',
            'srsName': 'EPSG:4326',
            'count': str(page_size),
            'startIndex': str(page * page_size),
        }
        if properties:
            # Keep the commas literal; the server rejects %2C in propertyName
            params['propertyName'] = ','.join(properties)
        query = urllib.parse.urlencode(params, safe=',')
        url = f'{WFS_URL.format(dataset=dataset)}?{query}'
        path = source.cache_dir / f'{dataset}_{page * page_size}.csv'
        retry_call(lambda: source.cached_download(url, path), attempts=3)

        text = path.read_text(encoding='utf-8-sig')
        reader = csv.DictReader(io.StringIO(text))
        page_fields = [f for f in (reader.fieldnames or [])
                       if f.lower() != 'shape']
        page_rows = [{k: html.unescape(v) if isinstance(v, str) else v
                      for k, v in row.items() if k.lower() != 'shape'}
                     for row in reader]
        if not fields:
            fields = page_fields
        if not page_rows:
            break
        rows.extend(page_rows)
        if len(page_rows) < page_size:
            break

    return fields, rows
