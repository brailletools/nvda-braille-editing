"""NVDA-specific glue: extracts word context via TextInfo, applies engine.py's
corrections to the real focus object, and tracks live per-word state across keystrokes.

UNVERIFIED outside NVDA -- this module cannot be imported or exercised on a machine
without NVDA installed (see CLAUDE.md, MANUAL_TESTING.md). It is kept deliberately thin
and mechanical: all actual translation/diff/reconstruction logic lives in engine.py,
which *is* unit-tested. Where this module can't safely determine something (TextInfo
operations an app doesn't support, a caret that's moved unpredictably, an edit that
engine.py flags as unsafe to apply blindly), it returns False/None and the caller
(patch.py) falls back to stock NVDA behavior rather than guessing.
"""

from __future__ import annotations

import api
import brailleInput
import keyboardHandler
import textInfos

from . import engine
from .translator import LouisModuleTranslator

_translator: LouisModuleTranslator | None = None


def _getTranslator() -> LouisModuleTranslator:
	global _translator
	if _translator is None:
		_translator = LouisModuleTranslator()
	return _translator


class _LiveWord:
	"""Tracks one in-progress word: its braille cells, the on-screen text they
	currently produce, and where the caret sits within it (both as a cell index, for
	engine.py, and a character offset, for applying corrections and detecting when the
	real caret has drifted out from under us).
	"""

	__slots__ = ("cells", "text", "caretCellIndex", "caretCharOffset", "focusObj")

	def __init__(self, cells, text, caretCellIndex, caretCharOffset, focusObj):
		self.cells = cells
		self.text = text
		self.caretCellIndex = caretCellIndex
		self.caretCharOffset = caretCharOffset
		self.focusObj = focusObj


_liveWord: _LiveWord | None = None


def _getWordTextInfos(obj):
	"""Return (preInfo, postInfo) -- the text from word-start to the caret, and from
	the caret to word-end -- or None if this object doesn't support the TextInfo
	operations needed (expand to word, split at an independent collapsed range).
	"""
	try:
		caretInfo = obj.makeTextInfo(textInfos.POSITION_CARET)
		wordInfo = caretInfo.copy()
		wordInfo.expand(textInfos.UNIT_WORD)
		preInfo = wordInfo.copy()
		preInfo.setEndPoint(caretInfo, "endToStart")
		postInfo = wordInfo.copy()
		postInfo.setEndPoint(caretInfo, "startToEnd")
	except (NotImplementedError, RuntimeError, LookupError):
		return None
	return preInfo, postInfo


def _beginWord(handler) -> _LiveWord | None:
	"""Bootstrap live word state from on-screen text at the current caret. This is
	what makes mid-word edits and edits into pre-existing (not-typed-by-this-plugin)
	text work: every time we've lost track of where we are, we re-derive it from
	scratch from whatever's actually on screen, per this addon's "always reconstruct
	from on-screen text" design.
	"""
	obj = api.getFocusObject()
	infos = _getWordTextInfos(obj)
	if infos is None:
		return None
	preInfo, postInfo = infos
	preText = preInfo.text
	postText = postInfo.text
	translator = _getTranslator()
	table = handler.table.fileName
	result = engine.reconstruct_word(preText, postText, translator, table)
	if not result.round_trip_ok:
		return None
	caretCellIndex = len(translator.forward(preText, table))
	return _LiveWord(
		cells=result.cells,
		text=result.text,
		caretCellIndex=caretCellIndex,
		caretCharOffset=len(preText),
		focusObj=obj,
	)


def _matchesScreen(live: _LiveWord, obj) -> bool:
	"""Whether the text around the real caret is still what `live` says it is. The caret
	or text can change without this addon seeing it (Home/End, up/down, the mouse,
	routing keys, PC-keyboard typing), and editing from a stale word corrupts text.
	"""
	infos = _getWordTextInfos(obj)
	if infos is None:
		return False
	preText, postText = infos[0].text, infos[1].text
	head = live.text[: live.caretCharOffset]
	tail = live.text[live.caretCharOffset :]
	# The tracked text can start in the word before this one (the word unit at the very
	# end of a text may be the previous word), so allow extra text up to a space.
	extra = head[: len(head) - len(preText)]
	sameHead = head.endswith(preText) and (not extra or extra[-1].isspace())
	# A word unit may or may not include the whitespace after the word.
	return sameHead and postText.rstrip() == tail.rstrip()


