"""Admin paths, derived from this file's location.

``admin/lib/`` is two levels below the repository root, so ``parent.parent`` is
``admin/``.  Data sources live under ``admin/`` with the domain as the first
path component; smaller sites sharing a domain suffix (gov.hk, gov.tw) are
grouped under that suffix and named by the remaining label(s).
"""

from pathlib import Path

ADMIN_DIR = Path(__file__).resolve().parent.parent
REPO_ROOT = ADMIN_DIR.parent
LIB_DIR = ADMIN_DIR / 'lib'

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
    """Source directory for a domain.

    Sources sharing a suffix are grouped: ``had.gov.hk`` -> ``admin/gov.hk/had``.
    Others keep the whole domain: ``dmfw.mca.gov.cn`` -> ``admin/dmfw.mca.gov.cn``.
    Single-source domains keep their fetch script at ``update.py`` inside this
    directory; grouped sites keep the script one level up at
    ``admin/gov.hk/had.py``.
    """
    group, site = source_group(domain)
    return ADMIN_DIR / group / site if group else ADMIN_DIR / domain


def source_cache(domain: str) -> Path:
    """Fetch cache directory for a domain (ignored by git)."""
    return source_dir(domain) / '.cache'


# Source tables, one directory per source site
DMFW_DIVISIONS = source_dir('dmfw.mca.gov.cn') / 'divisions.csv'
DSEC_DISTRICTS = source_dir('dsec.gov.mo') / 'districts.csv'
CP_TAIWAN = source_dir('citypopulation.de') / 'taiwan.csv'
CP_HONGKONG = source_dir('citypopulation.de') / 'hongkong.csv'
