"""Paths inside admin/, derived from this file's location.

``lib/`` is one level below admin/, so ``parent.parent`` is admin/ here.
Source scripts live deeper (``src/hk/gov/had.py``) and walk upwards until they
find ``lib/paths.py``.
"""

from pathlib import Path

ADMIN_DIR = Path(__file__).resolve().parent.parent
SRC_DIR = ADMIN_DIR / 'src'
BUILD_DIR = ADMIN_DIR / 'build'
SCRIPTS_DIR = ADMIN_DIR / 'scripts'
DIST_DIR = ADMIN_DIR / 'dist'
REFS_DIR = ADMIN_DIR / 'refs'
CACHE_DIR = ADMIN_DIR / '.cache'
REPO_ROOT = ADMIN_DIR.parent

def source_dir(domain: str) -> Path:
    """Source table directory for a domain, with its labels reversed.

    ``had.gov.hk`` -> ``dist/hk/gov/had``; ``citypopulation.de`` ->
    ``dist/de/citypopulation``. The same layout is used under ``src/``.
    """
    return DIST_DIR.joinpath(*reversed(domain.split('.')))


# Source tables, one directory per source site
DMFW_DIVISIONS = source_dir('dmfw.mca.gov.cn') / 'divisions.csv'
DMFW_DIVISIONS_REVOKED = source_dir('dmfw.mca.gov.cn') / 'divisions.revoked.csv'
DSEC_DISTRICTS = source_dir('dsec.gov.mo') / 'districts.csv'
CP_TAIWAN = source_dir('citypopulation.de') / 'taiwan.csv'
CP_HONGKONG = source_dir('citypopulation.de') / 'hongkong.csv'
