# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Libre Life
"""Project data model: element types, their editable properties, themes."""
import copy
import datetime
import re
import uuid

from . import art

FONTS = ["(theme default)", "Comic Sans MS", "Times New Roman", "Arial", "Arial Black", "Courier New",
         "Impact", "Verdana", "Georgia", "Trebuchet MS"]

# CSS fallback stacks for the exported HTML
FONT_STACKS = {
    "Comic Sans MS": "'Comic Sans MS', 'Comic Neue', 'Chalkboard SE', cursive",
    "Times New Roman": "'Times New Roman', Times, 'Liberation Serif', serif",
    "Arial": "Arial, Helvetica, 'Liberation Sans', sans-serif",
    "Arial Black": "'Arial Black', Gadget, sans-serif",
    "Courier New": "'Courier New', Courier, 'Liberation Mono', monospace",
    "Impact": "Impact, Haettenschweiler, 'Arial Narrow Bold', sans-serif",
    "Verdana": "Verdana, Geneva, sans-serif",
    "Georgia": "Georgia, serif",
    "Trebuchet MS": "'Trebuchet MS', Helvetica, sans-serif",
}

PAGE_EFFECTS = ["none", "sparkle trail", "falling snow", "sparkles + snow", "falling stars"]

THEMES = {
    "Outer Space": dict(bg_pattern="stars", bg_color="#000000", text_color="#ffffff", link_color="#00ffff",
                        vlink_color="#ff66ff", heading_color="#ffff00", font="Arial"),
    "Cosmic Nebula": dict(bg_pattern="nebula", bg_color="#100020", text_color="#e0e0ff", link_color="#66ffcc",
                          vlink_color="#ff99ff", heading_color="#ff66ff", font="Verdana"),
    "Cloud Nine": dict(bg_pattern="clouds", bg_color="#66aaff", text_color="#000080", link_color="#ff0000",
                       vlink_color="#800080", heading_color="#ffffff", font="Comic Sans MS"),
    "Sweetheart": dict(bg_pattern="hearts", bg_color="#ffd2e8", text_color="#800040", link_color="#cc0066",
                       vlink_color="#660066", heading_color="#ff0080", font="Comic Sans MS"),
    "Purple Party": dict(bg_pattern="checker", bg_color="#ff99ff", text_color="#000000", link_color="#0000ff",
                         vlink_color="#660099", heading_color="#ffff00", font="Comic Sans MS"),
    "L33t Hacker": dict(bg_pattern="matrix", bg_color="#000000", text_color="#00ff00", link_color="#00ff00",
                        vlink_color="#00aa00", heading_color="#00ff00", font="Courier New"),
    "Neon Grid": dict(bg_pattern="synthgrid", bg_color="#180030", text_color="#ff99ff", link_color="#00ffff",
                      vlink_color="#ff66ff", heading_color="#00ffff", font="Trebuchet MS"),
    "Stone Temple": dict(bg_pattern="stone", bg_color="#808080", text_color="#ffffcc", link_color="#ffcc00",
                         vlink_color="#ff9966", heading_color="#ffffff", font="Georgia"),
    "Under the Sea": dict(bg_pattern="water", bg_color="#003080", text_color="#ffffff", link_color="#ffff00",
                          vlink_color="#ffcc99", heading_color="#66ffff", font="Verdana"),
    "Inferno": dict(bg_pattern="lava", bg_color="#400000", text_color="#ffff66", link_color="#ffffff",
                    vlink_color="#ffcc00", heading_color="#ffcc00", font="Impact"),
    "Homework Helper": dict(bg_pattern="notebook", bg_color="#fffffa", text_color="#000000",
                            link_color="#0000ee", vlink_color="#551a8b", heading_color="#cc0000",
                            font="Comic Sans MS"),
    "Sunset Strip": dict(bg_pattern="sunset", bg_color="#200040", text_color="#ffffff", link_color="#ffff00",
                         vlink_color="#ffcc66", heading_color="#ffff99", font="Arial Black"),
    "Rainbow Dreams": dict(bg_pattern="rainbow", bg_color="#ffffcc", text_color="#330066", link_color="#0000ff",
                          vlink_color="#990099", heading_color="#ff00cc", font="Comic Sans MS"),
    "Flower Power": dict(bg_pattern="flowers", bg_color="#b4f08c", text_color="#003300", link_color="#cc0066",
                         vlink_color="#663399", heading_color="#ff3399", font="Comic Sans MS"),
    "Groovy Tie-Dye": dict(bg_pattern="tiedye", bg_color="#ff00ff", text_color="#000000",
                           link_color="#0000ff", vlink_color="#660066", heading_color="#ffffff",
                           font="Impact"),
    "Merry Christmas": dict(bg_pattern="xmas", bg_color="#004620", text_color="#ffffff", link_color="#ffd700",
                            vlink_color="#ffb0b0", heading_color="#ff3030", font="Georgia",
                            effect="falling snow"),
    "Spooky Halloween": dict(bg_pattern="halloween", bg_color="#2d0c46", text_color="#ffb347",
                             link_color="#7cff4f", vlink_color="#c77dff", heading_color="#ff7518",
                             font="Trebuchet MS"),
    "Classic Grey": dict(bg_pattern="none", bg_color="#c0c0c0", text_color="#000000", link_color="#0000ee",
                         vlink_color="#551a8b", heading_color="#000080", font="Times New Roman"),
}

