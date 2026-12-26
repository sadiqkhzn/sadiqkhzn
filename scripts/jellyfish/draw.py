"""A jellyfish made of numbers.

The bell carries one mark for every contribution of the past year, showing that
day's count. Every tentacle is a project, with the pull requests merged there.
"""
import json
import math
import sys
from pathlib import Path

import cv2
import numpy as np

from colors import COLORS
from paint import FIRST, Font, draw_dots, draw_letters, fill_mesh

HERE = Path(__file__).parent
FONT = Font(HERE / "fonts/JetBrainsMono-Bold.woff2")
TAU = 2 * math.pi
SCALE = 2
CAMERA = 9.5
FOCAL = 905 * SCALE

def flat(c, bell, faint, **rest):
    """The bell keeps one color all over, only the light on it changes."""
    return dict(page=c["page"], top=c[bell], low=c[bell], edge=c["lit"], body=c[faint], rim=c[faint], name=c["text"],
                number=c["accent"], count=c["accent"], arms=c["main"], thread=c["side"], speck=c[faint], **rest)


THEMES = {
    "dark": flat(COLORS["dark"], "lit", "side", soft=1.0, skin=.80, far=.30),
    "light": flat(COLORS["light"], "main", "lit", soft=.85, skin=.92, far=.22),
}
# picture size, size and place of the bell, where the tentacles end, text size, where the text fades in
LAYOUTS = {
    "wide": dict(size=(850, 470), bell=1.0, at=(-2.36, .46), end=(5.0, -.17, 1.96), text=.176, start=.10),
    "phone": dict(size=(440, 560), bell=.66, at=(-1.12, 1.72), end=(2.60, -.74, 1.92), text=.176, start=.26),
}


def rgb(code):
    return np.array([int(code[i:i + 2], 16) / 255 for i in (1, 3, 5)], np.float32)


def ease(x):
    x = np.clip(x, 0, 1)
    return x * x * (3 - 2 * x)


def unit(v):
    return v / np.maximum(np.linalg.norm(v, axis=-1, keepdims=True), 1e-9)


def short_name(repo):
    owner, name = repo.split("/")
    if name.endswith(".github.io"):
        return name[:-len(".github.io")]
    return f"{owner.split('-')[0]} {name}" if name == "docs" else name


# the bell leans up and to the left, across and deep span its rim
UP = unit(np.array([-.66, .72, .12]))
ACROSS = unit(np.cross(UP, [0, 0, 1.]))
DEEP = np.cross(UP, ACROSS)
LIGHT = unit(np.array([-.3, .85, .45]))


