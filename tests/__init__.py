from __future__ import annotations

import os
from pathlib import Path

TEST_DATA = Path(__file__).resolve().parent / "_data"
TEST_DATA.mkdir(parents=True, exist_ok=True)
os.environ.setdefault("CO_DATA_DIR", str(TEST_DATA))
