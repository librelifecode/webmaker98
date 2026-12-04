# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Libre Life
"""Procedurally generated retro graphics: tiled backgrounds, clip art,
under-construction banners, hit counters, 88x31 badges and dividers.

Everything is drawn with Pillow so the program ships without any image files
and every exported site gets its own freshly rendered GIFs/PNGs.
"""
import functools
import math
import random

from PIL import Image, ImageDraw, ImageFilter, ImageFont

# ----------------------------------------------------------------- fonts
_FONT_FILES = {
    "bold": ["DejaVuSans-Bold.ttf", "LiberationSans-Bold.ttf", "FreeSansBold.ttf"],
    "regular": ["DejaVuSans.ttf", "LiberationSans-Regular.ttf", "FreeSans.ttf"],
    "mono": ["DejaVuSansMono-Bold.ttf", "LiberationMono-Bold.ttf", "FreeMonoBold.ttf"],
    "impact": ["Impact.ttf", "impact.ttf", "DejaVuSansCondensed-Bold.ttf", "DejaVuSans-Bold.ttf"],
}


@functools.lru_cache(maxsize=None)
def font(size, kind="bold"):
    size = max(6, int(size))
    for name in _FONT_FILES[kind]:
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            continue
    try:
        return ImageFont.load_default(size)
    except TypeError:  # very old Pillow
        return ImageFont.load_default()


def _text_size(draw, text, fnt):
    l, t, r, b = draw.textbbox((0, 0), text, font=fnt)
    return r - l, b - t, l, t


def _fit_font(draw, text, max_w, max_h, kind="bold"):
    size = max(6, int(max_h))
    while size > 6:
        f = font(size, kind)
        w, h, _, _ = _text_size(draw, text, f)
        if w <= max_w and h <= max_h:
            return f
        size -= 1
    return font(6, kind)


def _center_text(draw, box, text, fnt, fill, shadow=None):
    x0, y0, x1, y1 = box
    w, h, l, t = _text_size(draw, text, fnt)
    x = x0 + (x1 - x0 - w) / 2 - l
    y = y0 + (y1 - y0 - h) / 2 - t
    if shadow:
        draw.text((x + 1, y + 1), text, font=fnt, fill=shadow)
    draw.text((x, y), text, font=fnt, fill=fill)


def _hex(c, default=(255, 255, 255)):
    try:
        c = c.lstrip("#")
        if len(c) == 3:
            c = "".join(ch * 2 for ch in c)
        return tuple(int(c[i:i + 2], 16) for i in (0, 2, 4))
    except Exception:
        return default


# ------------------------------------------------------------ helpers
def _wrap_blur(img, radius):
    """Gaussian blur that keeps the image seamlessly tileable."""
    w, h = img.size
    big = Image.new(img.mode, (w * 3, h * 3))
    for i in range(3):
        for j in range(3):
            big.paste(img, (i * w, j * h))
    big = big.filter(ImageFilter.GaussianBlur(radius))
    return big.crop((w, h, 2 * w, 2 * h))


def _wrapped(draw_fn, w, h):
    """Call draw_fn(dx, dy) for the 9 wrap-around offsets of a tile."""
    for dx in (-w, 0, w):
        for dy in (-h, 0, h):
            draw_fn(dx, dy)


def _colorize(gray, dark, light):
    """Map an L image onto a two-colour gradient."""
    d, l = _hex(dark), _hex(light)
    lut = []
    for ch in range(3):
        lut += [int(d[ch] + (l[ch] - d[ch]) * i / 255) for i in range(256)]
    return gray.convert("RGB").point(lut)


def _sparkle(draw, x, y, r, color):
    draw.line((x - r, y, x + r, y), fill=color)
    draw.line((x, y - r, x, y + r), fill=color)
    if r > 2:
        draw.point((x - 1, y - 1), fill=color)
        draw.point((x + 1, y + 1), fill=color)
        draw.point((x - 1, y + 1), fill=color)
        draw.point((x + 1, y - 1), fill=color)


def _heart(draw, cx, cy, s, fill, outline=None):
    r = s / 4
    draw.ellipse((cx - 2 * r, cy - r * 1.6, cx, cy + r * 0.4), fill=fill, outline=outline)
    draw.ellipse((cx, cy - r * 1.6, cx + 2 * r, cy + r * 0.4), fill=fill, outline=outline)
    draw.polygon([(cx - 2 * r + 0.5, cy - r * 0.35), (cx + 2 * r - 0.5, cy - r * 0.35), (cx, cy + 2 * r)],
                 fill=fill)


def _star_points(cx, cy, r_out, r_in, n=5, rot=-math.pi / 2):
    pts = []
    for i in range(n * 2):
        r = r_out if i % 2 == 0 else r_in
        a = rot + i * math.pi / n
        pts.append((cx + r * math.cos(a), cy + r * math.sin(a)))
    return pts


# --------------------------------------------------------- backgrounds
BACKGROUNDS = {
    "none": "Solid colour only",
    "stars": "Starfield",
    "nebula": "Space nebula",
    "clouds": "Blue sky clouds",
    "hearts": "Pink hearts",
    "checker": "Purple checkerboard",
    "matrix": "Hacker code rain",
    "synthgrid": "Neon grid",
    "stone": "Grey stone",
    "water": "Deep water",
    "lava": "Lava",
    "notebook": "Notebook paper",
    "sunset": "Sunset gradient",
    "rainbow": "Rainbow stripes",
    "flowers": "Flower power",
    "tiedye": "Tie-dye",
    "xmas": "Christmas snowflakes and trees",
    "halloween": "Halloween pumpkins and bats",
}


@functools.lru_cache(maxsize=None)
def background(name):
    """Return a seamless RGB tile for a named background, or None."""
    fn = globals().get("_bg_" + str(name))
    return fn() if fn else None


def _bg_stars():
    rng = random.Random(7)
    s = 160
    img = Image.new("RGB", (s, s), (0, 0, 0))
    d = ImageDraw.Draw(img)
    for _ in range(110):
        v = rng.randint(90, 255)
        c = rng.choice([(v, v, v), (v, v, 255), (255, 255, v)])
        d.point((rng.randrange(s), rng.randrange(s)), fill=c)
    for _ in range(5):
        _sparkle(d, rng.randrange(4, s - 4), rng.randrange(4, s - 4), rng.choice([2, 3]), (255, 255, 255))
    return img


def _bg_nebula():
    rng = random.Random(3)
    s = 200
    neb = Image.new("RGB", (s, s), (5, 0, 20))
    d = ImageDraw.Draw(neb)
    for _ in range(14):
        x, y, r = rng.randrange(s), rng.randrange(s), rng.randrange(15, 45)
        col = rng.choice([(90, 0, 120), (20, 40, 140), (140, 0, 90), (0, 70, 110)])
        _wrapped(lambda dx, dy: d.ellipse((x - r + dx, y - r + dy, x + r + dx, y + r + dy), fill=col), s, s)
    neb = _wrap_blur(neb, 14)
    d = ImageDraw.Draw(neb)
    for _ in range(120):
        v = rng.randint(120, 255)
        d.point((rng.randrange(s), rng.randrange(s)), fill=(v, v, v))
    for _ in range(4):
        _sparkle(d, rng.randrange(4, s - 4), rng.randrange(4, s - 4), 3, (255, 255, 255))
    return neb