class Jellyfish:
    def __init__(self, data, layout="wide"):
        self.look = LAYOUTS[layout]
        self.w, self.h = (v * SCALE for v in self.look["size"])
        self.count = str(len(data["merged"]) + data.get("private", 0))
        rng = np.random.default_rng(2)

        repos = {}
        for pr in sorted(data["merged"], key=lambda pr: pr["at"], reverse=True):
            repos.setdefault(pr["repo"], []).append(pr["number"])
        # long rows and short rows mixed, and the same place for a project every time
        self.repos = sorted(repos.items(), key=lambda r: hash_of(r[0]))
        self.text = self.look["text"] * min(1, (19 / len(self.repos)) ** .75)

        days = np.array([c for _, c in data["days"]])
        self.lay_skin(np.repeat(days, days))
        n = 900
        self.arm_turn = rng.integers(0, 4, n) * TAU / 4 + rng.normal(0, .35, n)
        self.arm_start, self.arm_length = rng.random(n), rng.uniform(2, 4.2, n)
        self.arm_code = rng.choice(np.repeat(days, days), n) % 10 + ord("0") - FIRST
        n = 260
        self.speck = rng.uniform((-6, -4, -4), (6, 4, 3), (n, 3))
        self.speck_size, self.speck_drift = rng.random(n), rng.integers(0, 2, n)

    # shape

    def bell(self, s, turn, squeeze):
        """s runs from the top of the bell (0) to its rim (1)."""
        g = s * 2.02
        pull = 1 - .22 * squeeze * ease(s * 1.1)
        r = 1.60 * np.sin(np.minimum(g, 1.62) + np.maximum(g - 1.62, 0) * .35) ** .88 * pull
        h = 1.50 * np.cos(g * .93) * (1 + .14 * squeeze) - .10
        frill = ease((s - .72) / .28) * np.cos(turn * 18)
        r, h = r * (1 + .024 * frill), h - .04 * frill
        shape = UP * h[..., None] + ACROSS * (r * np.cos(turn))[..., None] + DEEP * (r * np.sin(turn))[..., None]
        return self.at + shape * self.look["bell"]

    def lay_skin(self, counts):
        """Rows of marks around the bell, as many as there are contributions."""
        self.at = np.zeros(3)
        total = len(counts)
        rows = max(8, round(48 * (total / 3600) ** .5))
        s = (np.arange(rows) + .7) / rows
        around = np.linalg.norm(self.bell(s, np.zeros(rows), 0) - self.bell(s, np.full(rows, math.pi), 0), axis=1)
        per_row = np.maximum(np.round(around / around.sum() * total).astype(int), 3)
        per_row[-1] += total - per_row.sum()
        self.skin_s = np.repeat(s, per_row)
        self.skin_turn = np.concatenate([(np.arange(n) + i % 2 / 2) * TAU / n for i, n in enumerate(per_row)])
        self.skin_code = np.array([ord(str(c)[i % len(str(c))]) - FIRST for i, c in enumerate(counts)])
        self.skin_busy = np.minimum(counts / 40, 1)
        self.skin_size = .112 * self.look["bell"] * (3600 / total) ** .5

    # camera

    def project(self, p):
        z = CAMERA - p[..., 2]
        k = FOCAL / np.maximum(z, .05)
        return self.w / 2 + p[..., 0] * k, self.h / 2 - p[..., 1] * k, k

    # paint

    def letters(self, img, code, p, u, v, size, color, alpha):
        x, y, _ = self.project(p)
        x1, y1, _ = self.project(p + u * 1e-3)
        x2, y2, _ = self.project(p + v * 1e-3)
        k = np.broadcast_to(size, len(p)) * 1e3
        o = np.argsort(p[:, 2])
        color = np.broadcast_to(color, (len(p), 3)).astype(float)
        alpha = np.clip(np.broadcast_to(alpha, len(p)), 0, 1)
        draw_letters(img, FONT.sheet, FONT.sizes, np.asarray(code)[o].astype(np.int64), x[o], y[o],
                     ((x1 - x) * k)[o], ((y1 - y) * k)[o], ((x2 - x) * k)[o], ((y2 - y) * k)[o],
                     np.ascontiguousarray(color[o]), np.ascontiguousarray(alpha[o]),
                     FONT.advance, FONT.height, FONT.ascent)

    def dots(self, img, p, size, color, alpha):
        x, y, k = self.project(p)
        n = len(p)
        draw_dots(img, x, y, np.broadcast_to(size, n) * k, color.astype(float),
                  np.ascontiguousarray(np.broadcast_to(alpha, n)).astype(float))

    def membrane(self, squeeze):
        """How much soft light the far and the near half of the bell give off."""
        rows, cols = 60, 160
        s, turn = np.meshgrid(np.linspace(.002, 1, rows), np.linspace(0, TAU, cols, endpoint=False), indexing="ij")
        v = self.bell(s, turn, squeeze).reshape(-1, 3)
        i, j = (g.ravel() for g in np.meshgrid(np.arange(rows - 1), np.arange(cols), indexing="ij"))
        a, b = i * cols + j, i * cols + (j + 1) % cols
        faces = np.concatenate([np.stack([a, a + cols, b + cols], 1), np.stack([a, b + cols, b], 1)])
        normal = np.zeros_like(v)
        flat = np.cross(v[faces[:, 1]] - v[faces[:, 0]], v[faces[:, 2]] - v[faces[:, 0]])
        for k in range(3):
            np.add.at(normal, faces[:, k], flat)
        normal = unit(normal)
        normal *= np.sign(((v - self.at) * normal).sum())
        facing = (normal * unit(np.array([0, 0, CAMERA]) - v)).sum(1)
        edge = (1 - np.abs(facing)) ** 2.2
        lit = np.clip(normal @ LIGHT, 0, 1)
        light = np.stack([.42 * edge + .10 * lit ** 2, .10 + .30 * edge, .18 * s.ravel() ** 5], 1)
        x, y, _ = self.project(v)
        near = facing[faces].mean(1) >= 0
        halves = []
        for half in (faces[~near], faces[near]):
            img = np.zeros((self.h, self.w, 3), np.float32)
            fill_mesh(img, np.full((self.h, self.w), 1e9, np.float32), x, y, CAMERA - v[:, 2], half, light)
            halves.append(cv2.GaussianBlur(img, (0, 0), 1.2))
        return halves

    def glaze(self, img, light, amount):
        t = self.theme
        for k, name in enumerate(("edge", "body", "rim")):
            a = light[..., k:k + 1] * amount
            if self.dark:
                img += a * t[name]
            else:
                img += (t[name] - img) * np.clip(a * 1.5, 0, 1)

    def skin(self, squeeze, f):
        s, turn = self.skin_s, self.skin_turn
        p = self.bell(s, turn, squeeze)
        u = unit(self.bell(s, turn + 1e-3, squeeze) - p)
        v = -unit(self.bell(s + 1e-3, turn, squeeze) - p)
        normal = np.cross(u, v)
        normal *= np.sign((normal * (p - self.at)).sum(1))[:, None]
        facing = (normal * unit(np.array([0, 0, CAMERA]) - p)).sum(1)
        flip = np.where(u[:, 0] < 0, -1., 1.)[:, None]
        lit = np.clip(normal @ LIGHT, 0, 1)
        bright = .20 + .55 * lit ** 1.5 + .75 * (1 - np.abs(facing)) ** 1.5 + .30 * self.skin_busy
        wave = .5 * np.exp(-((s - f * 2 % 1 * 1.3) / .13) ** 2)
        mix = (s ** 2)[:, None]
        color = self.theme["top"] * (1 - mix) + self.theme["low"] * mix
        color = color * (1 + wave)[:, None] if self.dark else color * (1 - .6 * wave)[:, None]
        return p, u * flip, v * flip, color, bright, facing >= 0

    def tentacle(self, i, f, squeeze):
        """The line one project's text runs along, spaced evenly on the page whatever its depth."""
        n = len(self.repos)
        side = 1 if i % 2 else -1
        place = 1 - 2 * i / max(n - 1, 1)
        turn = side * math.acos(np.clip(place * .97, -1, 1))
        root = self.bell(np.array([.99]), np.array([turn]), squeeze)[0]
        depth = (root[2] - self.at[2]) / (1.7 * self.look["bell"])
        t = np.linspace(0, 1, 240)[:, None]
        z = root[2] * (1 - t[:, 0]) + depth * t[:, 0]

        end_x, end_y, spread = self.look["end"]
        size = self.look["bell"]
        start = root[:2] * CAMERA / (CAMERA - root[2])
        end = np.array([end_x, end_y + place * spread])
        # leave the bell straight, then fan out evenly
        middle = self.at[:2] + ACROSS[:2] * place * 1.5 * size
        out = middle - UP[:2] * size * (1.75 + .3 * (1 - place) / 2) + (.1, 0)
        back = end + ((start[0] - end_x) * .62, .12 * place - .1)
        xy = (1 - t) ** 3 * start + 3 * t * (1 - t) ** 2 * out + 3 * t * t * (1 - t) * back + t ** 3 * end
        phase = TAU * (1.25 * t[:, 0] - f * 2) + place * 1.1
        grow = ease(t[:, 0] * 2)
        xy[:, 1] += .13 * grow * np.sin(phase)
        z = z + .28 * grow * np.sin(phase + 1.3)
        line = np.column_stack([xy * ((CAMERA - z) / CAMERA)[:, None], z])
        return line, .38 + .62 * ease((depth + 1) / 1.6), place, depth < 0

    def tentacle_text(self, i, line, near, place, f):
        repo, numbers = self.repos[i]
        name = short_name(repo)
        text = name + "".join(f" #{n}" for n in numbers[:8])
        text += f" +{len(numbers) - 8}" if len(numbers) > 8 else ""
        text += "     "
        step = self.text * FONT.advance
        period = step * len(text)
        length = np.r_[0, np.cumsum(np.linalg.norm(np.diff(line, axis=0), axis=1))]
        copies = int(length[-1] / period) + 3
        code = np.array([ord(c) for c in text] * copies)
        is_name = np.tile(np.arange(len(text)) < len(name), copies)
        shift = (f * max(1, round(3.4 / period)) + i * .37) % 1 - 1
        s = np.arange(len(code)) * step + period * shift
        keep = (s > .05) & (s < length[-1] - .05) & (code > 32)
        s, code, is_name = s[keep], code[keep], is_name[keep]

        p = np.stack([np.interp(s, length, line[:, k]) for k in range(3)], 1)
        u = unit(np.stack([np.interp(s + step, length, line[:, k]) for k in range(3)], 1) - p)
        twist = .62 * np.sin(TAU * (.42 * s - f * 2) + place * 1.4)
        up = unit(np.array([0, 1., 0]) - u * u[:, 1:2])
        v = np.cos(twist)[:, None] * up + np.sin(twist)[:, None] * np.cross(u, up)
        along = np.interp(s, length, np.linspace(0, 1, len(line)))
        alpha = ease((along - self.look["start"]) / .16) * (1 - ease((along - .88) / .12)) * near * (.72 + .28 * np.cos(twist))
        color = np.where(is_name[:, None], self.theme["name"], self.theme["number"])
        return code - FIRST, p - v * self.text * .35, u, v, self.text, color, alpha

    def arms(self, img, f):
        """Small digits trailing out of the middle."""
        t = (self.arm_start + f * 2) % 1
        turn = self.arm_turn + t * 3.2 + .4 * np.sin(TAU * (1.3 * t - 2 * f))
        r = .34 * (1 - .35 * t) * (1 + .35 * np.sin(16 * t + 3 * self.arm_turn))
        reach = .15 + t * self.arm_length
        way = unit(-UP * (1 - t)[:, None] + np.array([1., -.12, 0]) * t[:, None])
        p = UP * (.25 - np.minimum(reach, 1.3))[:, None] + way * (np.maximum(reach - 1, 0) * .9)[:, None]
        p = p + ACROSS * (r * np.cos(turn))[:, None] + DEEP * (r * np.sin(turn))[:, None]
        n = len(t)
        self.letters(img, self.arm_code, self.at + p * self.look["bell"], np.tile([1., 0, 0], (n, 1)),
                     np.tile([0, 1., 0], (n, 1)), .085, self.theme["arms"], ease(t / .05) * (1 - t) ** 1.2 * .6)

    def number(self, img):
        size = 1.05 * self.look["bell"] * min(1, 2.2 / len(self.count))
        n = len(self.count)
        first = self.at + UP * .46 * self.look["bell"] - np.array([size * FONT.advance * n / 2, .33 * size, 0])
        p = first + np.arange(n)[:, None] * np.array([size * FONT.advance, 0, 0])
        self.letters(img, [ord(c) - FIRST for c in self.count], p, np.tile([1., 0, 0], (n, 1)),
                     np.tile([0, 1., 0], (n, 1)), size, self.theme["count"], .92)

    def frame(self, f, theme="dark"):
        """One picture, f runs from 0 to 1 and joins up again."""
        t = self.theme = {k: rgb(v) if isinstance(v, str) else v for k, v in THEMES[theme].items()}
        self.dark = theme == "dark"
        beat = f * 2 % 1
        squeeze = .5 - .5 * math.cos(TAU * (beat - .12 * math.sin(TAU * beat)))
        bob = np.array([-.10, .075, 0]) * math.sin(TAU * (f * 2 - .18))
        self.at = np.array([*self.look["at"], 0]) + bob

        img = np.zeros((self.h, self.w, 3), np.float32)
        img[:] = t["page"]
        speck = self.speck.copy()
        speck[:, 0] = (speck[:, 0] + 6 + 12 * f * self.speck_drift) % 12 - 6
        self.dots(img, speck, .010 + .012 * self.speck_size, t["speck"], .10 + .45 * self.speck_size ** 3)

        far, near = self.membrane(squeeze)
        self.glaze(img, far, .45 * t["soft"])
        front = []
        for i in range(len(self.repos)):
            line, strength, place, behind = self.tentacle(i, f, squeeze)
            text = self.tentacle_text(i, line, strength, place, f)
            fade = .28 * strength * (1 - .7 * np.linspace(0, 1, len(line)))
            if behind:
                self.dots(img, line, .0065, t["thread"], fade)
                self.letters(img, *text)
            else:
                front.append((line, fade, text))
        self.arms(img, f)

        p, u, v, color, bright, facing = self.skin(squeeze, f)
        code = self.skin_code
        self.letters(img, code[~facing], p[~facing], u[~facing], v[~facing], self.skin_size, color[~facing],
                     bright[~facing] * t["far"])
        self.glaze(img, near, .55 * t["soft"])
        self.number(img)
        self.letters(img, code[facing], p[facing], u[facing], v[facing], self.skin_size, color[facing],
                     bright[facing] * t["skin"])
        rim = self.bell(np.ones(1100), np.linspace(0, TAU, 1100), squeeze)
        self.dots(img, rim, .010 * self.look["bell"], t["edge"], np.where(rim[:, 2] > self.at[2], .55, .22))
        for line, fade, text in front:
            self.dots(img, line, .0065, t["thread"], fade)
            self.letters(img, *text)
        return self.glow(img, t["page"]) if self.dark else np.clip(img, 0, 1)

    def glow(self, img, page):
        small = cv2.resize(np.maximum(img - .40, 0), (self.w // 2, self.h // 2), interpolation=cv2.INTER_AREA)
        soft = (cv2.GaussianBlur(small, (0, 0), 3) + cv2.GaussianBlur(small, (0, 0), 11)) / 2
        img = img + .75 * cv2.resize(soft, (self.w, self.h), interpolation=cv2.INTER_LINEAR)
        over = np.maximum(img - page, 0)
        return np.clip(page + over / (1 + .18 * over.max(2, keepdims=True) ** 2), 0, 1)


def hash_of(name):
    value = 7
    for c in name:
        value = (value * 131 + ord(c)) % 1000003
    return value


def to_bytes(img):
    return (img[..., ::-1] * 255 + .5).astype(np.uint8)


def load():
    return json.loads((HERE / "data.json").read_text())


if __name__ == "__main__":
    # one picture to look at: python draw.py wide dark 0.3 out.png
    layout, theme, at, out = sys.argv[1:5]
    cv2.imwrite(out, to_bytes(Jellyfish(load(), layout).frame(float(at), theme)))
