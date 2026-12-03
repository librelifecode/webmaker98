# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Libre Life
"""Picture editing for the Picture element: crop, rotate, flip, retro filters and frames.

The same `render()` is used by the editor (to draw the picture) and by the exporter
(to write the finished image), so what you see is what gets published.
"""
import io
import os
import random

from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageOps, ImageSequence

MAX_FRAMES = 80
# Pillow before 9.1 has these straight on Image; newer ones also have Image.Dither
_DITHER = getattr(Image, "Dither", Image)
FLOYD, NO_DITHER = _DITHER.FLOYDSTEINBERG, _DITHER.NONE

# (key, label, tip)
FILTERS = [
    ("none", "None", "The picture as it is"),
    ("web216", "Web-safe", "The 216 'web-safe' colours of 1996, dithered"),
    ("vga16", "16 colours", "The 16 colours of a Windows 3.1 / VGA screen, dithered"),
    ("bayer", "Crosshatch", "16 colours with the cross-hatch pattern of old dithering"),
    ("cga", "CGA", "Black, cyan, magenta and white, like a 1980s PC"),
    ("gameboy", "Game Boy", "Four shades of green"),
    ("bw", "1-bit", "Black and white dots, like an early Mac"),
    ("gray", "Greyscale", "Shades of grey"),
    ("sepia", "Sepia", "Old brown photo"),
    ("pixelate", "Pixelate", "Big chunky pixels"),
    ("posterize", "Posterize", "Few, flat colours"),
    ("jpeg", "Crunchy", "Badly compressed JPEG, like a dial-up download"),
    ("crt", "CRT", "Monitor scanlines"),
]
FILTER_KEYS = [k for k, _, _ in FILTERS]

# (key, label, default colour, tip)
FRAMES = [
    ("none", "None", "#000000", "No frame"),
    ("raised", "3D", "#c0c0c0", "Raised grey bevel, like a Windows 95 button"),
    ("sunken", "Sunken", "#c0c0c0", "Pressed-in bevel"),
    ("ridge", "Ridge", "#8080ff", "Classic table border in any colour"),
    ("solid", "Line", "#000000", "A plain line in any colour"),
    ("double", "Double", "#000080", "Two thin lines"),
    ("dotted", "Dotted", "#ff00ff", "A row of dots"),
    ("gold", "Gold", "#d4af37", "Fancy gold picture frame"),
    ("wood", "Wood", "#8b5a2b", "Wooden picture frame"),
    ("polaroid", "Polaroid", "#ffffff", "Instant photo with a wide bottom edge"),
    ("film", "Film", "#101010", "Strip of camera film"),
    ("stamp", "Stamp", "#ffffff", "Postage stamp with a holey edge"),
    ("neon", "Neon", "#00ffff", "Glowing neon tube"),
    ("rainbow", "Rainbow", "#ff0000", "Stripes of the rainbow"),
    ("shadow", "Shadow", "#000000", "A hard drop shadow"),
]
FRAME_KEYS = [k for k, _, _, _ in FRAMES]
FRAME_COLORS = {k: c for k, _, c, _ in FRAMES}
FRAMES_WITHOUT_COLOR = {"none", "gold", "wood", "film", "rainbow"}

EDIT_KEYS = ("crop", "rotate", "flip_h", "flip_v", "filter", "frame", "frame_size", "frame_color")


def is_edited(el):
    crop = el.get("crop")
    return bool((crop and list(crop) != [0, 0, 1, 1]) or el.get("rotate") or el.get("flip_h") or el.get("flip_v")
                or el.get("filter", "none") != "none" or el.get("frame", "none") != "none")


def edit_key(el):
    return tuple(repr(el.get(k)) for k in EDIT_KEYS)


# ------------------------------------------------------------------ loading
_cache = {}


def load(src):
    """[(RGBA frame)], duration - read once per file version."""
    key = (src, os.path.getmtime(src))
    if key not in _cache:
        if len(_cache) > 20:
            _cache.clear()
        with Image.open(src) as pil:
            dur = pil.info.get("duration", 100) or 100
            frames = [f.convert("RGBA") for f in ImageSequence.Iterator(pil)][:MAX_FRAMES]
        _cache[key] = (frames, dur)
    return _cache[key]


