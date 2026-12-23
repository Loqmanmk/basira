"""Measures the live server the way the phone uses it: one image, then wait for the answer.

Start the server on this laptop, without --wifi:

    uv run --project backend basira serve

Then give the address it shows on the standard input, so the pairing code stays out of the
command history:

    uv run --project backend python scripts/benchmark.py street.mp4

The time of each step is written by the server when this script leaves.
"""

import argparse
import json
import struct
import sys
import time
from pathlib import Path
from statistics import median

import cv2
import numpy as np
from websockets.sync.client import connect
from websockets.typing import Origin

# The same image as the phone app: see frontend/src/features/camera/camera.ts.
SEND_WIDTH_PX = 960
JPEG_QUALITY = 70
VIDEO_IMAGES_PER_S = 15
MAX_IMAGES = 400
MS_PER_S = 1000
# The first images are slower, while the GPU gets ready.
WARM_UP_S = 5


def read_images(path: Path) -> list[bytes]:
    """Compress the images before the test, so this work is not measured."""
    capture = cv2.VideoCapture(str(path))
    step = max(round(capture.get(cv2.CAP_PROP_FPS) / VIDEO_IMAGES_PER_S), 1)
    images: list[bytes] = []
    index = 0
    while len(images) < MAX_IMAGES and capture.grab():
        if index % step == 0:
            _, image = capture.retrieve()
            height = round(image.shape[0] * SEND_WIDTH_PX / image.shape[1])
            small = cv2.resize(image, (SEND_WIDTH_PX, height), interpolation=cv2.INTER_AREA)
            quality = [cv2.IMWRITE_JPEG_QUALITY, JPEG_QUALITY]
            images.append(cv2.imencode(".jpg", small, quality)[1].tobytes())
        index += 1
    if not images:
        sys.exit(f"no image in {path}")
    return images


def measure(address: str, images: list[bytes], seconds: float) -> list[tuple[float, float]]:
    """Return the moment and the round trip of each image, in seconds."""
    origin, token = address.strip().split("/#token=")
    trips: list[tuple[float, float]] = []
    with connect(origin.replace("http", "ws", 1) + "/ws", origin=Origin(origin)) as socket:
        socket.send(json.dumps({"type": "hello", "version": 1, "token": token}))
        if json.loads(socket.recv(timeout=5))["type"] != "ready":
            sys.exit("the server refused the connection")
        start = time.perf_counter()
        frame_id = 0
        while (sent := time.perf_counter()) - start < seconds:
            frame_id += 1
            image = images[int((sent - start) * VIDEO_IMAGES_PER_S) % len(images)]
            socket.send(struct.pack(">I", frame_id) + image)
            while True:
                message = json.loads(socket.recv(timeout=10))
                if message["type"] == "error":
                    sys.exit(f"the server stopped: {message}")
                if message["type"] == "result":
                    break
            trips.append((sent - start, time.perf_counter() - sent))
    return trips


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("video", type=Path)
    parser.add_argument("--seconds", type=float, default=40)
    arguments = parser.parse_args()
    images = read_images(arguments.video)
    trips = measure(sys.stdin.readline(), images, arguments.seconds)

    kept = [(at, trip * MS_PER_S) for at, trip in trips if at >= WARM_UP_S]
    times = [trip for _, trip in kept]
    third = len(kept) // 3
    sys.stdout.write(
        f"images={len(kept)} per_second={len(kept) / (kept[-1][0] - kept[0][0]):.1f}\n"
        f"round trip: median={median(times):.0f} ms p95={np.percentile(times, 95):.0f} ms"
        f" slowest={max(times):.0f} ms\n"
        f"growing delay? first third={median(times[:third]):.0f} ms"
        f" last third={median(times[-third:]):.0f} ms\n"
    )


if __name__ == "__main__":
    main()