def _bg_clouds():
    rng = random.Random(11)
    s = 192
    img = Image.new("RGB", (s, s), (96, 160, 255))
    d = ImageDraw.Draw(img)
    for _ in range(7):
        cx, cy = rng.randrange(s), rng.randrange(s)
        for _ in range(6):
            x = cx + rng.randint(-26, 26)
            y = cy + rng.randint(-8, 8)
            r = rng.randint(10, 20)
            _wrapped(lambda dx, dy: d.ellipse((x - r + dx, y - r * 0.7 + dy, x + r + dx, y + r * 0.7 + dy),
                                              fill=(255, 255, 255)), s, s)
    return _wrap_blur(img, 3)


def _bg_hearts():
    s = 48
    img = Image.new("RGB", (s, s), (255, 210, 232))
    d = ImageDraw.Draw(img)
    _heart(d, 12, 12, 14, (255, 90, 160))
    _heart(d, 36, 36, 14, (230, 40, 120))
    _sparkle(d, 36, 12, 2, (255, 255, 255))
    _sparkle(d, 12, 36, 2, (255, 255, 255))
    return img


def _snowflake(d, x, y, r, color):
    for k in range(6):
        a = math.pi / 3 * k
        ex, ey = x + r * math.cos(a), y + r * math.sin(a)
        d.line((x, y, ex, ey), fill=color)
        for side in (-1, 1):  # little branches
            mx, my = x + r * 0.6 * math.cos(a), y + r * 0.6 * math.sin(a)
            b = a + side * math.pi / 4
            d.line((mx, my, mx + r * 0.35 * math.cos(b), my + r * 0.35 * math.sin(b)), fill=color)


def _bg_xmas():
    s = 72
    img = Image.new("RGB", (s, s), (0, 70, 32))
    d = ImageDraw.Draw(img)
    _snowflake(d, 18, 18, 9, (255, 255, 255))
    _snowflake(d, 56, 50, 6, (220, 240, 255))
    # a little tree with a star and baubles
    tx, ty = 52, 8
    d.polygon([(tx, ty + 4), (tx - 10, ty + 20), (tx + 10, ty + 20)], fill=(30, 150, 60))
    d.polygon([(tx, ty + 10), (tx - 13, ty + 28), (tx + 13, ty + 28)], fill=(30, 150, 60))
    d.rectangle((tx - 2, ty + 28, tx + 2, ty + 32), fill=(110, 60, 20))
    _sparkle(d, tx, ty + 3, 3, (255, 215, 0))
    for bx, by, c in [(tx - 4, ty + 17, (230, 30, 30)), (tx + 5, ty + 24, (255, 215, 0)),
                      (tx - 6, ty + 25, (80, 160, 255))]:
        d.ellipse((bx - 1, by - 1, bx + 2, by + 2), fill=c)
    # a candy cane
    cx, cy = 16, 44
    d.arc((cx, cy, cx + 10, cy + 10), 180, 360, fill=(255, 255, 255), width=3)
    d.line((cx + 9, cy + 5, cx + 9, cy + 22), fill=(255, 255, 255), width=3)
    for yy in range(cy + 7, cy + 22, 5):
        d.line((cx + 8, yy, cx + 10, yy + 2), fill=(220, 20, 20), width=2)
    d.arc((cx, cy, cx + 10, cy + 10), 220, 260, fill=(220, 20, 20), width=3)
    for x, y in [(36, 30), (6, 66), (66, 30), (40, 64), (30, 6)]:
        d.point((x, y), fill=(255, 255, 255))
    return img


def _bg_halloween():
    s = 80
    img = Image.new("RGB", (s, s), (45, 12, 70))
    d = ImageDraw.Draw(img)
    # jack-o'-lantern
    px, py = 22, 52
    for dx in (-8, 8, 0):
        d.ellipse((px + dx - 9, py - 11, px + dx + 9, py + 11), fill=(255, 120, 0), outline=(190, 70, 0))
    d.rectangle((px - 1, py - 15, px + 2, py - 10), fill=(40, 120, 30))
    d.polygon([(px - 8, py - 2), (px - 4, py - 7), (px - 1, py - 2)], fill=(255, 230, 60))
    d.polygon([(px + 2, py - 2), (px + 5, py - 7), (px + 9, py - 2)], fill=(255, 230, 60))
    d.polygon([(px - 9, py + 3), (px - 5, py + 6), (px - 2, py + 3), (px + 1, py + 6), (px + 4, py + 3),
               (px + 7, py + 6), (px + 10, py + 3), (px + 6, py + 9), (px - 5, py + 9)], fill=(255, 230, 60))
    # bats
    for bx, by, k in [(56, 16, 1.0), (62, 58, 0.7)]:
        wing = [(bx, by), (bx - 6 * k, by - 5 * k), (bx - 10 * k, by - 2 * k), (bx - 14 * k, by - 6 * k),
                (bx - 14 * k, by + 2 * k), (bx - 9 * k, by + 1 * k), (bx - 5 * k, by + 4 * k)]
        d.polygon(wing, fill=(0, 0, 0))
        d.polygon([(2 * bx - x, y) for x, y in wing], fill=(0, 0, 0))
        d.ellipse((bx - 2.5 * k, by - 3 * k, bx + 2.5 * k, by + 4 * k), fill=(0, 0, 0))
        d.point((bx - 1, by - 1), fill=(255, 60, 0))
        d.point((bx + 1, by - 1), fill=(255, 60, 0))
    # a moon sliver and stars
    d.ellipse((6, 4, 20, 18), fill=(255, 245, 190))
    d.ellipse((10, 2, 24, 16), fill=(45, 12, 70))
    for x, y in [(40, 40), (72, 34), (44, 74), (30, 26), (76, 76)]:
        d.point((x, y), fill=(200, 180, 255))
    return img


def _bg_checker():
    s = 32
    img = Image.new("RGB", (s, s), (255, 153, 255))
    d = ImageDraw.Draw(img)
    d.rectangle((0, 0, 15, 15), fill=(190, 110, 255))
    d.rectangle((16, 16, 31, 31), fill=(190, 110, 255))
    return img


def _bg_matrix():
    rng = random.Random(5)
    s = 120
    img = Image.new("RGB", (s, s), (0, 0, 0))
    d = ImageDraw.Draw(img)
    f = font(10, "mono")
    for col in range(10):
        for row in range(10):
            if rng.random() < 0.55:
                g = rng.choice([60, 100, 150, 220])
                d.text((col * 12 + 1, row * 12), rng.choice("01アイウエオカキクケコ$#@%"), font=f,
                       fill=(0, g, 0))
    return img


def _bg_synthgrid():
    s = 48
    img = Image.new("RGB", (s, s), (24, 0, 48))
    d = ImageDraw.Draw(img)
    d.line((0, 0, s, 0), fill=(255, 0, 200))
    d.line((0, 0, 0, s), fill=(255, 0, 200))
    d.line((0, 1, s, 1), fill=(110, 0, 120))
    d.line((1, 0, 1, s), fill=(110, 0, 120))
    return img


def _bg_stone():
    noise = Image.effect_noise((128, 128), 60)
    noise = _wrap_blur(noise, 1.4)
    img = _colorize(noise, "#5a5a5a", "#c8c8c8")
    rng = random.Random(9)
    d = ImageDraw.Draw(img)
    for _ in range(60):
        v = rng.choice([40, 220])
        d.point((rng.randrange(128), rng.randrange(128)), fill=(v, v, v))
    return img


