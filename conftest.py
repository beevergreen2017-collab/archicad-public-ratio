# Put the subset's source dirs on sys.path so the flat module imports
# (import compute, import ac_live, import registry_paths, ...) resolve when
# pytest runs from the repo root. Version-agnostic (loaded before collection),
# additive to sys.path -- harmless if a path is already present.
import os
import sys

_ROOT = os.path.dirname(os.path.abspath(__file__))
for _rel in ("public-ratio/src", "public-ratio/scripts", "_platform/src"):
    _abs = os.path.join(_ROOT, *_rel.split("/"))
    if _abs not in sys.path:
        sys.path.insert(0, _abs)