def geometry(img, el):
    """Crop, rotate and flip one frame."""
    crop = el.get("crop")
    if crop and list(crop) != [0, 0, 1, 1]:
        w, h = img.size
        x0, y0, x1, y1 = crop
        box = (int(round(x0 * w)), int(round(y0 * h)), int(round(x1 * w)), int(round(y1 * h)))
        if box[2] - box[0] >= 1 and box[3] - box[1] >= 1:
            img = img.crop(box)
    rot = int(el.get("rotate") or 0) % 360
    if rot:
        img = img.rotate(-rot, expand=True)  # rotate clockwise
    if el.get("flip_h"):
        img = ImageOps.mirror(img)
    if el.get("flip_v"):
        img = ImageOps.flip(img)
    return img


def source_size(el):
    """Size of the picture after crop/rotate, for keeping its shape."""
    frames, _ = load(el["src"])
    return geometry(frames[0], el).size


# ------------------------------------------------------------------ filters
def _palette_image(colors):
    flat = []
    for c in colors:
        flat += [int(c[1:3], 16), int(c[3:5], 16), int(c[5:7], 16)] if isinstance(c, str) else list(c)
    n = len(flat) // 3
    flat += flat[:3] * (256 - n)  # pad with a real colour so no extra black sneaks in
    pal = Image.new("P", (1, 1))
    pal.putpalette(flat)
    return pal


WEB216 = [(r, g, b) for r in range(0, 256, 51) for g in range(0, 256, 51) for b in range(0, 256, 51)]
VGA16 = ["#000000", "#800000", "#008000", "#808000", "#000080", "#800080", "#008080", "#c0c0c0",
         "#808080", "#ff0000", "#00ff00", "#ffff00", "#0000ff", "#ff00ff", "#00ffff", "#ffffff"]
CGA = ["#000000", "#55ffff", "#ff55ff", "#ffffff"]
GAMEBOY = ["#0f380f", "#306230", "#8bac0f", "#9bbc0f"]
PALETTES = {"web216": _palette_image(WEB216), "vga16": _palette_image(VGA16), "cga": _palette_image(CGA),
            "gameboy": _palette_image(GAMEBOY), "bayer": _palette_image(VGA16)}

BAYER4 = [[0, 8, 2, 10], [12, 4, 14, 6], [3, 11, 1, 9], [15, 7, 13, 5]]
_bayer_tiles = {}


def _bayer(size, spread):
    """Ordered-dither threshold pattern spanning 0..2*spread, tiled to `size`."""
    key = spread
    if key not in _bayer_tiles:
        t = Image.new("L", (4, 4))
        t.putdata([int((BAYER4[y][x] + 0.5) / 16 * 2 * spread) for y in range(4) for x in range(4)])
        _bayer_tiles[key] = t
    tile = _bayer_tiles[key]
    out = Image.new("L", size)
    for y in range(0, size[1], 4):
        for x in range(0, size[0], 4):
            out.paste(tile, (x, y))
    return out


def _flatten(img, bg=(255, 255, 255)):
    base = Image.new("RGB", img.size, bg)
    base.paste(img, mask=img.getchannel("A"))
    return base