MARQUEE_DIRS = ["left", "right", "bounce"]
ALIGNS = ["left", "center", "right"]
HEADING_EFFECTS = ["none", "shadow", "outline", "glow", "rainbow", "3D"]
LINK_STYLES = ["text", "button", "3D button", "neon"]
COUNTER_MODES = ["live", "fixed number"]
COUNTER_SERVICE = "https://abacus.jasoncameron.dev"
COUNTER_NAMESPACE = "webmaker98"
WINDOW_DEFAULT_TEXT = ("Welcome to my little window on the web! You can drag me around by my title bar, "
                       "and close me with the X.")
TABLE_BORDERS = ["3D", "thin", "none"]
DATE_STYLES = ["December 3, 2026", "3 December 2026", "Dec 3, 2026", "2026-12-03", "12/03/2026", "03/12/2026"]
POST_COUNTS = ["all", "newest 3", "newest 5", "newest 10"]
MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October",
          "November", "December"]
GALLERY_FRAMES = ["3D", "sunken", "solid", "none"]
COUNTDOWN_SHOWS = ["days", "days + time"]
BOX_BORDERS = ["outset", "inset", "ridge", "groove", "solid", "dashed", "dotted", "double", "none"]

# --------------------------------------------------------------- schema
# (key, kind, label, options)
TEXT_STYLE = [
    ("font", "font", "Font", None),
    ("size", "int", "Size (px)", (6, 200)),
    ("color", "color", "Colour", "theme"),
    ("bold", "bool", "Bold", None),
    ("italic", "bool", "Italic", None),
]

