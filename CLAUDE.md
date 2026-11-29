# Working in this repo

- `addon/globalPlugins/brailleEditing/` runs inside NVDA's Python process on Windows and cannot be executed or imported on this machine (no NVDA, no `louis` ctypes binding, no Windows). Treat it as unverified until tested on real NVDA — see `MANUAL_TESTING.md`.
- `addon/globalPlugins/brailleEditing/engine.py` must stay free of NVDA imports (`louis`, `braille`, `brailleInput`, `api`, `textInfos`, etc.) — it's the only part of the addon that's actually unit-tested here, via `tests/` and `liblouis-env`'s `lou_translate` CLI. Keep new logic there when possible instead of in the NVDA glue files.