def _bg_water():
    noise = _wrap_blur(Image.effect_noise((128, 128), 90), 4)
    return _colorize(noise.point(lambda v: max(0, min(255, (v - 100) * 3))), "#001860", "#3aa0ff")


def _bg_lava():
    noise = _wrap_blur(Image.effect_noise((128, 128), 90), 5)
    return _colorize(noise.point(lambda v: max(0, min(255, (v - 100) * 3))), "#400000", "#ffb000")


def _bg_notebook():
    img = Image.new("RGB", (32, 24), (255, 255, 250))
    ImageDraw.Draw(img).line((0, 23, 32, 23), fill=(150, 190, 255))
    return img


def _bg_sunset():
    h = 1000
    img = Image.new("RGB", (8, h))
    stops = [(0, (20, 0, 60)), (0.35, (120, 0, 120)), (0.65, (255, 80, 60)), (1.0, (255, 210, 60))]
    d = ImageDraw.Draw(img)
    for y in range(h):
        t = y / (h - 1)
        for (t0, c0), (t1, c1) in zip(stops, stops[1:]):
            if t0 <= t <= t1:
                k = (t - t0) / (t1 - t0)
                c = tuple(int(c0[i] + (c1[i] - c0[i]) * k) for i in range(3))
                d.line((0, y, 8, y), fill=c)
                break
    return img


def _bg_rainbow():
    cols = [(255, 179, 186), (255, 223, 186), (255, 255, 186), (186, 255, 201), (186, 225, 255),
            (210, 190, 255), (255, 190, 240)]
    img = Image.new("RGB", (8, 14 * len(cols)))
    d = ImageDraw.Draw(img)
    for i, c in enumerate(cols):
        d.rectangle((0, i * 14, 8, i * 14 + 13), fill=c)
    return img


def _bg_flowers():
    s = 64
    img = Image.new("RGB", (s, s), (180, 240, 140))
    d = ImageDraw.Draw(img)
    for (cx, cy, col) in [(16, 16, (255, 120, 200)), (48, 48, (255, 230, 60)), (48, 14, (140, 160, 255)),
                          (14, 48, (255, 150, 60))]:
        for k in range(5):
            a = k * 2 * math.pi / 5
            px, py = cx + 6 * math.cos(a), cy + 6 * math.sin(a)
            d.ellipse((px - 5, py - 5, px + 5, py + 5), fill=col)
        d.ellipse((cx - 3, cy - 3, cx + 3, cy + 3), fill=(255, 255, 255))
    return img


def _bg_tiedye():
    s = 160
    img = Image.new("RGB", (s, s))
    px = img.load()
    for y in range(s):
        for x in range(s):
            dx, dy = (x - s / 2) / s, (y - s / 2) / s
            r = math.hypot(dx, dy)
            a = math.atan2(dy, dx)
            v = r * 18 + a * 2 + math.sin(a * 6) * 0.8
            # periodic in x/y so the tile repeats softly
            w = math.sin(2 * math.pi * x / s) + math.sin(2 * math.pi * y / s)
            v += w
            px[x, y] = (int(128 + 127 * math.sin(v)), int(128 + 127 * math.sin(v + 2.1)),
                        int(128 + 127 * math.sin(v + 4.2)))
    return img


# ------------------------------------------------------------ clip art
CLIPART = {
    "new": ("NEW! starburst", (64, 40)),
    "hot": ("HOT! flames", (64, 40)),
    "cool": ("COOL! badge", (64, 40)),
    "star": ("Twinkling star", (48, 48)),
    "globe": ("Spinning globe", (64, 64)),
    "fire": ("Flickering fire", (48, 64)),
    "heart": ("Beating heart", (48, 48)),
    "smiley": ("Winking smiley", (48, 48)),
    "mail": ("Bouncing mail", (64, 48)),
    "arrow": ("Pointing arrow", (64, 32)),
    "book": ("Open book", (64, 48)),
    "computer": ("Computer", (64, 64)),
    "skull": ("Spooky skull", (48, 48)),
    "rainbow": ("Rainbow", (64, 40)),
    "note": ("Music note", (48, 48)),
    "dino": ("Little dinosaur", (64, 48)),
}


@functools.lru_cache(maxsize=None)
def clipart(name):
    """Return (frames, duration_ms) of RGBA images at their native size."""
    fn = globals().get("_clip_" + str(name)) or _clip_star
    frames, dur = fn()
    return tuple(frames), dur


def _canvas(size):
    img = Image.new("RGBA", size, (0, 0, 0, 0))
    return img, ImageDraw.Draw(img)


def _burst_word(word, fill1, fill2, text1, text2):
    frames = []
    for k in range(2):
        img, d = _canvas((64, 40))
        pts = []
        for i in range(28):
            r = (31, 23)[i % 2], (19, 14)[i % 2]
            a = i * math.pi / 14 + k * 0.11
            pts.append((32 + r[0] * math.cos(a), 20 + r[1] * math.sin(a)))
        d.polygon(pts, fill=(fill1, fill2)[k], outline=(0, 0, 0))
        f = font(15, "impact")
        _center_text(d, (0, 0, 64, 40), word, f, (text1, text2)[k], shadow=(0, 0, 0))
        frames.append(img)
    return frames, 350


def _clip_new():
    return _burst_word("NEW!", (255, 230, 0), (255, 40, 40), (255, 0, 0), (255, 255, 0))


def _clip_cool():
    return _burst_word("COOL!", (0, 220, 255), (0, 90, 255), (0, 0, 160), (255, 255, 255))


def _flame_shape(d, cx, base, h, w, rng, cols):
    for i, col in enumerate(cols):
        s = 1 - i * 0.28
        hh, ww = h * s, w * s
        tip = (cx + rng.uniform(-ww * 0.3, ww * 0.3), base - hh)
        pts = [(cx - ww / 2, base), (cx - ww * 0.45, base - hh * 0.45),
               (cx - ww * 0.15 + rng.uniform(-2, 2), base - hh * 0.75), tip,
               (cx + ww * 0.2 + rng.uniform(-2, 2), base - hh * 0.7), (cx + ww * 0.45, base - hh * 0.4),
               (cx + ww / 2, base)]
        d.polygon(pts, fill=col)


def _clip_hot():
    rng = random.Random(2)
    frames = []
    for k in range(4):
        img, d = _canvas((64, 40))
        for cx in range(6, 64, 10):
            _flame_shape(d, cx, 40, rng.randint(22, 36), 14, rng,
                         [(230, 30, 0), (255, 140, 0), (255, 240, 80)])
        _center_text(d, (0, 4, 64, 40), "HOT!", font(18, "impact"), (255, 255, 255), shadow=(0, 0, 0))
        frames.append(img)
    return frames, 120


def _clip_fire():
    rng = random.Random(4)
    frames = []
    for k in range(6):
        img, d = _canvas((48, 64))
        _flame_shape(d, 24, 62, rng.randint(50, 60), 40, rng,
                     [(200, 20, 0), (255, 120, 0), (255, 220, 40)])
        for cx in (12, 36):
            _flame_shape(d, cx, 62, rng.randint(24, 36), 18, rng, [(230, 60, 0), (255, 180, 20)])
        frames.append(img)
    return frames, 110


