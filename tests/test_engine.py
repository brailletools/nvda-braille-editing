"""Tests for engine.py against real liblouis translation (via liblouis-env's
lou_translate CLI, see fake_translator.py).

Fixture values here (expected corrections, which word splits fail the round-trip
check, etc.) were confirmed empirically against real en-ueb-g2.ctb output before being
written into assertions -- see the exploration in this repo's development history if
any of these ever need re-deriving after a liblouis/table upgrade.
"""

from __future__ import annotations

import engine

# Standard 6-dot alphabetic cell values (dots 2,3,4,5 / 1,2,4,5 / 1,2,3,5), used
# directly instead of forward-translating single letters -- a lone letter forward
# translates with a disambiguating letter-sign (it's ambiguous with the one-cell
# wordsign, e.g. "t" alone vs. the wordsign for "that"), which isn't what a braille
# keyboard press of that single cell actually sends.
T, G, R = 30, 27, 23


def _apply(old_text: str, caret_offset: int, correction: engine.Correction) -> str:
	"""Replay a Correction exactly the way wordcontext.py will: backspace
	`delete_count` times from `caret_offset`, then type `insert_text`."""
	return (
		old_text[: caret_offset - correction.delete_count]
		+ correction.insert_text
		+ old_text[caret_offset:]
	)


def test_incremental_contraction_growth(translator, table):
	"""Typing t, g, r one cell at a time ends up at "together", matching liblouis's own
	documented example of why contracted translation can't commit per-cell (NVDA's
	brailleInput.py cites exactly this "tg" vs "tgr" case).
	"""
	cells: list[int] = []
	text = ""
	for cell in (T, G, R):
		result = engine.insert_cell(cells, len(cells), cell, translator, table, text, len(text))
		assert result is not None
		assert _apply(text, len(text), result.correction) == result.text
		cells = result.cells
		text = result.text

	assert text == "together"
	assert cells == [T, G, R]


def test_erase_after_word_commit_removes_whole_contraction(translator, table):
	"""The original bug: stock NVDA's eraseLastCell only deletes one character when
	erase is pressed right after a contraction commits, because it clears its buffer on
	word-end. Here `cells` is kept alive across "commit" (there is no separate commit
	step -- that's the point), so erasing the last cell of "together" must remove far
	more than one character.
	"""
	cells = [T, G, R]
	old_text = translator.backward(cells, table)
	assert old_text == "together"

	result = engine.erase_cell(cells, len(cells), translator, table, old_text, len(old_text))

	assert result is not None
	assert result.cells == [T, G]
	# Stock NVDA's fallback would produce "togethe" (one plain backspace). The whole
	# contraction's worth of text must be affected, not a single trailing character.
	assert result.correction.delete_count > 1
	applied = _apply(old_text, len(old_text), result.correction)
	assert applied == result.text
	assert applied != "togethe"


def test_erase_with_nothing_before_caret_returns_none(translator, table):
	assert engine.erase_cell([T, G, R], 0, translator, table, "together", 0) is None


def test_mid_word_insertion_reinterprets_whole_word(translator, table):
	"""Reconstructing "together" split at the caret ("tog|ether"), then inserting a
	cell at that point, must re-derive a coherent whole-word correction rather than
	only touching text after the caret.
	"""
	reconstructed = engine.reconstruct_word("tog", "ether", translator, table)
	assert reconstructed.text == "together"

	# Insert a cell for the letter 's' (dots 2,3,4 = 14) right at the caret.
	S = 14
	caret_cell_index = len(translator.forward("tog", table))
	caret_char_offset = len("tog")
	result = engine.insert_cell(
		reconstructed.cells,
		caret_cell_index,
		S,
		translator,
		table,
		reconstructed.text,
		caret_char_offset,
	)

	assert result is not None
	applied = _apply(reconstructed.text, caret_char_offset, result.correction)
	assert applied == result.text
	# Whatever liblouis says the new word reads as, it must be a real re-translation of
	# the full spliced cell sequence, not just "tog" + "s" + "ether" pasted together
	# blindly.
	assert result.text == translator.backward(result.cells, table)


