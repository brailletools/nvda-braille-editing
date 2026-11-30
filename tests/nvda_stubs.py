"""Minimal stand-ins for the NVDA modules the glue code imports, so that its control
flow can be tested without NVDA. They show what the addon asks of NVDA, not how NVDA
or an application responds -- see MANUAL_TESTING.md for that.
"""

from __future__ import annotations

import importlib
import sys
import types
from pathlib import Path

PACKAGE = "brailleEditing_under_test"
_PACKAGE_DIR = Path(__file__).resolve().parent.parent / "addon" / "globalPlugins" / "brailleEditing"


def _module(name: str, **attrs) -> types.ModuleType:
	module = types.ModuleType(name)
	module.__dict__.update(attrs)
	return module


class FakeNVDA:
	"""Installs the stubs for one test and records the keys the addon produces."""

	def __init__(self, monkeypatch):
		self._monkeypatch = monkeypatch
		#: Keys sent straight to the operating system, via gesture.send().
		self.sent: list[str] = []
		#: Keys routed through NVDA's script lookup, where the addon's own global
		#: bindings would receive them again.
		self.emulated: list[str] = []
		self.typed: list[str] = []
		self.focus = object()
		self.handler = types.SimpleNamespace(
			table=types.SimpleNamespace(contracted=True, fileName="fake.ctb"),
			sendChars=self.typed.append,
		)
		nvda = self

		class KeyboardInputGesture:
			def __init__(self, name):
				self.name = name

			@classmethod
			def fromName(cls, name):
				return cls(name)

			def send(self):
				nvda.sent.append(self.name)

		manager = types.SimpleNamespace(emulateGesture=lambda g: nvda.emulated.append(g.name))
		self.install(
			_module("api", getFocusObject=lambda: nvda.focus),
			_module("baseObject", ScriptableObject=type("ScriptableObject", (), {})),
			_module("editableText", EditableText=type("EditableText", (), {})),
			_module("globalPluginHandler", GlobalPlugin=type("GlobalPlugin", (), {})),
			_module("logHandler", log=types.SimpleNamespace(error=lambda *args, **kwargs: None)),
			_module("brailleInput", handler=self.handler),
			_module("inputCore", manager=manager),
			_module("keyboardHandler", KeyboardInputGesture=KeyboardInputGesture),
			_module("textInfos", POSITION_CARET="caret", UNIT_WORD="word"),
		)
		self.install(_module(PACKAGE, __path__=[str(_PACKAGE_DIR)]))

	def install(self, *modules):
		for module in modules:
			self._monkeypatch.setitem(sys.modules, module.__name__, module)

	def load(self, name: str):
		return importlib.import_module(f"{PACKAGE}.{name}")

	def unload(self):
		for name in [n for n in sys.modules if n.startswith(f"{PACKAGE}.")]:
			del sys.modules[name]
