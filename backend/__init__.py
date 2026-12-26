"""Activate workspace-local packages for the existing Windows pilot."""

import sys
from pathlib import Path

for name in (".archdeps", ".deps"):
    directory = Path(__file__).resolve().parents[1] / name
    if directory.is_dir():
        sys.path.insert(0, str(directory))
