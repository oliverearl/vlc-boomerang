"""Run with the same virtual environment that provides PyAV to the helper."""

import os
from pathlib import Path
import shlex
import shutil
import subprocess
import sys
import tempfile
import unittest

from test_playback import brightness, make_clip


ROOT = Path(__file__).resolve().parents[1]
VLC = os.environ.get("VLC") or shutil.which("vlc")
if not VLC and sys.platform == "darwin":
    VLC = "/Applications/VLC.app/Contents/MacOS/VLC"


@unittest.skipUnless(VLC and Path(VLC).is_file(), "VLC 3 is not installed")
class VLCTests(unittest.TestCase):
    def test_vlc_playback(self):
        with tempfile.TemporaryDirectory() as temp:
            home = Path(temp)
            data = home / "share/vlc"
            if sys.platform == "darwin":
                data = home / "Library/Application Support/org.videolan.vlc"
            helper = data / "boomerang-playback"
            helper.mkdir(parents=True)
            # Exercise real shell exit codes and a warning before a valid response.
            launcher = helper / "venv/bin/python3"
            launcher.parent.mkdir(parents=True)
            launcher.write_text(
                '#!/bin/sh\n'
                # Simulate Python failing before the script runs under VLC's locale.
                'if [ "$LC_ALL" != C ] || [ "$LANG" != C ] || '
                '[ "$1 $2 $3" != "-I -X utf8" ]; then exit 1; fi\n'
                'if [ -f "$HOME/timeout" ]; then exit 142; fi\n'
                'if [ -f "$HOME/missing" ]; then exit 127; fi\n'
                'echo "Warning from the launcher"\n'
                f'exec {shlex.quote(sys.executable)} "$@"\n'
            )
            launcher.chmod(0o755)
            shutil.copy(ROOT / "boomerang.py", helper)
            (data / "lua/extensions").mkdir(parents=True)
            (data / "lua/intf").mkdir()
            shutil.copy(ROOT / "boomerang.lua", data / "lua/extensions")
            shutil.copy(ROOT / "tests/vlc_smoke.lua", data / "lua/intf")
            clip = home / "A café's $(false) & #1.mp4"
            make_clip(clip, fps=24)
            make_clip(home / "other.mp4", fps=1)

            env = dict(os.environ, HOME=temp, XDG_DATA_HOME=str(home / "share"))
            result = subprocess.run(
                [sys.executable, str(ROOT / "check.py"), str(clip)],
                env=env, capture_output=True, text=True, timeout=20,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn("Playback check passed", result.stdout)
            result = subprocess.run(
                [VLC, "--ignore-config", "--no-media-library", "--no-audio",
                 "--vout=dummy", "--no-video-title-show", "--no-osd",
                 "-I", "luaintf", "--lua-intf=vlc_smoke",
                 "--video-filter=scene", "--scene-ratio=1", "--scene-format=png",
                 "--scene-path=" + temp, str(clip)],
                env=env,
                capture_output=True, text=True, timeout=30,
            )
            self.assertIn("BOOMERANG TEST PASSED", result.stdout, result.stdout + result.stderr)
            # Check rendered frames, including both turns. Disregard any frames
            # captured from the original MP4 before the extension took over.
            levels = [brightness(str(p)) for p in sorted(home.glob("scene*.png"))]
            sequence = [round((level / 255 * 219 + 16 - 32) / 32) for level in levels]
            self.assertIn("012345432101234543210", "".join(map(str, sequence)), levels)