def _clip_star():
    frames = []
    for k, s in enumerate([1.0, 0.86, 0.72, 0.86]):
        img, d = _canvas((48, 48))
        pts = _star_points(24, 25, 22 * s, 9 * s)
        d.polygon(pts, fill=(255, 230 - k * 15, 0), outline=(180, 120, 0))
        d.polygon(_star_points(24, 25, 10 * s, 4 * s), fill=(255, 255, 180))
        if k % 2 == 0:
            _sparkle(d, 40, 8, 4, (255, 255, 255, 255))
        else:
            _sparkle(d, 8, 40, 3, (255, 255, 255, 255))
        frames.append(img)
    return frames, 160


def _clip_globe():
    rng = random.Random(8)
    strip = Image.new("RGB", (128, 64), (20, 70, 220))
    d = ImageDraw.Draw(strip)
    for _ in range(9):
        x, y = rng.randrange(128), rng.randrange(8, 56)
        for _ in range(5):
            r = rng.randint(4, 9)
            ox, oy = x + rng.randint(-8, 8), y + rng.randint(-6, 6)
            for dx in (-128, 0, 128):
                d.ellipse((ox - r + dx, oy - r, ox + r + dx, oy + r), fill=(40, 170, 60))
    mask = Image.new("L", (64, 64), 0)
    ImageDraw.Draw(mask).ellipse((2, 2, 61, 61), fill=255)
    frames = []
    for k in range(16):
        off = k * 8
        view = Image.new("RGB", (64, 64))
        view.paste(strip.crop((off, 0, off + 64, 64)) if off + 64 <= 128 else
                   _hconcat(strip.crop((off, 0, 128, 64)), strip.crop((0, 0, off + 64 - 128, 64))), (0, 0))
        img = Image.new("RGBA", (64, 64), (0, 0, 0, 0))
        img.paste(view, (0, 0), mask)
        d = ImageDraw.Draw(img)
        for lon in range(4):  # moving meridians
            a = ((lon * 45 + k * 11.25) % 180) * math.pi / 180
            ww = 29 * abs(math.cos(a))
            d.arc((32 - ww, 3, 32 + ww, 61), 0, 360, fill=(200, 230, 255, 120))
        for lat in (18, 32, 46):
            half = math.sqrt(max(0, 29 ** 2 - (lat - 32) ** 2))
            d.line((32 - half, lat, 32 + half, lat), fill=(200, 230, 255, 110))
        d.ellipse((2, 2, 61, 61), outline=(0, 0, 80))
        d.ellipse((14, 10, 26, 18), fill=(255, 255, 255, 110))
        frames.append(img)
    return frames, 90


def _hconcat(a, b):
    out = Image.new(a.mode, (a.width + b.width, a.height))
    out.paste(a, (0, 0))
    out.paste(b, (a.width, 0))
    return out


def _clip_heart():
    frames = []
    for s in (40, 44, 40, 36):
        img, d = _canvas((48, 48))
        _heart(d, 24, 22, s, (230, 0, 60))
        d.ellipse((12, 12, 18, 17), fill=(255, 160, 180))
        frames.append(img)
    return frames, 180


def _clip_smiley():
    frames = []
    for k in range(6):
        img, d = _canvas((48, 48))
        d.ellipse((2, 2, 45, 45), fill=(255, 220, 0), outline=(0, 0, 0), width=2)
        d.ellipse((14, 13, 19, 21), fill=(0, 0, 0))
        if k == 5:
            d.line((27, 18, 34, 18), fill=(0, 0, 0), width=2)
        else:
            d.ellipse((28, 13, 33, 21), fill=(0, 0, 0))
        d.arc((11, 14, 37, 37), 20, 160, fill=(0, 0, 0), width=3)
        frames.append(img)
    return frames, 300


def _clip_mail():
    frames = []
    for k, dy in enumerate([0, -3, -5, -3]):
        img, d = _canvas((64, 48))
        y0 = 12 + dy
        d.rectangle((6, y0, 58, y0 + 30), fill=(255, 255, 255), outline=(0, 0, 0), width=2)
        d.line((6, y0, 32, y0 + 18, 58, y0), fill=(0, 0, 0), width=2)
        d.rectangle((46, y0 + 4, 54, y0 + 12), fill=(230, 0, 0))
        if k in (1, 2):
            for i in range(3):
                d.line((2 + i * 6, 46 - i, 8 + i * 6, 44 - i), fill=(120, 120, 120))
        frames.append(img)
    return frames, 140


def _clip_arrow():
    frames = []
    for off in (0, 4, 8, 4):
        img, d = _canvas((64, 32))
        x = 4 + off
        d.polygon([(x, 10), (x + 30, 10), (x + 30, 2), (x + 50, 16), (x + 30, 30), (x + 30, 22), (x, 22)],
                  fill=(255, 0, 0), outline=(90, 0, 0))
        frames.append(img)
    return frames, 120


def _clip_book():
    frames = []
    for k in range(2):
        img, d = _canvas((64, 48))
        d.polygon([(4, 10), (32, 14), (60, 10), (60, 42), (32, 46), (4, 42)], fill=(120, 40, 10))
        d.polygon([(7, 8), (31, 12), (31, 42), (7, 38)], fill=(255, 255, 240), outline=(80, 80, 80))
        d.polygon([(33, 12), (57, 8), (57, 38), (33, 42)], fill=(255, 255, 240), outline=(80, 80, 80))
        for i in range(5):
            d.line((11, 16 + i * 5, 27, 19 + i * 5), fill=(120, 120, 200))
            d.line((37, 19 + i * 5, 53, 16 + i * 5), fill=(120, 120, 200))
        if k:
            d.polygon([(33, 12), (46, 4), (46, 34), (33, 42)], fill=(240, 240, 220), outline=(80, 80, 80))
        frames.append(img)
    return frames, 600


def _clip_computer():
    frames = []
    for k in range(2):
        img, d = _canvas((64, 64))
        d.rectangle((6, 4, 58, 44), fill=(225, 220, 195), outline=(80, 80, 70), width=2)
        d.rectangle((11, 9, 53, 37), fill=(0, 0, 170))
        f = font(8, "mono")
        d.text((14, 11), "C:\\>", font=f, fill=(255, 255, 255))
        if k == 0:
            d.rectangle((36, 19, 41, 21), fill=(255, 255, 255))
        d.rectangle((24, 44, 40, 50), fill=(200, 195, 170))
        d.rectangle((6, 50, 58, 60), fill=(225, 220, 195), outline=(80, 80, 70))
        for i in range(8):
            d.rectangle((10 + i * 6, 53, 13 + i * 6, 56), fill=(160, 160, 150))
        d.ellipse((50, 39, 54, 42), fill=(0, 220, 0) if k == 0 else (0, 90, 0))
        frames.append(img)
    return frames, 500


def _clip_skull():
    frames = []
    for k in range(2):
        img, d = _canvas((48, 48))
        d.ellipse((6, 2, 42, 34), fill=(240, 240, 230), outline=(0, 0, 0), width=2)
        d.rectangle((14, 28, 34, 44), fill=(240, 240, 230), outline=(0, 0, 0), width=2)
        eye = (255, 0, 0) if k else (0, 0, 0)
        d.ellipse((12, 13, 21, 23), fill=eye)
        d.ellipse((27, 13, 36, 23), fill=eye)
        d.polygon([(24, 24), (21, 29), (27, 29)], fill=(0, 0, 0))
        for x in (19, 24, 29):
            d.line((x, 36, x, 44), fill=(0, 0, 0))
        frames.append(img)
    return frames, 450


