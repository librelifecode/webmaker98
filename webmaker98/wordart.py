# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Libre Life
"""WordArt: big headline text bent into a shape, with gradient fills, outlines and 3D.

`render(el, w, h)` draws it as a picture, used both in the editor and for the exported PNG.
"""
import colorsys
import math

from PIL import Image, ImageChops, ImageDraw, ImageFilter

from . import art

# (key, label, tip)
SHAPES = [
    ("straight", "Straight", "Plain and straight"),
    ("arch", "Arch", "Curves up like a rainbow"),
    ("valley", "Valley", "Dips down in the middle"),
    ("wave", "Wave", "Wavy, like a flag"),
    ("slant-up", "Slant up", "Climbs from left to right"),
    ("slant-down", "Slant down", "Falls from left to right"),
    ("bulge", "Bulge", "Big in the middle, small at the ends"),
    ("grow", "Zoom", "Starts small and gets bigger"),
    ("shrink", "Fade away", "Starts big and gets smaller"),
]
SHAPE_KEYS = [k for k, _, _ in SHAPES]

# (key, label, colour stops top-to-bottom (or left-to-right for rainbow), 3D side colour)
FILLS = [
    ("rainbow", "Rainbow", None, (60, 0, 90)),
    ("gold", "Gold", [(255, 245, 170), (230, 175, 40), (255, 225, 110), (150, 95, 10)], (90, 55, 0)),
    ("fire", "Fire", [(255, 255, 140), (255, 170, 0), (230, 30, 0)], (100, 10, 0)),
    ("ocean", "Ocean", [(190, 255, 255), (0, 150, 255), (0, 20, 140)], (0, 0, 70)),
    ("chrome", "Chrome", [(255, 255, 255), (170, 175, 195), (55, 60, 80), (230, 235, 250)], (40, 40, 60)),
    ("sunset", "Sunset", [(255, 240, 100), (255, 100, 150), (120, 40, 200)], (50, 0, 80)),
    ("toxic", "Toxic", [(230, 255, 80), (60, 220, 0), (0, 110, 0)], (0, 60, 0)),
    ("candy", "Candy", [(255, 220, 245), (255, 90, 200), (160, 0, 140)], (90, 0, 70)),
    ("custom", "Custom", None, None),
]
FILL_KEYS = [k for k, *_ in FILLS]
FONTS = {"Chunky": "impact", "Bold": "bold", "Plain": "regular", "Typewriter": "mono"}
DEPTHS = ["none", "3D", "shadow"]


def _hex(c, default):
    try:
        c = c.strip()
        return tuple(int(c[i:i + 2], 16) for i in (1, 3, 5))
    except (AttributeError, ValueError, IndexError):
        return default


def _shape(name, t):
    """(vertical offset as a share of the free height, slope, size) at position t (0..1)."""
    if name == "arch":
        return -math.sin(math.pi * t), -math.pi * math.cos(math.pi * t), 1
    if name == "valley":
        return math.sin(math.pi * t), math.pi * math.cos(math.pi * t), 1
    if name == "wave":
        return math.sin(2 * math.pi * t), 2 * math.pi * math.cos(2 * math.pi * t), 1
    if name == "slant-up":
        return 1 - 2 * t, -2, 1
    if name == "slant-down":
        return 2 * t - 1, 2, 1
    if name == "bulge":
        return 0, 0, 0.55 + 0.6 * math.sin(math.pi * t)
    if name == "grow":
        return 0, 0, 0.45 + 0.7 * t
    if name == "shrink":
        return 0, 0, 1.15 - 0.7 * t
    return 0, 0, 1


def _gradient(kind, size, c1, c2):
    w, h = max(1, size[0]), max(1, size[1])
    img = Image.new("RGB", (w, h))
    d = ImageDraw.Draw(img)
    if kind == "rainbow":
        for x in range(w):
            r, g, b = colorsys.hsv_to_rgb(x / w * 0.85, 1, 1)
            d.line([(x, 0), (x, h)], fill=(int(r * 255), int(g * 255), int(b * 255)))
        # a light band near the top makes it look shiny
        shine = Image.new("L", (w, h), 0)
        sd = ImageDraw.Draw(shine)
        for y in range(h):
            sd.line([(0, y), (w, y)], fill=int(110 * max(0, 1 - abs(y / h - 0.25) * 4)))
        img = Image.composite(Image.new("RGB", (w, h), (255, 255, 255)), img, shine)
        return img
    if kind == "custom":
        stops = [c1, c2]
    elif kind == "solid":
        stops = [c1, c1]
    else:
        stops = next(f[2] for f in FILLS if f[0] == kind)
    n = len(stops) - 1
    for y in range(h):
        p = y / max(1, h - 1) * n
        k = min(n - 1, int(p))
        a, b = stops[k], stops[k + 1]
        f = p - k
        d.line([(0, y), (w, y)], fill=tuple(int(a[i] + (b[i] - a[i]) * f) for i in range(3)))
    return img


