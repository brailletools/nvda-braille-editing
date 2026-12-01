"""Load engine.py directly as a standalone module.

engine.py is deliberately import-safe outside NVDA (see its module docstring and
CLAUDE.md) -- it has no relative imports at runtime, only a TYPE_CHECKING-guarded one.
That means we don't need to go through brailleEditing/__init__.py's package import
machinery (which *does* import NVDA-only modules, and would fail here) -- just add its
directory to sys.path and import it like any other module.
"""

from __future__ import annotations

import sys
from pathlib import Path

_ADDON_PKG_DIR = Path(__file__).resolve().parent.parent / "addon" / "globalPlugins" / "brailleEditing"
sys.path.insert(0, str(_ADDON_PKG_DIR))

import pytest  # noqa: E402

from fake_translator import CliTranslator  # noqa: E402
from nvda_stubs import FakeNVDA  # noqa: E402

UEB_G2 = "en-ueb-g2.ctb"


@pytest.fixture(scope="session")
def translator() -> CliTranslator:
	return CliTranslator()


@pytest.fixture(scope="session")
def table() -> str:
	return UEB_G2


@pytest.fixture
def nvda(monkeypatch):
	fake = FakeNVDA(monkeypatch)
	yield fake
	fake.unload()
