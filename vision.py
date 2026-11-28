"""Step 13 · Vision: attach an image to a turn for a vision-capable model.

The OpenAI chat format lets a message's content be a list of parts instead of a
plain string, where one part can be an image. So to "show" the model a picture we
read the file, base64-encode it into a data: URL, and send a user message that is
[the question, the image]. Any vision model behind the gateway (e.g. NVIDIA's
nemotron-vl, a Groq vision model, or a local llava) can then look at it.

Unlike the model's file tools, /image is a command *you* type, so it may point at
any image on your machine (not just the workspace) — it's your own file, read-only,
and only sent to the model.

Part of pk-agent · by Pranav Kulkarni.
"""

import base64
import os

import config

MAX_BYTES = 8_000_000  # refuse images bigger than this (a data: URL inflates them further)
MIME = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg",
        ".gif": "image/gif", ".webp": "image/webp"}


def split_args(value):
    """Parse `/image` arguments into (path, question). A quoted path may contain
    spaces: /image "C:\\my pics\\a.png" what is this?"""
    value = value.strip()
    if value[:1] in ("'", '"'):
        quote = value[0]
        end = value.find(quote, 1)
        if end != -1:
            return value[1:end], value[end + 1:].strip()
        return value[1:].strip(), ""
    path, _, question = value.partition(" ")
    return path.strip(), question.strip()


def encode(path):
    """Read an image (relative to the workspace, or an absolute path) as a data: URL."""
    full = os.path.realpath(os.path.join(config.WORKDIR, path))  # absolute paths pass through
    if not os.path.isfile(full):
        raise FileNotFoundError(f"no such image: {path}")
    mime = MIME.get(os.path.splitext(full)[1].lower())
    if mime is None:
        raise ValueError(f"unsupported image type; use one of {', '.join(sorted(MIME))}")
    size = os.path.getsize(full)
    if size > MAX_BYTES:
        raise ValueError(f"image is {size // 1000} KB; the limit is {MAX_BYTES // 1000} KB")
    with open(full, "rb") as f:
        encoded = base64.b64encode(f.read()).decode()
    return f"data:{mime};base64,{encoded}"


def image_message(path, text):
    """Build a multimodal user message: the question plus the image."""
    return [{"type": "text", "text": text or "Describe this image."},
            {"type": "image_url", "image_url": {"url": encode(path)}}]
