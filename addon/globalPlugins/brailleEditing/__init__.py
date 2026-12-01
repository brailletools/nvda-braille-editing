"""NVDA global plugin entry point.

See README.md for what this addon does and MANUAL_TESTING.md for the checklist to run
before trusting it -- this whole package (everything except engine.py) is UNVERIFIED
outside NVDA, since it can't be imported or exercised on a machine without NVDA
installed.
"""

from __future__ import annotations

import editableText
import globalPluginHandler

from . import brailleEcho, patch, snapKeys


class GlobalPlugin(globalPluginHandler.GlobalPlugin):
	def __init__(self):
		super().__init__()
		patch.apply()

	def terminate(self):
		patch.revert()
		super().terminate()

	def chooseNVDAObjectOverlayClasses(self, obj, clsList):
		# Experimental (see brailleEcho.py) -- unconditional for now, since the
		# overlay's own getBrailleRegions() override is a cheap no-op (defers to
		# NVDA's normal behavior) whenever this addon isn't live-tracking a word in
		# `obj`. Narrowing this to only text-editable objects, the way patch.py's
		# _shouldHandle narrows input handling, can follow once the hook itself is
		# confirmed to work on real NVDA.
		if any(issubclass(cls, editableText.EditableText) for cls in clsList):
			clsList.insert(0, snapKeys.SnapKeysOverlay)
		clsList.insert(0, brailleEcho.LiveWordBrailleOverlay)
