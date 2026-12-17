"""Feed one VLC player a continuous, silent Motion JPEG stream."""

from array import array
from fractions import Fraction
from http.server import BaseHTTPRequestHandler, HTTPServer
from itertools import chain, islice
from pathlib import Path
import secrets
import shutil
import signal
import sys
import tempfile

import av


MEMORY_CACHE = 32 * 1024**2
DISK_RESERVE = 1024**3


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
        raise ValueError("Choose a video with at least two frames.")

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
        signal.alarm(0)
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

    with HTTPServer(("127.0.0.1", 0), Playback) as server:
        server.path = "/" + secrets.token_hex(16) + ".mjpg"
        server.frames = chain(first_two, frames)
        server.connected = False
        url = f"http://127.0.0.1:{server.server_port}{server.path}"
        # Don't leave a helper behind if VLC closes before opening the stream.
        signal.alarm(15)
        print(f"OK {float(fps):.6f} {url}", flush=True)
        while not server.connected:
            server.handle_request()


def play(path):
    if not path.is_file():
        raise ValueError("Open a readable local video file first.")
    with av.open(str(path), options={"protocol_whitelist": "file"}) as video:
        cover = av.stream.Disposition.attached_pic
        stream = next((s for s in video.streams.video if not s.disposition & cover), None)
        if stream is None:
            raise ValueError("This file has no video track.")
        fps = stream.average_rate or stream.guessed_rate or Fraction(30)
        with tempfile.SpooledTemporaryFile(max_size=MEMORY_CACHE) as cache:
            serve(boomerang(jpegs(video, stream, fps), cache), fps)


if __name__ == "__main__":
    # Bound how long the VLC extension can wait for the first status line.
    signal.alarm(8)
    try:
        play(Path(sys.argv[1]))
    except (av.FFmpegError, OSError):
        print("ERROR Could not read the video or start local playback.", flush=True)
        sys.exit(1)
    except ValueError as error:
        print(f"ERROR {error}", flush=True)
        sys.exit(1)
