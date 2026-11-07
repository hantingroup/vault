"""Paths inside admin/, derived from this file's location.

Every script under admin/ is one directory below admin/, so
``Path(__file__).resolve().parent.parent`` is admin/ for all of them.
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

# Source tables, one directory per source site
DMFW_DIVISIONS = DIST_DIR / 'dmfw.mca.gov.cn' / 'divisions.csv'
DMFW_DIVISIONS_REVOKED = DIST_DIR / 'dmfw.mca.gov.cn' / 'divisions.revoked.csv'
DSEC_DISTRICTS = DIST_DIR / 'dsec.gov.mo' / 'districts.csv'
CP_TAIWAN = DIST_DIR / 'citypopulation.de' / 'taiwan.csv'
CP_HONGKONG = DIST_DIR / 'citypopulation.de' / 'hongkong.csv'
