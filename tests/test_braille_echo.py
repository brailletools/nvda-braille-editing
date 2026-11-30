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
