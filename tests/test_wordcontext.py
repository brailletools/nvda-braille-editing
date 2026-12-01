"""Tests for wordcontext.py's control flow, with NVDA stubbed out (see nvda_stubs.py).

The tracked word is "xtogether", typed as the cells x, t, g, r. "x" and "t" each stand
alone, and the rest of the word only comes out right once all four cells are read, so
the clean caret offsets are 0, 1, 2 and 9.
"""

from __future__ import annotations

import types

import pytest

X, T, G, R = 45, 30, 27, 23


class _PrefixTranslator:
	def backward(self, cells, table, partial=False):
		return {1: "x", 2: "xt", 3: "xtg", 4: "xtogether"}[len(cells)]


@pytest.fixture
def wordcontext(nvda, monkeypatch):
	module = nvda.load("wordcontext")
	monkeypatch.setattr(module, "_getTranslator", _PrefixTranslator)
	#: The text before and after the real caret in the current word.
	nvda.screen = ("", "")

	def getWordTextInfos(obj):
		pre, post = nvda.screen
		return types.SimpleNamespace(text=pre), types.SimpleNamespace(text=post)

	monkeypatch.setattr(module, "_getWordTextInfos", getWordTextInfos)
	return module


def _track(wordcontext, nvda, cellIndex, charOffset):
	live = wordcontext._LiveWord([X, T, G, R], "xtogether", cellIndex, charOffset, nvda.focus)
	wordcontext._liveWord = live
	nvda.screen = ("xtogether"[:charOffset], "xtogether"[charOffset:])
	return live


def test_correction_backspaces_bypass_the_addons_own_bindings(wordcontext, nvda):
	correction = wordcontext.engine.Correction(delete_count=2, insert_text="ab")

	wordcontext._applyCorrection(nvda.handler, correction)

	assert nvda.sent == ["backspace", "backspace"]
	assert nvda.emulated == []
	assert nvda.typed == ["ab"]


@pytest.mark.parametrize(
	("direction", "start", "end", "key"),
	[("right", (2, 2), (4, 9), "rightArrow"), ("left", (4, 9), (2, 2), "leftArrow")],
)
def test_snapped_arrow_bypasses_the_addons_own_bindings(wordcontext, nvda, direction, start, end, key):
	live = _track(wordcontext, nvda, *start)

	assert wordcontext.handleArrowKey(direction)

	assert nvda.sent == [key] * 7
	assert nvda.emulated == []
	assert (live.caretCellIndex, live.caretCharOffset) == end


@pytest.mark.parametrize(
	("direction", "start", "key"),
	[("right", (2, 2), "delete"), ("left", (4, 9), "backspace")],
)
def test_snapped_delete_bypasses_the_addons_own_bindings(wordcontext, nvda, direction, start, key):
	live = _track(wordcontext, nvda, *start)

	assert wordcontext.handleDeleteKey(direction)

	assert nvda.sent == [key] * 7
	assert nvda.emulated == []
	assert (live.cells, live.text) == ([X, T], "xt")


@pytest.mark.parametrize(
	("direction", "start", "end"),
	[
		("right", (0, 0), (1, 1)),
		("right", (1, 1), (2, 2)),
		("left", (2, 2), (1, 1)),
		("left", (1, 1), (0, 0)),
	],
)
def test_plain_arrow_move_updates_the_tracked_caret(wordcontext, nvda, direction, start, end):
	live = _track(wordcontext, nvda, *start)

	# The caller sends the original key.
	assert not wordcontext.handleArrowKey(direction)

	assert wordcontext._liveWord is live
	assert (live.caretCellIndex, live.caretCharOffset) == end
	assert nvda.sent == []


def test_snap_after_plain_arrow_move_starts_from_the_new_caret(wordcontext, nvda):
	_track(wordcontext, nvda, 1, 1)

	assert not wordcontext.handleArrowKey("right")
	nvda.screen = ("xt", "ogether")
	assert wordcontext.handleArrowKey("right")

	assert nvda.sent == ["rightArrow"] * 7


@pytest.mark.parametrize(("direction", "start"), [("left", (0, 0)), ("right", (4, 9))])
def test_arrow_out_of_the_word_stops_tracking_it(wordcontext, nvda, direction, start):
	_track(wordcontext, nvda, *start)

	assert not wordcontext.handleArrowKey(direction)

	assert wordcontext._liveWord is None


@pytest.mark.parametrize(
	("direction", "start"),
	[
		("left", (1, 1)),
		("right", (0, 0)),
		# Deleting text on the far side of the word's edge.
		("left", (0, 0)),
		("right", (4, 9)),
	],
)
def test_plain_delete_stops_tracking_the_word(wordcontext, nvda, direction, start):
	_track(wordcontext, nvda, *start)

	assert not wordcontext.handleDeleteKey(direction)

	assert wordcontext._liveWord is None


@pytest.mark.parametrize("key", ["handleArrowKey", "handleDeleteKey"])
def test_key_passed_through_in_uncontracted_mode_stops_tracking(wordcontext, nvda, key):
	_track(wordcontext, nvda, 2, 2)
	nvda.handler.table.contracted = False

	assert not getattr(wordcontext, key)("left")

	assert wordcontext._liveWord is None


class _SameControl:
	"""Like NVDAObject: separate instances for one control compare equal."""

	def __eq__(self, other):
		return isinstance(other, _SameControl)


def test_live_word_is_found_through_another_instance_of_the_object(wordcontext, nvda):
	nvda.focus = _SameControl()
	live = _track(wordcontext, nvda, 4, 9)

	assert wordcontext.getLiveWordFor(_SameControl()) is live
	assert wordcontext.getLiveWordFor(object()) is None


@pytest.mark.parametrize(
	"screen",
	[
		# The caret moved within the word (a click, or Home).
		("", "xtogether"),
		# The text changed (PC-keyboard typing).
		("xtZ", "ogether"),
		# The caret is in another word (up/down).
		("an", "other"),
		# Only the end of the tracked word is left before the caret.
		("t", "ogether"),
	],
)
@pytest.mark.parametrize("key", ["handleArrowKey", "handleDeleteKey"])
def test_key_does_nothing_with_a_word_that_no_longer_matches(wordcontext, nvda, key, screen):
	_track(wordcontext, nvda, 2, 2)
	nvda.screen = screen

	assert not getattr(wordcontext, key)("right")

	assert nvda.sent == []
	assert wordcontext._liveWord is None


@pytest.mark.parametrize(
	("text", "offset", "screen"),
	[
		("xtogether", 2, ("xt", "ogether")),
		# The word unit includes the space after the word.
		("xtogether", 9, ("xtogether", " ")),
		# The tracked text starts in the previous word.
		("an xt", 5, ("xt", "")),
	],
)
def test_matching_word_is_kept_for_the_next_cell(wordcontext, nvda, monkeypatch, text, offset, screen):
	live = wordcontext._LiveWord([X, T], text, 2, offset, nvda.focus)
	wordcontext._liveWord = live
	nvda.screen = screen
	monkeypatch.setattr(wordcontext, "_beginWord", lambda handler: pytest.fail("re-read the word"))

	assert wordcontext._ensureLiveWord(nvda.handler) is live


def test_stale_word_is_read_again_before_the_next_cell(wordcontext, nvda, monkeypatch):
	_track(wordcontext, nvda, 4, 9)
	nvda.screen = ("an", "")
	fresh = object()
	monkeypatch.setattr(wordcontext, "_beginWord", lambda handler: fresh)

	assert wordcontext._ensureLiveWord(nvda.handler) is fresh
