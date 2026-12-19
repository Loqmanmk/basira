"""Checks each image from the network before it is decoded, then decodes it.

Hostile data is expected: the size is checked first, then the format and the dimensions from the
header only, and the full decoding comes last.
"""

import io
import struct
from dataclasses import dataclass

import numpy as np
from PIL.JpegImagePlugin import JpegImageFile

from basira.application.ports import Image

_FRAME_ID = struct.Struct(">I")
# Every JPEG file starts with these bytes.
_JPEG_START = b"\xff\xd8\xff"


class FrameError(Exception):
    """The image is refused. The message is a short code that can be sent back to the phone."""


@dataclass(frozen=True, slots=True)
class FrameLimits:
    max_bytes: int
    max_pixels: int
    max_side_px: int


def decode_frame(data: bytes, limits: FrameLimits) -> tuple[int, Image]:
    """Return the frame number and the image in blue-green-red order, like OpenCV."""
    if len(data) > _FRAME_ID.size + limits.max_bytes:
        raise FrameError("too_large")
    if len(data) <= _FRAME_ID.size:
        raise FrameError("broken")
    (frame_id,) = _FRAME_ID.unpack_from(data)

    payload = data[_FRAME_ID.size :]
    if not payload.startswith(_JPEG_START):
        raise FrameError("not_jpeg")
    try:
        # The JPEG reader is called directly: `PIL.Image.open` is replaced by Ultralytics, which
        # tries to install a package when it cannot recognise a file. Opening reads the header only.
        with JpegImageFile(io.BytesIO(payload)) as picture:
            width, height = picture.size
            if width * height > limits.max_pixels or max(width, height) > limits.max_side_px:
                raise FrameError("too_large")
            picture.load()
            red_green_blue = np.asarray(picture.convert("RGB"), dtype=np.uint8)
    except (OSError, SyntaxError, ValueError) as error:
        # A cut or damaged JPEG fails while it is decoded.
        raise FrameError("broken") from error
    return frame_id, np.ascontiguousarray(red_green_blue[:, :, ::-1])
