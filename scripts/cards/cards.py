"""Draws the two cards under the jellyfish: what I do, and my year in numbers."""
import base64
import datetime as dt
import io
import json
import math
import random
import sys
from pathlib import Path

from fontTools import subset
from fontTools.ttLib import TTFont

JELLYFISH = Path(__file__).parent.parent / "jellyfish"
sys.path.insert(0, str(JELLYFISH))
from colors import COLORS  # noqa: E402

FONT = JELLYFISH / "fonts/JetBrainsMono-Bold.woff2"
SANS = '-apple-system,BlinkMacSystemFont,"Segoe UI",Helvetica,Arial,sans-serif'
TAU = 2 * math.pi

ABOUT = [
    ("Working on", ["Multi-agent orchestration systems", "and retrieval infrastructure"]),
    ("Exploring", ["GraphRAG, AI memory systems, and", "distributed agent architectures"]),
    ("Interested in", ["AI infrastructure, developer tooling,", "and engineering-heavy B2B systems"]),
    ("Ask me about", ["Backend systems, GraphRAG,", "orchestration layers, and large-scale", "data platforms"]),
]


def n(value):
    return f"{value:.1f}".rstrip("0").rstrip(".")


def font(letters):
    """Only the letters a card needs, so the file stays small."""
    face = TTFont(FONT)
    cut = subset.Subsetter()
    cut.populate(text="".join(sorted(set(letters))))
    cut.subset(face)
    face.flavor = "woff2"
    out = io.BytesIO()
    face.save(out)
    return base64.b64encode(out.getvalue()).decode()


def page(size, theme, letters, body, defs="", style=""):
    w, h = size
    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}">