def _ensureLiveWord(handler) -> _LiveWord | None:
	global _liveWord
	obj = api.getFocusObject()
	if _liveWord is None or _liveWord.focusObj != obj or not _matchesScreen(_liveWord, obj):
		_liveWord = _beginWord(handler)
	return _liveWord


def getLiveWordFor(obj) -> _LiveWord | None:
	"""Return the live-tracked word state for `obj` if there is one, else None.
	Read-only accessor for other modules (brailleEcho.py) -- keeps `_liveWord`
	itself module-private.
	"""
	if _liveWord is not None and _liveWord.focusObj == obj:
		return _liveWord
	return None


def _sendKey(name: str) -> None:
	"""Send a key straight to the application. inputCore.manager.emulateGesture must not
	be used here: it looks up scripts first, so backspace, delete and the arrows would
	come back to this addon's own bindings (see snapKeys.py).
	"""
	keyboardHandler.KeyboardInputGesture.fromName(name).send()


def _applyCorrection(handler, correction: engine.Correction) -> None:
	for _ in range(correction.delete_count):
		_sendKey("backspace")
	if correction.insert_text:
		handler.sendChars(correction.insert_text)


def handleCellInput(handler, dots: int) -> bool:
	"""Try to handle one cell of live contracted input (including a space, which ends
	the current word). Returns True if handled -- the caller (patch.py) must not fall
	through to stock brailleInput.py behavior in that case, since this function will
	already have sent the correction itself. Returns False to signal "not handled,
	fall back", e.g. because this object's TextInfo doesn't support what's needed, or
	the reconstructed word failed its round-trip safety check, or the edit would ripple
	forward into text after the caret.
	"""
	global _liveWord
	live = _ensureLiveWord(handler)
	if live is None:
		return False

	translator = _getTranslator()
	table = handler.table.fileName
	result = engine.insert_cell(
		live.cells,
		live.caretCellIndex,
		dots,
		translator,
		table,
		live.text,
		live.caretCharOffset,
	)
	if result is None:
		# Ripple-forward or some other unsafe case: don't guess. Drop tracked state so
		# the next keystroke re-derives fresh context instead of compounding on
		# something we know is now out of sync with the real caret.
		_liveWord = None
		return False

	_applyCorrection(handler, result.correction)
	live.cells = result.cells
	live.text = result.text
	live.caretCellIndex += 1
	# insert_cell's contract (compute_caret_relative_correction) only ever deletes
	# text *before* the caret and inserts exactly at it, so the caret's new offset is
	# just its old one shifted by the net character delta.
	live.caretCharOffset += len(result.correction.insert_text) - result.correction.delete_count

	if dots == 0:
		# Space: this word is finished. Nothing typed from here on should retroactively
		# change it, so stop tracking it -- the next cell starts a fresh word, bootstrap
		# from scratch via _beginWord like any other not-yet-tracked position.
		_liveWord = None
	return True


def handleErase(handler) -> bool:
	"""Try to handle one erase (dot 7) of live contracted input. Same contract as
	handleCellInput: True means handled, False means fall back to stock behavior.
	"""
	global _liveWord
	live = _ensureLiveWord(handler)
	if live is None:
		return False

	translator = _getTranslator()
	table = handler.table.fileName
	result = engine.erase_cell(
		live.cells,
		live.caretCellIndex,
		translator,
		table,
		live.text,
		live.caretCharOffset,
	)
	if result is None:
		# Either nothing before the caret to erase (stock NVDA's "before buffer start"
		# case -- a plain backspace is the right fallback), or an unsafe ripple-forward
		# edit. Either way: don't guess, drop state, let the caller fall back.
		_liveWord = None
		return False

	_applyCorrection(handler, result.correction)
	live.cells = result.cells
	live.text = result.text
	live.caretCellIndex -= 1
	live.caretCharOffset += len(result.correction.insert_text) - result.correction.delete_count
	return True


