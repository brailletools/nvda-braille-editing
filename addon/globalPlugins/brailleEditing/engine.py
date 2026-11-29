"""Live contracted-braille word reconstruction, diffing, and cursor-boundary logic.

No NVDA imports here on purpose (see CLAUDE.md) -- this is the part of the addon that's
actually unit-tested on any platform, via tests/ and a `Translator` backed by
liblouis-env's `lou_translate` CLI. The NVDA-specific glue (wordcontext.py) calls into
this module; it does not duplicate this logic.

Core idea: on every braille cell (typed or erased), rebuild the word's braille-cell
sequence, splice the change in at the caret, back-translate the whole word, and diff the
result against what's currently on screen to get a minimal correction. This subsumes two
separate stock-NVDA gaps (see README.md):
  - erase right after a contraction commits only removing one character, and
  - nothing appearing in the field until a word is finished.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:
	# Only needed for type hints, which `from __future__ import annotations` turns into
	# strings -- so this import never actually runs. That keeps this module loadable as
	# a bare standalone file (see tests/conftest.py), without going through
	# brailleEditing/__init__.py's package-level NVDA imports (added in a later file),
	# which only resolve inside the NVDA process.
	from .translator import Translator


@dataclass(frozen=True)
class Correction:
	"""How to turn on-screen text `old` into `new` with one backspace+retype.

	This is caret-relative, not string-relative: applying it means "send
	`delete_count` backspaces from the caret's current position, then type
	`insert_text`". That's only correct if the real on-screen caret is already
	positioned right before the untouched common suffix of `old`/`new` (i.e.
	`len(old) - suffix_len`) at the moment it's applied -- true by construction for
	callers in this module (insert_cell/erase_cell always diff against the word text
	as it stood with the caret exactly there), but something a caller replaying a
	Correction some other way must guarantee itself.
	"""

	delete_count: int
	insert_text: str


def compute_correction(old_text: str, new_text: str) -> Correction:
	"""Minimal single-region backspace+retype to turn `old_text` into `new_text`.

	Longest common prefix/suffix -- safe even when the two texts happen to share extra
	matching characters beyond the "real" edit region, since characters that already
	match need no correction either way.
	"""
	max_overlap = min(len(old_text), len(new_text))
	prefix_len = 0
	while prefix_len < max_overlap and old_text[prefix_len] == new_text[prefix_len]:
		prefix_len += 1
	max_suffix = max_overlap - prefix_len
	suffix_len = 0
	while (
		suffix_len < max_suffix
		and old_text[len(old_text) - 1 - suffix_len] == new_text[len(new_text) - 1 - suffix_len]
	):
		suffix_len += 1
	delete_count = len(old_text) - prefix_len - suffix_len
	insert_text = new_text[prefix_len : len(new_text) - suffix_len]
	return Correction(delete_count=delete_count, insert_text=insert_text)


def compute_caret_relative_correction(
	old_text: str,
	new_text: str,
	caret_offset: int,
) -> Correction | None:
	"""Like `compute_correction`, but anchored at a known caret position instead of
	finding the string-relative minimal diff, and safety-checked against "ripple
	forward": a later cell in a contraction can retroactively change text *after* the
	caret too (not just before it), e.g. inserting a cell partway through a word could
	in principle change how a following cluster of cells reads. When that happens, a
	blind "backspace N times from the caret, then type" can't express the edit
	correctly -- the caret would need repositioning first, which this addon's first
	version deliberately doesn't attempt (see README.md's known limitations). This
	function detects that case and returns None instead of an unsafe Correction, so
	callers fall back to not handling the edit at all rather than risking corrupting
	text after the caret.

	Safe (returns a Correction) exactly when `old_text[caret_offset:]` -- the text
	that's supposed to be untouched -- is still a real suffix of `new_text`.
	"""
	tail = old_text[caret_offset:]
	if not new_text.endswith(tail):
		return None
	old_head = old_text[:caret_offset]
	new_head = new_text[: len(new_text) - len(tail)] if tail else new_text
	prefix_len = 0
	max_prefix = min(len(old_head), len(new_head))
	while prefix_len < max_prefix and old_head[prefix_len] == new_head[prefix_len]:
		prefix_len += 1
	delete_count = len(old_head) - prefix_len
	insert_text = new_head[prefix_len:]
	return Correction(delete_count=delete_count, insert_text=insert_text)


@dataclass(frozen=True)
class ReconstructResult:
	"""Result of reconstructing a word's braille cells from on-screen text.

	@ivar cells: Braille cells for `pre_text + post_text`, built by forward-translating
		each half independently and concatenating. This is not guaranteed to be the
		single most-compressed cell sequence for the combined text (translating a
		fragment in isolation can need disambiguation, e.g. a letter-sign, that
		wouldn't be needed in the full word's context) -- `round_trip_ok` is what
		guards against that mattering for correctness.
	@ivar round_trip_ok: True if back-translating `cells` reproduces `pre_text +
		post_text` exactly. Callers must not trust `cells` for splicing when this is
		False -- fall back to plain non-magic insertion at the caret instead, since we
		cannot verify that our reconstruction matches how this text actually reads.
	"""

	cells: list[int]
	text: str
	round_trip_ok: bool


def reconstruct_word(
	pre_text: str,
	post_text: str,
	translator: Translator,
	table: str,
) -> ReconstructResult:
	"""Rebuild a word's braille cells from the text on each side of the caret.

	Used the first time the caret lands in a word this session hasn't built up
	cell-by-cell itself (including pre-existing document text, per the "always
	reconstruct from on-screen text" design choice).
	"""
	full_text = pre_text + post_text
	pre_cells = translator.forward(pre_text, table)
	post_cells = translator.forward(post_text, table)
	cells = pre_cells + post_cells
	round_trip_ok = translator.backward(cells, table) == full_text
	return ReconstructResult(cells=cells, text=full_text, round_trip_ok=round_trip_ok)


@dataclass(frozen=True)
class EditResult:
	cells: list[int]
	text: str
	correction: Correction


def insert_cell(
	cells: list[int],
	caret_cell_index: int,
	new_cell: int,
	translator: Translator,
	table: str,
	old_text: str,
	caret_char_offset: int,
) -> EditResult | None:
	"""Splice `new_cell` into `cells` at the caret and compute the on-screen correction.

	This is the mechanism behind live per-cell typing (called with an empty word so
	far, caret at the end) and mid-word insertion (called with the word's full
	reconstructed cells, caret wherever the user placed it) alike -- there is only one
	code path.

	Returns None if the edit "ripples forward" into text after the caret in a way that
	can't be safely applied as a blind backspace+retype at the caret -- see
	`compute_caret_relative_correction`. Callers must not fall back to any other
	automatic correction in that case; only to not handling the edit at all.
	"""
	new_cells = cells[:caret_cell_index] + [new_cell] + cells[caret_cell_index:]
	# Nothing follows the caret yet, so the word might not be finished -- e.g. this
	# could be the "tg" partway through "tgr" -> "together". Where real content
	# already follows the caret (a genuine mid-word insertion), the word's extent is
	# already known, so a full (non-partial) translation of the whole sequence is the
	# more accurate read.
	at_open_end = caret_cell_index == len(cells)
	new_text = translator.backward(new_cells, table, partial=at_open_end)
	correction = compute_caret_relative_correction(old_text, new_text, caret_char_offset)
	if correction is None:
		return None
	return EditResult(cells=new_cells, text=new_text, correction=correction)


def erase_cell(
	cells: list[int],
	caret_cell_index: int,
	translator: Translator,
	table: str,
	old_text: str,
	caret_char_offset: int,
) -> EditResult | None:
	"""Remove the cell immediately before the caret and compute the correction.

	Returns None if there is no cell before the caret to erase (caller should fall
	back to a plain backspace, matching stock NVDA's "erasing before the start of the
	buffer" case), or if the edit ripples forward into text after the caret in a way
	that can't be safely applied at the caret -- see `compute_caret_relative_correction`.
	Callers can't distinguish these two None cases from the return value alone, but the
	fallback behavior is the same either way: don't handle it, let the caller's normal
	path run instead.

	This is what fixes the original bug: because callers keep `cells` alive for a word
	across word-end instead of clearing it the way stock NVDA's `eraseLastCell` does,
	erasing right after a contraction commits still has the full cell sequence
	available and removes the whole contraction's expansion, not one character.
	"""
	if caret_cell_index <= 0:
		return None
	new_cells = cells[: caret_cell_index - 1] + cells[caret_cell_index:]
	at_open_end = caret_cell_index >= len(cells)
	new_text = translator.backward(new_cells, table, partial=at_open_end)
	correction = compute_caret_relative_correction(old_text, new_text, caret_char_offset)
	if correction is None:
		return None
	return EditResult(cells=new_cells, text=new_text, correction=correction)


def stable_cell_boundaries(
	cells: list[int],
	full_text: str,
	translator: Translator,
	table: str,
) -> list[tuple[int, int]]:
	"""Find (cell_index, char_offset) points where the caret can cleanly sit.

	A later cell in a contraction can retroactively change the text produced by
	earlier cells (liblouis's own example: "tg" alone translates to "tg", but "tgr"
	translates to "together" -- "tg" is not a prefix of "together"). So a boundary is
	only trustworthy where translating just the cells up to that point, in partial
	(mid-word) mode, happens to already equal the corresponding prefix of the full
	word's text. Cell indices that don't land on such a checkpoint are folded into
	whichever atomic span they fall inside -- there is no reliable finer-grained
	position for them, and treating a whole multi-cell contraction as one jump unit is
	the correct behavior for it anyway (this is also what makes the cursor "jump
	several characters at once" over a compressed run, per the addon's design).

	Always includes (0, 0) and (len(cells), len(full_text)).

	Note: the test suite's CliTranslator can't pass liblouis's partialTrans mode (the
	`lou_translate` CLI has no generic mode flag), so it falls back to plain backward
	translation for the partial-mode calls this function makes. That can only ever
	cause this function to find *fewer* checkpoints here than on real NVDA (a
	non-partial translation of a word fragment is even less likely to coincidentally
	equal the true prefix), never incorrect ones -- but the richer, real boundary set
	is only confirmed manually on NVDA itself; see MANUAL_TESTING.md.
	"""
	boundaries: list[tuple[int, int]] = [(0, 0)]
	for k in range(1, len(cells)):
		prefix_text = translator.backward(cells[:k], table, partial=True)
		if full_text.startswith(prefix_text):
			boundaries.append((k, len(prefix_text)))
	boundaries.append((len(cells), len(full_text)))
	return boundaries


def snap_offset(
	char_offset: int,
	boundaries: list[tuple[int, int]],
	prefer_later: bool,
) -> tuple[int, int]:
	"""Snap a raw character offset to the nearest clean cell boundary.

	If `char_offset` already is a boundary, it's returned unchanged. Otherwise it falls
	strictly inside some atomic span (cell_lo, cell_hi) -- `prefer_later` picks which
	side to land on (e.g. True when moving right/forward, False when moving
	left/backward), so cursor movement direction determines which side of a compressed
	run you land on.
	"""
	for i, (cell_index, offset) in enumerate(boundaries):
		if offset == char_offset:
			return (cell_index, offset)
		if offset > char_offset:
			lo = boundaries[i - 1]
			hi = boundaries[i]
			return hi if prefer_later else lo
	return boundaries[-1]