def _clip_rainbow():
    img, d = _canvas((64, 40))
    cols = [(255, 0, 0), (255, 140, 0), (255, 240, 0), (0, 200, 0), (0, 120, 255), (120, 0, 220)]
    for i, c in enumerate(cols):
        r = 30 - i * 3
        d.arc((32 - r, 36 - r, 32 + r, 36 + r), 180, 360, fill=c, width=3)
    d.ellipse((0, 30, 16, 40), fill=(255, 255, 255))
    d.ellipse((48, 30, 64, 40), fill=(255, 255, 255))
    return [img], 1000


def _clip_note():
    frames = []
    for k, dy in enumerate([0, -3, 0, 3]):
        img, d = _canvas((48, 48))
        y = 4 + dy
        d.ellipse((6, y + 28, 20, y + 38), fill=(0, 0, 0))
        d.ellipse((28, y + 24, 42, y + 34), fill=(0, 0, 0))
        d.line((19, y + 32, 19, y + 4), fill=(0, 0, 0), width=3)
        d.line((41, y + 28, 41, y), fill=(0, 0, 0), width=3)
        d.polygon([(19, y + 4), (41, y), (41, y + 7), (19, y + 11)], fill=(0, 0, 0))
        frames.append(img)
    return frames, 200


def _clip_dino():
    frames = []
    for k in range(2):
        img, d = _canvas((64, 48))
        g = (60, 180, 60)
        d.ellipse((14, 16, 46, 38), fill=g)
        d.polygon([(14, 26), (0, 34), (16, 32)], fill=g)
        d.rectangle((38, 6, 46, 24), fill=g)
        d.ellipse((38, 2, 60, 16), fill=g)
        d.ellipse((50, 5, 54, 9), fill=(0, 0, 0))
        legs = [(20, 26), (34, 40)] if k == 0 else [(24, 22), (30, 36)]
        for lx, _ in legs:
            d.rectangle((lx, 34, lx + 5, 46), fill=(40, 140, 40))
        for i in range(4):
            d.polygon([(18 + i * 7, 17), (21 + i * 7, 10 - (i % 2)), (24 + i * 7, 16)], fill=(255, 140, 0))
        frames.append(img)
    return frames, 260