def test_round_trip_safety_check_flags_bad_reconstruction(translator, table):
	"""Splitting "cannot" as "can"+"not" and forward-translating each half
	independently does NOT recombine into valid braille for "cannot" (confirmed
	empirically: it backward-translates to "cn"). round_trip_ok must be False so
	callers know not to trust this reconstruction.
	"""
	result = engine.reconstruct_word("can", "not", translator, table)
	assert result.text == "cannot"
	assert result.round_trip_ok is False
	assert translator.backward(result.cells, table) != "cannot"


def test_round_trip_safety_check_passes_for_clean_split(translator, table):
	result = engine.reconstruct_word("know", "ledge", translator, table)
	assert result.text == "knowledge"
	assert result.round_trip_ok is True
	assert translator.backward(result.cells, table) == "knowledge"


def test_compute_correction_minimal_diff():
	assert engine.compute_correction("that", "tg") == engine.Correction(delete_count=3, insert_text="g")
	assert engine.compute_correction("tg", "together") == engine.Correction(
		delete_count=1,
		insert_text="ogether",
	)
	assert engine.compute_correction("same", "same") == engine.Correction(delete_count=0, insert_text="")


def test_caret_relative_correction_safe_case():
	# "tog|ether" -> "togs|ether": text after the caret ("ether") is untouched.
	correction = engine.compute_caret_relative_correction("together", "togsether", caret_offset=3)
	assert correction == engine.Correction(delete_count=0, insert_text="s")
	assert _apply("together", 3, correction) == "togsether"


def test_caret_relative_correction_detects_ripple_forward():
	"""If text *after* the caret changed too, a blind backspace+retype at the caret
	can't express the edit -- must return None rather than a Correction that would
	silently corrupt the untouched-looking tail.
	"""
	# Caret was after "sh" (offset 2) in "sheep"; the hypothetical new text changes
	# "eep" into "eeple", i.e. the tail after the caret is no longer "eep".
	correction = engine.compute_caret_relative_correction("sheep", "sheeple", caret_offset=2)
	assert correction is None


def test_caret_relative_correction_untouched_tail_is_required_exactly():
	# Tail matches exactly -> safe.
	assert engine.compute_caret_relative_correction("abcdef", "abXdef", caret_offset=3) == engine.Correction(
		delete_count=1,
		insert_text="X",
	)
	# Tail is shorter/different -> unsafe.
	assert engine.compute_caret_relative_correction("abcdef", "abXde", caret_offset=3) is None


def test_stable_cell_boundaries_and_snap(translator, table):
	cells = [T, G, R]
	full_text = translator.backward(cells, table)
	assert full_text == "together"

	boundaries = engine.stable_cell_boundaries(cells, full_text, translator, table)

	# Whole-word boundaries must always be present.
	assert boundaries[0] == (0, 0)
	assert boundaries[-1] == (len(cells), len(full_text))

	# A char offset strictly inside the contraction's span has no clean boundary of its
	# own (per this function's documented, conservative behavior against a translator
	# that can't do liblouis's partialTrans) -- it must snap to one end of the whole
	# span depending on direction, never to a nonsensical mid-cell position.
	cell_index, offset = engine.snap_offset(4, boundaries, prefer_later=True)
	assert (cell_index, offset) == (len(cells), len(full_text))
	cell_index, offset = engine.snap_offset(4, boundaries, prefer_later=False)
	assert (cell_index, offset) == (0, 0)

	# An offset that already lands exactly on a boundary is returned unchanged.
	assert engine.snap_offset(0, boundaries, prefer_later=True) == (0, 0)
	assert engine.snap_offset(len(full_text), boundaries, prefer_later=False) == (
		len(cells),
		len(full_text),
	)
