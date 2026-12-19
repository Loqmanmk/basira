"""Finds photos that are almost the same, even after resizing or compression."""

import cv2
import numpy as np

from basira.application.ports import Image

_HASH_WIDTH = 8


def difference_hash(image: Image) -> int:
    """64 bits saying, for each point of a tiny gray copy, if it is brighter than its neighbour."""
    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
    tiny = cv2.resize(gray, (_HASH_WIDTH + 1, _HASH_WIDTH), interpolation=cv2.INTER_AREA)
    bits = (tiny[:, 1:] > tiny[:, :-1]).flatten()
    return int(np.packbits(bits).view(">u8")[0])


def hamming_distance(first: int, second: int) -> int:
    return (first ^ second).bit_count()
