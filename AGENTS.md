# Boomerang Playback

- Keep this a stock VLC 3 extension. Preserve the user's Repeat settings and shortcuts.
- `boomerang.lua` controls VLC. `boomerang.py` decodes local video and serves frames over loopback. Keep paths and stream URLs out of error messages.
- Keep both installers and `check.py` in sync when changing helper paths or dependencies.
- Test with a virtual environment and the bundled sample. Avoid personal media.

## Tests

```sh
python3 -m venv .venv
.venv/bin/python -m pip install --only-binary=:all: -r requirements.txt
.venv/bin/python -m unittest discover -s tests -v
```

On Windows use `python` and `.venv\Scripts\python.exe`. The VLC integration test uses a temporary profile and skips when VLC is unavailable.

## Releases

Use signed Conventional Commits. Keep the version in the Lua descriptor and match it with a signed `vX.Y.Z` release tag.
