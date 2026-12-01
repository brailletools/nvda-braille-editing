"""Left/right arrow, Backspace and Delete in editable text, snapped to contraction
boundaries.

These bindings live on an overlay of editable text objects, not on the global plugin.
NVDA asks global plugins for a script first, so a global binding would replace NVDA's own
caret scripts everywhere: no spoken feedback in text fields, and no arrow navigation in
browse mode (whose tree interceptor comes after global plugins but before the focus
object). Here, whenever there is nothing to snap, NVDA's own EditableText script runs.

UNVERIFIED outside NVDA -- see MANUAL_TESTING.md.
"""

from __future__ import annotations

import baseObject
from logHandler import log

from . import wordcontext


def _trySnap(handle, direction: str) -> bool:
	# An uncaught exception here must never take down ordinary navigation or deletion,
	# so any error counts as "nothing to snap".
	try:
		return handle(direction)
	except Exception:
		log.error(f"nvda-braille-editing: {handle.__name__} failed, falling back", exc_info=True)
		wordcontext.reset()
		return False


class SnapKeysOverlay(baseObject.ScriptableObject):
	"""NVDAObject overlay mixin for objects that are also editableText.EditableText
	(see __init__.py), whose caret scripts the fallbacks below call.

	The scripts deliberately have no docstrings, like the NVDA scripts they replace:
	NVDA treats a script without one as intercepting a command key.
	"""

	def script_brailleEditing_left(self, gesture):
		if not _trySnap(wordcontext.handleArrowKey, "left"):
			self.script_caret_moveByCharacter(gesture)

	def script_brailleEditing_right(self, gesture):
		if not _trySnap(wordcontext.handleArrowKey, "right"):
			self.script_caret_moveByCharacter(gesture)

	def script_brailleEditing_backspace(self, gesture):
		if not _trySnap(wordcontext.handleDeleteKey, "left"):
			self.script_caret_backspaceCharacter(gesture)

	def script_brailleEditing_delete(self, gesture):
		if not _trySnap(wordcontext.handleDeleteKey, "right"):
			self.script_caret_deleteCharacter(gesture)

	__gestures = {
		"kb:leftArrow": "brailleEditing_left",
		"kb:rightArrow": "brailleEditing_right",
		"kb:backspace": "brailleEditing_backspace",
		"kb:delete": "brailleEditing_delete",
	}
