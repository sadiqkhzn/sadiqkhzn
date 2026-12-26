"""Renders the loops and stills: python render.py OUT_DIR [layout theme]"""
import os

os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")

import multiprocessing as mp
import subprocess
import sys
import time
from pathlib import Path

import cv2

from draw import Jellyfish, load, to_bytes

SECONDS = 14
STILL = .30
# saved width and height, pictures a second, and how hard to squeeze the file (higher is smaller)
# phones get a smaller and simpler file, the GitHub app is slow at unpacking big ones
SAVED = {"wide": (1360, 752), "phone": (660, 840)}
FPS = {"wide": 25, "phone": 15}
SQUEEZE = {"dark": 46, "light": 50}

fish = None


def start(layout):
    global fish
    cv2.setNumThreads(1)
    fish = Jellyfish(load(), layout)


def picture(job):
    layout, theme, f = job
    return cv2.resize(to_bytes(fish.frame(f, theme)), SAVED[layout], interpolation=cv2.INTER_AREA).tobytes()


def encoder(path, layout, theme):
    w, h = SAVED[layout]
    return subprocess.Popen([
        "ffmpeg", "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{w}x{h}", "-r", str(FPS[layout]),
        "-i", "-", "-vf", f"scale=out_color_matrix=bt709:out_range=pc,format={'yuv420p' if layout == 'phone' else 'yuv420p10le'}",
        "-color_range", "pc", "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "iec61966-2-1",
        "-c:v", "libsvtav1", "-preset", "6", "-crf", str(SQUEEZE[theme]), "-svtav1-params", "tune=0:fast-decode=1" if layout == "phone" else "tune=0", str(path),
    ], stdin=subprocess.PIPE)


def render(out, layout, theme):
    began, name = time.time(), out / f"jellyfish-{layout}-{theme}"
    frames = FPS[layout] * SECONDS
    jobs = [(layout, theme, i / frames) for i in range(frames)]
    with mp.get_context("spawn").Pool(initializer=start, initargs=(layout,)) as pool:
        still = pool.apply(picture, ((layout, theme, STILL),))
        size = "x".join(map(str, SAVED[layout]))
        subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", size, "-i", "-",
                        "-frames:v", "1", "-c:v", "libwebp", "-quality", "88", f"{name}.webp"], input=still, check=True)
        video = encoder(f"{name}.avif", layout, theme)
        for frame in pool.imap(picture, jobs, chunksize=2):
            video.stdin.write(frame)
        video.stdin.close()
        if video.wait():
            sys.exit("ffmpeg could not write the loop")
    kb = Path(f"{name}.avif").stat().st_size // 1000
    print(f"{layout} {theme}: {frames} frames, {kb} KB, {time.time() - began:.0f} s", flush=True)


if __name__ == "__main__":
    out = Path(sys.argv[1])
    out.mkdir(parents=True, exist_ok=True)
    wanted = [tuple(sys.argv[2:4])] if len(sys.argv) > 3 else [(l, t) for l in SAVED for t in SQUEEZE]
    for layout, theme in wanted:
        render(out, layout, theme)
