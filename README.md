# nvda-braille-editing

 [NVDA](https://www.nvaccess.org/) has great Braille support when it comes to reading text in Braille, but editing text is not as great an experience. This is because the conversion to and from ASCII does not account for efficiences that could be gained by editing the compressed version of words directly (such as deleting multiple characters at a time). 

The goal of this  plugin is to replaces NVDA's standard editing experience. For that reason, this is a global plugin.

## What it changes vs. standard NVDA

NVDA currently only commits contracted-braille text to the field once per word, at the space that
ends it — because a later cell can change how earlier cells expand (e.g. `"tg"` alone vs.
`"tgr"` → `"together"`). From NVDA's  `source/brailleInput.py` this has two consequences:

1. **Erase right after finishing a word only deletes one character, not the whole
   contraction.** NVDA's `eraseLastCell()` clears its buffer as soon as a word is committed,
   so pressing the braille erase key (dot 7) immediately afterwards falls back to a single
   plain backspace instead of removing the full expansion.
2. **Nothing appears in the field until the word is finished.** It is helpful to have feedback while typing, and should be feasible to reflect the actual Braille characters typed.  This addon instead pastes a
   best-guess expansion after *every* cell, and corrects it (backspace + retype the part that
   changed) as later cells refine the contraction — so the field always reflects your current
   input, not just the end of each word.
3. **Editing inside an existing word re-derives the most-compressed reading of the whole
   word.** Typing (or erasing) a cell in the middle of a word reconstructs the word's braille
   from what's on screen, splices in the change, and re-expands the whole word — rather than
   only affecting text after the cursor.
4. **The cursor jumps by whole contractions, not one character at a time**, when moving
   through a compressed run of characters, deleting characters, etc. 

## Status

Research prototype. The translation/diff/reconstruction core (`engine.py`) is pure Python
with no NVDA dependency and is unit-tested on any platform via
[`liblouis-env`](https://github.com/brailletools/liblouis-env)'s `lou_translate` CLI (see
`pixi run test`). The NVDA-specific glue (`wordcontext.py`, `patch.py`, `__init__.py`) runs
inside NVDA's Windows-only Python process and **has not been tested on real NVDA** — see
[`MANUAL_TESTING.md`](MANUAL_TESTING.md) for the checklist to run before relying on it.

## Install
Copy `addon/globalPlugins/brailleEditing/` into NVDA's
`%APPDATA%\nvda\addons\brailleEditing\globalPlugins\` (or use NVDA's developer scratchpad
directory during development — Preferences → General → "Enable loading custom code from
Developer Scratchpad Directory").

## Development / tests

Requires [pixi](https://pixi.sh).

```bash
pixi install
pixi run test
pixi run lint
```

This also installs [liblouis-env](https://github.com/brailletools/liblouis-env) as a
dev/test-only dependency, which fetches/locates the `lou_translate` binary and tables. The
addon itself has **no** runtime dependency on liblouis-env — NVDA provides the `louis` ctypes
binding internally, at `import louis`.
