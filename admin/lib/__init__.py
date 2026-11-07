"""Shared helpers for the scripts under admin/src, admin/build and admin/scripts.

These modules have no entry point of their own (lib/mark.py also has a small
inspection CLI); each script adds admin/ to sys.path (one line) and imports what
it needs:

    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
    from lib import paths, table

A relative import such as ``from ..paths import ...`` does not work here:
the scripts are run by path, not as part of a package, so they have no parent
package. admin/src files cannot even be imported by name because their
filenames contain dots (dmfw.mca.gov.cn.py).
"""