ELEMENTS = {
    "heading": dict(
        label="Heading", size=(600, 64), hint="Big title text",
        props=dict(text="Welcome to my Homepage!", font="", size=36, color="", bold=True, italic=False,
                   align="center", effect="shadow"),
        schema=[("text", "text", "Text", None)] + TEXT_STYLE + [
            ("align", "choice", "Align", ALIGNS), ("effect", "choice", "Effect", HEADING_EFFECTS)]),
    "text": dict(
        label="Text", size=(420, 120), hint="Paragraph of text",
        props=dict(text="Hi! Thanks for stopping by my little corner of the World Wide Web. "
                        "Have a look around and come back soon!", font="", size=16, color="", bold=False,
                   italic=False, align="left", bg="", rich=[]),
        schema=[("text", "multiline", "Text", None)] + TEXT_STYLE + [
            ("align", "choice", "Align", ALIGNS), ("bg", "color", "Background", "none")]),
    "image": dict(
        label="Picture", size=(200, 150), hint="Your own image file (double-click to choose)",
        props=dict(src="", alt="", link="", border=0, crop=[0, 0, 1, 1], rotate=0, flip_h=False, flip_v=False,
                   filter="none", frame="none", frame_size=10, frame_color="#c0c0c0"),
        schema=[("src", "image", "Image file", None), ("edit", "picedit", "Edit", None),
                ("filter", "filter", "Filter", None), ("frame", "frame", "Frame", None),
                ("frame_size", "int", "Frame size", (2, 60)), ("frame_color", "color", "Frame colour", None),
                ("alt", "text", "Alt text", None), ("link", "link", "Links to", None),
                ("border", "int", "Link border", (0, 20))]),
    "clipart": dict(
        label="Clip Art", size=(64, 64), hint="Animated GIF clip art",
        props=dict(art="star", link=""),
        schema=[("art", "clipart", "Clip art", None), ("link", "link", "Links to", None)]),
    "link": dict(
        label="Link / Button", size=(180, 36), hint="Clickable link to a page or website",
        props=dict(text="Click here!", target="", style="button", font="", size=16, color="", bold=True,
                   italic=False),
        schema=[("text", "text", "Text", None), ("target", "link", "Links to", None),
                ("style", "choice", "Style", LINK_STYLES)] + TEXT_STYLE),
    "marquee": dict(
        label="Marquee", size=(600, 32), hint="Scrolling text",
        props=dict(text="*** Welcome to my totally awesome web site!!! ***", direction="left", speed=6,
                   font="", size=20, color="", bold=True, italic=False, bg=""),
        schema=[("text", "text", "Text", None), ("direction", "choice", "Direction", MARQUEE_DIRS),
                ("speed", "int", "Speed", (1, 20))] + TEXT_STYLE + [("bg", "color", "Background", "none")]),
    "blink": dict(
        label="Blink", size=(160, 44), hint="Blinking text",
        props=dict(text="NEW!", font="Impact", size=28, color="#ff0000", bold=True, italic=False,
                   align="center"),
        schema=[("text", "text", "Text", None)] + TEXT_STYLE + [("align", "choice", "Align", ALIGNS)]),
    "hr": dict(
        label="Divider", size=(600, 12), hint="Horizontal rule / divider line",
        props=dict(style="rainbow", color="#ff00ff"),
        schema=[("style", "choice", "Style", art.HR_STYLES), ("color", "color", "Colour", None)]),
    "construction": dict(
        label="Construction", size=(420, 56), hint="Animated UNDER CONSTRUCTION banner",
        props=dict(text="UNDER CONSTRUCTION"),
        schema=[("text", "text", "Text", None)]),
    "counter": dict(
        label="Hit Counter", size=(330, 36),
        hint="Visitor counter. 'live' counts real visits to your published page using the free "
             "Abacus counter service (visitors need to be online). 'fixed number' just shows the number.",
        props=dict(label="You are visitor #", mode="live", number=0, count_once=False, digits=6,
                   style="green", font="", size=14, color="", bold=True, italic=False),
        schema=[("label", "text", "Label", None), ("mode", "choice", "Counts", COUNTER_MODES),
                ("number", "int", "Start at", (0, 99999999)),
                ("count_once", "bool", "Each visitor once", None),
                ("digits", "int", "Digits", (1, 10)), ("style", "choice", "Style", list(art.COUNTER_STYLES))]
        + TEXT_STYLE),
    "navbar": dict(
        label="Nav Bar", size=(600, 40), hint="Links to all your pages, made automatically",
        props=dict(orientation="horizontal", style="3D button", font="", size=14, color="", bold=True,
                   italic=False),
        schema=[("orientation", "choice", "Layout", ["horizontal", "vertical"]),
                ("style", "choice", "Style", LINK_STYLES)] + TEXT_STYLE),
    "badge": dict(
        label="88x31 Badge", size=(88, 31), hint="Tiny retro web button",
        props=dict(preset="webmaker", link=""),
        schema=[("preset", "badge", "Badge", None), ("link", "link", "Links to", None)]),
    "email": dict(
        label="E-mail Me", size=(200, 48), hint="Animated mail link",
        props=dict(address="me@example.com", text="E-mail me!", font="", size=16, color="", bold=True,
                   italic=False),
        schema=[("address", "text", "E-mail address", None), ("text", "text", "Text", None)] + TEXT_STYLE),
    "music": dict(
        label="Music", size=(300, 40), hint="Background music player (MIDI/MP3/OGG)",
        props=dict(src="", autoplay=True, loop=True),
        schema=[("src", "audio", "Music file", None), ("autoplay", "bool", "Auto-play", None),
                ("loop", "bool", "Loop", None)]),
    "box": dict(
        label="Box / Panel", size=(300, 200), hint="Coloured panel to put things on",
        props=dict(bg="#c0c0c0", border="outset", border_width=4, border_color="#c0c0c0", text="",
                   font="", size=14, color="#000000", bold=False, italic=False, rich=[]),
        schema=[("bg", "color", "Background", "none"), ("border", "choice", "Border", BOX_BORDERS),
                ("border_width", "int", "Border width", (0, 30)), ("border_color", "color", "Border colour", None),
                ("text", "multiline", "Text", None)] + TEXT_STYLE),
    "wordart": dict(
        label="WordArt", size=(520, 120), hint="Big bendy headline text with fancy colours",
        props=dict(text="My Awesome Page!", shape="arch", fill="rainbow", wa_font="Chunky", color1="#ff00ff",
                   color2="#00ffff", outline=2, outline_color="#000000", depth="3D", link=""),
        schema=[("text", "text", "Text", None), ("shape", "wa_shape", "Shape", None),
                ("fill", "wa_fill", "Colours", None), ("color1", "color", "Top colour", None),
                ("color2", "color", "Bottom colour", None), ("wa_font", "choice", "Letters",
                                                             ["Chunky", "Bold", "Plain", "Typewriter"]),
                ("outline", "int", "Outline", (0, 8)), ("outline_color", "color", "Outline colour", None),
                ("depth", "choice", "Depth", ["3D", "shadow", "none"]), ("link", "link", "Links to", None)]),
    "window": dict(
        label="Window", size=(360, 220), hint="A Windows 95-style window to put text in",
        props=dict(title="My Window", text=WINDOW_DEFAULT_TEXT, rich=[], body_bg="#ffffff", title_color="#000080",
                   buttons=True, draggable=True, font="", size=14, color="#000000", bold=False, italic=False),
        schema=[("title", "text", "Title", None), ("text", "multiline", "Text", None),
                ("body_bg", "color", "Inside colour", None), ("title_color", "color", "Title bar", None),
                ("buttons", "bool", "_ □ X buttons", None), ("draggable", "bool", "Drag & close on web", None)]
        + TEXT_STYLE),
    "table": dict(
        label="Table", size=(440, 150), hint="Rows and columns, like a mini spreadsheet",
        props=dict(cells=[["#", "Favourite thing", "Why"], ["1", "Dial-up modems", "That sound!"],
                          ["2", "Floppy disks", "1.44 MB of pure power"], ["3", "GeoCities", "Free web pages!"]],
                   header=True, border="3D", border_width=3, border_color="#c0c0c0", bg="#ffffff",
                   header_bg="#000080", header_color="#ffffff", stripe="#e0e8ff", align="left", font="", size=14,
                   color="#000000", bold=False, italic=False),
        schema=[("cells", "cells", "Cells", None), ("header", "bool", "Header row", None),
                ("border", "choice", "Border", TABLE_BORDERS), ("border_width", "int", "Border width", (1, 12)),
                ("border_color", "color", "Border colour", None), ("bg", "color", "Cell colour", "none"),
                ("stripe", "color", "Every 2nd row", "none"), ("header_bg", "color", "Header colour", None),
                ("header_color", "color", "Header text", None), ("align", "choice", "Align", ALIGNS)]
        + TEXT_STYLE),
    "list": dict(
        label="List", size=(320, 130), hint="A list with animated bullets",
        props=dict(items="My favourite links\nPictures of my cat\nMy MIDI collection\nSign my guestbook!",
                   bullet="star", spacing=6, font="", size=16, color="", bold=False, italic=False),
        schema=[("items", "lines", "Items", None), ("bullet", "bullet", "Bullet", None),
                ("spacing", "int", "Gap between", (0, 60))] + TEXT_STYLE),
    "countdown": dict(
        label="Countdown", size=(440, 44), hint="Counts down the days to a date, every day by itself",
        props=dict(date="", before="Only", after="days until Christmas!", done="Merry Christmas!!!",
                   show="days", style="text", font="", size=22, color="", bold=True, italic=False,
                   align="center"),
        schema=[("date", "date", "Count to", None), ("before", "text", "Words before", None),
                ("after", "text", "Words after", None), ("done", "text", "On the day", None),
                ("show", "choice", "Show", COUNTDOWN_SHOWS),
                ("style", "choice", "Number style", ["text"] + list(art.COUNTER_STYLES)),
                ("align", "choice", "Align", ALIGNS)] + TEXT_STYLE),
    "gallery": dict(
        label="Gallery", size=(440, 180), hint="Thumbnails that open the full picture (double-click to add)",
        props=dict(pictures=[], columns=3, gap=10, frame="3D", frame_color="#c0c0c0", bg=""),
        schema=[("pictures", "pictures", "Pictures", None), ("columns", "int", "Columns", (1, 8)),
                ("gap", "int", "Gap", (0, 40)), ("frame", "choice", "Frame", GALLERY_FRAMES),
                ("frame_color", "color", "Frame colour", None), ("bg", "color", "Background", "none")]),
    "bloglist": dict(
        label="Blog Posts", size=(440, 200), hint="Lists your blog posts, newest first. It updates by itself "
                                                   "whenever you add a post",
        props=dict(blog="", count="all", show_date=True, date_style=DATE_STYLES[0], excerpt=True,
                   bullet="arrow", spacing=12, font="", size=18, color="", bold=True, italic=False),
        schema=[("blog", "blogpick", "Blog", None), ("count", "choice", "Show", POST_COUNTS),
                ("show_date", "bool", "Show dates", None), ("date_style", "choice", "Date style", DATE_STYLES),
                ("excerpt", "bool", "First words", None), ("bullet", "bullet", "Bullet", None),
                ("spacing", "int", "Gap between", (0, 60))] + TEXT_STYLE),
    "webring": dict(
        label="Webring", size=(420, 84), hint="Webring navigation widget",
        props=dict(name="Cool Cats", prev="http://", next="http://", home="http://", bg="#000080",
                   color="#ffffff"),
        schema=[("name", "text", "Webring name", None), ("prev", "text", "Previous URL", None),
                ("next", "text", "Next URL", None), ("home", "text", "Ring home URL", None),
                ("bg", "color", "Background", None), ("color", "color", "Text colour", None)]),
}

