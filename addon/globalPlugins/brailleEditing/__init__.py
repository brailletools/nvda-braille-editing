"""NVDA global plugin entry point.

See README.md for what this addon does and MANUAL_TESTING.md for the checklist to run
before trusting it -- this whole package (everything except engine.py) is UNVERIFIED
outside NVDA, since it can't be imported or exercised on a machine without NVDA
installed.
"""

from __future__ import annotations

import globalPluginHandler
from logHandler import log

from . import brailleEcho, patch, wordcontext


class GlobalPlugin(globalPluginHandler.GlobalPlugin):
	def __init__(self):
		super().__init__()
		patch.apply()

	def terminate(self):
		patch.revert()
		super().terminate()

	def chooseNVDAObjectOverlayClasses(self, obj, clsList):
		# Experimental (see brailleEcho.py) -- unconditional for now, since the
		# overlay's own getBrailleRegions() override is a cheap no-op (falls straight
		# through to super()) whenever this addon isn't live-tracking a word in
		# `obj`. Narrowing this to only text-editable objects, the way patch.py's
		# _shouldHandle narrows input handling, can follow once the hook itself is
		# confirmed to work on real NVDA.
		clsList.insert(0, brailleEcho.LiveWordBrailleOverlay)

	def script_leftArrow(self, gesture):
		if not self._tryHandleArrow("left"):
			gesture.send()

	def script_rightArrow(self, gesture):
		if not self._tryHandleArrow("right"):
			gesture.send()

	def script_backspace(self, gesture):
		if not self._tryHandleDelete("left"):
			gesture.send()

	def script_delete(self, gesture):
		if not self._tryHandleDelete("right"):
			gesture.send()

	def _tryHandleArrow(self, direction: str) -> bool:
		# kb:leftArrow/kb:rightArrow are bound globally, across every application and
		# context NVDA runs in -- not just text fields being braille-edited. An
		# uncaught exception here must never take down ordinary arrow-key navigation,
		# so this always falls back to "let the normal single-character move happen"
		# on any error, the same as it does whenever there's simply nothing to snap.
		try:
			return wordcontext.handleArrowKey(direction)
		except Exception:
			log.error("nvda-braille-editing: handleArrowKey failed, falling back", exc_info=True)
			wordcontext.reset()
			return False

	def _tryHandleDelete(self, direction: str) -> bool:
		# Same global-binding caveat as _tryHandleArrow: kb:backspace/kb:delete fire
		# in every application and context, so an uncaught exception here must never
		# take down ordinary deletion.
		try:
			return wordcontext.handleDeleteKey(direction)
		except Exception:
			log.error("nvda-braille-editing: handleDeleteKey failed, falling back", exc_info=True)
			wordcontext.reset()
			return False

	__gestures = {
		"kb:leftArrow": "leftArrow",
		"kb:rightArrow": "rightArrow",
		"kb:backspace": "backspace",
		"kb:delete": "delete",
	}
