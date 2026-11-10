"""Shared helpers for the scripts under admin/src, admin/build and admin/scripts.

These modules have no entry point of their own (lib/mark.py also has a small
inspection CLI); each script walks up to admin/ and adds it to sys.path:

    ADMIN_DIR = Path(__file__).resolve().parent
    while not (ADMIN_DIR / 'lib' / 'paths.py').exists():
        ADMIN_DIR = ADMIN_DIR.parent
    sys.path.insert(0, str(ADMIN_DIR))
    from lib import paths, table

A relative import such as ``from ..paths import ...`` does not work here:
the scripts are run by path, not as part of a package, so they have no parent
package. Source scripts live at the reversed-domain path (src/hk/gov/had.py,
src/cn/gov/mca/dmfw.py), mirroring dist/.
"""