TOOLBOX_ORDER = ["heading", "wordart", "text", "list", "image", "gallery", "clipart", "link", "marquee", "blink",
                 "hr", "construction", "counter", "countdown", "navbar", "badge", "email", "music", "box",
                 "window", "table", "bloglist", "webring"]

GEOMETRY_SCHEMA = [("x", "int", "X", (-2000, 5000)), ("y", "int", "Y", (-2000, 20000)),
                   ("w", "int", "Width", (4, 5000)), ("h", "int", "Height", (4, 20000))]

# How the page background picture is laid out: (key, button label, CSS)
BG_MODES = [
    ("tile", "Tile", "background-repeat:repeat;"),
    ("stretch", "Stretch", "background-repeat:no-repeat;background-size:100% 100%;"),
    ("fill", "Fill", "background-repeat:no-repeat;background-size:cover;background-position:center center;"),
    ("fit", "Fit", "background-repeat:no-repeat;background-size:contain;background-position:center center;"),
    ("center", "Center", "background-repeat:no-repeat;background-position:center center;"),
    ("tile-x", "Tile across", "background-repeat:repeat-x;background-position:left top;"),
    ("tile-y", "Tile down", "background-repeat:repeat-y;background-position:left top;"),
]
BG_MODE_HINTS = {
    "tile": "Repeat the picture to cover the page (classic 90s wallpaper)",
    "stretch": "Stretch one copy over the whole page (may squash the picture)",
    "fill": "Cover the whole page, keeping the picture's shape (edges may be cut off)",
    "fit": "Show the whole picture as big as it fits; the background colour fills the rest",
    "center": "One copy in the middle of the page",
    "tile-x": "Repeat in a row along the top of the page",
    "tile-y": "Repeat in a column down the left side (great for sidebar strips)",
}

