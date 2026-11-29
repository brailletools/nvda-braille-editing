"""Monkeypatches replacing stock NVDA's contracted braille input in edit fields.

Patches brailleInput.BrailleInputHandler.input and .eraseLastCell at the *class* level
(not the singleton instance), so the replacement applies no matter when/how many times
the singleton handler is (re)constructed -- braille.py can reinitialize it, e.g. on
certain config changes.

Scope is deliberately narrow: `wordcontext` is only given a chance to handle input when
stock NVDA itself would have used contracted-mode buffering for it (mirrors
`useContractedForCurrentFocus`: a contracted table, a focused text object, no held
modifiers) and the field isn't marked as protected (passwords etc. -- never worth the
risk of this addon's extra braille<->text round-tripping touching those). Every other
case -- uncontracted tables, non-text-object focus, modifier gestures, protected fields,
and any case wordcontext itself declines (unsupported TextInfo, failed round-trip
safety check, ripple-forward edit) -- falls through to the original stock method
unchanged, so this addon can only ever narrow behavior, never break cases it doesn't
touch.

UNVERIFIED outside NVDA -- see MANUAL_TESTING.md.
"""

from __future__ import annotations

import api
import brailleInput
from logHandler import log

from . import wordcontext

_originalInput = None
_originalEraseLastCell = None


def _shouldHandle(handler: "brailleInput.BrailleInputHandler") -> bool:
	return (
		handler.table.contracted
		and handler.currentFocusIsTextObj
		and not handler.currentModifiers
		and not api.isTypingProtected()
	)


def _patchedInput(self, dots: int) -> None:
	if _shouldHandle(self):
		try:
			if wordcontext.handleCellInput(self, dots):
				return
		except Exception:
			# An uncaught exception here must not break braille typing outright -- log
			# and fall back to stock behavior for this keystroke rather than leaving
			# the user stuck. wordcontext's own tracked state may now be stale; drop it
			# so the next keystroke re-derives fresh context instead of compounding on
			# whatever went wrong.
			log.error("nvda-braille-editing: handleCellInput failed, falling back", exc_info=True)
			wordcontext.reset()
	_originalInput(self, dots)


def _patchedEraseLastCell(self) -> None:
	if _shouldHandle(self):
		try:
			if wordcontext.handleErase(self):
				return
		except Exception:
			log.error("nvda-braille-editing: handleErase failed, falling back", exc_info=True)
			wordcontext.reset()
	_originalEraseLastCell(self)


def apply() -> None:
	global _originalInput, _originalEraseLastCell
	if _originalInput is not None:
		return  # Already applied.
	_originalInput = brailleInput.BrailleInputHandler.input
	_originalEraseLastCell = brailleInput.BrailleInputHandler.eraseLastCell
	brailleInput.BrailleInputHandler.input = _patchedInput
	brailleInput.BrailleInputHandler.eraseLastCell = _patchedEraseLastCell


def revert() -> None:
	global _originalInput, _originalEraseLastCell
	if _originalInput is None:
		return  # Not applied.
	brailleInput.BrailleInputHandler.input = _originalInput
	brailleInput.BrailleInputHandler.eraseLastCell = _originalEraseLastCell
	_originalInput = None
	_originalEraseLastCell = None
	wordcontext.reset()
