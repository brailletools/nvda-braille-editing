# Manual testing checklist

Everything in `addon/globalPlugins/brailleEditing/` except `engine.py` cannot be
imported or exercised on a machine without NVDA installed (NVDA is Windows-only; this
addon was developed on a Mac with no Windows access -- see CLAUDE.md). `engine.py`'s
actual translation/diff/reconstruction logic is unit-tested (`pixi run test`) against
real liblouis output, but the NVDA glue that calls it (`wordcontext.py`, `patch.py`,
`__init__.py`) has **never been run**. Go through this checklist on real NVDA + a
contracted braille table (a physical braille display, or NVDA's braille-input-from-PC-
keyboard testing setup if you have one configured) before relying on this addon for real
editing.

Setup: install the addon, set Preferences → Braille → Input table to a contracted table
(e.g. "Unified English Braille Code grade 2"), open a plain edit control (Notepad is
fine) to test in.

## Core: live per-cell typing

- [ ] In an empty field, type the cells for "t", "g", "r" one at a time (the liblouis
      example NVDA's own source cites: "tg" alone reads differently than "tgr" →
      "together"). Confirm the field shows a live, self-correcting guess after each
      cell -- not just silence until you press space -- and ends at "together".
- [ ] Type a word that stock NVDA translates cleanly, confirm the final text matches
      what stock NVDA would produce (disable the addon and compare, or check against a
      known contraction reference).

## Core: the original erase bug

- [ ] Type "together" (as above) then press space, then immediately press the braille
      erase key (dot 7). Confirm this removes more than one character -- the whole
      contraction's worth, not just the trailing space or a single letter. Stock NVDA
      (addon disabled) produces "togethe" here; that specific wrong output should not
      appear.
- [ ] Erase repeatedly back through a whole word you just typed; confirm it unwinds
      sensibly cell by cell rather than corrupting text or getting stuck.
- [ ] Erase at the very start of a field (nothing before the caret): confirm this falls
      back to normal stock behavior (moves to the previous field/does nothing odd), not
      an error.

## Core: mid-word editing

- [ ] Type a full word, arrow left into the middle of it, type another cell there.
      Confirm the *whole* word re-expands sensibly (not just literal insertion at that
      point) and text before/after the edit point isn't corrupted.
