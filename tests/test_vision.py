"""Vision: encoding a workspace image into a multimodal message, safely."""

import base64
import os
import shutil
import struct
import tempfile
import unittest
import zlib

import config
import context
import vision


def make_png(path, width=8, height=8, rgb=(255, 0, 0)):
    """Write a tiny solid-colour PNG with the standard library only."""
    def chunk(kind, data):
        body = kind + data
        return struct.pack(">I", len(data)) + body + struct.pack(">I", zlib.crc32(body) & 0xffffffff)

    raw = b"".join(b"\x00" + bytes(rgb) * width for _ in range(height))
    png = (b"\x89PNG\r\n\x1a\n"
           + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0))
           + chunk(b"IDAT", zlib.compress(raw))
           + chunk(b"IEND", b""))
    with open(path, "wb") as f:
        f.write(png)


class VisionTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.saved_workdir = config.WORKDIR
        config.WORKDIR = os.path.realpath(self.tmp)
        make_png(os.path.join(self.tmp, "pic.png"))

    def tearDown(self):
        config.WORKDIR = self.saved_workdir
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_encode_returns_valid_data_url(self):
        url = vision.encode("pic.png")
        self.assertTrue(url.startswith("data:image/png;base64,"))
        base64.b64decode(url.split(",", 1)[1])  # decodes without error

    def test_image_message_shape(self):
        message = vision.image_message("pic.png", "what colour?")
        self.assertEqual(message[0], {"type": "text", "text": "what colour?"})
        self.assertEqual(message[1]["type"], "image_url")
        self.assertTrue(message[1]["image_url"]["url"].startswith("data:image/png"))

    def test_unsupported_type_is_rejected(self):
        open(os.path.join(self.tmp, "notes.txt"), "w").close()
        with self.assertRaises(ValueError):
            vision.encode("notes.txt")

    def test_missing_file_raises(self):
        with self.assertRaises(FileNotFoundError):
            vision.encode("nope.png")

    def test_absolute_path_outside_workspace_is_allowed(self):
        # /image is user-typed, so it may point anywhere the user owns
        outside = tempfile.mkdtemp()
        try:
            make_png(os.path.join(outside, "out.png"))
            url = vision.encode(os.path.join(outside, "out.png"))
            self.assertTrue(url.startswith("data:image/png;base64,"))
        finally:
            shutil.rmtree(outside, ignore_errors=True)

    def test_split_args_handles_quotes_and_spaces(self):
        self.assertEqual(vision.split_args('"C:/my pics/a.jpeg" what is this?'),
                         ("C:/my pics/a.jpeg", "what is this?"))
        self.assertEqual(vision.split_args("pic.png describe it"), ("pic.png", "describe it"))
        self.assertEqual(vision.split_args("pic.png"), ("pic.png", ""))
        self.assertEqual(vision.split_args('"only a path.png"'), ("only a path.png", ""))

    def test_image_does_not_inflate_token_estimate(self):
        huge = "data:image/png;base64," + "A" * 100_000
        messages = [{"role": "user", "content": [
            {"type": "text", "text": "hi"},
            {"type": "image_url", "image_url": {"url": huge}}]}]
        # counted as a flat ~1000 tokens, not ~25000 from the base64
        self.assertLess(context.estimate_tokens(messages), 2000)


if __name__ == "__main__":
    unittest.main()
