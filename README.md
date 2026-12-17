# Boomerang Playback

Loop a local video forwards and backwards in VLC 3, endlessly.
Each end frame plays once per turn — **A → B → C → B → A → …**

## Install or update

Quit VLC. Install [desktop VLC 3](https://www.videolan.org/vlc/) and
[Python 3.9+](https://www.python.org/downloads/) with `pip` and `venv`.
Download and extract this repository, then run the command from its folder.

| Platform | Command | Status |
| --- | --- | --- |
| macOS | `./install.sh` | Tested with VLC 3.0.24 |
| Linux | `./install.sh` | Experimental |
| Windows (PowerShell) | `.\install.ps1` | Experimental, untested in VLC |

The installer downloads PyAV into a private Python environment and installs
the extension for your user account. Restart VLC after installation.

## Play a loop

1. Open a short video, such as [A-to-B.mp4](examples/A-to-B.mp4).
2. Choose **VLC → Extensions → Boomerang Playback** on macOS or
   **View → Boomerang Playback** on Windows and Linux.
3. Use **Pause** and **Play** as usual. Press **Stop** to end the loop.

Playback is silent and starts at the beginning. The helper sends a local
video stream to VLC, so seeking is unavailable and the timer may stay at
zero. Long clips can use substantial temporary disk space. Your original
file and Repeat settings stay unchanged.

## Troubleshooting

Run `python3 check.py` (Windows: `python check.py`) to test the installed
helper with the example. Append a quoted video path to check another file.

To uninstall, quit VLC and remove `lua/extensions/boomerang.lua` and
`boomerang-playback/` from the VLC data folder.

- macOS — `~/Library/Application Support/org.videolan.vlc/`
- Linux — `$XDG_DATA_HOME/vlc/` or `~/.local/share/vlc/`
- Windows — `%APPDATA%\vlc\`

## License

[MIT](LICENSE)
