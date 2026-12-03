"""Translator backed by liblouis-env's `lou_translate` CLI subprocess.

Test-only. Production code (addon/globalPlugins/brailleEditing/translator.py) never
shells out -- it uses NVDA's bundled `louis` ctypes module directly, which is not
resolvable outside the NVDA process. This backend exists so engine.py's actual logic
can be exercised against real liblouis translation on any platform.

Known gap vs. production: the `lou_translate` CLI has no way to pass liblouis's
partialTrans mode flag (there is no generic "mode" option, only -f/-b/-d -- see
`lou_translate --help`), so `backward(..., partial=True)` here falls back to plain
backward translation. engine.py's cell-boundary detection is written to be conservative
under that difference (see its module docstring), but the exact boundaries it reports
are only verified against `louis.partialTrans` behavior on real NVDA -- see
MANUAL_TESTING.md.
"""

from __future__ import annotations

import os
import subprocess
from functools import lru_cache

from liblouis_env import get_liblouis_tables, get_lou_translate
from liblouis_env.version import LIBLOUIS_VERSION

UNICODE_BRAILLE_START = 0x2800
# The long form: lou_translate up to at least 3.36.0 (Ubuntu's, in CI) rejects -d even
# though its --help lists it.
DISPLAY_TABLE = "--display-table=unicode.dis"


@lru_cache(maxsize=1)
def _lou_translate_path() -> str:
	return str(get_lou_translate())


@lru_cache(maxsize=1)
def _env_with_tables() -> dict[str, str]:
	env = dict(os.environ)
	# Tables must match the binary. A system package may be older than the pinned release
	# (Ubuntu's was, in CI), and then it is left to find its own tables.
	version = subprocess.run(
		[_lou_translate_path(), "--version"], capture_output=True, text=True, check=True
	).stdout
	if LIBLOUIS_VERSION in version:
		env["LOUIS_TABLE_PATH"] = str(get_liblouis_tables())
	return env


def _run(args: list[str], input_text: str) -> str:
	result = subprocess.run(
		[_lou_translate_path(), *args],
		input=input_text,
		capture_output=True,
		# Windows would otherwise use its legacy code page, which has no Braille characters
		encoding="utf-8",
		env=_env_with_tables(),
		check=True,
	)
	return result.stdout


class CliTranslator:
	"""Translator implementing the same protocol as translator.Translator, backed by
	the `lou_translate` CLI via liblouis-env.
	"""

	def forward(self, text: str, table: str) -> list[int]:
		if not text:
			return []
		out = _run(["-f", DISPLAY_TABLE, table], text)
		return [ord(ch) - UNICODE_BRAILLE_START for ch in out]

	def backward(self, cells: list[int], table: str, partial: bool = False) -> str:
		# `partial` is accepted for interface compatibility but has no effect here --
		# see module docstring.
		if not cells:
			return ""
		data = "".join(chr(UNICODE_BRAILLE_START + cell) for cell in cells)
		return _run(["-b", DISPLAY_TABLE, table], data)
