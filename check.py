"""Check the installed Boomerang helper without starting VLC or changing settings."""

import argparse
from http.client import HTTPConnection, HTTPException
import os
from pathlib import Path
import re
import subprocess
import sys
from threading import Timer
import time


ROOT = Path(__file__).resolve().parent


def vlc_data():
    if sys.platform == "win32":
        return Path(os.environ["APPDATA"]) / "vlc"
    if sys.platform == "darwin":
        return Path.home() / "Library/Application Support/org.videolan.vlc"
    return Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local/share") / "vlc"


def check(clip):
    data = vlc_data()
    helper = data / "boomerang-playback"
    windows = sys.platform == "win32"
    python = helper / ("venv/Scripts/python.exe" if windows else "venv/bin/python3")
    script = helper / "boomerang.py"
    for installed in (data / "lua/extensions/boomerang.lua", script):
        if not installed.is_file():
            raise SystemExit(f"Missing {installed.name}. Run the installer again.")
        if installed.read_bytes() != (ROOT / installed.name).read_bytes():
            print(f"Warning: installed {installed.name} differs from this checkout.")
    if not os.access(python, os.X_OK):
        raise SystemExit("Missing or inaccessible Python environment. Run the installer again.")

    started = time.monotonic()
    path = str(clip.resolve())
    args = ["--hex-path", path.encode().hex()] if windows else [path]
    with subprocess.Popen([python, "-I", "-X", "utf8", script, *args],
                          env=dict(os.environ, LC_ALL="C", LANG="C"), stdout=subprocess.PIPE,
                          stdin=subprocess.DEVNULL, bufsize=0) as process:
        # Windows select() cannot monitor a subprocess pipe.
        timeout = Timer(12, process.kill)
        timeout.start()
        try:
            while True:
                line = process.stdout.readline()
                if not line and not timeout.is_alive():
                    raise SystemExit("Timed out waiting for the installed helper.")
                if not line:
                    raise SystemExit(f"No startup response. Helper exit code {process.wait()}.")
                if line.startswith(b"ERROR "):
                    raise SystemExit(line.decode().strip())
                status = re.fullmatch(rb"OK ([\d.]+) http://127\.0\.0\.1:(\d+)(/[a-f0-9]+\.mjpg)\r?\n", line)
                if status:
                    break
            timeout.cancel()
            fps, port, path = status.groups()
            connection = HTTPConnection("127.0.0.1", int(port), timeout=5)
            try:
                connection.request("GET", path.decode())
                with connection.getresponse() as response:
                    if response.status != 200 or response.read(2) != b"\xff\xd8":
                        raise SystemExit("The helper did not return a Motion JPEG stream.")
            finally:
                connection.close()
            print(f"Received video at {float(fps):g} fps after {time.monotonic() - started:.2f}s.")
            if process.wait(timeout=5):
                raise SystemExit("The helper failed while stopping.")
        finally:
            timeout.cancel()
            if process.poll() is None:
                process.kill()
    print("Playback check passed. The helper stopped after disconnect.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("clip", nargs="?", type=Path, default=ROOT / "examples/A-to-B.mp4")
    try:
        check(parser.parse_args().clip)
    except (OSError, HTTPException, subprocess.TimeoutExpired) as error:
        sys.exit(f"Playback check failed ({type(error).__name__}).")