def apply_filter(img, name):
    """Return an RGBA copy of img with a retro filter applied."""
    if name in (None, "", "none"):
        return img
    alpha = img.getchannel("A")
    rgb = _flatten(img)
    hard_alpha = alpha.point(lambda a: 255 if a >= 128 else 0)
    if name in ("web216", "vga16", "cga", "gameboy"):
        out = rgb.quantize(palette=PALETTES[name], dither=FLOYD).convert("RGB")
        alpha = hard_alpha
    elif name == "bayer":
        spread = 48
        pat = _bayer(rgb.size, spread)
        shifted = ImageChops.add(rgb, Image.merge("RGB", (pat, pat, pat)), 1.0, -spread)
        out = shifted.quantize(palette=PALETTES["bayer"], dither=NO_DITHER).convert("RGB")
        alpha = hard_alpha
    elif name == "bw":
        out = rgb.convert("L").convert("1", dither=FLOYD).convert("RGB")
        alpha = hard_alpha
    elif name == "gray":
        out = rgb.convert("L").convert("RGB")
    elif name == "sepia":
        out = ImageOps.colorize(ImageOps.autocontrast(rgb.convert("L")), "#2b1a08", "#fff0c8")
    elif name == "pixelate":
        block = max(3, round(min(rgb.size) / 40))
        small = rgb.resize((max(1, rgb.width // block), max(1, rgb.height // block)), Image.BOX)
        out = small.resize(rgb.size, Image.NEAREST)
        a_small = alpha.resize(small.size, Image.BOX)
        alpha = a_small.resize(rgb.size, Image.NEAREST)
    elif name == "posterize":
        out = ImageOps.posterize(ImageOps.autocontrast(rgb), 2)
    elif name == "jpeg":
        buf = io.BytesIO()
        rgb.save(buf, "JPEG", quality=6)
        buf.seek(0)
        out = Image.open(buf).convert("RGB")
    elif name == "crt":
        lines = Image.new("L", rgb.size, 255)
        d = ImageDraw.Draw(lines)
        for y in range(1, rgb.height, 3):
            d.line([(0, y), (rgb.width, y)], fill=110)
        glow = rgb.filter(ImageFilter.GaussianBlur(0.6))
        out = ImageChops.multiply(ImageOps.autocontrast(glow, cutoff=1), Image.merge("RGB", (lines,) * 3))
    else:
        return img
    out = out.convert("RGBA")
    out.putalpha(alpha)
    return out


# ------------------------------------------------------------------ frames
def _hex(c, default="#000000"):
    c = (c or default).strip()
    try:
        return tuple(int(c[i:i + 2], 16) for i in (1, 3, 5))
    except (ValueError, IndexError):
        return _hex(default)


def _mix(a, b, t):
    return tuple(int(round(a[i] + (b[i] - a[i]) * t)) for i in range(3))


def _shade(c, k):
    return _mix(c, (255, 255, 255), k) if k > 0 else _mix(c, (0, 0, 0), -k)


def _ring(d, w, h, i, top_left, bottom_right):
    """One-pixel ring i pixels in from the edge, with mitred corners."""
    d.line([(i, i), (w - 1 - i, i)], fill=top_left)
    d.line([(i, i), (i, h - 1 - i)], fill=top_left)
    d.line([(i, h - 1 - i), (w - 1 - i, h - 1 - i)], fill=bottom_right)
    d.line([(w - 1 - i, i), (w - 1 - i, h - 1 - i)], fill=bottom_right)


def _insets(style, f, w, h):
    """Content box (left, top, right, bottom margins)."""
    if style == "polaroid":
        return f, f, f, max(f * 3, f + 12)
    if style == "film":
        band = max(f, 10)
        return max(2, f // 3), band, max(2, f // 3), band
    if style == "shadow":
        return 0, 0, f, f
    return f, f, f, f


def build_frame(style, f, color, w, h):
    """(under, over, box): a background drawn before the picture, an overlay drawn after it,
    and the box the picture goes in."""
    f = max(1, int(f))
    col = _hex(color, FRAME_COLORS.get(style, "#000000"))
    l, t, r, b = _insets(style, f, w, h)
    l, r = min(l, (w - 1) // 2), min(r, (w - 1) // 2)
    t, b = min(t, (h - 1) // 2), min(b, (h - 1) // 2)
    box = (l, t, w - r, h - b)
    under = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    over = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    hole = Image.new("L", (w, h), 255)
    ImageDraw.Draw(hole).rectangle([box[0], box[1], box[2] - 1, box[3] - 1], fill=0)
    d = ImageDraw.Draw(over)

    if style in ("raised", "sunken"):
        light, lighter, dark, darker = _shade(col, .9), _shade(col, .45), _shade(col, -.35), _shade(col, -.8)
        d.rectangle([0, 0, w - 1, h - 1], fill=col)
        for i in range(f):
            if i == 0:
                tl, br = (lighter, darker) if style == "raised" else (dark, light)
            elif i == f - 1 and f > 2:
                tl, br = (dark, light) if style == "raised" else (darker, lighter)
            elif i == 1:
                tl, br = (light, dark) if style == "raised" else (darker, lighter)
            else:
                continue
            _ring(d, w, h, i, tl, br)
    elif style == "ridge":
        hi, lo = _shade(col, .55), _shade(col, -.5)
        for i in range(f):
            out = i < f / 2
            _ring(d, w, h, i, hi if out else lo, lo if out else hi)
    elif style == "solid":
        d.rectangle([0, 0, w - 1, h - 1], fill=col)
    elif style == "double":
        line = max(1, f // 3)
        for i in range(line):
            _ring(d, w, h, i, col, col)
            _ring(d, w, h, f - 1 - i, col, col)
    elif style == "dotted":
        dot = max(2, f)
        step = dot + max(2, dot // 2)
        for x in range(0, w - dot + 1, step):
            d.ellipse([x, 0, x + dot - 1, dot - 1], fill=col)
            d.ellipse([x, h - dot, x + dot - 1, h - 1], fill=col)
        for y in range(0, h - dot + 1, step):
            d.ellipse([0, y, dot - 1, y + dot - 1], fill=col)
            d.ellipse([w - dot, y, w - 1, y + dot - 1], fill=col)
    elif style == "gold":
        stops = [(122, 90, 18), (249, 226, 122), (184, 134, 11), (255, 242, 168), (139, 101, 8)]
        for i in range(f):
            p = i / max(1, f - 1) * (len(stops) - 1)
            k = min(len(stops) - 2, int(p))
            c = _mix(stops[k], stops[k + 1], p - k)
            _ring(d, w, h, i, _shade(c, .15), _shade(c, -.25))
        if f >= 6:  # little studs in the corners
            r_ = max(2, f // 4)
            for cx, cy in [(f // 2, f // 2), (w - 1 - f // 2, f // 2), (f // 2, h - 1 - f // 2),
                           (w - 1 - f // 2, h - 1 - f // 2)]:
                d.ellipse([cx - r_, cy - r_, cx + r_, cy + r_], fill=(255, 246, 190), outline=(122, 90, 18))
    elif style == "wood":
        rnd = random.Random(7)
        base = col
        horiz = Image.new("RGB", (w, h), base)
        vert = Image.new("RGB", (w, h), base)
        hd, vd = ImageDraw.Draw(horiz), ImageDraw.Draw(vert)
        for y in range(h):
            k = rnd.uniform(-.25, .15)
            hd.line([(0, y), (w, y)], fill=_shade(base, k))
        for x in range(w):
            k = rnd.uniform(-.25, .15)
            vd.line([(x, 0), (x, h)], fill=_shade(base, k))
        sides = Image.new("L", (w, h), 0)
        ImageDraw.Draw(sides).polygon([(0, 0), (f, f), (f, h - f), (0, h)], fill=255)
        ImageDraw.Draw(sides).polygon([(w, 0), (w - f, f), (w - f, h - f), (w, h)], fill=255)
        wood = horiz.copy()
        wood.paste(vert, mask=sides)
        over.paste(wood.convert("RGBA"))
        d = ImageDraw.Draw(over)
        _ring(d, w, h, 0, _shade(base, .3), _shade(base, -.6))
        _ring(d, w, h, f - 1, _shade(base, -.6), _shade(base, .3))
    elif style == "polaroid":
        d.rectangle([0, 0, w - 1, h - 1], fill=col, outline=_shade(col, -.25))
    elif style == "film":
        d.rectangle([0, 0, w - 1, h - 1], fill=col)
        band = t
        hw, hh = max(3, band // 2), max(3, band // 2)
        gap = max(4, hw)
        y_top, y_bot = (band - hh) // 2, h - band + (band - hh) // 2
        for x in range(gap // 2, w - hw, hw + gap):
            for y in (y_top, y_bot):
                d.rectangle([x, y, x + hw - 1, y + hh - 1], fill=(240, 235, 220))
    elif style == "stamp":
        d.rectangle([0, 0, w - 1, h - 1], fill=col)
        r_ = max(2, f // 3)
        step = r_ * 3
        for x in range(0, w + step, step):
            d.ellipse([x - r_, -r_, x + r_, r_], fill=(0, 0, 0, 0))
            d.ellipse([x - r_, h - 1 - r_, x + r_, h - 1 + r_], fill=(0, 0, 0, 0))
        for y in range(0, h + step, step):
            d.ellipse([-r_, y - r_, r_, y + r_], fill=(0, 0, 0, 0))
            d.ellipse([w - 1 - r_, y - r_, w - 1 + r_, y + r_], fill=(0, 0, 0, 0))
        _ring(d, w, h, f - 1, _shade(col, -.3), _shade(col, -.3))
    elif style == "neon":
        d.rectangle([0, 0, w - 1, h - 1], fill=(12, 8, 24))
        for i in range(f):
            k = abs(i - (f - 1) / 2) / max(1, (f - 1) / 2)  # 0 in the middle of the tube
            c = _mix(_mix(col, (12, 8, 24), k ** 1.2), (255, 255, 255), max(0, .6 - k * 1.5))
            _ring(d, w, h, i, c, c)
    elif style == "rainbow":
        bands = [(255, 0, 0), (255, 128, 0), (255, 255, 0), (0, 200, 0), (0, 128, 255), (75, 0, 200),
                 (160, 0, 220)]
        for i in range(f):
            c = bands[int(i / f * len(bands))]
            _ring(d, w, h, i, c, c)
    elif style == "shadow":
        sh = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        ImageDraw.Draw(sh).rectangle([f, f, w - 1, h - 1], fill=col + (255,))
        under = sh
    if style not in ("shadow",):
        over.putalpha(ImageChops.multiply(over.getchannel("A"), hole))
    return under, over, box


# ------------------------------------------------------------------ the whole thing
def render(el, w, h):
    """The finished picture at element size: ([RGBA frames], duration)."""
    frames, dur = load(el["src"])
    w, h = max(1, int(w)), max(1, int(h))
    style = el.get("frame", "none")
    if style != "none":
        under, over, box = build_frame(style, el.get("frame_size", 8), el.get("frame_color"), w, h)
    else:
        under, over, box = None, None, (0, 0, w, h)
    iw, ih = max(1, box[2] - box[0]), max(1, box[3] - box[1])
    out = []
    for fr in frames:
        img = geometry(fr, el).resize((iw, ih), Image.LANCZOS)
        img = apply_filter(img, el.get("filter", "none"))
        if style == "none":
            out.append(img)
            continue
        canvas = under.copy()
        canvas.alpha_composite(img, (box[0], box[1]))
        canvas.alpha_composite(over)
        out.append(canvas)
    return out, dur


# ------------------------------------------------------------------ toolbox pictures
def sample_picture(size=(48, 36)):
    """A little sunset-and-hills scene for previews when no picture is chosen yet."""
    w, h = size
    img = Image.new("RGBA", size)
    d = ImageDraw.Draw(img)
    for y in range(h):
        d.line([(0, y), (w, y)], fill=_mix((40, 60, 200), (255, 170, 80), y / h) + (255,))
    d.ellipse([w * .55, h * .2, w * .85, h * .6], fill=(255, 240, 120))
    d.polygon([(0, h), (0, h * .7), (w * .3, h * .5), (w * .6, h * .75), (w, h * .55), (w, h)], fill=(40, 140, 60))
    return img


def filter_previews(el, size=(48, 36)):
    """[(key, PIL thumbnail, tip)] showing the element's own picture with every filter."""
    base = None
    if el.get("src") and os.path.isfile(el["src"]):
        try:
            frames, _ = load(el["src"])
            base = geometry(frames[0], el)
            base = ImageOps.fit(base, size, Image.LANCZOS)
        except Exception:
            base = None
    if base is None:
        base = sample_picture(size)
    return [(k, apply_filter(base, k), f"{label}: {tip}") for k, label, tip in FILTERS]


def frame_previews(el, size=(48, 36)):
    w, h = size
    pic = sample_picture(size)
    out = []
    for k, label, col, tip in FRAMES:
        if k == "none":
            img = pic
        else:
            under, over, box = build_frame(k, 5, el.get("frame_color") if el.get("frame") == k else col, w, h)
            img = under.copy()
            img.alpha_composite(pic.resize((box[2] - box[0], box[3] - box[1])), (box[0], box[1]))
            img.alpha_composite(over)
        bg = Image.new("RGBA", size, (192, 192, 192, 255))
        bg.alpha_composite(img)
        out.append((k, bg, f"{label}: {tip}"))
    return out
