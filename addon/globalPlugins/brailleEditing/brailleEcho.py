"""Experimental: show the raw braille cells of the word currently being live-typed
directly on the display, bypassing print<->braille translation entirely.

This is the addon's first braille *output*-side code -- everything else here only
ever touches braille *input*. It exists to answer one question first, before any
further design: does overriding NVDAObject.getBrailleRegions() via
chooseNVDAObjectOverlayClasses (see __init__.py) actually let a global plugin
substitute what's shown, the way source/braille/regions/focus.py's getFocusRegions()
(which tries `obj.getBrailleRegions()` before falling back to its own isinstance
dispatch) suggests it should. UNVERIFIED, more so than the rest of this addon (see
CLAUDE.md, MANUAL_TESTING.md) -- this exact mechanism has not been exercised on real
NVDA at all yet.

Deliberately crude for now: whenever there's a live-tracked word for the focused
object, this replaces the *entire* display with just that word's raw cells, rather
than splicing them in alongside the surrounding real text the way the eventual
design should. Fine-grained splicing (and keeping brailleToRawPos/rawToBraillePos
consistent for cursor display and routing-key clicks) is deferred until this hook is
confirmed to work at all.
"""

from __future__ import annotations

from . import wordcontext

try:
	# NVDA versions where `braille` is a package.
	from braille.regions.base import Region
except ModuleNotFoundError as error:
	# Any other missing module means a broken import that should show up in NVDA's log.
	if error.name not in ("braille.regions", "braille.regions.base"):
		raise
	# NVDA 2024.1, where `braille` is a single module.
	from braille import Region


class RawCellRegion(Region):
	"""Displays the raw braille cell values of `obj`'s live-tracked word directly -- no
	print->braille translation, since these are already dot-pattern values (the
	same representation `engine.py`'s `cells` lists use), not print text.
	"""

	def __init__(self, obj, cells: list[int]):
		super().__init__()
		# NVDA reads `.obj` on the last region when the caret moves.
		self.obj = obj
		self._cells = cells

	def update(self):
		# Editing replaces the live word's cell list, so look it up again each time. With
		# no live word left, keep showing the last cells until NVDA rebuilds the regions.
		live = wordcontext.getLiveWordFor(self.obj)
		if live is not None:
			self._cells = live.cells
		self.brailleCells = list(self._cells)
		self.rawText = "".join(chr(0x2800 | c) for c in self._cells)
		self.brailleCursorPos = len(self._cells)


class LiveWordBrailleOverlay:
	"""NVDAObject overlay mixin (injected via chooseNVDAObjectOverlayClasses in
	__init__.py): shows the raw in-progress cells for this object while this addon
	is live-tracking a word in it; otherwise leaves NVDA's normal behavior in place.
	"""

	def getBrailleRegions(self, review=False):
		live = wordcontext.getLiveWordFor(self)
		if live is not None:
			return [RawCellRegion(self, live.cells)]
		# Stock NVDAObject has no getBrailleRegions, but another class may.
		inherited = getattr(super(), "getBrailleRegions", None)
		if inherited is None:
			# Tells NVDA's getFocusRegions to build the regions itself.
			raise NotImplementedError
		return inherited(review=review)
