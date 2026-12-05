#!/usr/bin/env python3
"""合奏台流水线便捷入口：python3 run_ensemble.py [--out delivery]"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from ensemble.pipeline import main  # noqa: E402

if __name__ == "__main__":
    raise SystemExit(main())
