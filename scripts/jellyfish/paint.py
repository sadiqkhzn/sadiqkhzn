"""Letters, dots and soft surfaces drawn in perspective."""
import cv2
import numpy as np
from fontTools.pens.recordingPen import DecomposingRecordingPen
from fontTools.ttLib import TTFont
from numba import njit

FIRST, LAST = 32, 127


def curve(points, steps=8):
    """Points along a quadratic or cubic curve, without the first one."""
    t = np.linspace(0, 1, steps + 1)[1:, None]
    p = [np.array(q, float) for q in points]
    while len(p) > 1:
        p = [(1 - t) * a + t * b for a, b in zip(p, p[1:])]
    return [tuple(q) for q in p[0]]


def outline(glyph_set, name):
    pen = DecomposingRecordingPen(glyph_set)
    glyph_set[name].draw(pen)
    shapes, line = [], []
    for step, args in pen.value:
        if step == "moveTo":
            line = [args[0]]
        elif step == "lineTo":
            line.append(args[0])
        elif step == "curveTo":
            line += curve([line[-1], *args])
        elif step == "qCurveTo":
            for i in range(len(args) - 1):
                last = i == len(args) - 2
                end = args[i + 1] if last else np.mean([args[i], args[i + 1]], axis=0)
                line += curve([line[-1], args[i], end])
        elif line:
            shapes.append(np.array(line, float))
            line = []
    return shapes


class Font:
    """Every letter as a small picture, kept at five sizes so tiny text stays clean."""

    height, ascent = 1.32, 1.0

    def __init__(self, path, size=96):
        font = TTFont(path)
        glyphs, codes = font.getGlyphSet(), font.getBestCmap()
        unit = font["head"].unitsPerEm
        self.advance = glyphs[codes[ord("0")]].width / unit
        w, h, fine = round(self.advance * size), round(self.height * size), 4

        level = np.zeros((LAST - FIRST, h, w), np.float32)
        for code in range(FIRST + 1, LAST):
            if code not in codes:
                continue
            big = np.zeros((h * fine, w * fine), np.uint8)
            shapes = []
            for s in outline(glyphs, codes[code]):
                xy = np.stack([s[:, 0] / unit, self.ascent - s[:, 1] / unit], 1)
                shapes.append(np.round(xy * size * fine * 16).astype(np.int32))
            cv2.fillPoly(big, shapes, 255, cv2.LINE_AA, 4)
            level[code - FIRST] = cv2.resize(big, (w, h), interpolation=cv2.INTER_AREA) / 255.0

        self.sheet = np.zeros((5, LAST - FIRST, h + 2, w + 2), np.float32)
        self.sizes = np.zeros((5, 2), np.int64)
        for i in range(5):
            lh, lw = level.shape[1:]
            self.sheet[i, :, 1:lh + 1, 1:lw + 1] = level
            self.sizes[i] = lw, lh
            half = (max(lw // 2, 3), max(lh // 2, 4))
            level = np.stack([cv2.resize(g, half, interpolation=cv2.INTER_AREA) for g in level])


@njit(cache=True, fastmath=True)
def draw_letters(img, sheet, sizes, code, x, y, ux, uy, vx, vy, color, alpha, advance, height, ascent):
    """u points along the text and v up the letter, both in pixels for one text size."""
    rows, cols = img.shape[:2]
    for i in range(len(code)):
        det = ux[i] * vy[i] - uy[i] * vx[i]
        if alpha[i] <= .004 or abs(det) < .02:
            continue
        size = (vx[i] ** 2 + vy[i] ** 2) ** .5
        lv = 0
        while lv < 4 and sizes[lv, 1] / height > size * 1.5:
            lv += 1
        w, h = sizes[lv]
        x0 = y0 = 1e9
        x1 = y1 = -1e9
        for a in (0., advance):
            for b in (ascent - height, ascent):
                px, py = x[i] + a * ux[i] + b * vx[i], y[i] + a * uy[i] + b * vy[i]
                x0, x1, y0, y1 = min(x0, px), max(x1, px), min(y0, py), max(y1, py)
        for r in range(max(0, int(y0)), min(rows - 1, int(y1) + 1) + 1):
            for c in range(max(0, int(x0)), min(cols - 1, int(x1) + 1) + 1):
                dx, dy = c - x[i], r - y[i]
                fx = (dx * vy[i] - dy * vx[i]) / det / advance * w + .5
                fy = (ascent - (dy * ux[i] - dx * uy[i]) / det) / height * h + .5
                if fx < 0 or fy < 0 or fx >= w + 1 or fy >= h + 1:
                    continue
                ix, iy = int(fx), int(fy)
                tx, ty = fx - ix, fy - iy
                g = sheet[lv, code[i]]
                top = g[iy, ix] * (1 - tx) + g[iy, ix + 1] * tx
                low = g[iy + 1, ix] * (1 - tx) + g[iy + 1, ix + 1] * tx
                a = (top * (1 - ty) + low * ty) * alpha[i]
                for k in range(3):
                    img[r, c, k] += (color[i, k] - img[r, c, k]) * a


@njit(cache=True, fastmath=True)
def draw_dots(img, x, y, radius, color, alpha):
    rows, cols = img.shape[:2]
    for i in range(len(x)):
        s = radius[i]
        for r in range(max(0, int(y[i] - s - 1)), min(rows - 1, int(y[i] + s + 2)) + 1):
            for c in range(max(0, int(x[i] - s - 1)), min(cols - 1, int(x[i] + s + 2)) + 1):
                d = ((c - x[i]) ** 2 + (r - y[i]) ** 2) ** .5
                a = min(1., max(0., s + .5 - d)) * min(1., (s + .3) ** 2) * alpha[i]
                for k in range(3):
                    img[r, c, k] += (color[k] - img[r, c, k]) * a


@njit(cache=True, fastmath=True)
def fill_mesh(img, depth, x, y, z, faces, color):
    """Shaded triangles, the nearest one wins."""
    rows, cols = depth.shape
    for f in range(len(faces)):
        a, b, c = faces[f]
        area = (x[b] - x[a]) * (y[c] - y[a]) - (x[c] - x[a]) * (y[b] - y[a])
        if abs(area) < 1e-6:
            continue
        for r in range(max(0, int(min(y[a], y[b], y[c]))), min(rows - 1, int(max(y[a], y[b], y[c])) + 1) + 1):
            for q in range(max(0, int(min(x[a], x[b], x[c]))), min(cols - 1, int(max(x[a], x[b], x[c])) + 1) + 1):
                wa = ((x[b] - q) * (y[c] - r) - (x[c] - q) * (y[b] - r)) / area
                wb = ((x[c] - q) * (y[a] - r) - (x[a] - q) * (y[c] - r)) / area
                wc = 1 - wa - wb
                if min(wa, wb, wc) < -1e-4:
                    continue
                d = wa * z[a] + wb * z[b] + wc * z[c]
                if d < depth[r, q]:
                    depth[r, q] = d
                    for k in range(color.shape[1]):
                        img[r, q, k] = wa * color[a, k] + wb * color[b, k] + wc * color[c, k]