# -------------------------------------------------- generated widgets
def construction_frames(w, h, text="UNDER CONSTRUCTION"):
    w, h = max(40, int(w)), max(16, int(h))
    frames = []
    stripe = max(8, h // 3)
    for k in range(4):
        img = Image.new("RGB", (w, h), (255, 210, 0))
        d = ImageDraw.Draw(img)
        off = k * stripe // 2
        for x in range(-h - stripe * 2, w + h, stripe * 2):
            xx = x + off
            d.polygon([(xx, h), (xx + stripe, h), (xx + stripe + h, 0), (xx + h, 0)], fill=(0, 0, 0))
        pad = max(3, h // 6)
        box = (pad * 2, pad, w - pad * 2, h - pad)
        d.rectangle(box, fill=(0, 0, 0))
        f = _fit_font(d, text, box[2] - box[0] - 8, (box[3] - box[1]) * 0.8, "impact")
        _center_text(d, box, text, f, (255, 210, 0) if k % 2 == 0 else (255, 255, 255))
        frames.append(img)
    return frames, 200


COUNTER_STYLES = {
    "green": ((0, 0, 0), (0, 255, 70)),
    "red": ((20, 0, 0), (255, 40, 40)),
    "amber": ((10, 5, 0), (255, 180, 0)),
    "odometer": ((25, 25, 25), (255, 255, 255)),
    "blue": ((0, 0, 30), (80, 200, 255)),
}


def counter_image(number, digits=6, style="green", height=30):
    bg, fg = COUNTER_STYLES.get(style, COUNTER_STYLES["green"])
    height = max(12, int(height))
    dw = max(8, int(height * 0.68))
    text = str(abs(int(number))).zfill(int(digits))
    img = Image.new("RGB", (dw * len(text) + 4, height), (120, 120, 120))
    d = ImageDraw.Draw(img)
    d.rectangle((0, 0, img.width - 1, height - 1), outline=(60, 60, 60))
    f = _fit_font(d, "8", dw - 3, height - 6, "mono")
    for i, ch in enumerate(text):
        x0 = 2 + i * dw
        d.rectangle((x0, 2, x0 + dw - 2, height - 3), fill=bg)
        if style == "odometer":
            d.line((x0, height // 2, x0 + dw - 2, height // 2), fill=(60, 60, 60))
        _center_text(d, (x0, 2, x0 + dw - 2, height - 3), ch, f, fg)
    return img


def counter_digit_images(style="green", height=30):
    """Ten single-digit tiles (0-9) that a live counter strings together in the browser."""
    return [counter_image(d, 1, style, height) for d in range(10)]


BADGES = {
    "webmaker": ("MADE WITH", "WebMaker 98", (0, 0, 128), (255, 255, 0)),
    "800x600": ("BEST VIEWED AT", "800 x 600", (0, 0, 0), (0, 255, 0)),
    "y2k": ("CERTIFIED", "Y2K READY", (192, 0, 0), (255, 255, 255)),
    "html": ("VALID", "HTML 3.2", (255, 255, 255), (0, 0, 160)),
    "free": ("GET YOUR OWN", "FREE PAGE!", (255, 102, 0), (255, 255, 255)),
    "linux": ("POWERED BY", "LINUX", (0, 0, 0), (255, 200, 0)),
    "love": ("I LOVE THE", "INTERNET", (255, 105, 180), (255, 255, 255)),
    "surfer": ("CERTIFIED", "CYBERSURFER", (0, 128, 128), (255, 255, 255)),
    "noframes": ("THIS SITE HAS", "NO FRAMES", (128, 0, 128), (255, 255, 0)),
    "mouse": ("THIS PAGE MADE", "WITH A MOUSE", (60, 60, 60), (0, 255, 255)),
    "anyb": ("BEST VIEWED IN", "ANY BROWSER", (0, 100, 0), (255, 255, 255)),
    "webring": ("PROUD MEMBER", "OF A WEBRING", (100, 0, 0), (255, 220, 120)),
}


def badge_image(preset):
    top, big, bg, fg = BADGES.get(preset, BADGES["webmaker"])
    img = Image.new("RGB", (88, 31), bg)
    d = ImageDraw.Draw(img)
    d.line((0, 0, 87, 0), fill=(255, 255, 255))
    d.line((0, 0, 0, 30), fill=(255, 255, 255))
    d.line((87, 0, 87, 30), fill=(40, 40, 40))
    d.line((0, 30, 87, 30), fill=(40, 40, 40))
    d.rectangle((2, 2, 85, 10), fill=fg)
    _center_text(d, (2, 2, 86, 11), top, _fit_font(d, top, 80, 8, "regular"), bg)
    _center_text(d, (2, 12, 86, 29), big, _fit_font(d, big, 80, 14, "bold"), fg)
    return img


HR_STYLES = ["rainbow", "groove", "dots", "zigzag", "flames", "stars", "barbed"]


def hr_image(style, w, h, color="#ff00ff"):
    w, h = max(8, int(w)), max(2, int(h))
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    c = _hex(color, (255, 0, 255))
    if style == "rainbow":
        for x in range(w):
            hue = x / w * 6
            i, f = int(hue) % 6, hue - int(hue)
            q, t = int(255 * (1 - f)), int(255 * f)
            rgb = [(255, t, 0), (q, 255, 0), (0, 255, t), (0, q, 255), (t, 0, 255), (255, 0, q)][i]
            d.line((x, 0, x, h), fill=rgb)
        d.line((0, 0, w, 0), fill=(255, 255, 255, 140))
    elif style == "dots":
        r = h / 2
        cols = [c, (255, 255, 0), (0, 255, 255)]
        for i, x in enumerate(range(0, w, int(h * 1.6) or 1)):
            d.ellipse((x, 0, x + h - 1, h - 1), fill=cols[i % 3])
    elif style == "zigzag":
        pts = []
        step = max(4, h)
        for i, x in enumerate(range(0, w + step, step)):
            pts.append((x, 1 if i % 2 else h - 2))
        d.line(pts, fill=c, width=max(1, h // 5))
    elif style == "flames":
        rng = random.Random(1)
        for cx in range(0, w + 8, max(6, h // 2)):
            _flame_shape(d, cx, h, rng.uniform(h * 0.6, h), max(8, h * 0.7), rng,
                         [(220, 30, 0), (255, 140, 0), (255, 235, 70)])
    elif style == "stars":
        for i, x in enumerate(range(h // 2, w, int(h * 1.5) or 1)):
            d.polygon(_star_points(x, h / 2, h / 2, h / 5), fill=c if i % 2 else (255, 230, 0))
    elif style == "barbed":
        mid = h // 2
        d.line((0, mid, w, mid), fill=(90, 90, 90), width=max(1, h // 6))
        for x in range(4, w, max(10, h * 2)):
            d.line((x - h / 3, mid - h / 2.4, x + h / 3, mid + h / 2.4), fill=(60, 60, 60), width=max(1, h // 8))
            d.line((x - h / 3, mid + h / 2.4, x + h / 3, mid - h / 2.4), fill=(60, 60, 60), width=max(1, h // 8))
    else:  # groove
        d.rectangle((0, 0, w - 1, h - 1), fill=c)
        d.line((0, 0, w, 0), fill=(255, 255, 255))
        d.line((0, h - 1, w, h - 1), fill=(64, 64, 64))
    return img


# ------------------------------------------------- toolbox icons
@functools.lru_cache(maxsize=None)
def tool_icon(kind):
    """32x32 icon for the toolbox."""
    img = Image.new("RGBA", (32, 32), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    if kind in ("heading", "text", "link", "blink", "marquee"):
        if kind == "heading":
            _center_text(d, (0, 0, 32, 32), "H1", font(18, "impact"), (0, 0, 160), shadow=(255, 200, 0))
        elif kind == "text":
            for i in range(5):
                d.line((4, 6 + i * 5, 28 - (i % 2) * 6, 6 + i * 5), fill=(0, 0, 0), width=2)
        elif kind == "link":
            _center_text(d, (0, 0, 32, 28), "link", font(12, "bold"), (0, 0, 255))
            d.line((4, 22, 28, 22), fill=(0, 0, 255), width=2)
        elif kind == "blink":
            d.rectangle((2, 8, 29, 24), fill=(0, 0, 0))
            _center_text(d, (2, 8, 30, 24), "BLINK", font(8, "bold"), (255, 255, 0))
        else:
            d.rectangle((1, 9, 30, 23), fill=(0, 0, 128))
            _center_text(d, (1, 9, 30, 23), "»ABC»", font(9, "bold"), (255, 255, 0))
    elif kind == "image":
        d.rectangle((2, 5, 29, 26), fill=(120, 200, 255), outline=(0, 0, 0))
        d.polygon([(3, 25), (12, 13), (19, 21), (23, 16), (28, 25)], fill=(40, 140, 40))
        d.ellipse((20, 7, 26, 13), fill=(255, 230, 0))
    elif kind == "clipart":
        img.paste(clipart("star")[0][0].resize((30, 30)), (1, 1))
    elif kind == "hr":
        img.paste(hr_image("rainbow", 28, 6), (2, 13))
    elif kind == "construction":
        img.paste(construction_frames(30, 14, "!!")[0][0], (1, 9))
    elif kind == "counter":
        img.paste(counter_image(42, 3, "green", 14), (2, 9))
    elif kind == "navbar":
        for i in range(3):
            d.rectangle((2, 4 + i * 9, 29, 11 + i * 9), fill=(192, 192, 192), outline=(64, 64, 64))
            d.line((3, 5 + i * 9, 28, 5 + i * 9), fill=(255, 255, 255))
    elif kind == "badge":
        img.paste(badge_image("webmaker").resize((30, 11)), (1, 10))
    elif kind == "email":
        img.paste(clipart("mail")[0][0].resize((30, 22)), (1, 5))
    elif kind == "music":
        img.paste(clipart("note")[0][0].resize((28, 28)), (2, 2))
    elif kind == "box":
        d.rectangle((3, 4, 28, 27), fill=(192, 192, 192))
        d.line((3, 4, 28, 4), fill=(255, 255, 255), width=2)
        d.line((3, 4, 3, 27), fill=(255, 255, 255), width=2)
        d.line((28, 4, 28, 27), fill=(64, 64, 64), width=2)
        d.line((3, 27, 28, 27), fill=(64, 64, 64), width=2)
    elif kind == "webring":
        d.ellipse((5, 5, 27, 27), outline=(200, 0, 0), width=3)
        d.ellipse((11, 11, 21, 21), outline=(0, 0, 200), width=2)
    elif kind == "button":
        d.rectangle((2, 9, 29, 23), fill=(192, 192, 192))
        d.line((2, 9, 29, 9), fill=(255, 255, 255), width=2)
        d.line((2, 9, 2, 23), fill=(255, 255, 255), width=2)
        d.line((29, 9, 29, 23), fill=(64, 64, 64), width=2)
        d.line((2, 23, 29, 23), fill=(64, 64, 64), width=2)
        _center_text(d, (2, 9, 30, 24), "OK", font(9, "bold"), (0, 0, 0))
    elif kind == "wordart":
        from . import wordart
        img.alpha_composite(wordart.render(dict(text="Aa", shape="straight", wa_font="Chunky", fill="rainbow",
                                                outline=1, depth="3D"), 32, 32))
    elif kind == "window":
        d.rectangle((1, 3, 30, 28), fill=(192, 192, 192), outline=(0, 0, 0))
        d.line((1, 3, 30, 3), fill=(255, 255, 255))
        d.line((1, 3, 1, 28), fill=(255, 255, 255))
        d.rectangle((3, 5, 28, 10), fill=(0, 0, 128))
        d.rectangle((24, 6, 27, 9), fill=(192, 192, 192))
        d.rectangle((4, 12, 27, 26), fill=(255, 255, 255), outline=(128, 128, 128))
    elif kind == "table":
        d.rectangle((2, 4, 29, 27), fill=(255, 255, 255), outline=(64, 64, 64))
        d.rectangle((3, 5, 28, 10), fill=(0, 0, 128))
        for y in (11, 16, 21):
            d.line((3, y, 28, y), fill=(128, 128, 128))
        for x in (11, 20):
            d.line((x, 5, x, 26), fill=(128, 128, 128))
    elif kind == "list":
        star = bullet_frames("star", 8)[0][0]
        for i in range(3):
            img.alpha_composite(star, (2, 3 + i * 10))
            d.line((13, 7 + i * 10, 28 - (i % 2) * 5, 7 + i * 10), fill=(0, 0, 0), width=2)
    elif kind == "countdown":
        d.rectangle((2, 6, 29, 26), fill=(255, 255, 255), outline=(0, 0, 0))
        d.rectangle((2, 6, 29, 11), fill=(220, 0, 0))
        _center_text(d, (2, 11, 30, 26), "25", font(12, "bold"), (0, 0, 0))
    elif kind == "bloglist":
        d.rectangle((3, 2, 26, 29), fill=(255, 255, 240), outline=(0, 0, 0))
        d.polygon([(19, 2), (26, 9), (19, 9)], fill=(200, 200, 200), outline=(0, 0, 0))
        for i, (c, ln) in enumerate([((0, 0, 220), 14), ((90, 90, 90), 18), ((0, 0, 220), 12), ((90, 90, 90), 17)]):
            d.line((6, 12 + i * 4 + (i // 2) * 2, 6 + ln, 12 + i * 4 + (i // 2) * 2), fill=c, width=2)
        d.line((24, 30, 31, 19), fill=(200, 120, 0), width=3)
        d.line((23, 31, 24, 29), fill=(0, 0, 0), width=1)
    elif kind == "gallery":
        for i in range(4):
            x, y = 2 + (i % 2) * 15, 3 + (i // 2) * 14
            d.rectangle((x, y, x + 12, y + 11), fill=(120, 200, 255), outline=(0, 0, 0))
            d.polygon([(x + 1, y + 10), (x + 5, y + 5), (x + 11, y + 10)], fill=(40, 140, 40))
    else:
        d.rectangle((4, 4, 28, 28), outline=(0, 0, 0))
    return img


# ----------------------------------------------------------------- list bullets
# (key, label)
BULLETS = [("star", "Spinning star"), ("flame", "Flame"), ("arrow", "Arrow"), ("ball", "3D ball"),
           ("heart", "Beating heart"), ("check", "Tick"), ("new", "NEW!"), ("dot", "Dot"), ("number", "1. 2. 3.")]
BULLET_KEYS = [k for k, _ in BULLETS]


@functools.lru_cache(maxsize=64)
def bullet_frames(kind, size=16):
    """Animated (or still) list bullet: ([RGBA frames], duration ms). Drawn 4x big, then shrunk."""
    size = max(8, int(size))
    S = size * 4
    frames, dur = [], 100

    def new():
        return Image.new("RGBA", (S, S), (0, 0, 0, 0))
    if kind == "star":
        for i in range(10):
            img = new()
            d = ImageDraw.Draw(img)
            squash = abs(math.cos(math.pi * i / 10))  # spins round like a coin
            pts = _star_points(S / 2, S / 2, S * 0.48, S * 0.2)
            pts = [(S / 2 + (x - S / 2) * max(0.08, squash), y) for x, y in pts]
            d.polygon(pts, fill=(255, 215, 0) if squash > 0.3 else (230, 170, 0), outline=(150, 90, 0))
            frames.append(img)
        dur = 80
    elif kind == "flame":
        for i in range(6):
            img = new()
            d = ImageDraw.Draw(img)
            _flame_shape(d, S / 2, S * 0.96, S * 0.9, S * 0.75, random.Random(i),
                         [(255, 60, 0), (255, 150, 0), (255, 240, 120)])
            frames.append(img)
        dur = 110
    elif kind == "arrow":
        for off in (0, 1, 2, 3, 2, 1):
            img = new()
            d = ImageDraw.Draw(img)
            x0 = S * 0.05 + off * S * 0.06
            d.polygon([(x0, S * 0.34), (x0 + S * 0.45, S * 0.34), (x0 + S * 0.45, S * 0.15), (x0 + S * 0.8, S * 0.5),
                       (x0 + S * 0.45, S * 0.85), (x0 + S * 0.45, S * 0.66), (x0, S * 0.66)],
                      fill=(0, 200, 0), outline=(0, 90, 0))
            frames.append(img)
        dur = 90
    elif kind == "heart":
        for k in (0.8, 0.9, 1.0, 0.92, 0.84, 0.8):
            img = new()
            _heart(ImageDraw.Draw(img), S / 2, S * 0.56, S * 0.95 * k, (230, 0, 60), (120, 0, 30))
            frames.append(img)
        dur = 110
    elif kind == "ball":
        img = new()
        d = ImageDraw.Draw(img)
        for r in range(int(S * 0.45), 0, -1):  # shaded sphere
            t = r / (S * 0.45)
            c = (int(255 - 120 * t ** 3), int(60 * (1 - t)), int(60 * (1 - t)))
            cx, cy = S / 2 - (1 - t) * S * 0.12, S / 2 - (1 - t) * S * 0.12
            d.ellipse((cx - r, cy - r, cx + r, cy + r), fill=c)
        frames.append(img)
    elif kind == "check":
        img = new()
        ImageDraw.Draw(img).line([(S * 0.12, S * 0.55), (S * 0.4, S * 0.82), (S * 0.9, S * 0.18)],
                                 fill=(0, 170, 0), width=max(2, S // 6), joint="curve")
        frames.append(img)
    elif kind == "new":
        for col, bg in [((255, 255, 0), (220, 0, 0)), ((220, 0, 0), (255, 255, 0))]:
            img = new()
            d = ImageDraw.Draw(img)
            d.polygon(_star_points(S / 2, S / 2, S * 0.5, S * 0.36, n=10), fill=bg)
            _center_text(d, (0, 0, S, S), "NEW", font(int(S * 0.3), "impact"), col)
            frames.append(img)
        dur = 400
    else:  # dot
        img = new()
        ImageDraw.Draw(img).ellipse((S * 0.25, S * 0.25, S * 0.75, S * 0.75), fill=(0, 0, 0))
        frames.append(img)
    return [f.resize((size, size), Image.LANCZOS) for f in frames], dur


@functools.lru_cache(maxsize=None)
def bg_mode_icon(mode):
    """36x26 picture of how a background layout looks (a little sun picture laid out on a page)."""
    W, H = 36, 26
    img = Image.new("RGB", (W, H), (255, 255, 255))
    d = ImageDraw.Draw(img)

    def pic(x0, y0, x1, y1):
        d.rectangle((x0, y0, x1 - 1, y1 - 1), fill=(90, 170, 255))
        w, h = x1 - x0, y1 - y0
        d.rectangle((x0, y0 + h * 0.7, x1 - 1, y1 - 1), fill=(60, 160, 60))
        d.ellipse((x0 + w * 0.3, y0 + h * 0.15, x0 + w * 0.7, y0 + h * 0.15 + w * 0.4), fill=(255, 200, 0))

    t = 9
    if mode == "tile":
        for x in range(1, W, t):
            for y in range(1, H, t):
                pic(x, y, x + t - 1, y + t - 1)
    elif mode == "stretch":
        pic(1, 1, W - 1, H - 1)
    elif mode == "fill":
        pic(1, -6, W - 1, H + 6)
    elif mode == "fit":
        d.rectangle((1, 1, W - 2, H - 2), fill=(200, 200, 200))
        pic(W // 2 - 12, 1, W // 2 + 12, H - 1)
    elif mode == "center":
        pic(W // 2 - 6, H // 2 - 6, W // 2 + 6, H // 2 + 6)
    elif mode == "tile-x":
        for x in range(1, W, t):
            pic(x, 1, x + t - 1, 1 + t)
    elif mode == "tile-y":
        for y in range(1, H, t):
            pic(1, y, 1 + t, y + t - 1)
    d.rectangle((0, 0, W - 1, H - 1), outline=(0, 0, 0))
    return img


@functools.lru_cache(maxsize=None)
def layer_icon(name):
    """16x16 icons for the Layers panel: eye / eye_off / lock / unlock."""
    img = Image.new("RGBA", (16, 16), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    if name in ("eye", "eye_off"):
        col = (0, 0, 0) if name == "eye" else (150, 150, 150)
        d.ellipse((1, 4, 14, 11), outline=col, fill=(255, 255, 255) if name == "eye" else None)
        if name == "eye":
            d.ellipse((5, 5, 10, 10), fill=(0, 0, 128))
        else:
            d.line((2, 13, 13, 2), fill=(200, 0, 0), width=2)
    else:
        col = (0, 0, 0) if name == "lock" else (170, 170, 170)
        d.rectangle((3, 7, 12, 14), fill=(255, 200, 0) if name == "lock" else None, outline=col)
        if name == "lock":
            d.arc((4, 1, 11, 11), 180, 360, fill=col, width=2)
        else:
            d.arc((7, 1, 14, 11), 180, 360, fill=col, width=2)
    return img


ALIGN_TOOLS = [
    ("left", "Left edges", "Line up the left edges"),
    ("hcenter", "Centres", "Line up the middles, side to side"),
    ("right", "Right edges", "Line up the right edges"),
    ("top", "Tops", "Line up the top edges"),
    ("vmiddle", "Middles", "Line up the middles, top to bottom"),
    ("bottom", "Bottoms", "Line up the bottom edges"),
    ("dist_h", "Space across", "Equal gaps from left to right (3 or more items)"),
    ("dist_v", "Space down", "Equal gaps from top to bottom (3 or more items)"),
    ("center_page", "Page centre", "Centre on the page, side to side"),
    ("same_w", "Same width", "Make them as wide as the first one you picked"),
    ("same_h", "Same height", "Make them as tall as the first one you picked"),
    ("same_size", "Same size", "Make them the same size as the first one you picked"),
]


def align_icon(kind):
    """20x20 toolbar picture for an alignment tool."""
    img = Image.new("RGBA", (20, 20), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    a, b, line = (0, 0, 128), (0, 128, 128), (200, 0, 0)

    def box(x0, y0, x1, y1, c):
        d.rectangle([x0, y0, x1, y1], fill=c, outline=(0, 0, 0))
    if kind in ("left", "hcenter", "right"):
        if kind == "left":
            box(3, 3, 13, 8, a), box(3, 11, 17, 16, b)
            d.line([(2, 0), (2, 19)], fill=line, width=1)
        elif kind == "hcenter":
            box(5, 3, 15, 8, a), box(2, 11, 18, 16, b)
            d.line([(10, 0), (10, 19)], fill=line, width=1)
        else:
            box(7, 3, 17, 8, a), box(3, 11, 17, 16, b)
            d.line([(18, 0), (18, 19)], fill=line, width=1)
    elif kind in ("top", "vmiddle", "bottom"):
        if kind == "top":
            box(3, 3, 8, 13, a), box(11, 3, 16, 17, b)
            d.line([(0, 2), (19, 2)], fill=line)
        elif kind == "vmiddle":
            box(3, 5, 8, 15, a), box(11, 2, 16, 18, b)
            d.line([(0, 10), (19, 10)], fill=line)
        else:
            box(3, 7, 8, 17, a), box(11, 3, 16, 17, b)
            d.line([(0, 18), (19, 18)], fill=line)
    elif kind == "dist_h":
        for x in (1, 8, 15):
            box(x, 5, x + 3, 14, a)
        d.line([(5, 18), (7, 18)], fill=line), d.line([(12, 18), (14, 18)], fill=line)
    elif kind == "dist_v":
        for y in (1, 8, 15):
            box(5, y, 14, y + 3, a)
        d.line([(18, 5), (18, 7)], fill=line), d.line([(18, 12), (18, 14)], fill=line)
    elif kind == "center_page":
        d.rectangle([0, 1, 19, 18], outline=(80, 80, 80), fill=(255, 255, 255))
        box(6, 6, 13, 13, a)
        d.line([(10, 2), (10, 4)], fill=line), d.line([(10, 15), (10, 17)], fill=line)
    elif kind in ("same_w", "same_h", "same_size"):
        if kind == "same_w":
            box(3, 2, 16, 7, a), box(3, 11, 16, 17, b)
        elif kind == "same_h":
            box(2, 3, 7, 16, a), box(11, 3, 17, 16, b)
        else:
            box(2, 2, 8, 8, a), box(11, 11, 17, 17, b)
            d.line([(9, 9), (10, 10)], fill=line)
    return img


def layout_icon(kind, frames=False):
    """36x26 picture of a page layout (or, with frames=True, of a framed site)."""
    W, H = 36, 26
    img = Image.new("RGB", (W, H), (255, 255, 255))
    d = ImageDraw.Draw(img)
    side, band = (0, 0, 128), (0, 128, 128)
    lines = (150, 150, 150)

    def text_lines(x0, y0, x1, y1):
        for y in range(y0 + 2, y1 - 1, 3):
            d.line([(x0 + 2, y), (x1 - 3, y)], fill=lines)
    if frames:
        if kind == "left":
            d.rectangle([0, 0, 10, H - 1], fill=(192, 192, 192))
            for y in (3, 8, 13):
                d.rectangle([2, y, 8, y + 3], fill=side)
            d.line([(11, 0), (11, H)], fill=(0, 0, 0))
            d.line([(12, 0), (12, H)], fill=(255, 255, 255))
            text_lines(13, 1, W, H - 1)
        elif kind == "top":
            d.rectangle([0, 0, W - 1, 7], fill=(192, 192, 192))
            for x in (3, 13, 23):
                d.rectangle([x, 2, x + 8, 5], fill=side)
            d.line([(0, 8), (W, 8)], fill=(0, 0, 0))
            d.line([(0, 9), (W, 9)], fill=(255, 255, 255))
            text_lines(0, 10, W, H - 1)
        else:
            text_lines(0, 1, W, H - 1)
    else:
        if kind in ("top", "top-left"):
            d.rectangle([0, 0, W - 1, 6], fill=band)
        if kind in ("left", "top-left"):
            d.rectangle([0, 7 if kind == "top-left" else 0, 9, H - 1], fill=side)
            text_lines(11, 8 if kind == "top-left" else 1, W, H - 1)
        elif kind == "right":
            d.rectangle([W - 10, 0, W - 1, H - 1], fill=side)
            text_lines(0, 1, W - 10, H - 1)
        elif kind == "top":
            text_lines(0, 8, W, H - 1)
        else:
            text_lines(0, 1, W, H - 1)
    d.rectangle([0, 0, W - 1, H - 1], outline=(0, 0, 0))
    return img