- [ ] Do the same inside a word you did **not** type via this addon (text already in an
      open document, or typed with the addon temporarily disabled then re-enabled).
      Confirm one of two safe outcomes: either the whole-word smart re-interpretation
      works correctly, or the addon quietly falls back to plain per-cell insertion at
      the caret. In neither case should surrounding text be corrupted -- watch
      specifically for this, since it's the addon's most novel/risky behavior (see
      `engine.reconstruct_word`'s round-trip safety check in the code).
- [ ] Erase a cell from the middle of a word (not at the end). Same corruption check as
      above.

## Cursor snapping over compressed runs

- [ ] Right after typing or editing a contracted word (so the addon has live-tracked
      state for it), arrow through it left and right. Confirm the cursor jumps over a
      multi-character contraction as a single unit rather than stopping on every
      character inside it, and that the landing side depends on direction (arrowing
      right from before a contraction lands after it; arrowing left from after it lands
      before it).
- [ ] Arrow through a plain, uncontracted word (no multi-character contractions) the
      same way -- confirm this is indistinguishable from normal one-character-at-a-time
      arrow movement (the addon should never change behavior when there's nothing to
      snap).
- [ ] **Check first.** In an edit field (Notepad), with no live-tracked word, press left,
      right, Backspace and Delete. Confirm NVDA speaks exactly as it does with the addon
      disabled, and that a braille display follows the caret. The addon binds these keys
      only on editable text and calls NVDA's own caret scripts when there is nothing to
      snap (`snapKeys.py`).
- [ ] In browse mode (a web page), arrow left and right. Confirm browse-mode navigation
      is unchanged. Repeat in focus mode in a web form field, and in menus, lists and
      dialogs.
- [ ] Repeat the first check in other editors you use (Word, a browser text area, a
      terminal). Some may normally handle these keys with scripts of their own, which the
      addon's bindings would take over: note any difference.
- [ ] Known gap: after a *snapped* arrow, Backspace or Delete, the addon sends the keys
      itself and nothing is spoken. Note how this sounds and whether braille follows.
- [ ] Right after typing or editing a contracted word, place the caret right after it
      and press Backspace once. Confirm it removes the whole contraction's expansion in
      one press, not one character. Same check with Delete, caret placed right before
      the contraction.
- [ ] Backspace/Delete through a plain, uncontracted word -- confirm normal
      one-character-at-a-time deletion, unchanged from stock NVDA.
- [ ] With the NVDA log level set to "input/output", snap once with each of the four
      keys, and type a cell that rewrites earlier text. Confirm each moves or deletes
      exactly the expected number of characters, and that the log shows no further
      `Input: kb...` entries or runaway repeats caused by the keys the addon sends.

- [ ] Type a contracted word without a space, arrow one plain character at a time,
      then type a cell. Confirm the edit lands where the caret actually is.
- [ ] Same, but use a single plain (non-snapping) Backspace or Delete before typing
      the next cell. Confirm no text is corrupted. (The addon stops tracking the word
      after such a delete, so the next Backspace/Delete is also a plain one.)
- [ ] Type a contracted word without a space, move the caret with Home/End, up/down,
      Ctrl+arrows, a routing key or the mouse, or type on the PC keyboard, then type a cell
      or arrow. Confirm no text is corrupted. (The addon compares its tracked word with the
      text at the caret and reads the screen again when they differ.)
- [ ] Type cells quickly in a slow application (a web editor, remote desktop). That same
      comparison reads the screen, which may not yet show the addon's last correction.
      Watch for wrong expansions or lost contractions.
- [ ] Type "tg" then "r" at the end of a line, before an existing space, and just before
      another word. Confirm each still becomes "together": if the comparison wrongly
      fails, the addon re-reads the word and the contraction may not grow.

## Scope / fallback correctness

- [ ] Switch the braille input table to an **uncontracted** one. Confirm typing behaves
      exactly like stock NVDA -- this addon should be a complete no-op outside
      contracted mode.
- [ ] Test in a password/protected field. Confirm the addon does nothing there (stock
      masked-input behavior only).
- [ ] Test while holding a braille modifier (whatever your display's setup uses for
      emulating Ctrl/Alt/etc. combos). Confirm this addon doesn't interfere -- gesture
      emulation should be unaffected.
- [ ] Test in a control/app known for unusual or partial `TextInfo` support (if you have
      one handy). Confirm no crash and no stuck/frozen input -- worst case should be a
      silent fallback to stock behavior. Check NVDA's log (`NVDA menu → Tools → View
      log`) for `nvda-braille-editing: ... failed, falling back` entries if something
      seems off; every failure path in this addon logs before falling back rather than
      failing silently or crashing.

## Lifecycle

- [ ] Disable/uninstall the addon (or reload NVDA's plugins) mid-session after having
      typed with it. Confirm braille input cleanly reverts to stock behavior with no
      leftover state or errors.
- [ ] Re-enable and confirm it picks back up correctly.

## Performance

- [ ] Type at a normal, fast pace. Confirm no perceptible per-cell lag from the live
      translate/diff/correct cycle running on every keystroke.

## Experimental: raw braille echo (brailleEcho.py)

Proof-of-concept only, not yet part of the addon's real design -- see its module
docstring. Just answering one question: does overriding `getBrailleRegions()` via
`chooseNVDAObjectOverlayClasses` actually work at all.

- [ ] On NVDA 2024.1, confirm the addon loads with no import error in the log.
- [ ] With a word still being typed (no space yet), move focus away and back so the
      raw cells are shown, then type and arrow. Confirm no error is logged from
      `handleCaretMove`, and that the displayed cells refresh after each cell.
- [ ] Begin typing a multi-cell contraction (e.g. the "tg"/"tgr" example above).
      Confirm the display shows *only* the raw cells you've pressed so far (as
      literal braille dot patterns, not any translated print guess), updating after
      each cell -- and that this is visibly different from what's in the real text
      field (which still shows the addon's usual guess-and-correct print text).
- [ ] Finish the word (space). Confirm the display goes back to showing the real
      on-screen text normally (no leftover raw-cell region).
- [ ] Move focus elsewhere (no live-tracked word). Confirm the display for every
      other object -- menus, lists, other fields -- is completely unaffected. This
      is the important safety check, since `chooseNVDAObjectOverlayClasses` fires
      for every NVDAObject NVDA constructs, not just text fields.
- [ ] Watch for any crash, freeze, or NVDA log error mentioning `brailleEcho` or
      `getBrailleRegions` anywhere during ordinary use, not just while typing.
