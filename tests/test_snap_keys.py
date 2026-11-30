"""Tests for which scripts handle the arrow and delete keys, with NVDA stubbed out (see
nvda_stubs.py). Which object NVDA asks for a script first is not modeled here.
"""

from __future__ import annotations

import sys

import pytest

from nvda_stubs import _module

KEYS = [
	("script_brailleEditing_left", "handleArrowKey", "left", "script_caret_moveByCharacter"),
	("script_brailleEditing_right", "handleArrowKey", "right", "script_caret_moveByCharacter"),
	("script_brailleEditing_backspace", "handleDeleteKey", "left", "script_caret_backspaceCharacter"),
	("script_brailleEditing_delete", "handleDeleteKey", "right", "script_caret_deleteCharacter"),
]


@pytest.fixture
def snapKeys(nvda):
	return nvda.load("snapKeys")


def _field(snapKeys, calls):
	"""An editable object: the overlay in front of NVDA's caret scripts."""

	class EditableText:
		def __getattr__(self, name):
			if not name.startswith("script_caret_"):
				raise AttributeError(name)
			return lambda gesture: calls.append((name, gesture))

	return type("Field", (snapKeys.SnapKeysOverlay, EditableText), {})()


@pytest.mark.parametrize(("script", "handler", "direction", "nvdaScript"), KEYS)
@pytest.mark.parametrize("snapped", [True, False])
def test_key_runs_nvdas_script_only_when_there_is_nothing_to_snap(
	snapKeys, monkeypatch, script, handler, direction, nvdaScript, snapped
):
	asked, calls = [], []
	monkeypatch.setattr(snapKeys.wordcontext, handler, lambda d: asked.append(d) or snapped)

	getattr(_field(snapKeys, calls), script)("gesture")

	assert asked == [direction]
	assert calls == ([] if snapped else [(nvdaScript, "gesture")])


@pytest.mark.parametrize(("script", "handler", "direction", "nvdaScript"), KEYS)
def test_failure_while_snapping_falls_back_to_nvdas_script(
	snapKeys, monkeypatch, script, handler, direction, nvdaScript
):
	def fail(direction):
		raise RuntimeError("no text")

	calls = []
	monkeypatch.setattr(snapKeys.wordcontext, handler, fail)

	getattr(_field(snapKeys, calls), script)("gesture")

	assert calls == [(nvdaScript, "gesture")]


def test_only_editable_text_gets_the_key_bindings(nvda):
	nvda.install(_module("braille", Region=object))
	plugin = nvda.load("__init__")
	EditableText = sys.modules["editableText"].EditableText

	class Edit(EditableText):
		pass

	class Button:
		pass

	editable, button = [Edit], [Button]
	for clsList in (editable, button):
		plugin.GlobalPlugin.chooseNVDAObjectOverlayClasses(None, None, clsList)

	assert plugin.snapKeys.SnapKeysOverlay in editable
	assert plugin.snapKeys.SnapKeysOverlay not in button
	# Global plugin scripts would take priority over NVDA's own everywhere.
	assert not [name for name in vars(plugin.GlobalPlugin) if name.startswith("script_")]
