"""Shared helpers for the admin scripts.

These modules have no entry point of their own (admin/lib/mark.py also has a
small inspection CLI); scripts add admin/ to sys.path before importing:

    ADMIN_DIR = Path(__file__).resolve().parent
    while not (ADMIN_DIR / 'lib' / 'paths.py').exists():
        ADMIN_DIR = ADMIN_DIR.parent
    sys.path.insert(0, str(ADMIN_DIR))
    from lib import paths, table

A relative import such as ``from ..paths import ...`` does not work here:
the scripts are run by path, not as part of a package, so they have no parent
package. Admin sources live under ``admin/<domain>/``; sites sharing a domain
suffix are grouped under that suffix (``admin/gov.hk/had/update.py`` with data
in the same directory).
"""
