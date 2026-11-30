"""Tests for brailleEcho.py with NVDA stubbed out (see nvda_stubs.py)."""

from __future__ import annotations

import types

import pytest


class _Region:
	pass


def _module(name, **attrs):
	module = types.ModuleType(name)
	module.__dict__.update(attrs)
	return module


def _nvda2024Braille():
	"""NVDA 2024.1: `braille` is a single module that defines Region."""
	return [_module("braille", Region=_Region)]


def _packagedBraille():
	"""Later NVDA (e.g. 2026.3): `braille` is a package and Region is in
	braille.regions.base.
	"""
	return [
		_module("braille", __path__=[]),
		_module("braille.regions", __path__=[]),
		_module("braille.regions.base", Region=_Region),
	]


@pytest.mark.parametrize("layout", [_nvda2024Braille, _packagedBraille])
def test_imports_region_from_either_braille_layout(nvda, layout):
	nvda.install(*layout())

	brailleEcho = nvda.load("brailleEcho")

	assert issubclass(brailleEcho.RawCellRegion, _Region)


def test_other_import_failures_are_not_hidden(nvda):
	"""A packaged layout without Region is broken, not the 2024.1 layout."""
	nvda.install(
		_module("braille", __path__=[], Region=_Region),
		_module("braille.regions", __path__=[]),
		_module("braille.regions.base"),
	)

	with pytest.raises(ImportError):
		nvda.load("brailleEcho")


@pytest.fixture
def brailleEcho(nvda):
	nvda.install(*_nvda2024Braille())
	return nvda.load("brailleEcho")


def test_untracked_object_defers_to_nvdas_default_regions(brailleEcho):
	class StockObject:
		"""Like NVDAObject, which defines no getBrailleRegions."""

	class Overlaid(brailleEcho.LiveWordBrailleOverlay, StockObject):
		pass

	# NotImplementedError is how getFocusRegions is told to build the regions itself.
	with pytest.raises(NotImplementedError):
		Overlaid().getBrailleRegions()


def test_untracked_object_keeps_an_underlying_override(brailleEcho):
	class CustomObject:
		def getBrailleRegions(self, review=False):
			return ["custom", review]

	class Overlaid(brailleEcho.LiveWordBrailleOverlay, CustomObject):
		pass

	assert Overlaid().getBrailleRegions(review=True) == ["custom", True]


def test_raw_cell_region_identifies_its_object(brailleEcho, monkeypatch):
	"""BrailleHandler.handleCaretMove reads `.obj` on the last region shown."""
	obj = brailleEcho.LiveWordBrailleOverlay()
	live = types.SimpleNamespace(cells=[30, 27])
	monkeypatch.setattr(brailleEcho.wordcontext, "getLiveWordFor", lambda o: live)

	(region,) = obj.getBrailleRegions()

	assert region.obj is obj


def test_raw_cell_region_shows_the_cells_as_they_change(brailleEcho, monkeypatch):
	live = types.SimpleNamespace(cells=[30])
	state = {"live": live}
	monkeypatch.setattr(brailleEcho.wordcontext, "getLiveWordFor", lambda o: state["live"])
	(region,) = brailleEcho.LiveWordBrailleOverlay().getBrailleRegions()
	region.update()
	assert region.brailleCells == [30]

	# Editing assigns a new list rather than changing the old one.
	live.cells = [30, 27]
	region.update()
	assert region.brailleCells == [30, 27]

	# The word is finished.
	state["live"] = None
	region.update()
	assert region.brailleCells == [30, 27]