def _liveWordForNavigation() -> tuple[_LiveWord, "brailleInput.BrailleInputHandler"] | None:
	"""Shared precondition for handleArrowKey/handleDeleteKey: there must be
	live-tracked word state for the current focus object that still matches the screen,
	and an active contracted table. Deliberately narrow, same reasoning in both callers: reconstructing this
	for arbitrary untouched text on every keystroke everywhere would be a much
	larger, unverified surface for a feature that matters most right where you're
	already editing.
	"""
	live = _liveWord
	if live is None:
		return None
	obj = api.getFocusObject()
	if live.focusObj != obj or not _matchesScreen(live, obj):
		return None
	handler = brailleInput.handler
	if handler is None or not handler.table.contracted:
		return None
	return live, handler


def _snapBoundary(live: _LiveWord, handler, delta: int) -> tuple[int, int] | None:
	"""Return (cellIndex, charOffset) of the contraction boundary where a
	one-character move/delete in the direction `delta` (+1 right, -1 left) should
	end up: the natural position if that is already a clean boundary, otherwise the
	nearest one beyond it. None if the natural position is off the end of the tracked
	word.
	"""
	naturalOffset = live.caretCharOffset + delta
	if naturalOffset < 0 or naturalOffset > len(live.text):
		return None
	translator = _getTranslator()
	table = handler.table.fileName
	boundaries = engine.stable_cell_boundaries(live.cells, live.text, translator, table)
	return engine.snap_offset(naturalOffset, boundaries, prefer_later=(delta > 0))


def handleArrowKey(direction: str) -> bool:
	"""Try to snap a left/right arrow-key caret move onto a contraction boundary, so
	the cursor jumps over a whole compressed run of characters at once instead of
	stopping partway through it. Returns False (meaning: let the normal
	single-character arrow move happen) whenever there's nothing to do here,
	including whenever the natural single-character move already lands on a clean
	boundary -- so ordinary uncontracted navigation is never touched.

	When returning False, the tracked caret follows the plain move, or tracking stops
	if the move can't be followed.
	"""
	nav = _liveWordForNavigation()
	if nav is None:
		reset()
		return False
	live, handler = nav

	delta = 1 if direction == "right" else -1
	snap = _snapBoundary(live, handler, delta)
	if snap is None:
		# The caret is leaving the word.
		reset()
		return False
	cellIndex, snappedOffset = snap

	naturalOffset = live.caretCharOffset + delta
	if snappedOffset == naturalOffset:
		live.caretCellIndex = cellIndex
		live.caretCharOffset = snappedOffset
		return False
	extraPresses = abs(snappedOffset - naturalOffset)
	gestureName = "rightArrow" if direction == "right" else "leftArrow"
	for _ in range(1 + extraPresses):
		_sendKey(gestureName)
	live.caretCellIndex = cellIndex
	live.caretCharOffset = snappedOffset
	return True


def handleDeleteKey(direction: str) -> bool:
	"""Try to snap a Backspace ("left") or Delete ("right") press onto a contraction
	boundary, so it removes a whole compressed run of characters at once instead of
	one character -- same idea and same narrow scope as handleArrowKey, but removing
	the span instead of moving the caret over it. Returns False (meaning: let the
	normal single-character delete happen) whenever there's nothing to snap.

	A plain delete changes the text without telling us which cells now produce it, so
	returning False also stops tracking the word; the next cell re-reads the screen.
	"""
	nav = _liveWordForNavigation()
	if nav is None:
		reset()
		return False
	live, handler = nav

	delta = -1 if direction == "left" else 1
	snap = _snapBoundary(live, handler, delta)
	if snap is None or snap[1] == live.caretCharOffset + delta:
		reset()
		return False
	cellIndex, snappedOffset = snap

	deleteCount = abs(snappedOffset - live.caretCharOffset)
	gestureName = "backspace" if direction == "left" else "delete"
	for _ in range(deleteCount):
		_sendKey(gestureName)

	if direction == "left":
		live.cells = live.cells[:cellIndex] + live.cells[live.caretCellIndex :]
		live.text = live.text[:snappedOffset] + live.text[live.caretCharOffset :]
		live.caretCellIndex = cellIndex
		live.caretCharOffset = snappedOffset
	else:
		live.cells = live.cells[: live.caretCellIndex] + live.cells[cellIndex:]
		live.text = live.text[: live.caretCharOffset] + live.text[snappedOffset:]
		# A forward Delete doesn't move the caret itself.
	return True


def reset() -> None:
	"""Clear all tracked state."""
	global _liveWord
	_liveWord = None
