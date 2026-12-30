from contextlib import redirect_stdout
from fractions import Fraction
from io import BytesIO, StringIO
from itertools import islice
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
import wave

import av

import boomerang


def make_clip(path, count=6, fps=5):
    """An MP4 with a different shade of grey for each frame."""
    with av.open(str(path), "w") as video:
        stream = video.add_stream("libx264", rate=fps)
        stream.width, stream.height = 160, 120
        for i in range(count):
            frame = av.VideoFrame(stream.width, stream.height, "yuv420p")
            for plane, value in zip(frame.planes, (32 + 32 * i, 128, 128)):
                plane.update(bytes([value]) * plane.buffer_size)
            video.mux(stream.encode(frame))
        video.mux(stream.encode(None))


def brightness(image):
    with av.open(image) as source:
        frame = next(source.decode(video=0)).reformat(format="gray")
        return bytes(frame.planes[0])[0]


class PlaybackTests(unittest.TestCase):
    def test_windows_path_argument(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "café & %TEMP%.mp4"
            path.write_bytes(b"broken")
            result = subprocess.run(
                [sys.executable, "-I", "-X", "utf8", boomerang.__file__,
                 "--hex-path", str(path).encode().hex()],
                capture_output=True, text=True, timeout=5,
            )
            # Decoding should reach the actual file without expanding %TEMP%.
            self.assertIn("ERROR Cannot decode this video", result.stdout)

    def test_two_frames_alternate(self):
        frames = boomerang.boomerang([b"A", b"B"], BytesIO())
        self.assertEqual(b"".join(islice(frames, 7)), b"ABABABA")

    def test_first_pass_is_streamed_and_cached_only_once(self):
        source = iter([b"A", b"BB", b"CCC", b"DDDD"])
        with tempfile.SpooledTemporaryFile(max_size=4) as cache:
            frames = boomerang.boomerang(source, cache)
            self.assertEqual(next(frames), b"A")
            self.assertEqual(cache.tell(), 1)
            sequence = [f[:1] for f in islice(frames, 18)]
            self.assertEqual(b"".join(sequence), b"BCDCBA" * 3)
            self.assertEqual(cache.seek(0, 2), 10)

    def test_mp4_preserves_frame_order_and_fractional_rate(self):
        fps = Fraction(30000, 1001)
        with tempfile.TemporaryDirectory() as directory:
            clip = Path(directory) / "source.mp4"
            make_clip(clip, fps=fps)
            original = clip.read_bytes()

            def inspect(frames, rate):
                self.assertEqual(rate, fps)
                images = list(islice(frames, 21))
                levels = [brightness(BytesIO(image)) for image in images[:6]]
                self.assertEqual(levels, sorted(set(levels)))
                cycle = images[:6] + images[4:0:-1]
                self.assertEqual(images, cycle * 2 + images[:1])

            with patch.object(boomerang, "serve", side_effect=inspect) as serve:
                boomerang.play(clip)
                serve.assert_called_once()
            self.assertEqual(clip.read_bytes(), original)

    def test_rejects_single_frame_before_listening(self):
        with tempfile.TemporaryDirectory() as directory:
            clip = Path(directory) / "still.mp4"
            make_clip(clip, count=1)
            with self.assertRaisesRegex(boomerang.PlaybackError, "at least two frames"):
                boomerang.play(clip)

    def test_rejects_non_files(self):
        with self.assertRaisesRegex(boomerang.PlaybackError, "local video"):
            boomerang.play(Path("."))

    def test_rejects_audio(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "sound.wav"
            with wave.open(str(path), "wb") as audio:
                audio.setparams((1, 2, 8000, 0, "NONE", ""))
                audio.writeframes(bytes(16000))
            with self.assertRaisesRegex(boomerang.PlaybackError, "no video track"):
                boomerang.play(path)

    def test_low_disk_space_stops_cache_growth(self):
        with patch.object(boomerang, "MEMORY_CACHE", 1), patch("shutil.disk_usage") as usage:
            usage.return_value.free = 0
            cache = BytesIO()
            with self.assertRaisesRegex(OSError, "temporary storage"):
                next(boomerang.boomerang([b"test"], cache))
            self.assertEqual(cache.tell(), 0)

    def test_reports_missing_pyav_before_startup(self):
        result = subprocess.run(
            [sys.executable, "-I", "-S", boomerang.__file__, "unused"],
            capture_output=True, text=True, timeout=5,
        )
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("ERROR PyAV could not load", result.stdout)

    def test_startup_does_not_resolve_a_hostname(self):
        def disconnect(server):
            server.connected = True

        output = StringIO()
        with patch("socket.getfqdn", side_effect=AssertionError("unexpected lookup")), \
                patch("boomerang.alarm"), redirect_stdout(output), \
                patch.object(boomerang.TCPServer, "handle_request", disconnect):
            boomerang.serve(iter([b"A", b"B"]), 24)
        self.assertRegex(output.getvalue(), r"^OK 24[.]000000 http://127[.]0[.]0[.]1:[0-9]+/")

    def test_distinguishes_video_and_socket_failures(self):
        with tempfile.TemporaryDirectory() as directory:
            clip = Path(directory) / "private.mp4"
            clip.write_bytes(b"broken")
            output = StringIO()
            with redirect_stdout(output):
                self.assertEqual(boomerang.main(clip), 1)
            self.assertIn("ERROR Cannot decode this video", output.getvalue())
            self.assertNotIn(str(clip), output.getvalue())

            make_clip(clip)
            output = StringIO()
            with redirect_stdout(output), patch.object(
                boomerang, "TCPServer", side_effect=PermissionError(1, "denied")
            ):
                self.assertEqual(boomerang.main(clip), 1)
            self.assertIn("ERROR Could not start the local stream", output.getvalue())

    def test_unexpected_failure_reports_type_without_private_details(self):
        output = StringIO()
        with redirect_stdout(output), patch.object(
            boomerang, "play", side_effect=RuntimeError("private filename")
        ):
            self.assertEqual(boomerang.main(Path("unused")), 1)
        self.assertIn("RuntimeError", output.getvalue())
        self.assertNotIn("private filename", output.getvalue())
