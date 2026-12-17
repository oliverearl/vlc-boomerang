"""Feed one VLC player a continuous, silent Motion JPEG stream."""

from array import array
from fractions import Fraction
from http.server import BaseHTTPRequestHandler
from itertools import chain, islice
import os
from pathlib import Path
import secrets
import shutil
import signal
from socketserver import TCPServer
import sys
import tempfile
from threading import Timer

try:
    import av
except (ImportError, OSError) as error:
    if __name__ != "__main__":
        raise
    print(f"ERROR PyAV could not load ({type(error).__name__}). Run the installer again.")
    sys.exit(1)


MEMORY_CACHE = 32 * 1024**2
DISK_RESERVE = 1024**3
_timer = None


def alarm(seconds):
    """Bound startup and connection waits even on Windows without SIGALRM."""
    global _timer
    if hasattr(signal, "alarm"):
        signal.alarm(seconds)
        return
    if _timer:
        _timer.cancel()
        _timer = None
    if seconds:
        _timer = Timer(seconds, os._exit, args=(142,))
        _timer.daemon = True
        _timer.start()


class PlaybackError(Exception):
    """An actionable message that can be shown in VLC without a file path."""


def boomerang(frames, cache):
    """Stream the first pass as it is decoded. Store each JPEG only once."""
    offsets = array("Q", [0])
    next_disk_check = MEMORY_CACHE
    for frame in frames:
        # Once the cache spills to disk, leave space for the rest of the system.
        end = offsets[-1] + len(frame)
        if end > next_disk_check:
            if shutil.disk_usage(tempfile.gettempdir()).free < DISK_RESERVE:
                raise OSError("Not enough temporary storage for Boomerang Playback.")
            next_disk_check = end + MEMORY_CACHE
        cache.write(frame)
        offsets.append(end)
        yield frame

    count = len(offsets) - 1
    if count < 2:
        raise PlaybackError("Choose a video with at least two frames.")

    # Both endpoints belong to the forward pass. For ABCD, emit CB ABCD CB ...
    while True:
        for index in chain(range(count - 2, 0, -1), range(count)):
            cache.seek(offsets[index])
            yield cache.read(offsets[index + 1] - offsets[index])


def orient(frames):
    """Apply the display rotation commonly stored on phone videos."""
    first = next(frames, None)
    if first is None:
        return
    angle = first.rotation % 360
    if angle not in (90, 180, 270):
        yield first
        yield from frames
        return

    graph = av.filter.Graph()
    source = graph.add_buffer(template=first)
    if angle == 180:
        filters = [graph.add("hflip"), graph.add("vflip")]
    else:
        filters = [graph.add("transpose", "cclock" if angle == 90 else "clock")]
    sink = graph.add("buffersink")
    graph.link_nodes(source, *filters, sink)
    graph.configure()
    for frame in chain([first], frames):
        source.push(frame)
        yield sink.pull()


def jpegs(video, stream, fps):
    encoder = av.CodecContext.create("mjpeg", "w")
    encoder.pix_fmt = "yuvj420p"
    encoder.time_base = 1 / fps
    encoder.qmin, encoder.qmax = 2, 4
    for index, frame in enumerate(orient(video.decode(stream))):
        if index == 0:
            encoder.width, encoder.height = frame.width, frame.height
        frame.pts = index
        frame.time_base = encoder.time_base
        for packet in encoder.encode(frame):
            yield bytes(packet)


class Playback(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass  # Keep the private URL out of request logs.

    def do_GET(self):
        if self.path != self.server.path:
            self.send_error(404)
            return
        alarm(0)
        self.server.connected = True
        self.server.server_close()  # Only the accepted connection is needed.
        self.send_response(200)
        self.send_header("Content-Type", "application/octet-stream")
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        try:
            for frame in self.server.frames:
                self.wfile.write(frame)
        except (BrokenPipeError, ConnectionResetError):
            pass  # VLC stopped, switched tracks or quit.


def serve(frames, fps):
    # Trigger validation and decoding before VLC switches away from the source.
    first_two = list(islice(frames, 2))

    try:
        # HTTPServer resolves a hostname during bind, which can exhaust the
        # startup timeout. Playback only needs a numeric loopback address.
        listener = TCPServer(("127.0.0.1", 0), Playback)
    except OSError as error:
        raise PlaybackError(f"Could not start the local stream on 127.0.0.1 (OS error {error.errno}).") from error
    with listener as server:
        server.path = "/" + secrets.token_hex(16) + ".mjpg"
        server.frames = chain(first_two, frames)
        server.connected = False
        url = f"http://127.0.0.1:{server.server_address[1]}{server.path}"
        # Don't leave a helper behind if VLC closes before opening the stream.
        alarm(15)
        print(f"OK {float(fps):.6f} {url}", flush=True)
        while not server.connected:
            server.handle_request()


def play(path):
    if not path.is_file():
        raise PlaybackError("Open a readable local video file first.")
    with av.open(str(path), options={"protocol_whitelist": "file"}) as video:
        cover = av.stream.Disposition.attached_pic
        stream = next((s for s in video.streams.video if not s.disposition & cover), None)
        if stream is None:
            raise PlaybackError("This file has no video track.")
        fps = stream.average_rate or stream.guessed_rate or Fraction(30)
        with tempfile.SpooledTemporaryFile(max_size=MEMORY_CACHE) as cache:
            serve(boomerang(jpegs(video, stream, fps), cache), fps)


def main(path):
    try:
        play(path)
        return 0
    except PlaybackError as error:
        message = str(error)
    except PermissionError:
        message = "Access denied. Check that VLC can read the file and use temporary storage."
    except av.FFmpegError as error:
        message = f"Cannot decode this video ({type(error).__name__}, FFmpeg error {error.errno})."
    except OSError as error:
        message = f"Cannot read the file or write temporary data (OS error {error.errno})."
    except Exception as error:
        # Never pass a raw traceback, path or media metadata through to VLC.
        message = f"Playback helper failed ({type(error).__name__}, PyAV {av.__version__})."
    print("ERROR " + message, flush=True)
    return 1


if __name__ == "__main__":
    alarm(8)
    if sys.argv[1:2] == ["--hex-path"]:
        path = bytes.fromhex(sys.argv[2]).decode("utf-8")
    else:
        path = sys.argv[1]
    sys.exit(main(Path(path)))