# Table layouts: coloured columns/bands behind the page, written as an HTML <table>
# (key, label, tip)
PAGE_LAYOUTS = [
    ("none", "None", "One big page"),
    ("left", "Left side", "A sidebar down the left, for your menu"),
    ("right", "Right side", "A sidebar down the right"),
    ("top", "Banner", "A band across the top, for your title"),
    ("top-left", "Both", "A banner across the top and a sidebar down the left"),
]
SIDE_EDGES = ["ridge", "raised", "sunken", "solid", "none"]

# HTML frames: the menu stays put in its own frame while pages change in the other one
# (key, label, tip)
FRAME_MODES = [
    ("off", "No frames", "Every page stands on its own"),
    ("left", "Menu left", "A Menu frame down the left of every page"),
    ("top", "Menu top", "A Menu frame across the top of every page"),
]

PAGE_SCHEMA = [
    ("title", "text", "Page title", None),
    ("width", "choice", "Page width", ["640", "800", "1024"]),
    ("height", "pageheight", "Page length", (200, 20000)),
    ("theme", "theme", "Theme", None),
    ("bg_pattern", "background", "Background", None),
    ("bg_image", "image", "Own picture", None),
    ("bg_mode", "bgmode", "Layout", None),
    ("bg_fixed", "bool", "Fixed background", None),
    ("bg_color", "color", "Back colour", None),
    ("text_color", "color", "Text colour", None),
    ("heading_color", "color", "Heading colour", None),
    ("link_color", "color", "Link colour", None),
    ("vlink_color", "color", "Visited link", None),
    ("font", "font", "Font", None),
    ("effect", "choice", "Mouse effect", PAGE_EFFECTS),
    ("layout", "pagelayout", "Page layout", None),
    ("side_size", "int", "Sidebar width", (40, 500)),
    ("top_size", "int", "Banner height", (30, 500)),
    ("side_color", "color", "Sidebar colour", None),
    ("side_pattern", "sidepattern", "Sidebar pattern", None),
    ("side_edge", "choice", "Sidebar edge", SIDE_EDGES),
    ("frames", "frames", "Site frames", None),
]

