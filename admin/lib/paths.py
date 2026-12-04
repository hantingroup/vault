"""Paths inside admin/, derived from this file's location.

``lib/`` is one level below admin/, so ``parent.parent`` is admin/ here.
Source scripts live in ``src/`` and walk upwards until they find
``lib/paths.py``.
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

# Domain suffixes shared by several sources; their sites are grouped under the
# suffix and named by the remaining label(s)
GROUPS = ('gov.hk', 'gov.tw')


def source_group(domain: str):
    """Split a domain into (group, site).

    ``had.gov.hk`` -> ``('gov.hk', 'had')``; ``dmfw.mca.gov.cn`` ->
    ``('', 'dmfw.mca.gov.cn')`` because its suffix is not a shared group.
    """
    for group in GROUPS:
        if domain.endswith('.' + group):
            return group, domain[:-len(group) - 1]
    return '', domain


def source_dir(domain: str) -> Path:
    """Source table directory for a domain.

    Sources sharing a suffix are grouped: ``had.gov.hk`` ->
    ``dist/gov.hk/had``. Others keep the whole domain: ``dmfw.mca.gov.cn`` ->
    ``dist/dmfw.mca.gov.cn``. The matching scripts live at the same relative
    path under ``src/`` (``src/gov.hk/had.py``, ``src/dmfw.mca.gov.cn.py``).
    """
    group, site = source_group(domain)
    return DIST_DIR / group / site if group else DIST_DIR / domain


# Source tables, one directory per source site
DMFW_DIVISIONS = source_dir('dmfw.mca.gov.cn') / 'divisions.csv'
DMFW_DIVISIONS_REVOKED = source_dir('dmfw.mca.gov.cn') / 'divisions.revoked.csv'
DSEC_DISTRICTS = source_dir('dsec.gov.mo') / 'districts.csv'
CP_TAIWAN = source_dir('citypopulation.de') / 'taiwan.csv'
CP_HONGKONG = source_dir('citypopulation.de') / 'hongkong.csv'
