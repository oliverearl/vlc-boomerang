# Boomerang Playback

A VLC 3 extension that plays a local video from start to finish, then backwards
to the start, continuously. Each turn shows the endpoint once. A clip with four
frames plays as `1 → 2 → 3 → 4 → 3 → 2 → 1 → 2 → …`.

This first version is designed for short, silent loops. It leaves the original
file and VLC's repeat settings alone.

## Install

Use desktop VLC 3 with Lua extensions and Python 3.9 or newer with `venv` and
`pip`. Tested on macOS with VLC 3.0.24 and PyAV 15.1. The installer also
recognises standard Linux installations, which are untested. Windows is not
supported yet.

From the repository directory, run

```sh
./install.sh
```

The installer copies the extension and helper to your VLC data directory. It
downloads [PyAV](https://pyav.org/docs/stable/overview/installation.html) into
a private Python environment there. This requires a prebuilt PyAV wheel for
your platform. You don't need a separate FFmpeg executable or administrator
access. Quit and reopen VLC after installation. Rerun the same command to
update the extension.

## Play a loop

1. Open a local video in VLC. You can pause it. If a short clip has already
   ended, it can still be used when it's the only item in the playlist.
2. On macOS, choose **VLC → Extensions → Boomerang Playback**. On Linux
   with the Qt interface, look in **View**.
3. The loop starts from the first frame. Use **Pause** and **Play** as usual.
   Press **Stop**, select the extension again, or play another item to exit.

**Keyboard access on macOS** — Press **⌘⇧/** to search the Help menu, type
`Boom`, then press **↓** and **Return** to toggle Boomerang Playback. This
uses the built-in menu search and needs no shortcut setup.

Try [the three-second example](examples/A-to-B.mp4). The dot only travels
from A to B in the file. With Boomerang Playback enabled, it should return
to A and keep going back and forth.

The extension adds a temporary playlist item while it runs. The loop behaves
like a live stream, so the progress bar cannot seek and the time display may
stay at zero. Play the original item for normal sound and seeking.

## Check a failed start

From the project folder, run the first command to check the installation with
the bundled clip. Use the second to check a particular video.

```sh
python3 check.py
python3 check.py "/path/to/video.mp4"
```

The check uses the installed helper and its Python environment. It verifies
that a video stream starts locally and the helper exits after disconnection.
It doesn't open VLC or change settings. If the bundled clip works but your
video fails, the error can help identify a file access or decoding problem.
If both work and VLC still fails, note the exact message in the extension
dialog. VLC may have different file permissions from Terminal.

On macOS, older versions could show an installer suggestion or report
`exit 1` even when the check passed. Python could fail to detect the text
encoding when launched from VLC. Version 0.1.2 sets a known locale and UTF-8
mode for the helper only. To update an older installation, quit VLC, run
`./install.sh` from this checkout and reopen VLC.

## How it works

[VLC 3 can reject negative playback rates](https://github.com/videolan/vlc-3.0/blob/master/src/input/input.c#L1963-L1976).
The [Lua extension](boomerang.lua) starts a [Python helper](boomerang.py) that
decodes the first video track and sends VLC a continuous Motion JPEG stream.
The helper caches frames during the first forward pass, then reads them in
alternating directions. The stream uses a random, single-use URL bound to
`127.0.0.1` on your computer. Closing playback disconnects the helper and
releases the cache.

- Use a readable local video with at least two frames. Live inputs, network
  URLs, audio and subtitles are excluded.
- Frames are JPEG-compressed and played at the video's average frame rate.
  Variable frame timing, HDR and colour reproduction can differ from the source.
- The first 32 MiB of compressed frames fit in memory. Larger caches move to
  temporary storage and can be much larger than the original video. The cache
  stops growing if a free-space check finds less than 1 GiB available, ending
  playback. Long clips and high resolutions require more disk space and CPU.

## Remove

Quit VLC and remove `lua/extensions/boomerang.lua` and the
`boomerang-playback` directory from the VLC data directory.

| Platform | VLC data directory |
| --- | --- |
| macOS | `~/Library/Application Support/org.videolan.vlc` |
| Linux | `$XDG_DATA_HOME/vlc` or `~/.local/share/vlc` |

## Test

```sh
python3 -m venv .venv
.venv/bin/python3 -m pip install --only-binary=:all: -r requirements.txt
.venv/bin/python3 -m unittest discover -s tests -v
```

The tests generate their own videos. With VLC installed, the integration test
uses a temporary profile and VLC's scene filter to check the displayed frame
order over two complete cycles. It also checks pause, resume, Stop, switching
tracks and removing the temporary playlist entry. Set `VLC` to the full path
of the VLC executable if it isn't on your path or in `/Applications/VLC.app`.
