"""Tests for wordcontext.py's control flow, with NVDA stubbed out (see nvda_stubs.py).

The tracked word is "xtogether", typed as the cells x, t, g, r. "x" and "t" each stand
alone, and the rest of the word only comes out right once all four cells are read, so
the clean caret offsets are 0, 1, 2 and 9.
"""

from __future__ import annotations

import pytest

X, T, G, R = 45, 30, 27, 23


class _PrefixTranslator:
	def backward(self, cells, table, partial=False):
		return {1: "x", 2: "xt", 3: "xtg", 4: "xtogether"}[len(cells)]


@pytest.fixture
def wordcontext(nvda, monkeypatch):
	module = nvda.load("wordcontext")
	monkeypatch.setattr(module, "_getTranslator", _PrefixTranslator)
	return module


def _track(wordcontext, nvda, cellIndex, charOffset):
	live = wordcontext._LiveWord([X, T, G, R], "xtogether", cellIndex, charOffset, nvda.focus)
	wordcontext._liveWord = live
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