# Extra settings at the top of a blog post's Page Settings
POST_SCHEMA = [
    ("title", "text", "Post title", None),
    ("date", "postdate", "Post date", None),
    ("blog", "blogpick", "In blog", None),
] + [row for row in PAGE_SCHEMA if row[0] != "title"]
BLOG_SCHEMA = [("title", "text", "Blog title", None), ("posts", "blogposts", "Posts", None)] + [
    row for row in PAGE_SCHEMA if row[0] != "title"]

# Settings that only make sense for the Menu page of a framed site
MENU_PAGE_SCHEMA = [
    ("title", "text", "Page title", None),
    ("frames", "frames", "Site frames", None),
    ("menu_size", "menusize", "Menu size", None),
] + [row for row in PAGE_SCHEMA if row[0] not in ("title", "width", "frames", "layout", "side_size",
                                                   "top_size", "side_color", "side_pattern", "side_edge")]


def rich_runs(el):
    """Formatted text as [[text, {b, i, u, link}], ...]; falls back to the plain text."""
    rich = el.get("rich")
    if rich and "".join(r[0] for r in rich) == el.get("text", ""):
        return rich
    return [[el.get("text", ""), {}]]


def uid():
    return uuid.uuid4().hex[:10]


def new_element(kind, x=0, y=0):
    spec = ELEMENTS[kind]
    w, h = spec["size"]
    el = dict(id=uid(), type=kind, x=int(x), y=int(y), w=w, h=h)
    el.update(copy.deepcopy(spec["props"]))
    if kind == "clipart":
        el["w"], el["h"] = art.CLIPART[el["art"]][1]
    if kind == "countdown":
        el["date"] = next_christmas()
    return renew(el)


GALLERY_FRAME_WIDTH = {"3D": 3, "sunken": 3, "solid": 2, "none": 0}


