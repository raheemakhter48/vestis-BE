"""Isolated offline tests."""

import sys
from pathlib import Path

local_checks = Path(__file__).resolve().parents[2] / ".archcheck"
if local_checks.is_dir():
    sys.path.append(str(local_checks))