<style>
@font-face{{font-family:Mono;src:url(data:font/woff2;base64,{font(letters)}) format("woff2")}}
text{{font-family:{SANS};fill:{theme['dim']}}}
.m{{font-family:Mono,"JetBrains Mono",monospace;font-weight:700;fill:{theme['text']}}}
.still{{display:none}}
{style}
@media (prefers-reduced-motion:reduce){{*{{animation:none!important}}.move{{display:none}}.still{{display:inline}}}}
</style>
{defs}
{body}
</svg>
"""


# ---- small 3D figures for the topic cards ----

STEPS = 30


def shape(tag, frames, seconds, moving, **fixed):
    """One svg element whose attributes follow the frames, or stand at the first one."""
    first = " ".join(f'{k}="{n(v)}"' for k, v in frames[0].items())
    rest = " ".join(f'{k.replace("_", "-")}="{v}"' for k, v in fixed.items())
    if not moving:
        return f"<{tag} {first} {rest}/>"
    inside = ""
    for key in frames[0]:
        values = [n(f[key]) for f in frames] + [n(frames[0][key])]
        if len(set(values)) > 1:
            inside += f'<animate attributeName="{key}" dur="{seconds}s" repeatCount="indefinite" values="{";".join(values)}"/>'
    return f"<{tag} {first} {rest}>{inside}</{tag}>"


def spin(points, tilt, scale):
    """Turns points once round the upright axis, seen a little from above."""
    out = []
    for step in range(STEPS):
        a = TAU * step / STEPS
        row = []
        for x, y, z in points:
            x, z = x * math.cos(a) + z * math.sin(a), z * math.cos(a) - x * math.sin(a)
            y, z = y * math.cos(tilt) - z * math.sin(tilt), y * math.sin(tilt) + z * math.cos(tilt)
            near = 1 / (1 - z * .28)
            row.append((x * near * scale, y * near * scale, near))
        out.append(row)
    return out


def dots_and_lines(points, edges, tilt, scale, size, seconds, moving, t, marked=()):
    turns = spin(points, tilt, scale)
    out = ""
    for a, b in edges:
        out += shape("line", [dict(x1=f[a][0], y1=f[a][1], x2=f[b][0], y2=f[b][1]) for f in turns], seconds, moving,
                     stroke=t["side"], stroke_width=1)
    for i in range(len(points)):
        r = size[i] if isinstance(size, list) else size
        out += shape("circle", [dict(cx=f[i][0], cy=f[i][1], r=r * f[i][2] ** 1.6) for f in turns], seconds, moving,
                     fill=t["accent"] if i in marked else t["main"])
    return out


def hub(t, moving):
    ring = [(math.cos(TAU * k / 6), 0, math.sin(TAU * k / 6)) for k in range(6)]
    edges = [(0, k) for k in range(1, 7)] + [(k, k % 6 + 1) for k in range(1, 7)]
    return dots_and_lines([(0, -.42, 0)] + ring, edges, .5, 40, [7] + [3.6] * 6, 12, moving, t, marked=(0,))


def graph(t, moving):
    pick = random.Random(5)
    points = []
    while len(points) < 13:
        p = [pick.uniform(-1, 1) for _ in range(3)]
        if .35 < math.hypot(*p) < 1 and all(math.dist(p, q) > .55 for q in points):
            points.append(p)
    edges = set()
    for i, p in enumerate(points):
        for j in sorted(range(len(points)), key=lambda j: math.dist(p, points[j]))[1:3]:
            edges.add((min(i, j), max(i, j)))
    return dots_and_lines(points, sorted(edges), .3, 42, 2.9, 16, moving, t, marked=(1, 6, 9))


def layers(t, moving):
    out = ""
    w, h, d = 31, 15.5, 5.5
    for k in range(3):
        y = 16 - 18 * k
        top, front, right = (t[name] for name in (("accent", "accent_side", "accent_side") if k == 2 else ("lit", "main", "side")))
        block = (f'<path d="M{-w} 0L0 {h}V{h + d}L{-w} {d}Z" fill="{front}"/><path d="M{w} 0L0 {h}V{h + d}L{w} {d}Z" fill="{right}"/>'
                 f'<path d="M0 {-h}L{w} 0L0 {h}L{-w} 0Z" fill="{top}"/>')
        bob = (f'<animateTransform attributeName="transform" type="translate" dur="4s" begin="-{n(k * .5)}s" repeatCount="indefinite" '
               f'calcMode="spline" keySplines=".4 0 .6 1;.4 0 .6 1" keyTimes="0;.5;1" values="0 {y + 2.5};0 {y - 2.5};0 {y + 2.5}"/>') if moving else ""
        out += f'<g transform="translate(0 {y})">{bob}{block}</g>'
    return out


def sea(t, moving):
    """A field of points with a wave running through it."""
    out, side = "", 8
    for i in range(side):
        for j in range(side):
            u, v = i - (side - 1) / 2, j - (side - 1) / 2
            x, y = (u - v) * 6.3, (u + v) * 3.2
            far = math.hypot(u, v)
            frames = []
            for step in range(16):
                lift = math.sin(far * 1.25 - TAU * step / 16)
                frames.append(dict(cy=y - 9 * lift, r=1.7 + .7 * lift))
            color = t["accent"] if far < 1 else t["main"]
            out += shape("circle", frames, 3.6, moving, cx=n(x), fill=color)
    return out


FIGURES = [hub, graph, layers, sea]


def about(layout, t):
    wide = layout == "wide"
    w, h, gap = (417, 116, 12) if wide else (400, 112, 10)
    body = ""
    for k, ((title, lines), figure) in enumerate(zip(ABOUT, FIGURES)):
        x, y = ((k % 2) * (w + gap), k // 2 * (h + gap)) if wide else (0, k * (h + gap))
        middle = h / 2
        first = middle - 9.5 * (len(lines) - 1) - 4
        body += f'<g transform="translate({x} {y})"><rect x=".5" y=".5" width="{w - 1}" height="{h - 1}" rx="10" fill="none" stroke="{t["line"]}"/>'
        body += f'<text class="m" x="22" y="{n(first)}" font-size="18">{title}</text>'
        for i, line in enumerate(lines):
            body += f'<text x="22" y="{n(first + 23 + 19 * i)}" font-size="13.5">{line}</text>'
        place = f'transform="translate({w - 62} {n(middle)})"'
        body += f'<g class="move" {place}>{figure(t, True)}</g><g class="still" {place}>{figure(t, False)}</g></g>\n'
    size = (2 * w + gap, 2 * h + gap) if wide else (w, 4 * h + 3 * gap)
    return page(size, t, "".join(title for title, _ in ABOUT), body)


# ---- the year ----

def numbers(days, today):
    days = [(dt.date.fromisoformat(d), c) for d, c in days]
    days = [(d, c) for d, c in days if d <= today]
    run = best = 0
    for _, c in days:
        run = run + 1 if c else 0
        best = max(best, run)
    months, year, month = [], today.year, today.month
    for _ in range(12):
        months.append((dt.date(year, month, 1).strftime("%b"), sum(c for d, c in days if (d.year, d.month) == (year, month))))
        year, month = (year, month - 1) if month > 1 else (year - 1, 12)
    return dict(active=sum(c > 0 for _, c in days), of=len(days), streak=best, busiest=max(c for _, c in days),
                total=sum(c for _, c in days), months=months[::-1])


def year(layout, t, data):
    look = numbers(data["days"], dt.date.fromisoformat(data["days"][-1][0]))
    if layout == "wide":
        size, ring, stats = (846, 224), (106, 112, 62, 13), (208, 50, 56)
        left, step, width, base, tall, head = 408, 34.4, 20, 184, 112, (408, 33)
    else:
        size, ring, stats = (400, 392), (88, 98, 54, 12), (184, 42, 52)
        left, step, width, base, tall, head = 22, 30, 17, 354, 112, (22, 207)
    cx, cy, r, thick = ring
    share = look["active"] / look["of"]
    a = TAU * share
    arc = f"M{cx} {cy - r}A{r} {r} 0 {int(share > .5)} 1 {n(cx + r * math.sin(a))} {n(cy - r * math.cos(a))}"
    length = r * a
    body = f'<rect x=".5" y=".5" width="{size[0] - 1}" height="{size[1] - 1}" rx="10" fill="none" stroke="{t["line"]}"/>\n'
    body += f'<circle cx="{cx}" cy="{cy}" r="{r}" fill="none" stroke="{t["track"]}" stroke-width="{thick}"/>'
    body += f'<path class="arc" d="{arc}" fill="none" stroke="{t["main"]}" stroke-width="{thick}" stroke-linecap="round"/>'
    body += (f'<circle class="move" r="{n(thick * .22)}" fill="#fff" opacity=".9"><animateMotion dur="7s" repeatCount="indefinite" '
             f'calcMode="spline" keyTimes="0;.5;1" keyPoints="0;1;0" keySplines=".45 0 .55 1;.45 0 .55 1" path="{arc}"/></circle>\n')
    body += f'<text class="m" x="{cx}" y="{cy + 5}" font-size="{n(r * .47)}" text-anchor="middle">{look["active"]}</text>'
    body += f'<text x="{cx}" y="{cy + 23}" font-size="12" text-anchor="middle">days active</text>\n'
    x, y, gap = stats
    for k, (value, label) in enumerate(((look["total"], "contributions in a year"), (look["streak"], "days in a row"),
                                        (look["busiest"], "on the busiest day"))):
        body += f'<text class="m" x="{x}" y="{y + gap * k + 7}" font-size="23">{value:,}</text>'
        body += f'<text x="{x}" y="{y + gap * k + 25}" font-size="12.5">{label}</text>\n'

    body += f'<text x="{head[0]}" y="{head[1]}" font-size="12.5">Contributions per month</text>\n'
    top = max(c for _, c in look["months"]) or 1
    dx, dy = 7, 5
    body += f'<path d="M{left} {base + .5}H{n(left + step * 11 + width + dx)}" stroke="{t["line"]}"/>\n<g clip-path="url(#floor)">'
    under = ""
    for k, (name, count) in enumerate(look["months"]):
        high = max(2, tall * count / top)
        x0, x1, y1 = left + step * k, left + step * k + width, base - high
        main, lit, dark = (t[k] for k in (("accent", "accent_lit", "accent_side") if count == top else ("main", "lit", "side")))
        side = f"M{n(x1)} {base}l{dx} {-dy}V{n(y1 - dy)}l{-dx} {dy}Z"
        lid = f"M{n(x0)} {n(y1)}l{dx} {-dy}h{width}l{-dx} {dy}Z"
        front = f'<rect x="{n(x0)}" y="{n(y1)}" width="{width}" height="{n(high)}"'
        body += (f'<g class="up" style="--h:{n(high + 26)}px;animation-delay:{n(.06 * k + .1)}s">{front} fill="{main}"/>'
                 f'<path d="{side}" fill="{dark}"/><path d="{lid}" fill="{lit}"/>'
                 f'<text class="m" x="{n(x0 + (width + dx) / 2)}" y="{n(y1 - dy - 6)}" font-size="10.5" text-anchor="middle">{count:,}</text></g>\n')
        under += f'<text x="{n(x0 + width / 2)}" y="{base + 19}" font-size="11.5" text-anchor="middle">{name}</text>'
    body += f'</g>\n{under}'
    defs = f'<defs><clipPath id="floor"><rect width="{size[0]}" height="{base}"/></clipPath></defs>'
    style = (f".arc{{stroke-dasharray:{n(length + 1)} 999;animation:arc 1.4s ease-out both}}@keyframes arc{{from{{stroke-dasharray:0 999}}}}\n"
             ".up{animation:up .9s cubic-bezier(.2,.8,.3,1) both}@keyframes up{from{transform:translateY(var(--h))}}")
    return page(size, t, "0123456789,", body, defs, style)


def main():
    out = Path(sys.argv[1])
    out.mkdir(parents=True, exist_ok=True)
    data = json.loads((JELLYFISH / "data.json").read_text())
    for theme, t in COLORS.items():
        for layout in ("wide", "phone"):
            (out / f"about-{layout}-{theme}.svg").write_text(about(layout, t))
            (out / f"year-{layout}-{theme}.svg").write_text(year(layout, t, data))


if __name__ == "__main__":
    main()