def render(el, w, h):
    """The WordArt as an RGBA picture of size (w, h)."""
    w, h = max(8, int(w)), max(8, int(h))
    text = (el.get("text") or " ").replace("\n", " ")
    shape = el.get("shape", "arch")
    kind = FONTS.get(el.get("wa_font"), "impact")
    outline = int(el.get("outline", 2) or 0)
    depth_style = el.get("depth", "3D")
    curvy = shape in ("arch", "valley", "wave", "slant-up", "slant-down")

    # how big can the letters be?
    free = 0.34 if curvy else 0.0          # share of the height kept for the bend
    size = int(h * (1 - free) * 0.78)
    probe = ImageDraw.Draw(Image.new("L", (1, 1)))
    scales = []
    for _ in range(6):
        f = art.font(size, kind)
        widths = [max(1.0, probe.textlength(ch, font=f)) for ch in text]
        total = sum(widths)
        scales = [_shape(shape, (sum(widths[:i]) + widths[i] / 2) / total)[2] for i in range(len(text))]
        real = sum(wd * s for wd, s in zip(widths, scales))
        room = w * 0.94 - 2 * outline - (size * 0.12 if depth_style != "none" else 0)
        tall = size * max(scales)
        k = min(room / max(1, real), h * (1 - free) * 0.85 / max(1, tall), 1.0)
        if k >= 0.99:
            break
        size = max(6, int(size * k))
    f = art.font(size, kind)
    widths = [max(1.0, probe.textlength(ch, font=f)) * s for ch, s in zip(text, scales)]
    total = sum(widths)
    amp = h * free / 2
    left = (w - total) / 2

    fill_mask = Image.new("L", (w, h), 0)
    edge_mask = Image.new("L", (w, h), 0)
    x = left
    pad = outline + 4
    for ch, cw, s in zip(text, widths, scales):
        t = (x + cw / 2 - left) / max(1, total)
        dy, slope, _ = _shape(shape, t)
        x_c, y_c = x + cw / 2, h / 2 + dy * amp
        x += cw
        if ch == " ":
            continue
        cf = art.font(max(6, int(size * s)), kind)
        l, tp, r, b = probe.textbbox((0, 0), ch, font=cf, stroke_width=outline)
        gw, gh = r - l + 2 * pad, b - tp + 2 * pad
        glyph = Image.new("L", (gw, gh), 0)
        edge = Image.new("L", (gw, gh), 0)
        ImageDraw.Draw(glyph).text((pad - l, pad - tp), ch, font=cf, fill=255)
        ImageDraw.Draw(edge).text((pad - l, pad - tp), ch, font=cf, fill=255, stroke_width=outline,
                                  stroke_fill=255)
        # letters lean with the curve
        angle = -math.degrees(math.atan(slope * amp / max(1, total))) if curvy else 0
        if abs(angle) > 0.5:
            glyph = glyph.rotate(angle, resample=Image.BICUBIC, expand=True)
            edge = edge.rotate(angle, resample=Image.BICUBIC, expand=True)
        # centre each letter on its spot (the font's middle, not the glyph's)
        _, mt, _, mb = probe.textbbox((0, 0), "H", font=cf)
        cy_font = (mt + mb) / 2 - tp + pad
        ox = int(round(x_c - glyph.width / 2))
        oy = int(round(y_c - glyph.height / 2 + (glyph.height / 2 - cy_font) * (0 if abs(angle) > 0.5 else 1)))
        fill_mask.paste(255, (ox, oy), glyph)
        edge_mask.paste(255, (ox, oy), edge)

    out = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    box = edge_mask.getbbox()
    if not box:
        return out
    fill_kind = el.get("fill", "rainbow")
    c1 = _hex(el.get("color1"), (255, 0, 255))
    c2 = _hex(el.get("color2"), (0, 255, 255))
    side = next((f[3] for f in FILLS if f[0] == fill_kind), None) or tuple(int(v * 0.35) for v in c2)
    if depth_style == "3D":
        depth = max(2, size // 9)
        for k in range(depth, 0, -1):
            shade = tuple(int(v * (0.6 + 0.4 * (1 - k / depth))) for v in side)
            layer = Image.new("RGBA", (w, h), shade + (255,))
            out.paste(layer, (0, 0), ImageChops.offset(edge_mask, k, k))
    elif depth_style == "shadow":
        off = max(2, size // 12)
        sh = ImageChops.offset(edge_mask, off, off).filter(ImageFilter.GaussianBlur(max(1, size / 40)))
        out.paste(Image.new("RGBA", (w, h), (0, 0, 0, 255)), (0, 0), sh.point(lambda v: v * 0.6))
    if outline:
        out.paste(Image.new("RGBA", (w, h), _hex(el.get("outline_color"), (0, 0, 0)) + (255,)), (0, 0), edge_mask)
    grad = Image.new("RGB", (w, h), (0, 0, 0))
    grad.paste(_gradient(fill_kind, (box[2] - box[0], box[3] - box[1]), c1, c2), box[:2])
    out.paste(grad.convert("RGBA"), (0, 0), fill_mask)
    return out


def shape_icon(kind):
    """40x24 preview of a shape."""
    el = dict(text="ABCDE", shape=kind, wa_font="Chunky", fill="ocean", outline=1, depth="none")
    img = Image.new("RGBA", (40, 24), (255, 255, 255, 255))
    img.alpha_composite(render(el, 40, 24))
    return img


def fill_icon(kind, c1="#ff00ff", c2="#00ffff"):
    """40x24 preview of a fill."""
    el = dict(text="Aa", shape="straight", wa_font="Chunky", fill=kind, color1=c1, color2=c2, outline=1,
              depth="3D")
    img = Image.new("RGBA", (40, 24), (255, 255, 255, 255))
    img.alpha_composite(render(el, 40, 24))
    return img