def gallery_layout(el):
    """Thumbnail cells: (cell_w, cell_h, [(x, y)...], total height) in element pixels."""
    cols = max(1, int(el.get("columns", 3)))
    gap = max(0, int(el.get("gap", 10)))
    cw = max(12, (int(el["w"]) - gap * (cols + 1)) // cols)
    ch = max(9, cw * 3 // 4)
    n = len(el.get("pictures") or [])
    pos = [(gap + (i % cols) * (cw + gap), gap + (i // cols) * (ch + gap)) for i in range(n)]
    rows = max(1, -(-n // cols))
    return cw, ch, pos, gap + rows * (ch + gap)


def table_rows(el):
    """The table's cells as a tidy rectangle of strings."""
    cells = el.get("cells") or [[""]]
    cols = max(1, max(len(r) for r in cells))
    return [[str(c) for c in r] + [""] * (cols - len(r)) for r in cells]


def list_items(el):
    return [line for line in (el.get("items") or "").split("\n") if line.strip()]


def next_christmas(today=None):
    today = today or datetime.date.today()
    xmas = datetime.date(today.year, 12, 25)
    return (xmas if xmas >= today else datetime.date(today.year + 1, 12, 25)).isoformat()


def days_until(date_text, today=None):
    """Whole days from today to the date (YYYY-MM-DD), or None if it isn't a date."""
    try:
        target = datetime.date.fromisoformat(date_text.strip())
    except (AttributeError, ValueError):
        return None
    return (target - (today or datetime.date.today())).days


def countdown_words(el, n):
    """('Only', '22', 'days until Christmas!') - or the 'on the day' words when it's over."""
    if n is None:
        return "", "?", "(pick a date)"
    if n <= 0:
        return "", "", el.get("done", "")
    after = el.get("after", "")
    if n == 1 and after.startswith("days"):
        after = "day" + after[4:]
    return el.get("before", ""), str(n), after


def countdown_after_time(el):
    """The words after a 'days + time' countdown ('days until X' -> 'until X')."""
    return re.sub(r"^days?\b\s*", "", el.get("after", ""))


def renew(el):
    """Give an element (e.g. a copy) its own id, and its own live-counter key."""
    el["id"] = uid()
    if el.get("type") == "counter":
        el["counter_key"] = "wm-" + uuid.uuid4().hex[:24]
    return el


def new_page(title="Home", theme="Outer Space"):
    page = dict(id=uid(), title=title, theme=theme, bg_image="", bg_mode="tile", bg_fixed=False, effect="none",
                width="800", height=900, layout="none", side_size=180, top_size=110, side_color="#000080",
                side_pattern="none", side_edge="ridge", elements=[])
    page.update(THEMES[theme])
    return page


def apply_theme(page, theme):
    # a theme that brought its own mouse effect (like Christmas snow) takes it away again
    old = THEMES.get(page.get("theme"), {})
    if old.get("effect") and page.get("effect") == old["effect"] and "effect" not in THEMES[theme]:
        page["effect"] = "none"
    page["theme"] = theme
    page.update(THEMES[theme])
    page["bg_image"] = ""
    page["bg_mode"] = "tile"  # theme patterns are tiles


def new_project(sample=True):
    home = new_page("Home")
    proj = dict(format="webmaker98", version=1, frames="off", frame_border=True, pages=[home])
    if not sample:
        return proj
    home["effect"] = "sparkle trail"

    def add(kind, x, y, **kw):
        el = new_element(kind, x, y)
        el.update(kw)
        home["elements"].append(el)
        return el

    add("heading", 100, 24, text="~*~ Welcome to My Homepage ~*~", effect="rainbow")
    add("marquee", 100, 96)
    add("clipart", 40, 24, art="globe", w=64, h=64)
    add("clipart", 696, 24, art="globe", w=64, h=64)
    add("construction", 190, 150)
    add("text", 60, 230, w=460, h=150,
        text="Hello and welcome, fellow netizen! This page was made with WebMaker 98 -- "
             "no HTML coding needed. Drag things from the Toolbox on the left onto the page, "
             "click them to change their settings on the right, then press Export to make "
             "your web site!")
    add("clipart", 560, 236, art="computer", w=128, h=128)
    add("blink", 560, 380, text="NEW!", w=128)
    add("hr", 100, 440)
    add("navbar", 100, 470)
    add("counter", 235, 540)
    add("email", 300, 600)
    today = datetime.date.today()
    add("text", 200, 680, w=400, h=30, size=12, align="center",
        text=f"Last updated: {today.strftime('%B')} {today.day}, {today.year}")
    for i, preset in enumerate(["webmaker", "800x600", "y2k", "linux"]):
        add("badge", 212 + i * 96, 720, preset=preset)
    home["height"] = 800
    return proj


def ensure_defaults(proj):
    """Fill in any missing keys after loading an older or hand-edited project."""
    proj.setdefault("frames", "off")
    proj.setdefault("frame_border", True)
    blog_ids = {p["id"] for p in proj.get("pages", []) if p.get("role") == "blog"}
    for page in proj.get("pages", []):
        if page.get("blog") and page["blog"] not in blog_ids:
            page.pop("blog")  # its blog is gone: it's an ordinary page now
        base = new_page(page.get("title", "Page"), page.get("theme", "Outer Space")
                        if page.get("theme") in THEMES else "Outer Space")
        for k, v in base.items():
            page.setdefault(k, v)
        page["width"] = str(page["width"])
        # drop element types this version no longer has (e.g. the old guestbook)
        page["elements"] = [el for el in page["elements"] if el.get("type") in ELEMENTS]
        for el in page["elements"]:
            spec = ELEMENTS[el["type"]]
            for k, v in spec["props"].items():
                el.setdefault(k, copy.deepcopy(v))
            el.setdefault("id", uid())
            if el["type"] == "counter" and not el.get("counter_key"):
                el["counter_key"] = "wm-" + uuid.uuid4().hex[:24]
    return proj


def slug(text):
    s = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")
    return s or "page"


EDGE_WIDTH = {"ridge": 4, "raised": 3, "sunken": 3, "solid": 2, "none": 0}


def layout_boxes(page):
    """The coloured areas of a table layout: [(name, x0, y0, x1, y1)] in page pixels."""
    W, H = int(page["width"]), int(page["height"])
    lay = page.get("layout", "none")
    s = max(10, min(W - 10, int(page.get("side_size", 180))))
    t = max(10, min(H - 10, int(page.get("top_size", 110))))
    boxes = []
    if lay in ("top", "top-left"):
        boxes.append(("top", 0, 0, W, t))
    if lay == "left":
        boxes.append(("side", 0, 0, s, H))
    elif lay == "top-left":
        boxes.append(("side", 0, t, s, H))
    elif lay == "right":
        boxes.append(("side", W - s, 0, W, H))
    return boxes


def menu_page(proj):
    return next((p for p in proj["pages"] if p.get("role") == "menu"), None)


def frames_on(proj):
    return proj.get("frames", "off") != "off" and menu_page(proj) is not None


def content_pages(proj):
    """Pages that Nav Bars list (everything except the Menu frame and blog posts)."""
    return [p for p in proj["pages"] if p.get("role") != "menu" and not p.get("blog")]


# ---- blogs: a page with role "blog", and posts (pages with "blog" = the blog's id and a "date")
def blogs(proj):
    return [p for p in proj["pages"] if p.get("role") == "blog"]


def find_page(proj, pid):
    return next((p for p in proj["pages"] if p["id"] == pid), None)


def blog_of(proj, page):
    """The blog a page belongs to (itself if it is one), or None."""
    if page.get("role") == "blog":
        return page
    return find_page(proj, page.get("blog")) if page.get("blog") else None


def post_date(page):
    try:
        return datetime.date.fromisoformat(str(page.get("date", "")).strip())
    except ValueError:
        return None


def posts(proj, blog):
    """A blog's posts, newest first (posts on the same day: the one lower in the page list first)."""
    mine = [(i, p) for i, p in enumerate(proj["pages"]) if p.get("blog") == blog["id"]]
    mine.sort(key=lambda ip: (post_date(ip[1]) or datetime.date.min, ip[0]), reverse=True)
    return [p for _, p in mine]


def format_date(d, style=None):
    if d is None:
        return "(no date)"
    style = style or DATE_STYLES[0]
    i = DATE_STYLES.index(style) if style in DATE_STYLES else 0
    m = MONTHS[d.month - 1]
    return [f"{m} {d.day}, {d.year}", f"{d.day} {m} {d.year}", f"{m[:3]} {d.day}, {d.year}", d.isoformat(),
            f"{d.month:02d}/{d.day:02d}/{d.year}", f"{d.day:02d}/{d.month:02d}/{d.year}"][i]


def post_excerpt(page, words=24):
    """The first few words of a post's writing."""
    for el in page["elements"]:
        if el.get("type") in ("text", "box", "window") and not el.get("post_role") and el.get("text", "").strip():
            ws = el["text"].split()
            return " ".join(ws[:words]) + (" ..." if len(ws) > words else "")
    return ""


def blog_entries(proj, el):
    """What a Blog Posts element lists: [(post page, title, date text, excerpt)]."""
    blog = find_page(proj, el.get("blog")) if el.get("blog") else None
    if blog is None or blog.get("role") != "blog":
        all_blogs = blogs(proj)
        blog = all_blogs[0] if all_blogs else None
    if blog is None:
        return None
    ps = posts(proj, blog)
    n = {"newest 3": 3, "newest 5": 5, "newest 10": 10}.get(el.get("count"))
    if n:
        ps = ps[:n]
    return [(p, p["title"], format_date(post_date(p), el.get("date_style")) if el.get("show_date", True) else "",
             post_excerpt(p) if el.get("excerpt", True) else "") for p in ps]


def page_filenames(proj):
    """With frames on, index.html is the frameset, the home page is home.html and the
    menu is menu.html."""
    framed = frames_on(proj)
    names, used = {}, {"index.html"} | ({"menu.html", "home.html"} if framed else set())
    first = next((p["id"] for p in content_pages(proj)), None)
    for page in proj["pages"]:
        if page.get("role") == "menu":
            name = "menu.html" if framed else None
        elif page["id"] == first:
            name = "home.html" if framed else "index.html"
        else:
            name = None
        if not name:
            base = slug(page["title"])
            blog = find_page(proj, page["blog"]) if page.get("blog") else None
            if blog:
                base = slug(blog["title"]) + "-" + base
            if base == "index":
                base = "index-page"
            name, n = base + ".html", 2
            while name in used:
                name = f"{base}-{n}.html"
                n += 1
        used.add(name)
        names[page["id"]] = name
    return names
