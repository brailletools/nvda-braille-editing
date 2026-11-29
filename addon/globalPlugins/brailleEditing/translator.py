"""Braille translation backend used by engine.py.

Production code only ever uses `LouisModuleTranslator`, which wraps NVDA's bundled
`louis` ctypes module -- the same one `source/brailleInput.py` uses, with the same
`dotsIO` / `noUndefinedDots` / `LOUIS_DOTS_IO_START` conventions. `import louis` only
resolves inside the NVDA process, so this module defers that import to
`LouisModuleTranslator.__init__` rather than the top of the file, so the module itself
can still be imported (e.g. by type checkers) outside NVDA.

`engine.py` depends only on the `Translator` protocol, not on this class, so it can be
tested with a different backend (see tests/fake_translator.py) on any platform.
"""

from __future__ import annotations

from typing import Protocol

#: This bit flag must be added to all braille cells when using liblouis with dotsIO,
#: matching source/brailleInput.py's LOUIS_DOTS_IO_START.
LOUIS_DOTS_IO_START = 0x8000

#: Auxiliary table NVDA always chains alongside the input table for braille input.
AUX_TABLE = "braille-patterns.cti"


class Translator(Protocol):
	"""What engine.py needs from a braille translation backend."""

	def forward(self, text: str, table: str) -> list[int]:
		"""Forward-translate text to a list of braille dot patterns (0-255 each)."""
		...

	def backward(self, cells: list[int], table: str, partial: bool = False) -> str:
		"""Back-translate a list of braille dot patterns to text.

		@param partial: If True, use liblouis's partialTrans mode: don't assume `cells`
			is a complete word, so end-of-word-only rules aren't applied. This is what
			NVDA's own brailleInput.py uses to guess text mid-word before it's finished.
		"""
		...


class LouisModuleTranslator:
	"""Translator backed by NVDA's bundled `louis` ctypes module.

	Only usable inside the NVDA process. Constructing this class outside NVDA raises
	ImportError.
	"""

	def __init__(self):
		import louis  # NVDA-provided; not resolvable outside the NVDA process.

		self._louis = louis

	def forward(self, text: str, table: str) -> list[int]:
		if not text:
			return []
		mode = self._louis.dotsIO | self._louis.noUndefinedDots
		result = self._louis.translate([table, AUX_TABLE], text, mode=mode)[0]
		return [ord(ch) - LOUIS_DOTS_IO_START for ch in result]

	def backward(self, cells: list[int], table: str, partial: bool = False) -> str:
		if not cells:
			return ""
		mode = self._louis.dotsIO | self._louis.noUndefinedDots
		if partial:
			mode |= self._louis.partialTrans
		data = "".join(chr(cell | LOUIS_DOTS_IO_START) for cell in cells)
		return self._louis.backTranslate([table, AUX_TABLE], data, mode=mode)[0]
