# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Libre Life
"""WebMaker 98 - the drag-and-drop editor window."""
import copy
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import queue
import weakref
import threading
import tkinter as tk
import webbrowser
from tkinter import colorchooser, filedialog, messagebox, simpledialog, ttk
from tkinter import font as tkfont

from PIL import Image, ImageOps, ImageSequence, ImageTk

from . import art, export, imagefx, model, online, spell, wordart

APP = "WebMaker 98"
EXT = ".wm98"
GRAY, DARK, DARKER, WHITE, NAVY = "#c0c0c0", "#808080", "#404040", "#ffffff", "#000080"
PAD = 40          # gap around the page on the canvas
GRID = 8
HANDLE = 7
UI_FONT = ("DejaVu Sans", 9)
UI_BOLD = ("DejaVu Sans", 9, "bold")
CONFIG_DIR = os.path.join(os.path.expanduser("~"), ".config", "webmaker98")
CACHE_DIR = os.path.join(os.path.expanduser("~"), ".cache", "webmaker98")

TK_FONT_FALLBACK = {
    "Comic Sans MS": ["Comic Sans MS", "Comic Neue", "Comic Relief", "Purisa", "DejaVu Sans"],
    "Times New Roman": ["Times New Roman", "Liberation Serif", "DejaVu Serif", "Times"],
    "Arial": ["Arial", "Liberation Sans", "DejaVu Sans", "Helvetica"],
    "Arial Black": ["Arial Black", "Liberation Sans", "DejaVu Sans"],
    "Courier New": ["Courier New", "Liberation Mono", "DejaVu Sans Mono", "Courier"],
    "Impact": ["Impact", "Anton", "DejaVu Sans Condensed", "DejaVu Sans"],
    "Verdana": ["Verdana", "DejaVu Sans", "Liberation Sans"],
    "Georgia": ["Georgia", "DejaVu Serif", "Liberation Serif"],
    "Trebuchet MS": ["Trebuchet MS", "DejaVu Sans", "Liberation Sans"],
}
ZOOMS = [0.25, 0.33, 0.5, 0.67, 0.75, 1.0, 1.25, 1.5, 2.0, 3.0, 4.0]
IMAGE_EXTS = (".png", ".gif", ".jpg", ".jpeg", ".bmp", ".webp")
RAINBOW = ["#ff0000", "#ff8000", "#ffff00", "#00ff00", "#00ffff", "#0080ff", "#8000ff", "#ff00ff"]


# ===================================================================== dialogs
def _zenity(args):
    if not shutil.which("zenity"):
        return False, None
    try:
        r = subprocess.run(["zenity"] + args, capture_output=True, text=True)
    except OSError:
        return False, None
    return True, (r.stdout.strip() or None) if r.returncode == 0 else None


def ask_open(parent, title, label, patterns, initialdir=None):
    args = ["--file-selection", f"--title={title}", f"--file-filter={label} | {' '.join(patterns)}",
            "--file-filter=All files | *"]
    if initialdir:
        args.append(f"--filename={initialdir.rstrip('/')}/")
    ok, res = _zenity(args)
    if ok:
        return res
    return filedialog.askopenfilename(parent=parent, title=title, initialdir=initialdir,
                                      filetypes=[(label, " ".join(patterns)), ("All files", "*")]) or None


def ask_open_many(parent, title, label, patterns, initialdir=None):
    args = ["--file-selection", "--multiple", "--separator=\n", f"--title={title}",
            f"--file-filter={label} | {' '.join(patterns)}", "--file-filter=All files | *"]
    if initialdir:
        args.append(f"--filename={initialdir.rstrip('/')}/")
    ok, res = _zenity(args)
    if ok:
        return [p for p in (res or "").split("\n") if p]
    return list(filedialog.askopenfilenames(parent=parent, title=title, initialdir=initialdir,
                                            filetypes=[(label, " ".join(patterns)), ("All files", "*")]) or [])


def ask_save(parent, title, default_name, ext, initialdir=None):
    start = os.path.join(initialdir or os.path.expanduser("~"), default_name)
    ok, res = _zenity(["--file-selection", "--save", "--confirm-overwrite", f"--title={title}",
                       f"--filename={start}", f"--file-filter=WebMaker projects | *{ext}"])
    if not ok:
        res = filedialog.asksaveasfilename(parent=parent, title=title, initialdir=initialdir,
                                           initialfile=default_name, defaultextension=ext,
                                           filetypes=[("WebMaker projects", "*" + ext)]) or None
    if res and not res.endswith(ext):
        res += ext
    return res


def ask_dir(parent, title, initialdir=None):
    args = ["--file-selection", "--directory", f"--title={title}"]
    if initialdir:
        args.append(f"--filename={initialdir.rstrip('/')}/")
    ok, res = _zenity(args)
    if ok:
        return res
    return filedialog.askdirectory(parent=parent, title=title, initialdir=initialdir) or None


# ===================================================================== widgets
class Tooltip:
    def __init__(self, widget, text):
        self.widget, self.text, self.tip, self.job = widget, text, None, None
        widget.bind("<Enter>", self._schedule, add="+")
        widget.bind("<Leave>", self.hide, add="+")
        widget.bind("<ButtonPress>", self.hide, add="+")

    def _schedule(self, _e=None):
        self.job = self.widget.after(650, self.show)

    def show(self):
        if self.tip:
            return
        x = self.widget.winfo_rootx() + 20
        y = self.widget.winfo_rooty() + self.widget.winfo_height() + 2
        self.tip = tk.Toplevel(self.widget)
        self.tip.overrideredirect(True)
        self.tip.geometry(f"+{x}+{y}")
        tk.Label(self.tip, text=self.text, bg="#ffffe1", relief="solid", bd=1, font=UI_FONT,
                 padx=4, pady=2).pack()

    def hide(self, _e=None):
        if self.job:
            self.widget.after_cancel(self.job)
            self.job = None
        if self.tip:
            self.tip.destroy()
            self.tip = None


class ScrollFrame(tk.Frame):
    """A vertically scrolling frame (mouse wheel works while hovered)."""

    def __init__(self, master, width=None):
        super().__init__(master, bg=GRAY)
        self.canvas = tk.Canvas(self, bg=GRAY, highlightthickness=0, width=width or 10)
        self.vsb = tk.Scrollbar(self, orient="vertical", command=self.canvas.yview)
        self.inner = tk.Frame(self.canvas, bg=GRAY)
        self._win = self.canvas.create_window(0, 0, window=self.inner, anchor="nw")
        self.canvas.configure(yscrollcommand=self.vsb.set)
        self.vsb.pack(side="right", fill="y")
        self.canvas.pack(side="left", fill="both", expand=True)
        self.inner.bind("<Configure>", lambda e: self.canvas.configure(scrollregion=self.canvas.bbox("all")))
        self.canvas.bind("<Configure>", lambda e: self.canvas.itemconfigure(self._win, width=e.width))
        self.bind("<Enter>", self._on_enter)
        self.bind("<Leave>", self._on_leave)

    def _on_enter(self, _e):
        self.bind_all("<Button-4>", lambda e: self._scroll(-2))
        self.bind_all("<Button-5>", lambda e: self._scroll(2))
        self.bind_all("<MouseWheel>", lambda e: self._scroll(-1 if e.delta > 0 else 1))

    def _on_leave(self, _e):
        w = self.winfo_containing(*self.winfo_pointerxy())
        if w is not None and str(w).startswith(str(self)):
            return
        self.unbind_all("<Button-4>")
        self.unbind_all("<Button-5>")
        self.unbind_all("<MouseWheel>")

    def _scroll(self, n):
        if self.inner.winfo_height() > self.canvas.winfo_height():
            self.canvas.yview_scroll(n, "units")

    def top(self):
        self.canvas.yview_moveto(0)


def title_bar(parent, text):
    f = tk.Frame(parent, bg=NAVY)
    tk.Label(f, text=" " + text, bg=NAVY, fg=WHITE, font=UI_BOLD, anchor="w").pack(side="left", fill="x",
                                                                                     expand=True, pady=1)
    return f


def bevel_button(parent, text, command, image=None, width=None, tip=None):
    b = tk.Button(parent, text=text, command=command, image=image, compound="left" if image else None,
                  bg=GRAY, activebackground="#d4d0c8", relief="raised", bd=2, font=UI_FONT, padx=6, pady=1,
                  highlightthickness=0)
    if width:
        b.configure(width=width)
    if tip:
        Tooltip(b, tip)
    return b


class SpellCheck:
    """Underlines misspelt words in a Text box in red; right-click one for suggestions."""

    def __init__(self, app, text, on_change=None):
        self.app, self.t, self.on_change = app, text, on_change
        self.job = None
        try:
            text.tag_configure("misspelt", underline=True, underlinefg="#ff0000")
        except tk.TclError:  # older Tk: no underline colour
            text.tag_configure("misspelt", underline=True, foreground="#d00000")
        text.bind("<KeyRelease>", self.schedule, add="+")
        text.bind("<FocusOut>", lambda e: self.schedule(delay=10), add="+")
        text.bind("<<Paste>>", lambda e: self.schedule(delay=50), add="+")
        text.bind("<Button-3>", self.menu, add="+")
        app._spell_boxes.add(self)
        self.schedule(delay=30)

    def schedule(self, _e=None, delay=400):
        try:
            if self.job:
                self.t.after_cancel(self.job)
            self.job = self.t.after(delay, self.check)
        except tk.TclError:
            pass

    def check(self):
        self.job = None
        try:
            if not self.t.winfo_exists():
                return
        except tk.TclError:
            return
        self.t.tag_remove("misspelt", "1.0", "end")
        sp = self.app.speller()
        if not sp:
            return
        text = self.t.get("1.0", "end-1c")
        found = list(spell.words_in(text))
        bad = sp.misspelled([w for w, _, _ in found])
        if not bad:
            return
        typing = self.t.focus_get() is self.t
        cur = len(self.t.get("1.0", "insert"))
        for w, a, b in found:
            if w in bad and not (typing and b == cur):  # leave the word being typed alone
                self.t.tag_add("misspelt", f"1.0+{a}c", f"1.0+{b}c")

    def menu(self, e):
        t = self.t
        idx = t.index(f"@{e.x},{e.y}")
        kw = dict(tearoff=0, bg=GRAY, activebackground=NAVY, activeforeground=WHITE)
        m = tk.Menu(t, **kw)
        sp = self.app.speller()
        rng = t.tag_prevrange("misspelt", idx + "+1c") if sp else None
        if rng and t.compare(rng[0], "<=", idx) and t.compare(idx, "<", rng[1]):
            a, b = rng
            word = t.get(a, b)
            sugg = sp.suggest(word)
            for sg in sugg:
                m.add_command(label=sg, font=UI_BOLD, command=lambda sg=sg: self.replace(a, b, sg))
            if not sugg:
                m.add_command(label="(no suggestions)", state="disabled")
            m.add_separator()
            m.add_command(label=f'Add "{word}" to Dictionary', command=lambda: self._learn(sp.add, word))
            m.add_command(label="Ignore This Word", command=lambda: self._learn(sp.ignore, word))
            m.add_separator()
        else:
            t.mark_set("insert", idx)
        m.add_command(label="Cut", command=lambda: t.event_generate("<<Cut>>"))
        m.add_command(label="Copy", command=lambda: t.event_generate("<<Copy>>"))
        m.add_command(label="Paste", command=lambda: t.event_generate("<<Paste>>"))
        m.add_separator()
        m.add_checkbutton(label="Check Spelling", variable=self.app.spell_on, command=self.app.toggle_spell)
        m.tk_popup(e.x_root, e.y_root)
        return "break"

    def replace(self, a, b, word):
        t = self.t
        tags = tuple(tg for tg in t.tag_names(a) if tg not in ("misspelt", "sel"))
        t.edit_separator()
        t.delete(a, b)
        t.insert(a, word, tags)
        t.edit_separator()
        if self.on_change:
            self.on_change()
        self.schedule(delay=10)

    def _learn(self, fn, word):
        fn(word)
        self.app.recheck_spelling()


class RichBox:
    """A text box with B / I / U / Link buttons that edits an element's formatted text."""

    def __init__(self, app, parent, target, big=False):
        self.app, self.target, self.big = app, target, big
        self.on_edit = None
        self.bar = bar = tk.Frame(parent, bg=GRAY)
        bar.pack(fill="x", pady=(0, 2))
        base = ("DejaVu Sans", 12 if big else 10)
        t = self.t = tk.Text(parent, height=20 if big else 7, width=70 if big else 24, wrap="word", bg=WHITE,
                             relief="sunken", bd=2, undo=True, font=base, exportselection=False,
                             padx=8 if big else 1, pady=6 if big else 1, spacing2=2 if big else 0)
        t.tag_configure("u", underline=True)
        t.tag_configure("f_b", font=base + ("bold",))
        t.tag_configure("f_i", font=base + ("italic",))
        t.tag_configure("f_bi", font=base + ("bold", "italic"))
        t.tag_configure("sel", background=NAVY, foreground=WHITE)
        t.tag_raise("sel")
        if big:
            sb = tk.Scrollbar(parent, orient="vertical", command=t.yview)
            t.configure(yscrollcommand=sb.set)
            sb.pack(side="right", fill="y")
            t.pack(fill="both", expand=True)
        else:
            t.pack(fill="x")
        self.load()

        for txt, fnt, cmd, tip in [("B", ("DejaVu Serif", 10, "bold"), lambda: self.toggle("b"), "Bold (Ctrl+B)"),
                                   ("I", ("DejaVu Serif", 10, "italic"), lambda: self.toggle("i"),
                                    "Italic (Ctrl+I)"),
                                   ("U", ("DejaVu Serif", 10, "underline"), lambda: self.toggle("u"),
                                    "Underline (Ctrl+U)"),
                                   ("Link...", UI_FONT, self.link, "Make the highlighted words a link (Ctrl+K)"),
                                   ("Plain", UI_FONT, self.plain, "Remove formatting from the highlighted words")]:
            b = bevel_button(bar, txt, cmd, tip=tip)
            b.configure(font=fnt, padx=4 if len(txt) == 1 else 6)
            b.pack(side="left", padx=1)
        if big:
            tk.Frame(bar, width=2, bd=1, relief="sunken", height=20).pack(side="left", padx=6)
            for txt, cmd, tip in [("Undo", lambda: self._undo("edit_undo"), "Undo typing (Ctrl+Z)"),
                                  ("Redo", lambda: self._undo("edit_redo"), "Redo typing (Ctrl+Y)")]:
                bevel_button(bar, txt, cmd, tip=tip).pack(side="left", padx=1)
            t.bind("<Control-z>", lambda e: self._undo("edit_undo"))
            t.bind("<Control-y>", lambda e: self._undo("edit_redo"))
            t.bind("<Control-Z>", lambda e: self._undo("edit_redo"))
        t.bind("<Control-b>", lambda e: self.toggle("b"))
        t.bind("<Control-i>", lambda e: self.toggle("i"))
        t.bind("<Control-u>", lambda e: self.toggle("u"))
        t.bind("<Control-k>", lambda e: self.link())
        t.bind("<KeyRelease>", lambda e: self.changed() if e.keysym not in (
            "Shift_L", "Shift_R", "Control_L", "Control_R", "Left", "Right", "Up", "Down", "Home", "End",
            "Prior", "Next") else None)
        t.bind("<<Paste>>", lambda e: app.after_idle(self.changed))
        t.bind("<<Cut>>", lambda e: app.after_idle(self.changed))
        self.spell = SpellCheck(app, t, on_change=self.changed)
        app._rich_boxes.add(self)

    def alive(self):
        try:
            return bool(self.t.winfo_exists())
        except tk.TclError:
            return False

    def _undo(self, how):
        try:
            getattr(self.t, how)()
        except tk.TclError:
            pass
        self.changed()
        return "break"

    def _link_tag(self, target_url):
        name = "L:" + target_url.replace(" ", "%20")
        self.t.tag_configure(name, foreground="#0000ee", underline=True)
        return name

    def load(self):
        """(Re)fill the box from the element, keeping the cursor and scroll position."""
        t = self.t
        ins, top = t.index("insert"), t.yview()[0]
        t.delete("1.0", "end")
        for text, st in model.rich_runs(self.target):
            tags = [k for k in ("b", "i", "u") if st.get(k)]
            if st.get("link"):
                tags.append(self._link_tag(st["link"]))
            t.insert("end", text, tuple(tags))
        t.edit_reset()
        t.mark_set("insert", ins)
        t.yview_moveto(top)
        self.refresh()
        if getattr(self, "spell", None):
            self.spell.schedule(delay=30)
        if self.on_edit:
            self.on_edit()

    def runs(self):
        active, out = [], []
        for kind, value, _idx in self.t.dump("1.0", "end-1c", tag=True, text=True):
            if kind == "tagon":
                active.append(value)
            elif kind == "tagoff" and value in active:
                active.remove(value)
            elif kind == "text":
                st = {k: 1 for k in ("b", "i", "u") if k in active}
                for tg in active:
                    if tg.startswith("L:"):
                        st["link"] = tg[2:]
                if out and out[-1][1] == st:
                    out[-1][0] += value
                else:
                    out.append([value, st])
        return out

    def refresh(self):
        t = self.t
        for tg in ("f_b", "f_i", "f_bi"):
            t.tag_remove(tg, "1.0", "end")
        pos = 0
        for text, st in self.runs():
            n = len(text)
            if st.get("b") or st.get("i"):
                tg = "f_" + ("b" if st.get("b") else "") + ("i" if st.get("i") else "")
                t.tag_add(tg, f"1.0+{pos}c", f"1.0+{pos + n}c")
            pos += n

    def changed(self):
        self.refresh()
        self.commit()
        if self.on_edit:
            self.on_edit()

    def commit(self):
        app, target = self.app, self.target
        if app._loading:
            return
        plain = self.t.get("1.0", "end-1c")
        r = self.runs()
        rich = r if any(st for _, st in r) else []
        if target.get("text") == plain and (target.get("rich") or []) == rich:
            return
        app.push_undo((id(target), "rich"))
        target["text"] = plain
        target["rich"] = rich
        app.mark_dirty()
        app.redraw_element(target)
        app._update_layer_name(target)
        app.rich_changed(target, self)

    def selection(self):
        r = self.t.tag_ranges("sel")
        if not r:
            self.app.hint("First highlight some words in the text box, then press B, I, U or Link.")
            return None
        return self.t.index(r[0]), self.t.index(r[1])

    def toggle(self, tag):
        sel = self.selection()
        if not sel:
            return "break"
        s, e = sel
        t = self.t
        n = len(t.get(s, e))
        has = all(tag in t.tag_names(f"{s}+{i}c") for i in range(n))
        (t.tag_remove if has else t.tag_add)(tag, s, e)
        self.changed()
        return "break"

    def link(self):
        sel = self.selection()
        if not sel:
            return "break"
        s, e = sel
        t = self.t
        current = ""
        for tg in t.tag_names(s):
            if tg.startswith("L:"):
                current = tg[2:]
        res = self.app._ask_link(current, parent=t.winfo_toplevel())
        if res is None:
            return "break"
        for tg in t.tag_names():
            if tg.startswith("L:"):
                t.tag_remove(tg, s, e)
        if res:
            t.tag_add(self._link_tag(res), s, e)
        self.changed()
        return "break"

    def plain(self):
        sel = self.selection()
        if not sel:
            return
        for tg in self.t.tag_names():
            if tg in ("b", "i", "u") or tg.startswith("L:"):
                self.t.tag_remove(tg, *sel)
        self.changed()


class CropDialog(tk.Toplevel):
    """Drag a box over the picture to choose the part to keep."""
    VIEW = (520, 390)

    def __init__(self, app, el):
        super().__init__(app, bg=GRAY)
        self.app, self.el = app, el
        self.title("Crop Picture")
        self.transient(app)
        self.resizable(False, False)
        frames, _ = imagefx.load(el["src"])
        pic = frames[0]
        self.sw, self.sh = pic.size
        k = min(self.VIEW[0] / self.sw, self.VIEW[1] / self.sh, 4)
        self.dw, self.dh = max(1, int(self.sw * k)), max(1, int(self.sh * k))
        shown = Image.new("RGBA", (self.dw, self.dh), (192, 192, 192, 255))
        shown.alpha_composite(pic.resize((self.dw, self.dh), Image.LANCZOS))
        self.photo = ImageTk.PhotoImage(shown)
        self.dim = ImageTk.PhotoImage(Image.blend(shown.convert("RGB"), Image.new("RGB", shown.size), .55))
        tk.Label(self, text="Drag the box or its corners to choose the part of the picture to keep. "
                            "Drag outside the box to draw a new one.", bg=GRAY, wraplength=self.dw + 20,
                 justify="left").pack(padx=10, pady=(8, 4), anchor="w")
        m = 10
        self.m = m
        self.c = tk.Canvas(self, width=self.dw + 2 * m, height=self.dh + 2 * m, bg="#808080",
                           highlightthickness=0)
        self.c.pack(padx=10)
        self.c.create_image(m, m, image=self.dim, anchor="nw")
        x0, y0, x1, y1 = el.get("crop") or [0, 0, 1, 1]
        self.box = [x0 * self.dw, y0 * self.dh, x1 * self.dw, y1 * self.dh]
        self.size_lbl = tk.Label(self, bg=GRAY, anchor="w")
        self.size_lbl.pack(fill="x", padx=10, pady=(4, 0))
        self.aspect = tk.StringVar(value="Free")
        bar = tk.Frame(self, bg=GRAY)
        bar.pack(fill="x", padx=10, pady=8)
        tk.Label(bar, text="Shape:", bg=GRAY).pack(side="left")
        cb = ttk.Combobox(bar, textvariable=self.aspect, values=["Free", "Square", "4:3", "3:4", "16:9", "88x31"],
                          state="readonly", width=7)
        cb.pack(side="left", padx=(2, 8))
        cb.bind("<<ComboboxSelected>>", lambda e: self._apply_aspect())
        bevel_button(bar, "Whole picture", self._whole).pack(side="left")
        bevel_button(bar, "Cancel", self.destroy, width=8).pack(side="right")
        bevel_button(bar, "OK", self._ok, width=8).pack(side="right", padx=4)
        self.c.bind("<ButtonPress-1>", self._press)
        self.c.bind("<B1-Motion>", self._drag)
        self.c.bind("<Motion>", self._hover)
        self.bind("<Return>", lambda e: self._ok())
        self.bind("<Escape>", lambda e: self.destroy())
        self._act = None
        self._draw()
        self.update_idletasks()
        self.geometry(f"+{app.winfo_rootx() + 120}+{app.winfo_rooty() + 80}")
        self.grab_set()
        self.focus_set()

    def _ratio(self):
        return {"Square": 1, "4:3": 4 / 3, "3:4": 3 / 4, "16:9": 16 / 9, "88x31": 88 / 31}.get(self.aspect.get())

    def _apply_aspect(self):
        r = self._ratio()
        if not r:
            return
        x0, y0, x1, y1 = self.box
        r_disp = r * self.dh / self.dw * self.sw / self.sh  # ratio in screen pixels
        w, h = x1 - x0, y1 - y0
        if w / max(1, h) > r_disp:
            w = h * r_disp
        else:
            h = w / r_disp
        cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
        self.box = self._clamp([cx - w / 2, cy - h / 2, cx + w / 2, cy + h / 2], move=True)
        self._draw()

    def _whole(self):
        self.aspect.set("Free")
        self.box = [0, 0, self.dw, self.dh]
        self._draw()

    def _clamp(self, b, move=False):
        x0, y0, x1, y1 = b
        if move:  # keep the size, slide back inside
            w, h = min(x1 - x0, self.dw), min(y1 - y0, self.dh)
            x0, y0 = max(0, min(x0, self.dw - w)), max(0, min(y0, self.dh - h))
            return [x0, y0, x0 + w, y0 + h]
        return [max(0, min(x0, self.dw)), max(0, min(y0, self.dh)), max(0, min(x1, self.dw)),
                max(0, min(y1, self.dh))]

    def _draw(self):
        c, m = self.c, self.m
        c.delete("box")
        x0, y0, x1, y1 = [int(round(v)) for v in self.box]
        if x1 - x0 >= 1 and y1 - y0 >= 1:
            # the kept part shows bright; the rest stays dimmed
            c.create_image(m, m, image=self.photo, anchor="nw", tags="box")
            self._clip(x0, y0, x1, y1)
        c.create_rectangle(m + x0, m + y0, m + x1, m + y1, outline="#ffffff", tags="box")
        c.create_rectangle(m + x0, m + y0, m + x1, m + y1, outline="#000000", dash=(4, 4), tags="box")
        for hx, hy in [(x0, y0), (x1, y0), (x0, y1), (x1, y1)]:
            c.create_rectangle(m + hx - 4, m + hy - 4, m + hx + 4, m + hy + 4, fill=NAVY, outline=WHITE, tags="box")
        sx, sy = self.sw / self.dw, self.sh / self.dh
        self.size_lbl.configure(text=f"Keeping {round((x1 - x0) * sx)} x {round((y1 - y0) * sy)} pixels "
                                     f"of {self.sw} x {self.sh}")

    def _clip(self, x0, y0, x1, y1):
        # Tk can't clip an image item, so show the bright picture only inside the box by
        # covering the outside with the dimmed copy again (four strips).
        c, m = self.c, self.m
        for (a, b, cc, d) in [(0, 0, self.dw, y0), (0, y1, self.dw, self.dh), (0, y0, x0, y1), (x1, y0, self.dw, y1)]:
            if cc - a >= 1 and d - b >= 1:
                ph = self._dim_part(a, b, cc, d)
                c.create_image(m + a, m + b, image=ph, anchor="nw", tags="box")

    def _dim_part(self, a, b, cc, d):
        if not hasattr(self, "_dim_pil"):
            self._dim_pil = ImageTk.getimage(self.dim).convert("RGB")
            self._parts = []
        if len(self._parts) > 8:
            self._parts = self._parts[-4:]
        ph = ImageTk.PhotoImage(self._dim_pil.crop((int(a), int(b), int(cc), int(d))))
        self._parts.append(ph)
        return ph

    def _where(self, e):
        x, y = e.x - self.m, e.y - self.m
        x0, y0, x1, y1 = self.box
        for name, (hx, hy) in {"nw": (x0, y0), "ne": (x1, y0), "sw": (x0, y1), "se": (x1, y1)}.items():
            if abs(x - hx) <= 7 and abs(y - hy) <= 7:
                return name
        if x0 < x < x1 and y0 < y < y1:
            return "move"
        return "new"

    def _hover(self, e):
        w = self._where(e)
        self.c.configure(cursor={"nw": "top_left_corner", "ne": "top_right_corner", "sw": "bottom_left_corner",
                                 "se": "bottom_right_corner", "move": "fleur"}.get(w, "crosshair"))

    def _press(self, e):
        x, y = e.x - self.m, e.y - self.m
        self._act = (self._where(e), x, y, list(self.box))

    def _drag(self, e):
        if not self._act:
            return
        mode, sx, sy, b = self._act
        x, y = max(0, min(self.dw, e.x - self.m)), max(0, min(self.dh, e.y - self.m))
        if mode == "move":
            dx, dy = x - sx, y - sy
            self.box = self._clamp([b[0] + dx, b[1] + dy, b[2] + dx, b[3] + dy], move=True)
        else:
            if mode == "new":
                ax, ay = sx, sy
            else:  # the opposite corner stays put
                ax = b[2] if "w" in mode else b[0]
                ay = b[3] if "n" in mode else b[1]
            r = self._ratio()
            if r:
                r_disp = r * self.dh / self.dw * self.sw / self.sh
                w, h = abs(x - ax), abs(y - ay)
                if w / max(1, h) > r_disp:
                    w = h * r_disp
                else:
                    h = w / r_disp
                x = ax + (w if x >= ax else -w)
                y = ay + (h if y >= ay else -h)
            self.box = self._clamp([min(ax, x), min(ay, y), max(ax, x), max(ay, y)])
        self._draw()

    def _ok(self):
        x0, y0, x1, y1 = self.box
        if x1 - x0 < 2 or y1 - y0 < 2:
            self.app.bell()
            return
        crop = [round(x0 / self.dw, 4), round(y0 / self.dh, 4), round(x1 / self.dw, 4), round(y1 / self.dh, 4)]
        if crop[2] > .999 and crop[3] > .999 and crop[0] < .001 and crop[1] < .001:
            crop = [0, 0, 1, 1]
        el, app = self.el, self.app
        self.destroy()
        if crop == list(el.get("crop") or [0, 0, 1, 1]):
            return
        app.push_undo()
        el["crop"] = crop
        app._keep_shape(el)
        app._grow_page(el)
        app.mark_dirty()
        app.redraw()
        app.after_idle(app.show_props)
        app.hint("Cropped. (Ctrl+Z to undo, or Crop... > Whole picture)")


# ===================================================================== app
class App(tk.Tk):
    def __init__(self, path=None):
        super().__init__(className="WebMaker98")
        self.title(APP)
        self.geometry("1440x880")
        self.minsize(1000, 600)
        self.configure(bg=GRAY)
        self.option_add("*Font", UI_FONT)
        self.option_add("*Background", GRAY)
        self.option_add("*selectBackground", NAVY)
        self.option_add("*selectForeground", WHITE)
        self._style()

        self.project = model.new_project()
        self.page_idx = 0
        self.selected = None
        self.path = None
        self.dirty = False
        self.undo_stack, self.redo_stack = [], []
        self._undo_key, self._undo_time = None, 0
        self.clipboard = None
        self.snap = tk.BooleanVar(value=True)
        self.show_grid = tk.BooleanVar(value=False)
        self._photos = {}        # cache: key -> PhotoImage / list of PhotoImage
        self._keep = []          # references for the current canvas drawing
        self._fonts = {}
        self._anims = {}         # element id -> callable(t_ms)
        self._drag = None        # toolbox drag state
        self._act = None         # canvas move/resize state
        self._loading = False
        self._t0 = time.time()
        self.recent_dir = os.path.expanduser("~")
        self.spell_on = tk.BooleanVar(value=True)
        self._speller = None
        self._spell_boxes = weakref.WeakSet()
        self._rich_boxes = weakref.WeakSet()
        self._popouts = {}       # element id -> (pop-out window, RichBox)
        self._load_settings()
        self._families = set(tkfont.families(self))
        self._gallery = None
        self.zoom = 1.0
        self._layer_rows = []
        self._layer_drag = None
        self._thumb_jobs = queue.Queue()
        self._thumb_done = queue.Queue()
        for _ in range(2):
            threading.Thread(target=self._thumb_worker, daemon=True).start()
        self._select_all_bindings()

        icon = ImageTk.PhotoImage(art.clipart("globe")[0][0])
        self.iconphoto(True, icon)
        self._keep_icon = icon

        self._build_menu()
        self._build_toolbar()
        self._build_body()
        self._build_status()
        self._bind_keys()

        if path:
            self.open_path(path)
        self.refresh_all()
        self.after(60, self._animate)
        self.protocol("WM_DELETE_WINDOW", self.quit_app)

    # ------------------------------------------------------------ setup
    def _style(self):
        st = ttk.Style(self)
        st.theme_use("clam")
        st.configure(".", background=GRAY, font=UI_FONT)
        st.configure("TCombobox", fieldbackground=WHITE, background=GRAY, arrowcolor="#000000")
        st.map("TCombobox", fieldbackground=[("readonly", WHITE)], selectbackground=[("readonly", WHITE)],
               selectforeground=[("readonly", "#000000")])
        st.configure("TNotebook", background=GRAY, borderwidth=1)
        st.configure("TNotebook.Tab", background="#b0b0b0", padding=(5, 3))
        st.map("TNotebook.Tab", background=[("selected", GRAY)])
        self.option_add("*TCombobox*Listbox.background", WHITE)
        self.option_add("*TCombobox*Listbox.selectBackground", NAVY)

    def _select_all_bindings(self):
        def text_all(e):
            e.widget.tag_add("sel", "1.0", "end-1c")
            e.widget.mark_set("insert", "end-1c")
            e.widget.see("insert")
            return "break"

        def entry_all(e):
            try:
                e.widget.selection_range(0, "end")
                e.widget.icursor("end")
            except tk.TclError:
                pass
            return "break"
        for key in ("<Control-a>", "<Control-A>"):
            self.bind_class("Text", key, text_all)
            for cls in ("Entry", "Spinbox", "TEntry", "TCombobox"):
                self.bind_class(cls, key, entry_all)

    def _load_settings(self):
        self.library = []
        try:
            with open(os.path.join(CONFIG_DIR, "settings.json")) as fh:
                s = json.load(fh)
            self.recent_dir = s.get("recent_dir", self.recent_dir)
            self.snap.set(s.get("snap", True))
            self.spell_on.set(s.get("spell", True))
            self.library = [d for d in s.get("library", []) if isinstance(d, dict) and d.get("path")]
        except (OSError, ValueError):
            pass

    def _save_settings(self):
        try:
            os.makedirs(CONFIG_DIR, exist_ok=True)
            with open(os.path.join(CONFIG_DIR, "settings.json"), "w") as fh:
                json.dump(dict(recent_dir=self.recent_dir, snap=self.snap.get(), library=self.library,
                               spell=self.spell_on.get()), fh, indent=1)
        except OSError:
            pass

    # ------------------------------------------------------------ spelling
    def speller(self):
        """The spell checker, or None when it's switched off or the computer has none."""
        if not self.spell_on.get():
            return None
        if self._speller is None:
            self._speller = spell.Speller(CONFIG_DIR)
        return self._speller if self._speller.available else None

    def toggle_spell(self):
        self._save_settings()
        if self.spell_on.get() and not self.speller():
            messagebox.showinfo(APP, "WebMaker 98 couldn't find a spell checker on this computer.\n\n"
                                     "To get one, install hunspell and a dictionary, for example:\n"
                                     "    sudo apt install hunspell hunspell-en-us", parent=self)
        self.recheck_spelling()

    def recheck_spelling(self):
        for box in list(self._spell_boxes):
            box.schedule(delay=1)

    def _build_menu(self):
        mb = tk.Menu(self, bg=GRAY, relief="flat", activebackground=NAVY, activeforeground=WHITE)
        kw = dict(tearoff=0, bg=GRAY, activebackground=NAVY, activeforeground=WHITE)

        m = tk.Menu(mb, **kw)
        m.add_command(label="New Site", accelerator="Ctrl+N", command=self.new_site)
        m.add_command(label="New Site from Example", command=lambda: self.new_site(sample=True))
        m.add_command(label="Open...", accelerator="Ctrl+O", command=self.open_site)
        m.add_separator()
        m.add_command(label="Save", accelerator="Ctrl+S", command=self.save)
        m.add_command(label="Save As...", accelerator="Ctrl+Shift+S", command=self.save_as)
        m.add_separator()
        m.add_command(label="Search GifCities for GIFs...", command=lambda: self.open_gallery("gif"))
        m.add_command(label="Texture Station Backgrounds...", command=lambda: self.open_gallery("tex"))
        m.add_separator()
        m.add_command(label="Preview in Browser", accelerator="F5", command=self.preview)
        m.add_command(label="Export Web Site...", accelerator="Ctrl+E", command=self.export)
        m.add_separator()
        m.add_command(label="Exit", accelerator="Ctrl+Q", command=self.quit_app)
        mb.add_cascade(label="File", menu=m, underline=0)

        m = tk.Menu(mb, **kw)
        m.add_command(label="Undo", accelerator="Ctrl+Z", command=self.undo)
        m.add_command(label="Redo", accelerator="Ctrl+Y", command=self.redo)
        m.add_separator()
        m.add_command(label="Cut", accelerator="Ctrl+X", command=self.cut)
        m.add_command(label="Copy", accelerator="Ctrl+C", command=self.copy)
        m.add_command(label="Paste", accelerator="Ctrl+V", command=self.paste)
        m.add_command(label="Duplicate", accelerator="Ctrl+D", command=self.duplicate)
        m.add_command(label="Delete", accelerator="Del", command=self.delete_selected)
        m.add_separator()
        m.add_command(label="Bring to Front", accelerator="PgUp", command=lambda: self.restack("front"))
        m.add_command(label="Send to Back", accelerator="PgDn", command=lambda: self.restack("back"))
        m.add_command(label="Center Horizontally", command=self.center_selected)
        m.add_separator()
        m.add_checkbutton(label="Snap to Grid", variable=self.snap, command=self._save_settings)
        m.add_checkbutton(label="Show Grid", variable=self.show_grid, command=self.redraw)
        m.add_separator()
        m.add_checkbutton(label="Check Spelling as You Type", variable=self.spell_on, command=self.toggle_spell)
        mb.add_cascade(label="Edit", menu=m, underline=0)

        m = tk.Menu(mb, **kw)
        m.add_command(label="Add Page", command=self.add_page)
        m.add_command(label="Add Blog...", command=self.add_blog)
        m.add_command(label="Add Blog Post", command=self.add_post)
        m.add_command(label="Duplicate Page", command=self.duplicate_page)
        m.add_command(label="Rename Page", command=self.rename_page)
        m.add_command(label="Delete Page", command=self.delete_page)
        m.add_separator()
        m.add_command(label="Move Page Up", command=lambda: self.move_page(-1))
        m.add_command(label="Move Page Down", command=lambda: self.move_page(1))
        m.add_separator()
        m.add_command(label="Make Page Longer", command=self.page_longer)
        m.add_command(label="Fit Page Length to Content", command=self.page_fit)
        m.add_separator()
        m.add_command(label="Page Settings", command=self.select_none)
        mb.add_cascade(label="Page", menu=m, underline=0)
        am = self._arrange_menu(mb)
        am.insert_command(0, label="Select All", accelerator="Ctrl+A", command=self.select_all)
        am.insert_separator(1)
        mb.add_cascade(label="Arrange", menu=am, underline=0)

        m = tk.Menu(mb, **kw)
        for name in model.THEMES:
            m.add_command(label=name, command=lambda n=name: self.set_theme(n))
        m.add_separator()
        m.add_command(label="Apply Current Theme to All Pages", command=self.theme_all_pages)
        mb.add_cascade(label="Themes", menu=m, underline=0)

        m = tk.Menu(mb, **kw)
        m.add_command(label="Zoom In", accelerator="Ctrl++", command=lambda: self.zoom_step(1))
        m.add_command(label="Zoom Out", accelerator="Ctrl+-", command=lambda: self.zoom_step(-1))
        m.add_command(label="Actual Size (100%)", accelerator="Ctrl+0", command=lambda: self.set_zoom(1.0))
        m.add_command(label="Fit Page Width", command=self.zoom_fit)
        m.add_separator()
        m.add_checkbutton(label="Show Grid", variable=self.show_grid, command=self.redraw)
        mb.add_cascade(label="View", menu=m, underline=0)

        self.library_menu = tk.Menu(mb, postcommand=self._fill_library_menu, **kw)
        mb.add_cascade(label="Library", menu=self.library_menu, underline=0)

        m = tk.Menu(mb, **kw)
        m.add_command(label="How to Use", accelerator="F1", command=self.show_help)
        m.add_command(label="About WebMaker 98", command=self.show_about)
        mb.add_cascade(label="Help", menu=m, underline=0)
        self.config(menu=mb)

    def _build_toolbar(self):
        tb = tk.Frame(self, bg=GRAY, bd=1, relief="raised")
        tb.pack(side="top", fill="x")
        buttons = [
            ("New", self.new_site, "Start a new web site"),
            ("Open", self.open_site, "Open a saved site"),
            ("Save", self.save, "Save your site"),
            None,
            ("Undo", self.undo, "Undo (Ctrl+Z)"),
            ("Redo", self.redo, "Redo (Ctrl+Y)"),
            None,
            ("Duplicate", self.duplicate, "Copy the selected item (Ctrl+D)"),
            ("Delete", self.delete_selected, "Delete the selected item (Del)"),
            ("To Front", lambda: self.restack("front"), "Bring to front"),
            ("To Back", lambda: self.restack("back"), "Send to back"),
            None,
            ("Find GIFs", lambda: self.open_gallery("gif"), "Search millions of old GeoCities GIFs (GifCities)"),
            ("Textures", lambda: self.open_gallery("tex"), "Classic tiling backgrounds from Texture Station"),
            None,
            ("Preview", self.preview, "See your site in a real web browser (F5)"),
            ("Export Site", self.export, "Save your finished site as web pages you can upload (Ctrl+E)"),
        ]
        for b in buttons:
            if b is None:
                tk.Frame(tb, width=2, bd=1, relief="sunken", height=22).pack(side="left", padx=4, pady=3)
                continue
            bevel_button(tb, b[0], b[1], tip=b[2]).pack(side="left", padx=1, pady=3)
        tk.Checkbutton(tb, text="Snap to grid", variable=self.snap, bg=GRAY, activebackground=GRAY,
                       command=self._save_settings).pack(side="left", padx=(12, 0))
        tk.Checkbutton(tb, text="Show grid", variable=self.show_grid, bg=GRAY, activebackground=GRAY,
                       command=self.redraw).pack(side="left")
        tk.Label(tb, text="Zoom:", bg=GRAY).pack(side="left", padx=(12, 2))
        bevel_button(tb, "-", lambda: self.zoom_step(-1), tip="Zoom out (Ctrl+-, or Ctrl+mouse wheel)").pack(
            side="left")
        self.zoom_label = tk.Label(tb, text="100%", bg=WHITE, relief="sunken", bd=1, width=5, cursor="hand2")
        self.zoom_label.pack(side="left", padx=1)
        self.zoom_label.bind("<Button-1>", lambda e: self.set_zoom(1.0))
        Tooltip(self.zoom_label, "Click for 100%")
        bevel_button(tb, "+", lambda: self.zoom_step(1), tip="Zoom in (Ctrl++, or Ctrl+mouse wheel)").pack(
            side="left")
        tk.Label(tb, text="Theme:", bg=GRAY).pack(side="left", padx=(16, 2))
        self.theme_var = tk.StringVar()
        cb = ttk.Combobox(tb, textvariable=self.theme_var, values=list(model.THEMES), state="readonly",
                          width=18)
        cb.pack(side="left")
        cb.bind("<<ComboboxSelected>>", lambda e: self.set_theme(self.theme_var.get()))

    def _build_body(self):
        body = tk.Frame(self, bg=GRAY)
        body.pack(side="top", fill="both", expand=True)

        # ---- left: toolbox + pages
        left = tk.Frame(body, bg=GRAY, width=250, bd=2, relief="groove")
        left.pack(side="left", fill="y", padx=(3, 0), pady=3)
        left.pack_propagate(False)
        title_bar(left, "Toolbox  -  drag onto your page").pack(fill="x")
        nb = ttk.Notebook(left)
        nb.pack(fill="both", expand=True, pady=(2, 0))
        self._tile_imgs = []
        self._build_toolbox_elements(nb)
        self._build_toolbox_clipart(nb)
        self._build_toolbox_backgrounds(nb)

        pages = tk.Frame(left, bg=GRAY)
        pages.pack(fill="x", side="bottom")
        title_bar(pages, "Pages").pack(fill="x", pady=(4, 0))
        self.page_list = tk.Listbox(pages, height=8, bg=WHITE, relief="sunken", bd=2, activestyle="none",
                                    exportselection=False, highlightthickness=0)
        self.page_list.pack(fill="x", padx=2, pady=2)
        self.page_list.bind("<<ListboxSelect>>", self._on_page_pick)
        self.page_list.bind("<Double-Button-1>", lambda e: self.rename_page())
        row = tk.Frame(pages, bg=GRAY)
        row.pack(fill="x", padx=2, pady=(0, 3))
        for txt, cmd, tip in [("+ Add", self._add_menu, "Add a page, a blog, or a blog post"),
                              ("Rename", self.rename_page, "Rename this page"),
                              ("Delete", self.delete_page, "Delete this page"),
                              ("▲", lambda: self.move_page(-1), "Move up"),
                              ("▼", lambda: self.move_page(1), "Move down")]:
            bevel_button(row, txt, cmd, tip=tip).pack(side="left", padx=1)

        # ---- right: properties
        right = tk.Frame(body, bg=GRAY, width=312, bd=2, relief="groove")
        right.pack(side="right", fill="y", padx=(0, 3), pady=3)
        right.pack_propagate(False)
        self._build_layers(right)
        self.props_title = title_bar(right, "Properties")
        self.props_title.pack(fill="x")
        self.props = ScrollFrame(right)
        self.props.pack(fill="both", expand=True)

        # ---- centre: the page canvas
        mid = tk.Frame(body, bg=GRAY, bd=2, relief="sunken")
        mid.pack(side="left", fill="both", expand=True, padx=3, pady=3)
        self.canvas = tk.Canvas(mid, bg="#008080", highlightthickness=0, xscrollincrement=1,
                                yscrollincrement=1, cursor="arrow")
        vsb = tk.Scrollbar(mid, orient="vertical", command=self.canvas.yview)
        hsb = tk.Scrollbar(mid, orient="horizontal", command=self.canvas.xview)
        self.canvas.configure(yscrollcommand=vsb.set, xscrollcommand=hsb.set)
        vsb.pack(side="right", fill="y")
        hsb.pack(side="bottom", fill="x")
        self.canvas.pack(fill="both", expand=True)
        c = self.canvas
        c.bind("<ButtonPress-1>", self._on_press)
        c.bind("<B1-Motion>", self._on_motion)
        c.bind("<ButtonRelease-1>", self._on_release)
        c.bind("<Double-Button-1>", self._on_double)
        c.bind("<Motion>", self._on_hover)
        c.bind("<ButtonPress-3>", self._on_context)
        c.bind("<Button-4>", lambda e: self._wheel(e, -40))
        c.bind("<Button-5>", lambda e: self._wheel(e, 40))
        c.bind("<Control-Button-4>", lambda e: self.zoom_step(1, e.x, e.y))
        c.bind("<Control-Button-5>", lambda e: self.zoom_step(-1, e.x, e.y))
        c.bind("<Control-MouseWheel>", lambda e: self.zoom_step(1 if e.delta > 0 else -1, e.x, e.y))
        c.bind("<MouseWheel>", lambda e: self._wheel(e, -40 if e.delta > 0 else 40))
        c.bind("<Configure>", self._on_canvas_configure)
        self._last_origin = None

    def _build_status(self):
        sb = tk.Frame(self, bg=GRAY)
        sb.pack(side="bottom", fill="x")
        self.status = tk.Label(sb, text="", bg=GRAY, anchor="w", relief="sunken", bd=1)
        self.status.pack(side="left", fill="x", expand=True, padx=2, pady=2)
        self.coords = tk.Label(sb, text="", bg=GRAY, width=22, relief="sunken", bd=1)
        self.coords.pack(side="right", padx=2, pady=2)
        self.hint("Drag things from the Toolbox onto your page. Click an item to change it.")

    def hint(self, text):
        self.status.configure(text=" " + text)

    # ------------------------------------------------------------ toolbox
    def _tile(self, parent, row, col, pil_img, text, payload, tip):
        photo = ImageTk.PhotoImage(pil_img)
        self._tile_imgs.append(photo)
        t = tk.Label(parent, image=photo, text=text, compound="top", bg=GRAY, relief="raised", bd=2,
                     width=92, height=58, font=("DejaVu Sans", 8), cursor="hand2", wraplength=92)
        t.grid(row=row, column=col, padx=2, pady=2, sticky="nsew")
        t._photo = photo
        t.bind("<ButtonPress-1>", lambda e: self._drag_start(e, payload, t))
        t.bind("<B1-Motion>", self._drag_motion)
        t.bind("<ButtonRelease-1>", self._drag_end)
        t.bind("<Enter>", lambda e: t.configure(bg="#d4d0c8"), add="+")
        t.bind("<Leave>", lambda e: t.configure(bg=GRAY), add="+")
        Tooltip(t, tip)
        return t

    def _build_toolbox_elements(self, nb):
        sf = ScrollFrame(nb)
        nb.add(sf, text="Elements")
        for i, kind in enumerate(model.TOOLBOX_ORDER):
            spec = model.ELEMENTS[kind]
            self._tile(sf.inner, i // 2, i % 2, art.tool_icon(kind), spec["label"], ("element", kind),
                       spec["hint"] + "\n(drag onto the page, or click to add)")
        sf.inner.columnconfigure(0, weight=1)
        sf.inner.columnconfigure(1, weight=1)

    def _build_toolbox_clipart(self, nb):
        self._clip_sf = sf = ScrollFrame(nb)
        nb.add(sf, text="Clip Art")
        self._fill_clipart_tab()

    def _fill_clipart_tab(self):
        sf = self._clip_sf
        for w in sf.inner.winfo_children():
            w.destroy()
        bevel_button(sf.inner, "Search GifCities for more GIFs...", lambda: self.open_gallery("gif")).grid(
            row=0, column=0, columnspan=2, sticky="ew", padx=2, pady=4)
        i = 2
        for name, (label, size) in art.CLIPART.items():
            img = art.clipart(name)[0][0].copy()
            img.thumbnail((40, 32))
            self._tile(sf.inner, i // 2, i % 2, img, label, ("clipart", name), label + " (animated)")
            i += 1
        tk.Label(sf.inner, text="88x31 Badges", bg=NAVY, fg=WHITE, font=UI_BOLD).grid(
            row=i // 2 + 1, column=0, columnspan=2, sticky="ew", pady=(6, 2))
        i = (i // 2 + 2) * 2
        for preset, info in art.BADGES.items():
            self._tile(sf.inner, i // 2, i % 2, art.badge_image(preset), "", ("badge", preset),
                       f"{info[0].title()} {info[1]}")
            i += 1
        self._library_sections(sf, i, "pictures")
        sf.inner.columnconfigure(0, weight=1)
        sf.inner.columnconfigure(1, weight=1)

    def _build_toolbox_backgrounds(self, nb):
        self._bg_sf = sf = ScrollFrame(nb)
        nb.add(sf, text="Backgrounds")
        self._fill_backgrounds_tab()

    def _fill_backgrounds_tab(self):
        sf = self._bg_sf
        for w in sf.inner.winfo_children():
            w.destroy()
        tk.Label(sf.inner, text="Drag a pattern onto the page\n(or click it)", bg=GRAY).grid(
            row=0, column=0, columnspan=2, pady=4)
        bevel_button(sf.inner, "More from Texture Station...", lambda: self.open_gallery("tex")).grid(
            row=1, column=0, columnspan=2, sticky="ew", padx=2, pady=(0, 4))
        i = 4
        for name, label in art.BACKGROUNDS.items():
            tile = art.background(name)
            img = Image.new("RGB", (64, 40), "#ffffff")
            if tile:
                for x in range(0, 64, tile.width):
                    for y in range(0, 40, tile.height):
                        img.paste(tile, (x, y))
            self._tile(sf.inner, i // 2, i % 2, img, label, ("bg", name), "Background: " + label)
            i += 1
        self._library_sections(sf, i, "backgrounds")
        sf.inner.columnconfigure(0, weight=1)
        sf.inner.columnconfigure(1, weight=1)

    # ---- drag from toolbox
    def _drag_start(self, e, payload, widget):
        self._drag = dict(payload=payload, x=e.x_root, y=e.y_root, ghost=None, widget=widget)
        widget.configure(relief="sunken")

    def _drag_motion(self, e):
        d = self._drag
        if not d:
            return
        if not d["ghost"] and abs(e.x_root - d["x"]) + abs(e.y_root - d["y"]) > 5:
            g = tk.Toplevel(self)
            g.overrideredirect(True)
            try:
                g.attributes("-topmost", True)
                g.attributes("-alpha", 0.85)
            except tk.TclError:
                pass
            w = d["widget"]
            tk.Label(g, image=w._photo, text=w.cget("text"), compound="top", bg="#ffffe1", relief="solid",
                     bd=1, padx=4).pack()
            d["ghost"] = g
            self.configure(cursor="hand2")
        if d["ghost"]:
            d["ghost"].geometry(f"+{e.x_root + 12}+{e.y_root + 8}")
            over = self.winfo_containing(e.x_root, e.y_root) is self.canvas
            msg = "Let go to drop it here!"
            if over and d["payload"][0] in ("webimg", "file"):
                px, py = self.to_page(e.x_root - self.canvas.winfo_rootx(), e.y_root - self.canvas.winfo_rooty())
                hit = self._hit(px, py)
                if hit and hit["type"] == "image":
                    msg = "Let go to swap this Picture for the GIF!"
            self.hint(msg if over else "Drag onto the page...")

    def _drag_end(self, e):
        d, self._drag = self._drag, None
        if not d:
            return
        d["widget"].configure(relief="raised")
        self.configure(cursor="")
        if d["ghost"]:
            d["ghost"].destroy()
            if self.winfo_containing(e.x_root, e.y_root) is not self.canvas:
                self.hint("Drop cancelled - drop things onto the page area.")
                return
            cx, cy = self.to_page(e.x_root - self.canvas.winfo_rootx(), e.y_root - self.canvas.winfo_rooty())
            self.drop(d["payload"], cx, cy)
        elif not d["payload"][0].startswith("web"):  # simple click: add in the middle
            self.drop_center(d["payload"])

    def drop_center(self, payload):
        c = self.canvas
        cx, cy = self.to_page(c.winfo_width() / 2, c.winfo_height() / 3)
        self.drop(payload, cx, cy)

    def drop(self, payload, px, py):
        kind, name = payload
        if kind in ("webimg", "webbg"):
            self.drop_web(kind, name, px, py)
            return
        if kind in ("file", "filebg"):
            self.drop_file(kind, name, px, py)
            return
        if kind == "bg":
            self.push_undo()
            self.page["bg_pattern"] = name
            self.page["bg_image"] = ""
            self.page["theme"] = "(custom)"
            self.mark_dirty()
            self.redraw()
            self.show_props()
            self.hint(f"Background set to '{art.BACKGROUNDS[name]}'.")
            return
        if kind == "element":
            el = model.new_element(name)
            if name == "bloglist":
                blog = model.blog_of(self.project, self.page) or (model.blogs(self.project) or [None])[0]
                el["blog"] = blog["id"] if blog else ""
        elif kind == "clipart":
            el = model.new_element("clipart")
            el["art"] = name
            el["w"], el["h"] = art.CLIPART[name][1]
        else:  # badge
            el = model.new_element("badge")
            el["preset"] = name
        el["w"] = min(el["w"], int(self.page["width"]))
        el["x"] = self._snap(px - el["w"] / 2)
        el["y"] = self._snap(py - el["h"] / 2)
        el["x"] = max(0, min(el["x"], int(self.page["width"]) - el["w"]))
        el["y"] = max(0, el["y"])
        self.push_undo()
        self.page["elements"].append(el)
        self._grow_page(el)
        self.selected = el["id"]
        self.mark_dirty()
        self.redraw()
        self.show_props()
        self.canvas.focus_set()
        self.hint(f"Added {model.ELEMENTS[el['type']]['label']}. Drag it around, or change it on the right.")

    def drop_web(self, kind, url, px, py):
        self.hint("Downloading...")
        self.update_idletasks()
        try:
            path = online.keep(url, "gifs" if kind == "webimg" else "textures")
        except Exception as ex:
            messagebox.showerror(APP, f"Couldn't download that picture:\n{ex}", parent=self)
            return
        self.drop_file("file" if kind == "webimg" else "filebg", path, px, py)
        self._refresh_library_tabs(quiet=True)

    def drop_file(self, kind, path, px, py):
        try:
            with Image.open(path) as im:
                w, h = im.size
        except Exception as ex:
            messagebox.showerror(APP, f"Couldn't open that picture:\n{ex}", parent=self)
            return
        self.push_undo()
        if kind == "filebg":
            self.page["bg_image"] = path
            self.page["theme"] = "(custom)"
            self.theme_var.set("(custom)")
            self.selected = None
            self.mark_dirty()
            self.redraw()
            self.show_props()
            self.hint(f"New background: {os.path.basename(path)}. Choose Tile, Stretch, Fill... under "
                      f"Layout in Page Settings (right).")
            return
        hit = self._hit(px, py)
        if hit and hit["type"] == "gallery":
            if path not in hit.setdefault("pictures", []):
                hit["pictures"].append(path)
            self._fit_gallery(hit)
            el = hit
            self.hint(f"Added to the gallery ({len(hit['pictures'])} pictures).")
        elif hit and hit["type"] == "image":
            hit["src"] = path
            el = hit
            self.hint("Picture swapped.")
        else:
            el = model.new_element("image")
            maxw = int(self.page["width"])
            if w > maxw:
                w, h = maxw, int(h * maxw / w)
            el.update(src=path, w=max(4, w), h=max(4, h), alt="")
            el["x"] = max(0, min(self._snap(px - el["w"] / 2), maxw - el["w"]))
            el["y"] = max(0, self._snap(py - el["h"] / 2))
            self.page["elements"].append(el)
            self.hint(f"Added {os.path.basename(path)}. Resize it with the blue handles.")
        self._grow_page(el)
        self.selected = el["id"]
        self.mark_dirty()
        self.redraw()
        self.show_props()

    # ------------------------------------------------------------ layers panel
    def _build_layers(self, parent):
        f = tk.Frame(parent, bg=GRAY, height=250)
        f.pack(side="bottom", fill="x")
        f.pack_propagate(False)
        title_bar(f, "Layers  -  top of the list is in front").pack(fill="x", pady=(4, 0))
        bar = tk.Frame(f, bg=GRAY)
        bar.pack(side="bottom", fill="x", pady=2)
        for txt, cmd, tip in [("▲", lambda: self.restack("up"), "Bring forward"),
                              ("▼", lambda: self.restack("down"), "Send backward"),
                              ("Show/Hide", lambda: self.toggle_layer("hidden"),
                               "Hidden items aren't drawn and are left out of the web site"),
                              ("Lock", lambda: self.toggle_layer("locked"),
                               "Locked items can't be clicked or moved on the page"),
                              ("Rename", self.rename_layer, "Give this layer a name")]:
            bevel_button(bar, txt, cmd, tip=tip).pack(side="left", padx=1)
        self.layers = ScrollFrame(f)
        self.layers.configure(bd=2, relief="sunken")
        self.layers.pack(fill="both", expand=True, padx=2)
        self.layers.inner.configure(bg=WHITE)
        self.layers.canvas.configure(bg=WHITE)
        self._layer_icons = {k: ImageTk.PhotoImage(art.layer_icon(k)) for k in ("eye", "eye_off", "lock", "unlock")}
        self._type_icons = {}
        self._drop_line = tk.Frame(self.layers.inner, bg="#ff0000", height=2)

    def _layer_name(self, el):
        if el.get("name"):
            return el["name"]
        label = model.ELEMENTS[el["type"]]["label"]
        detail = ""
        if el["type"] in ("heading", "text", "link", "marquee", "blink", "box", "construction", "email"):
            detail = el.get("text", "")
        elif el["type"] == "clipart":
            detail = art.CLIPART.get(el["art"], ("",))[0]
        elif el["type"] == "image":
            detail = os.path.basename(el.get("src", "")) or "(empty)"
        elif el["type"] == "badge":
            detail = " ".join(art.BADGES.get(el["preset"], ("", ""))[:2]).title()
        elif el["type"] == "wordart":
            detail = el.get("text", "")
        elif el["type"] == "window":
            detail = el.get("title", "")
        elif el["type"] == "table":
            detail = " | ".join(model.table_rows(el)[0])
        elif el["type"] == "list":
            detail = (model.list_items(el) or [""])[0]
        elif el["type"] == "countdown":
            detail = el.get("after", "")
        elif el["type"] == "gallery":
            n = len(el.get("pictures") or [])
            detail = f"{n} picture{'s' if n != 1 else ''}"
        elif el["type"] == "bloglist":
            blog = model.find_page(self.project, el.get("blog")) or (model.blogs(self.project) or [None])[0]
            detail = blog["title"] if blog else ""
        detail = " ".join(detail.split())
        if len(detail) > 26:
            detail = detail[:25] + "…"
        return f"{label}: {detail}" if detail else label

    def refresh_layers(self):
        inner = self.layers.inner
        for w in inner.winfo_children():
            if w is not self._drop_line:
                w.destroy()
        self._drop_line.place_forget()
        self._layer_rows = []
        els = self.page["elements"]
        if not els:
            tk.Label(inner, text="Nothing on this page yet.", bg=WHITE, fg="#808080").pack(anchor="w", padx=4)
        for el in reversed(els):
            row = tk.Frame(inner, bg=WHITE)
            row.pack(fill="x")
            eye = tk.Label(row, image=self._layer_icons["eye_off" if el.get("hidden") else "eye"], bg=WHITE,
                           cursor="hand2")
            eye.pack(side="left", padx=(2, 0))
            eye.bind("<Button-1>", lambda e, el=el: self.toggle_layer("hidden", el))
            lock = tk.Label(row, image=self._layer_icons["lock" if el.get("locked") else "unlock"], bg=WHITE,
                            cursor="hand2")
            lock.pack(side="left", padx=2)
            lock.bind("<Button-1>", lambda e, el=el: self.toggle_layer("locked", el))
            if el["type"] not in self._type_icons:
                self._type_icons[el["type"]] = ImageTk.PhotoImage(art.tool_icon(el["type"]).resize((16, 16)))
            ic = tk.Label(row, image=self._type_icons[el["type"]], bg=WHITE)
            ic.pack(side="left")
            name = tk.Label(row, text=self._layer_name(el), bg=WHITE, anchor="w", cursor="hand2",
                            fg="#808080" if el.get("hidden") else "#000000")
            name.pack(side="left", fill="x", expand=True, padx=2)
            for w in (name, ic):
                w.bind("<ButtonPress-1>", lambda e, el=el: self._layer_press(e, el))
                w.bind("<B1-Motion>", self._layer_motion)
                w.bind("<ButtonRelease-1>", self._layer_release)
                w.bind("<Double-Button-1>", lambda e, el=el: self.rename_layer(el))
            self._layer_rows.append((el["id"], row, [row, eye, lock, ic, name], name))
        self._highlight_layers()

    def _highlight_layers(self):
        chosen = {self._sel, *self.extra}
        for eid, row, widgets, name in getattr(self, "_layer_rows", []):
            sel = eid in chosen
            try:
                for w in widgets:
                    w.configure(bg=NAVY if sel else WHITE)
                if sel:
                    name.configure(fg=WHITE)
                else:
                    el = next((e for e in self.page["elements"] if e["id"] == eid), None)
                    name.configure(fg="#808080" if el and el.get("hidden") else "#000000")
            except tk.TclError:
                pass

    def _update_layer_name(self, el):
        for eid, row, widgets, name in self._layer_rows:
            if eid == el["id"]:
                try:
                    name.configure(text=self._layer_name(el))
                except tk.TclError:
                    pass

    def _layer_press(self, e, el):
        if e.state & 0x1:  # Shift+click adds to / takes from the selection
            self._toggle_sel(el)
            self._layer_drag = None
            return
        self.selected = el["id"]
        self.draw_selection()
        self.show_props()
        self._layer_drag = dict(id=el["id"], y=e.y_root, moved=False, target=None)

    def _layer_target(self, y_root):
        """Index (in list order, 0 = top) of the gap the pointer is nearest to."""
        rows = self._layer_rows
        for i, (_, row, _, _) in enumerate(rows):
            mid = row.winfo_rooty() + row.winfo_height() / 2
            if y_root < mid:
                return i
        return len(rows)

    def _layer_motion(self, e):
        d = self._layer_drag
        if not d:
            return
        if not d["moved"] and abs(e.y_root - d["y"]) < 4:
            return
        d["moved"] = True
        i = self._layer_target(e.y_root)
        d["target"] = i
        rows = self._layer_rows
        if not rows:
            return
        if i < len(rows):
            y = rows[i][1].winfo_y()
        else:
            last = rows[-1][1]
            y = last.winfo_y() + last.winfo_height()
        self._drop_line.place(x=0, y=max(0, y - 1), relwidth=1)
        self._drop_line.lift()
        self.hint("Drop to move this layer here (top = in front).")

    def _layer_release(self, e):
        d, self._layer_drag = self._layer_drag, None
        self._drop_line.place_forget()
        if not d or not d["moved"] or d["target"] is None:
            return
        order = [r[0] for r in self._layer_rows]   # top first
        src = order.index(d["id"])
        dst = d["target"]
        if dst in (src, src + 1):
            return
        order.pop(src)
        order.insert(dst - 1 if dst > src else dst, d["id"])
        by_id = {el["id"]: el for el in self.page["elements"]}
        self.push_undo()
        self.page["elements"] = [by_id[i] for i in reversed(order)]
        self.mark_dirty()
        self.redraw()
        self.hint("Layer moved.")

    def toggle_layer(self, key, el=None):
        el = el or self.sel_el()
        if not el:
            self.hint("Pick a layer first.")
            return
        self.push_undo()
        el[key] = not el.get(key)
        self.mark_dirty()
        self.redraw()
        if key == "hidden":
            self.hint("Hidden - it won't appear on the page or in your web site." if el[key] else "Shown again.")
        else:
            self.hint("Locked - it can't be clicked or moved on the page (select it here in Layers)."
                      if el[key] else "Unlocked.")

    def rename_layer(self, el=None):
        el = el or self.sel_el()
        if not el:
            return
        name = simpledialog.askstring(APP, "Name for this layer (leave empty for automatic):", parent=self,
                                      initialvalue=el.get("name", ""))
        if name is None:
            return
        self.push_undo()
        el["name"] = name.strip()
        self.mark_dirty()
        self._update_layer_name(el)

    # ------------------------------------------------------------ local library
    def _thumb_worker(self):
        while True:
            label, path, size, tile = self._thumb_jobs.get()
            try:
                with Image.open(path) as im:
                    src = im.convert("RGBA")
                if tile:
                    img = Image.new("RGB", size, "#ffffff")
                    t = src.copy()
                    t.thumbnail((size[0], size[1]))
                    if src.width <= size[0] and src.height <= size[1]:
                        t = src
                    for x in range(0, size[0], max(1, t.width)):
                        for y in range(0, size[1], max(1, t.height)):
                            img.paste(t, (x, y))
                else:
                    img = src
                    img.thumbnail(size)
                self._thumb_done.put((label, img))
            except Exception:
                pass

    def _deliver_thumbs(self):
        for _ in range(12):
            try:
                label, img = self._thumb_done.get_nowait()
            except queue.Empty:
                return
            try:
                if label.winfo_exists():
                    ph = ImageTk.PhotoImage(img)
                    label._photo = ph
                    label.configure(image=ph)
            except tk.TclError:
                pass

    def _library_folders(self, kind):
        """User folders of this kind, plus the auto folder of things saved from the web."""
        out = [(d["path"], os.path.basename(d["path"].rstrip("/")) or d["path"], True)
               for d in self.library if d.get("kind") == kind]
        auto = os.path.join(online.LIBRARY, "gifs" if kind == "pictures" else "textures")
        if os.path.isdir(auto) and os.listdir(auto):
            out.append((auto, "Saved from GifCities" if kind == "pictures" else "Saved from Texture Station",
                        False))
        return out

    @staticmethod
    def _scan(folder, limit=300):
        found = []
        for root, dirs, files in os.walk(folder):
            dirs[:] = sorted(d for d in dirs if not d.startswith("."))
            for f in sorted(files):
                if f.lower().endswith(IMAGE_EXTS):
                    found.append(os.path.join(root, f))
                    if len(found) >= limit:
                        return found
        return found

    def _library_sections(self, sf, i, kind):
        row = i // 2 + 1
        payload_kind = "file" if kind == "pictures" else "filebg"
        blank = Image.new("RGBA", (40, 32), (0, 0, 0, 0))
        for folder, label, removable in self._library_folders(kind):
            head = tk.Frame(sf.inner, bg=NAVY)
            head.grid(row=row, column=0, columnspan=2, sticky="ew", pady=(8, 2))
            tk.Label(head, text=" " + label, bg=NAVY, fg=WHITE, font=UI_BOLD, anchor="w").pack(
                side="left", fill="x", expand=True)
            if removable:
                x = tk.Label(head, text=" x ", bg=NAVY, fg=WHITE, cursor="hand2")
                x.pack(side="right")
                x.bind("<Button-1>", lambda e, p=folder: self.remove_library_folder(p))
                Tooltip(x, "Remove this folder from the library (your files are not deleted)")
            Tooltip(head.winfo_children()[0], folder)
            row += 1
            files = self._scan(folder) if os.path.isdir(folder) else []
            if not files:
                tk.Label(sf.inner, text="(no pictures found here)" if os.path.isdir(folder) else
                         "(folder not found)", bg=GRAY, fg="#606060").grid(row=row, column=0, columnspan=2)
                row += 1
            for k, path in enumerate(files):
                name = os.path.basename(path)
                short = name if len(name) <= 15 else name[:13] + "…"
                t = self._tile(sf.inner, row + k // 2, k % 2, blank, short, (payload_kind, path),
                               name + ("\n(drag onto the page to use as the background)" if kind == "backgrounds"
                                       else "\n(drag onto the page, or onto a Picture to swap it)"))
                self._thumb_jobs.put((t, path, (64, 40) if kind == "backgrounds" else (40, 32),
                                      kind == "backgrounds"))
            row += (len(files) + 1) // 2
        bevel_button(sf.inner, "+ Add a folder of my own " + ("pictures..." if kind == "pictures" else
                                                               "backgrounds..."),
                     lambda: self.add_library_folder(kind)).grid(row=row + 1, column=0, columnspan=2,
                                                                 sticky="ew", padx=2, pady=8)

    def add_library_folder(self, kind):
        path = ask_dir(self, f"Choose a folder of {'pictures and GIFs' if kind == 'pictures' else 'backgrounds'}",
                       self.recent_dir)
        if not path:
            return
        path = os.path.abspath(path)
        if any(d["path"] == path and d["kind"] == kind for d in self.library):
            self.hint("That folder is already in your library.")
            return
        self.library.append(dict(path=path, kind=kind))
        self.recent_dir = path
        self._save_settings()
        self._refresh_library_tabs()
        n = len(self._scan(path))
        self.hint(f"Added '{os.path.basename(path)}' to your library ({n} pictures). Find it in the "
                  f"{'Clip Art' if kind == 'pictures' else 'Backgrounds'} tab.")

    def remove_library_folder(self, path):
        if not messagebox.askyesno(APP, f"Remove this folder from your library?\n\n{path}\n\n"
                                        "(Your files stay where they are.)", parent=self):
            return
        self.library = [d for d in self.library if d["path"] != path]
        self._save_settings()
        self._refresh_library_tabs()

    def _refresh_library_tabs(self, quiet=False):
        self._fill_clipart_tab()
        self._fill_backgrounds_tab()
        if not quiet:
            self.hint("Library refreshed.")

    def _fill_library_menu(self):
        m = self.library_menu
        m.delete(0, "end")
        m.add_command(label="Add Folder of Pictures / GIFs...", command=lambda: self.add_library_folder("pictures"))
        m.add_command(label="Add Folder of Backgrounds...", command=lambda: self.add_library_folder("backgrounds"))
        m.add_command(label="Refresh Library", command=self._refresh_library_tabs)
        if self.library:
            m.add_separator()
            for d in self.library:
                m.add_command(label=f"Remove: {d['path']}  ({d['kind']})",
                              command=lambda p=d["path"]: self.remove_library_folder(p))
        m.add_separator()
        m.add_command(label="Search GifCities...", command=lambda: self.open_gallery("gif"))
        m.add_command(label="Texture Station...", command=lambda: self.open_gallery("tex"))

    def open_gallery(self, tab="gif"):
        from . import gallery
        if self._gallery is not None and self._gallery.winfo_exists():
            self._gallery.show(tab)
            return
        self._gallery = gallery.WebGallery(self, tab)

    # ------------------------------------------------------------ helpers
    @property
    def page(self):
        return self.project["pages"][self.page_idx]

    # ---- selection: `selected` is the main item; `extra` holds more when several are selected
    @property
    def selected(self):
        return self._sel

    @selected.setter
    def selected(self, v):
        self._sel = v
        self.extra = []

    def sel_els(self):
        ids = ([self._sel] if self._sel else []) + [i for i in self.extra if i != self._sel]
        by = {e["id"]: e for e in self.page["elements"]}
        return [by[i] for i in ids if i in by]

    def set_selection(self, ids):
        ids = list(dict.fromkeys(ids))
        self._sel = ids[0] if ids else None
        self.extra = ids[1:]
        self.draw_selection()
        self.show_props()
        if len(ids) > 1:
            self.hint(f"{len(ids)} items selected. Drag one to move them all, or use the Arrange menu to line "
                      "them up.")

    def _toggle_sel(self, el):
        ids = [x["id"] for x in self.sel_els()]
        if el["id"] in ids:
            ids.remove(el["id"])
        else:
            ids.append(el["id"])
        self.set_selection(ids)

    def select_all(self):
        self.set_selection([e["id"] for e in self.page["elements"] if not e.get("hidden") and not e.get("locked")])

    def sel_el(self):
        if not self.selected:
            return None
        for el in self.page["elements"]:
            if el["id"] == self.selected:
                return el
        return None

    def _snap(self, v):
        v = int(round(v))
        return int(round(v / GRID) * GRID) if self.snap.get() else v

    def _grow_page(self, el):
        bottom = el["y"] + el["h"] + 40
        if bottom > self.page["height"]:
            self.page["height"] = int((bottom + 99) // 100 * 100)

    MIN_PAGE_H, MAX_PAGE_H = 200, 20000

    def _content_bottom(self):
        """Lowest point any item reaches, plus a little room."""
        return max([el["y"] + el["h"] + 40 for el in self.page["elements"]] + [self.MIN_PAGE_H])

    def set_page_height(self, h, msg=None):
        h = int(max(self.MIN_PAGE_H, min(self.MAX_PAGE_H, h)))
        if h == self.page["height"]:
            return
        self.push_undo()
        self.page["height"] = h
        self.mark_dirty()
        self.redraw()
        if self.sel_el() is None:
            self.show_props()
        self.hint(msg or f"Page is now {h} pixels long.")

    def page_longer(self):
        self.set_page_height(self.page["height"] + 500,
                             f"Added 500 pixels. The page is now {min(self.MAX_PAGE_H, self.page['height'] + 500)}"
                             " pixels long. (You can also drag the handle under the page.)")

    def page_fit(self):
        h = int((self._content_bottom() + 99) // 100 * 100)
        if h == self.page["height"]:
            self.hint("The page is already just long enough for what's on it.")
        self.set_page_height(h, f"Page fitted to its content: {h} pixels long.")

    def _page_grip_hit(self, ex, ey):
        """Is the mouse on the bar under the page that drags its length?"""
        ox, oy = self._page_origin()
        cx, cy = self.canvas.canvasx(ex), self.canvas.canvasy(ey)
        bottom = oy + self.page["height"] * self.zoom
        return ox <= cx <= ox + int(self.page["width"]) * self.zoom and bottom - 3 <= cy <= bottom + 16

    def mark_dirty(self, d=True):
        self.dirty = d
        name = os.path.basename(self.path) if self.path else "Untitled"
        self.title(f"{APP} - {name}{' *' if d else ''}")

    def tkfont(self, fam, px, bold=False, italic=False, underline=False):
        fam = fam or self.page["font"]
        key = (fam, int(px), bool(bold), bool(italic), bool(underline))
        if key not in self._fonts:
            real = fam
            for cand in TK_FONT_FALLBACK.get(fam, [fam]):
                if cand in self._families:
                    real = cand
                    break
            self._fonts[key] = tkfont.Font(self, family=real, size=-max(4, int(px)),
                                           weight="bold" if bold else "normal",
                                           slant="italic" if italic else "roman", underline=underline)
        return self._fonts[key]

    def photo(self, key, make):
        """Cached PhotoImage (or list of them)."""
        if key not in self._photos:
            if len(self._photos) > 400:
                self._photos.clear()
            self._photos[key] = make()
        return self._photos[key]

    def frames_photos(self, key, frames, w, h, smooth=False):
        def make():
            rs = Image.LANCZOS if smooth else Image.NEAREST
            return [ImageTk.PhotoImage(f.convert("RGBA").resize((max(1, int(w)), max(1, int(h))), rs))
                    for f in frames]
        return self.photo(key, make)

    # ------------------------------------------------------------ undo
    def _snapshot(self):
        return json.dumps(dict(p=self.project, i=self.page_idx, s=self.selected))

    def push_undo(self, key=None):
        now = time.time()
        if key is not None and key == self._undo_key and now - self._undo_time < 1.5:
            self._undo_time = now
            return
        self._undo_key, self._undo_time = key, now
        self.undo_stack.append(self._snapshot())
        del self.undo_stack[:-200]
        self.redo_stack.clear()

    def _restore(self, snap):
        d = json.loads(snap)
        self.project, self.page_idx, self.selected = d["p"], d["i"], d["s"]
        self.page_idx = min(self.page_idx, len(self.project["pages"]) - 1)
        self._undo_key = None
        self.mark_dirty()
        self.refresh_all()

    def undo(self):
        if not self.undo_stack:
            self.hint("Nothing to undo.")
            return
        self.redo_stack.append(self._snapshot())
        self._restore(self.undo_stack.pop())
        self.hint("Undone.")

    def redo(self):
        if not self.redo_stack:
            self.hint("Nothing to redo.")
            return
        self.undo_stack.append(self._snapshot())
        self._restore(self.redo_stack.pop())
        self.hint("Redone.")

    # ------------------------------------------------------------ drawing
    def refresh_all(self):
        self._rebind_popouts()
        self._refresh_pages()
        self.redraw()
        self.show_props()

    def _refresh_pages(self):
        self.page_list.delete(0, "end")
        files = model.page_filenames(self.project)
        for p in self.project["pages"]:
            if p.get("blog"):
                d = model.post_date(p)
                when = f"{model.MONTHS[d.month - 1][:3]} {d.day}" if d else "no date"
                self.page_list.insert("end", f"    \u21b3 {p['title']}   ({when})")
                continue
            tag = {"menu": " [Menu frame]", "blog": " [Blog]"}.get(p.get("role"), "")
            self.page_list.insert("end", f" {p['title']}{tag}   ({files[p['id']]})")
        self.page_list.selection_clear(0, "end")
        self.page_list.selection_set(self.page_idx)
        self.theme_var.set(self.page.get("theme", ""))

    def _update_scrollregion(self):
        c = self.canvas
        w = int(int(self.page["width"]) * self.zoom) + 2 * PAD
        h = int(int(self.page["height"]) * self.zoom) + 2 * PAD
        c.configure(scrollregion=(0, 0, max(w, c.winfo_width()), max(h, c.winfo_height())))

    def _update_scrollregion_for(self, h):
        """While dragging the page length, let the view grow so you can keep dragging down."""
        c = self.canvas
        w = int(int(self.page["width"]) * self.zoom) + 2 * PAD
        h = int(max(h, self.page["height"]) * self.zoom) + 2 * PAD
        c.configure(scrollregion=(0, 0, max(w, c.winfo_width()), max(h, c.winfo_height())))

    def _on_canvas_configure(self, _e=None):
        if self._page_origin() != self._last_origin:
            self.redraw()
        else:
            self._update_scrollregion()

    def _page_origin(self):
        """Canvas x of the page's left edge (page is centred when the window is wide)."""
        cw = self.canvas.winfo_width()
        return max(PAD, int(cw - int(self.page["width"]) * self.zoom) // 2), PAD

    def to_canvas(self, x, y):
        ox, oy = self._page_origin()
        return ox + x * self.zoom, oy + y * self.zoom

    def to_page(self, ex, ey):
        ox, oy = self._page_origin()
        return (self.canvas.canvasx(ex) - ox) / self.zoom, (self.canvas.canvasy(ey) - oy) / self.zoom

    # ---- zoom
    def set_zoom(self, z, ex=None, ey=None):
        z = max(ZOOMS[0], min(ZOOMS[-1], z))
        self.zoom_label.configure(text=f"{round(z * 100)}%")
        if abs(z - self.zoom) < 1e-6:
            return
        c = self.canvas
        if ex is None:
            ex, ey = c.winfo_width() / 2, c.winfo_height() / 2
        px, py = self.to_page(ex, ey)
        self.zoom = z
        self.redraw()
        cx, cy = self.to_canvas(px, py)
        sr = [float(v) for v in str(c.cget("scrollregion")).split()]
        tw, th = max(1, sr[2] - sr[0]), max(1, sr[3] - sr[1])
        c.xview_moveto(max(0, (cx - ex) / tw))
        c.yview_moveto(max(0, (cy - ey) / th))
        self.hint(f"Zoom {round(z * 100)}%  (Ctrl+mouse wheel to zoom, Ctrl+0 for 100%)")

    def zoom_step(self, d, ex=None, ey=None):
        cur = self.zoom
        if d > 0:
            nxt = next((z for z in ZOOMS if z > cur + 1e-6), ZOOMS[-1])
        else:
            nxt = next((z for z in reversed(ZOOMS) if z < cur - 1e-6), ZOOMS[0])
        self.set_zoom(nxt, ex, ey)

    def zoom_fit(self):
        avail = self.canvas.winfo_width() - 2 * PAD
        self.set_zoom(max(ZOOMS[0], min(ZOOMS[-1], avail / int(self.page["width"]))))

    def redraw(self):
        c = self.canvas
        c.delete("all")
        self._keep = []
        self._anims = {}
        page = self.page
        RW, RH = int(page["width"]), int(page["height"])
        W, H = int(RW * self.zoom), int(RH * self.zoom)
        self._update_scrollregion()
        ox, oy = self._page_origin()
        self._last_origin = (ox, oy)
        c.create_rectangle(ox + 6, oy + 6, ox + W + 6, oy + H + 6, fill="#003030", outline="")
        bg = self._page_bg(page)
        if bg:
            c.create_image(ox, oy, image=bg, anchor="nw")
        else:
            c.create_rectangle(ox, oy, ox + W, oy + H, fill=page["bg_color"], outline="")
        self._draw_layout(page, ox, oy)
        c.create_rectangle(ox - 1, oy - 1, ox + W, oy + H, outline="#000000")
        if self.show_grid.get():
            step = GRID * 4 * self.zoom
            n = 0
            while n * step < W:
                c.create_line(ox + n * step, oy, ox + n * step, oy + H, fill="#7f7f7f", dash=(1, 3))
                n += 1
            n = 0
            while n * step < H:
                c.create_line(ox, oy + n * step, ox + W, oy + n * step, fill="#7f7f7f", dash=(1, 3))
                n += 1
        for el in page["elements"]:
            self.draw_element(el)
        narrow = W < 420  # not enough room beside the length handle: put the label under it
        c.create_text(ox + W - 4 if not narrow else ox + W / 2, oy + H + (4 if not narrow else 18),
                      anchor="ne" if not narrow else "n", fill="#c0ffff", font=UI_FONT,
                      text=f"{model.page_filenames(self.project)[page['id']]}  -  {RW} x {RH}")
        # the length handle: drag it down to make the page longer
        gx = ox + W // 2
        c.create_rectangle(gx - 46, oy + H + 3, gx + 46, oy + H + 14, fill=GRAY, outline="#000000",
                           tags="pagegrip")
        for d in (-3, 0, 3):
            c.create_line(gx - 30, oy + H + 8 + d, gx + 30, oy + H + 8 + d, fill="#808080", tags="pagegrip")
        c.create_text(ox + 4, oy + H + 4, anchor="nw", fill="#c0ffff", font=UI_FONT,
                      text="drag the handle to change the page length" if W >= 520 else "")
        self.draw_selection()
        self.refresh_layers()

    def _draw_layout(self, page, ox, oy):
        """Sidebar / banner areas of a table layout."""
        if page.get("layout", "none") == "none":
            return
        c, z = self.canvas, self.zoom
        col = page.get("side_color") or "#000080"
        edge = page.get("side_edge", "ridge")
        bw = max(1, round(model.EDGE_WIDTH.get(edge, 0) * z)) if model.EDGE_WIDTH.get(edge) else 0
        pat = page.get("side_pattern", "none")
        for name, x0, y0, x1, y1 in model.layout_boxes(page):
            X0, Y0, X1, Y1 = ox + x0 * z, oy + y0 * z, ox + x1 * z, oy + y1 * z
            c.create_rectangle(X0, Y0, X1, Y1, fill=col, outline="", tags="layout")
            if pat != "none":
                w, h = max(1, int(X1 - X0)), max(1, int(Y1 - Y0))

                def make(w=w, h=h):
                    tile = art.background(pat)
                    img = Image.new("RGB", (w, h), col)
                    if tile:
                        if z != 1:
                            tile = tile.resize((max(1, round(tile.width * z)), max(1, round(tile.height * z))),
                                               Image.NEAREST)
                        for x in range(0, w, tile.width):
                            for y in range(0, h, tile.height):
                                img.paste(tile, (x, y))
                    return ImageTk.PhotoImage(img)
                c.create_image(X0, Y0, image=self.photo(("sidepat", pat, col, w, h, z), make), anchor="nw",
                               tags="layout")
            if bw:
                light, dark = self._shade(col, 1.55), self._shade(col, 0.45)
                if edge == "solid":
                    light = dark = "#000000"
                elif edge == "sunken":
                    light, dark = dark, light
                for i in range(bw):
                    if edge == "ridge" and i >= bw / 2:
                        lt, dk = dark, light
                    else:
                        lt, dk = light, dark
                    c.create_line(X0 + i, Y1 - 1 - i, X0 + i, Y0 + i, X1 - 1 - i, Y0 + i, fill=lt, tags="layout")
                    c.create_line(X1 - 1 - i, Y0 + i, X1 - 1 - i, Y1 - 1 - i, X0 + i, Y1 - 1 - i, fill=dk,
                                  tags="layout")

    def _page_bg(self, page):
        z = self.zoom
        W, H = int(int(page["width"]) * z), int(int(page["height"]) * z)
        src = page.get("bg_image") or page.get("bg_pattern")
        if not src or src == "none":
            return None
        mode = page.get("bg_mode", "tile")
        key = ("bg", src, page["bg_color"], W, H, z, mode)

        def make():
            if page.get("bg_image"):
                try:
                    with Image.open(page["bg_image"]) as im:
                        pic = im.convert("RGB")
                except OSError:
                    return None
            else:
                pic = art.background(page["bg_pattern"])
                if pic is None:
                    return None
            img = Image.new("RGB", (W, H), page["bg_color"])
            pw, ph = max(1, pic.width), max(1, pic.height)
            if mode == "stretch":
                img = pic.resize((W, H), Image.LANCZOS)
            elif mode in ("fill", "fit"):
                k = (max if mode == "fill" else min)(W / pw, H / ph)
                big = pic.resize((max(1, round(pw * k)), max(1, round(ph * k))), Image.LANCZOS)
                img.paste(big, ((W - big.width) // 2, (H - big.height) // 2))
            else:  # tile / center / tile-x / tile-y use the picture at its real size
                if z != 1:
                    pic = pic.resize((max(1, round(pw * z)), max(1, round(ph * z))),
                                     Image.NEAREST if z > 1 else Image.LANCZOS)
                tw, th = pic.width, pic.height
                if mode == "center":
                    img.paste(pic, ((W - tw) // 2, (H - th) // 2))
                else:
                    xs = range(0, W, tw) if mode in ("tile", "tile-x") else [0]
                    ys = range(0, H, th) if mode in ("tile", "tile-y") else [0]
                    for x in xs:
                        for y in ys:
                            img.paste(pic, (x, y))
            return ImageTk.PhotoImage(img)
        return self.photo(key, make)

    def redraw_element(self, el):
        c = self.canvas
        tag = "e" + el["id"]
        if not any(e is el for e in self.page["elements"]):
            return  # e.g. edited in a pop-out window while another page is showing
        c.delete(tag)
        self._anims.pop(el["id"], None)
        self.draw_element(el)
        els = self.page["elements"]
        i = els.index(el)
        for nxt in els[i + 1:]:
            if c.find_withtag("e" + nxt["id"]):
                c.tag_lower(tag, "e" + nxt["id"])
                break
        self.draw_selection()

    # ---- drawing primitives
    def _bevel(self, x0, y0, x1, y1, tags, raised=True, width=2, fill=GRAY, light=WHITE, dark=DARKER):
        c = self.canvas
        if fill:
            c.create_rectangle(x0, y0, x1, y1, fill=fill, outline="", tags=tags)
        tl, br = (light, dark) if raised else (dark, light)
        for i in range(width):
            c.create_line(x0 + i, y1 - i, x0 + i, y0 + i, x1 - i, y0 + i, fill=tl, tags=tags)
            c.create_line(x0 + i, y1 - i, x1 - i, y1 - i, x1 - i, y0 + i, fill=br, tags=tags)

    def _wrap_lines(self, text, fnt, width):
        lines = []
        for para in text.split("\n"):
            words = para.split(" ")
            cur = ""
            for w in words:
                trial = (cur + " " + w) if cur else w
                if fnt.measure(trial) <= width or not cur:
                    cur = trial
                else:
                    lines.append(cur)
                    cur = w
            lines.append(cur)
        return lines

    def _center_text(self, x0, y0, x1, y1, text, fnt, fill, tags, align="center", shadow=None):
        c = self.canvas
        anchor = {"left": "w", "right": "e"}.get(align, "center")
        x = {"left": x0 + 2, "right": x1 - 2}.get(align, (x0 + x1) / 2)
        y = (y0 + y1) / 2
        if shadow:
            c.create_text(x + 1, y + 1, text=text, font=fnt, fill=shadow, anchor=anchor, tags=tags,
                          justify=align, width=max(1, x1 - x0))
        return c.create_text(x, y, text=text, font=fnt, fill=fill, anchor=anchor, tags=tags, justify=align,
                             width=max(1, x1 - x0))

    def _anim_frames(self, el, items, photos, duration):
        if len(photos) < 2:
            return
        state = {"i": 0}

        def tick(t):
            i = int(t / max(20, duration)) % len(photos)
            if i != state["i"]:
                state["i"] = i
                for it in items:
                    self.canvas.itemconfigure(it, image=photos[i])
        self._anims[el["id"]] = tick

    def _link_widget(self, x0, y0, x1, y1, text, style, fnt_args, color, tags):
        c = self.canvas
        page = self.page
        if style == "button":
            self._bevel(x0, y0, x1, y1, tags)
            self._center_text(x0, y0, x1, y1, text, self.tkfont(*fnt_args), color or "#000000", tags)
        elif style == "3D button":
            self._bevel(x0, y0, x1, y1, tags, width=3, fill="#4466cc", light="#99bbff", dark="#1a2a66")
            self._center_text(x0, y0, x1, y1, text, self.tkfont(*fnt_args), color or "#ffffff", tags,
                              shadow="#000000")
        elif style == "neon":
            col = color or page["link_color"]
            c.create_rectangle(x0, y0, x1, y1, fill="#000000", outline=col, width=2, tags=tags)
            self._center_text(x0, y0, x1, y1, text, self.tkfont(*fnt_args), col, tags)
        else:
            fam, px, b, it = fnt_args
            self._center_text(x0, y0, x1, y1, text, self.tkfont(fam, px, b, it, True),
                              color or page["link_color"], tags)

    # ---- element renderers
    def draw_element(self, el):
        c = self.canvas
        page = self.page
        if el.get("hidden"):
            return
        tags = ("el", "e" + el["id"])
        x0, y0 = self.to_canvas(el["x"], el["y"])
        zz = self.zoom
        real = el
        if zz != 1:  # draw a scaled copy; the real element keeps its page-pixel sizes
            el = dict(el)
            for k in ("w", "h", "size", "border", "border_width"):
                if isinstance(el.get(k), (int, float)) and not isinstance(el.get(k), bool):
                    el[k] = max(1, int(round(el[k] * zz))) if el[k] else 0
        x1, y1 = x0 + el["w"], y0 + el["h"]
        t = el["type"]
        fargs = (el.get("font", ""), el.get("size", 16), el.get("bold"), el.get("italic"))

        if t == "heading":
            color = el["color"] or page["heading_color"]
            fnt = self.tkfont(*fargs)
            eff, align = el["effect"], el["align"]
            if eff == "rainbow":
                lines = self._wrap_lines(el["text"], fnt, el["w"])
                lh = fnt.metrics("linespace")
                y = (y0 + y1) / 2 - lh * len(lines) / 2
                k = 0
                for line in lines:
                    lw = fnt.measure(line)
                    x = {"left": x0, "right": x1 - lw}.get(align, (x0 + x1 - lw) / 2)
                    for ch in line:
                        if not ch.isspace():
                            c.create_text(x + 2, y + 2, text=ch, font=fnt, fill="#000000", anchor="nw", tags=tags)
                            c.create_text(x, y, text=ch, font=fnt, fill=RAINBOW[k % len(RAINBOW)], anchor="nw",
                                          tags=tags)
                            k += 1
                        x += fnt.measure(ch)
                    y += lh
                return
            offsets = {"shadow": [(3, 3, "#000000")],
                       "outline": [(dx, dy, "#000000") for dx in (-2, 0, 2) for dy in (-2, 0, 2) if dx or dy],
                       "glow": [(dx, dy, "#ffffff") for dx in (-2, 0, 2) for dy in (-2, 0, 2) if dx or dy],
                       "3D": [(i, i, g) for i, g in [(5, "#333333"), (4, "#555555"), (3, "#666666"),
                                                    (2, "#777777"), (1, "#888888")]]}.get(eff, [])
            for dx, dy, col in offsets:
                self._center_text(x0 + dx, y0 + dy, x1 + dx, y1 + dy, el["text"], fnt, col, tags, align)
            self._center_text(x0, y0, x1, y1, el["text"], fnt, color, tags, align)

        elif t == "text":
            if el.get("bg"):
                c.create_rectangle(x0, y0, x1, y1, fill=el["bg"], outline="", tags=tags)
            pad = 4 if el.get("bg") else 0
            self._draw_rich(el, x0 + pad, y0 + pad, el["w"] - pad * 2, fargs, el["color"] or page["text_color"],
                            el["align"], tags)

        elif t == "image":
            src = el.get("src")
            ok = False
            if src and os.path.isfile(src) and imagefx.is_edited(real):
                try:  # edited: the same picture the exporter writes, scaled crisply for the zoom
                    key = ("imgfx", src, os.path.getmtime(src), real["w"], real["h"], el["w"], el["h"],
                           imagefx.edit_key(real))

                    def make(r=dict(real), w=el["w"], h=el["h"]):
                        frames, dur = imagefx.render(r, r["w"], r["h"])
                        rs = Image.NEAREST if w >= r["w"] else Image.LANCZOS
                        return [ImageTk.PhotoImage(f.resize((max(1, w), max(1, h)), rs)) for f in frames], dur
                    photos, dur = self.photo(key, make)
                    it = c.create_image(x0, y0, image=photos[0], anchor="nw", tags=tags)
                    self._anim_frames(el, [it], photos, dur)
                    ok = True
                except Exception:
                    ok = False
            elif src and os.path.isfile(src):
                try:
                    key = ("img", src, os.path.getmtime(src), el["w"], el["h"])

                    def make(src=src, w=el["w"], h=el["h"]):
                        with Image.open(src) as pil:
                            dur = pil.info.get("duration", 100) or 100
                            frames = [f.convert("RGBA").resize((max(1, w), max(1, h)), Image.LANCZOS)
                                      for f in ImageSequence.Iterator(pil)][:80]
                        return [ImageTk.PhotoImage(f) for f in frames], dur
                    photos, dur = self.photo(key, make)
                    it = c.create_image(x0, y0, image=photos[0], anchor="nw", tags=tags)
                    self._anim_frames(el, [it], photos, dur)
                    ok = True
                except Exception:
                    ok = False
            if not ok:
                c.create_rectangle(x0, y0, x1, y1, fill="#e0e0e0", outline="#808080", dash=(4, 2), tags=tags)
                self._center_text(x0, y0, x1, y1, "Double-click\nto choose a picture", self.tkfont("Arial", 12),
                                  "#404040", tags)
            if el.get("border"):
                b = int(el["border"])
                c.create_rectangle(x0 + b / 2, y0 + b / 2, x1 - b / 2, y1 - b / 2, width=b,
                                   outline=page["link_color"] if el.get("link") else "#000000", tags=tags)

        elif t in ("clipart", "badge", "construction", "hr", "counter"):
            if t == "clipart":
                frames, dur = art.clipart(el["art"])
                key = ("clip", el["art"], el["w"], el["h"])
            elif t == "badge":
                frames, dur, key = [art.badge_image(el["preset"])], 0, ("badge", el["preset"], el["w"], el["h"])
            elif t == "construction":
                frames, dur = art.construction_frames(el["w"], el["h"], el["text"])
                key = ("uc", el["text"], el["w"], el["h"])
            elif t == "hr":
                if el["style"] == "groove":
                    my = (y0 + y1) / 2
                    hh = max(1, el["h"] // 4)
                    c.create_rectangle(x0, my - hh, x1, my + hh, fill=el["color"], outline="", tags=tags)
                    c.create_line(x0, my - hh, x1, my - hh, fill="#404040", tags=tags)
                    c.create_line(x0, my + hh, x1, my + hh, fill="#ffffff", tags=tags)
                    return
                frames, dur = [art.hr_image(el["style"], el["w"], el["h"], el["color"])], 0
                key = ("hr", el["style"], el["w"], el["h"], el["color"])
            else:  # counter
                hh = max(6, int(min(el["h"] - 6 * zz, 60 * zz)))
                img = art.counter_image(el["number"], el["digits"], el["style"], hh)
                fnt = self.tkfont(*fargs)
                tw = fnt.measure(el["label"])
                total = tw + 8 + img.width
                sx = x0 + (el["w"] - total) / 2
                c.create_text(sx, (y0 + y1) / 2, text=el["label"], font=fnt, anchor="w",
                              fill=el["color"] or page["text_color"], tags=tags)
                ph = self.photo(("ctr", el["number"], el["digits"], el["style"], hh),
                                lambda: ImageTk.PhotoImage(img))
                c.create_image(sx + tw + 8, (y0 + y1) / 2, image=ph, anchor="w", tags=tags)
                return
            photos = self.frames_photos(key, frames, el["w"], el["h"], smooth=(t == "construction"))
            it = c.create_image(x0, y0, image=photos[0], anchor="nw", tags=tags)
            self._anim_frames(el, [it], photos, dur)

        elif t == "link":
            self._link_widget(x0, y0, x1, y1, el["text"], el["style"], fargs, el["color"], tags)

        elif t == "marquee":
            if el.get("bg"):
                c.create_rectangle(x0, y0, x1, y1, fill=el["bg"], outline="", tags=tags)
            fnt = self.tkfont(*fargs)
            col = el["color"] or page["text_color"]
            text = el["text"]
            tw = fnt.measure(text)
            ym = (y0 + y1) / 2
            item = c.create_text(x0, ym, text="", font=fnt, fill=col, anchor="w", tags=tags)
            spd = max(1, int(el["speed"]))
            if el["direction"] == "bounce" and tw < el["w"]:
                span = el["w"] - tw

                def tick(tm, item=item):
                    p = (tm * spd * 0.03) % (2 * span or 1)
                    p = p if p <= span else 2 * span - p
                    c.coords(item, x0 + p, ym)
                    c.itemconfigure(item, text=text)
            else:
                space = fnt.measure(" ") or 4
                gap = " " * max(4, int((el["w"] - tw) / space) + 4 if tw < el["w"] else 6)
                loop = text + gap
                n = len(loop)
                cache = {}

                def visible(start):
                    if start not in cache:
                        s = (loop * 3)[start:start + n * 2]
                        lo, hi = 0, len(s)
                        while lo < hi:  # longest prefix that fits
                            mid = (lo + hi + 1) // 2
                            if fnt.measure(s[:mid]) <= el["w"]:
                                lo = mid
                            else:
                                hi = mid - 1
                        cache[start] = s[:lo]
                    return cache[start]
                step_ms = max(25, 260 - spd * 12)
                rightward = el["direction"] == "right"

                def tick(tm, item=item):
                    k = int(tm / step_ms) % n
                    start = (n - k) % n if rightward else k
                    c.itemconfigure(item, text=visible(start))
            tick(0)
            self._anims[el["id"]] = tick

        elif t == "blink":
            self._center_text(x0, y0, x1, y1, el["text"], self.tkfont(*fargs), el["color"] or page["text_color"],
                              tags, el["align"])
            tag = "e" + el["id"]

            def tick(tm):
                c.itemconfigure(tag, state="hidden" if int(tm / 500) % 2 else "normal")
            self._anims[el["id"]] = tick

        elif t == "navbar":
            pages = model.content_pages(self.project)
            n = max(1, len(pages))
            horiz = el["orientation"] == "horizontal"
            gap = 4
            for i, pg in enumerate(pages):
                if horiz:
                    cw = (el["w"] - gap * (n - 1)) / n
                    bx0, by0, bx1, by1 = x0 + i * (cw + gap), y0, x0 + i * (cw + gap) + cw, y1
                else:
                    ch = (el["h"] - gap * (n - 1)) / n
                    bx0, by0, bx1, by1 = x0, y0 + i * (ch + gap), x1, y0 + i * (ch + gap) + ch
                self._link_widget(bx0, by0, bx1, by1, pg["title"], el["style"], fargs, el["color"], tags)

        elif t == "email":
            frames, dur = art.clipart("mail")
            ih = max(16, el["h"] - 4)
            iw = int(frames[0].width * ih / frames[0].height)
            fnt = self.tkfont(*fargs)
            tw = fnt.measure(el["text"])
            sx = x0 + (el["w"] - (iw + 6 + tw)) / 2
            photos = self.frames_photos(("clip", t, iw, ih), frames, iw, ih)
            it = c.create_image(sx, (y0 + y1) / 2, image=photos[0], anchor="w", tags=tags)
            self._anim_frames(el, [it], photos, dur)
            c.create_text(sx + iw + 6, (y0 + y1) / 2, text=el["text"], anchor="w",
                          font=self.tkfont(fargs[0], fargs[1], fargs[2], fargs[3], True),
                          fill=el["color"] or page["link_color"], tags=tags)

        elif t == "music":
            self._bevel(x0, y0, x1, y1, tags)
            self._bevel(x0 + 4, y0 + 4, x1 - 4, y1 - 4, tags, raised=False, width=1, fill="#000000")
            my = (y0 + y1) / 2
            c.create_polygon(x0 + 12, my - 7, x0 + 12, my + 7, x0 + 24, my, fill="#00ff00", tags=tags)
            name = os.path.basename(el["src"]) if el.get("src") else "(double-click to choose music)"
            c.create_text(x0 + 32, my, text="♫ " + name, fill="#00ff00", anchor="w",
                          font=("DejaVu Sans Mono", 9), tags=tags, width=max(1, el["w"] - 40))

        elif t == "box":
            bw = int(el["border_width"]) if el["border"] != "none" else 0
            if el.get("bg"):
                c.create_rectangle(x0, y0, x1, y1, fill=el["bg"], outline="", tags=tags)
            bc = el["border_color"] or GRAY
            if bw:
                light, dark = self._shade(bc, 1.6), self._shade(bc, 0.4)
                b = el["border"]
                if b in ("outset", "inset"):
                    self._bevel(x0, y0, x1 - 1, y1 - 1, tags, raised=(b == "outset"), width=bw, fill=None,
                                light=light, dark=dark)
                elif b in ("ridge", "groove"):
                    h = max(1, bw // 2)
                    self._bevel(x0, y0, x1 - 1, y1 - 1, tags, raised=(b == "ridge"), width=h, fill=None,
                                light=light, dark=dark)
                    self._bevel(x0 + h, y0 + h, x1 - 1 - h, y1 - 1 - h, tags, raised=(b != "ridge"),
                                width=max(1, bw - h), fill=None, light=light, dark=dark)
                else:
                    dash = {"dashed": (8, 4), "dotted": (2, 3)}.get(b)
                    if b == "double" and bw >= 3:
                        t3 = max(1, bw // 3)
                        c.create_rectangle(x0 + t3 / 2, y0 + t3 / 2, x1 - t3 / 2, y1 - t3 / 2, outline=bc,
                                           width=t3, tags=tags)
                        o = bw - t3 / 2
                        c.create_rectangle(x0 + o, y0 + o, x1 - o, y1 - o, outline=bc, width=t3, tags=tags)
                    else:
                        c.create_rectangle(x0 + bw / 2, y0 + bw / 2, x1 - bw / 2, y1 - bw / 2, outline=bc,
                                           width=bw, dash=dash, tags=tags)
            if el.get("text"):
                self._draw_rich(el, x0 + bw + 8, y0 + bw + 8, el["w"] - 2 * bw - 16, fargs,
                                el["color"] or page["text_color"], "left", tags)

        elif t == "wordart":
            key = ("wordart", el["w"], el["h"]) + tuple(repr(real.get(k)) for k in model.ELEMENTS["wordart"]["props"]
                                                       if k != "link")

            def make(r=dict(real), w=el["w"], h=el["h"]):
                return ImageTk.PhotoImage(wordart.render(r, w, h))  # drawn at the zoomed size, so it stays sharp
            c.create_image(x0, y0, image=self.photo(key, make), anchor="nw", tags=tags)
            c.create_rectangle(x0, y0, x1, y1, outline="", fill="", tags=tags)

        elif t == "window":
            self._draw_window(el, real, x0, y0, x1, y1, zz, fargs, tags)

        elif t == "table":
            self._draw_table(el, real, x0, y0, x1, y1, zz, tags)

        elif t == "list":
            self._draw_list(el, real, x0, y0, x1, y1, zz, fargs, tags)

        elif t == "countdown":
            self._draw_countdown(el, real, x0, y0, x1, y1, zz, fargs, tags)

        elif t == "gallery":
            self._draw_gallery(el, real, x0, y0, x1, y1, zz, tags)

        elif t == "bloglist":
            self._draw_bloglist(el, real, x0, y0, x1, y1, zz, fargs, tags)

        elif t == "webring":
            c.create_rectangle(x0, y0, x1, y1, fill=el["bg"], outline="", tags=tags)
            self._bevel(x0, y0, x1 - 1, y1 - 1, tags, width=2, fill=None)
            self._bevel(x0 + 2, y0 + 2, x1 - 3, y1 - 3, tags, raised=False, width=2, fill=None)
            fnt = self.tkfont(page["font"], 13 * zz)
            fntb = self.tkfont(page["font"], 13 * zz, True)
            my = (y0 + y1) / 2
            c.create_text((x0 + x1) / 2, my - 11 * zz, text=f"This site is a proud member of the {el['name']} webring!",
                          fill=el["color"], font=fnt, tags=tags, width=max(1, el["w"] - 12), justify="center")
            c.create_text((x0 + x1) / 2, my + 13 * zz, text="[ << Prev | Ring Home | Next >> ]",
                          fill=el["color"], font=fntb, tags=tags)

    # ---- drawing the newer elements
    def _gradient_bar(self, x0, y0, x1, y1, c1, c2, tags):
        a, b = art._hex(c1), art._hex(c2)
        n = max(8, int((x1 - x0) / 4))
        for i in range(n):
            f = i / max(1, n - 1)
            col = "#%02x%02x%02x" % tuple(int(a[k] + (b[k] - a[k]) * f) for k in range(3))
            self.canvas.create_rectangle(x0 + (x1 - x0) * i / n, y0, x0 + (x1 - x0) * (i + 1) / n, y1, fill=col,
                                         outline="", tags=tags)

    def _draw_window(self, el, real, x0, y0, x1, y1, z, fargs, tags):
        c = self.canvas
        b2 = max(1, round(2 * z))
        self._bevel(x0, y0, x1 - 1, y1 - 1, tags, raised=True, width=b2, fill=GRAY, light="#dfdfdf", dark="#000000")
        tx0, ty0, tx1 = x0 + 4 * z, y0 + 4 * z, x1 - 4 * z
        ty1 = ty0 + 18 * z
        tc = el.get("title_color") or NAVY
        light = self._shade(tc, 1.45)
        self._gradient_bar(tx0, ty0, tx1, ty1, tc, light, tags)
        bx = tx1
        if el.get("buttons"):
            for glyph in ("X", "\u25a1", "_"):
                bx0, bx1 = bx - 18 * z, bx - 2 * z
                self._bevel(bx0, ty0 + 2 * z, bx1, ty1 - 2 * z, tags, width=1, fill=GRAY, dark="#000000")
                c.create_text((bx0 + bx1) / 2, (ty0 + ty1) / 2, text=glyph, fill="#000000", tags=tags,
                              font=self.tkfont("Verdana", 10 * z, True))
                bx = bx0
        c.create_text(tx0 + 4 * z, (ty0 + ty1) / 2, text=el["title"], anchor="w", fill="#ffffff", tags=tags,
                      font=self.tkfont("Verdana", 12 * z, True), width=max(1, bx - tx0 - 8 * z))
        by0, bx0_, bx1_, by1 = ty1 + 2 * z, x0 + 4 * z, x1 - 4 * z, y1 - 4 * z
        self._bevel(bx0_, by0, bx1_, by1, tags, raised=False, width=b2, fill=el.get("body_bg") or WHITE,
                    light=WHITE, dark=DARK)
        if el.get("text"):
            self._draw_rich(el, bx0_ + 8 * z, by0 + 8 * z, bx1_ - bx0_ - 16 * z, fargs,
                            el.get("color") or self.page["text_color"], "left", tags)

    def _draw_table(self, el, real, x0, y0, x1, y1, z, tags):
        c = self.canvas
        rows = model.table_rows(real)
        nr, nc = len(rows), len(rows[0])
        style = el.get("border", "3D")
        bc = el.get("border_color") or GRAY
        bw = int(el["border_width"]) if style == "3D" else (1 if style == "thin" else 0)
        sp = max(1, round(2 * z)) if style == "3D" else 0
        if style == "3D":
            self._bevel(x0, y0, x1 - 1, y1 - 1, tags, raised=True, width=bw, fill=None,
                        light=self._shade(bc, 1.6), dark=self._shade(bc, 0.4))
        cw = max(2, ((x1 - x0) - 2 * bw - sp * (nc + 1)) / nc)
        ch = max(2, ((y1 - y0) - 2 * bw - sp * (nr + 1)) / nr)
        align = el.get("align", "left")
        anchor = {"left": "w", "right": "e"}.get(align, "center")
        for i, row in enumerate(rows):
            head = i == 0 and el.get("header")
            odd = (i - (1 if el.get("header") else 0)) % 2 == 1
            fill = (el.get("header_bg") or NAVY) if head else (
                (el.get("stripe") if odd and el.get("stripe") else el.get("bg")) or "")
            color = (el.get("header_color") or WHITE) if head else (el.get("color") or self.page["text_color"])
            fnt = self.tkfont(el.get("font", ""), el.get("size", 14), el.get("bold") or head, el.get("italic"))
            for j, text in enumerate(row):
                cx0 = x0 + bw + sp + j * (cw + sp)
                cy0 = y0 + bw + sp + i * (ch + sp)
                cx1, cy1 = cx0 + cw, cy0 + ch
                if fill:
                    c.create_rectangle(cx0, cy0, cx1, cy1, fill=fill, outline="", tags=tags)
                if style == "3D":
                    self._bevel(cx0, cy0, cx1, cy1, tags, raised=False, width=1, fill=None,
                                light=self._shade(bc, 1.6), dark=self._shade(bc, 0.4))
                elif style == "thin":
                    c.create_rectangle(cx0, cy0, cx1, cy1, outline=bc, tags=tags)
                if text:
                    tx = {"w": cx0 + 4 * z, "e": cx1 - 4 * z}.get(anchor, (cx0 + cx1) / 2)
                    c.create_text(tx, (cy0 + cy1) / 2, text=text, anchor=anchor, fill=color, font=fnt, tags=tags,
                                  width=max(1, cw - 8 * z), justify=align if align != "center" else "center")

    def _draw_list(self, el, real, x0, y0, x1, y1, z, fargs, tags):
        c = self.canvas
        kind = el.get("bullet", "star")
        real_b = max(8, round(int(real.get("size", 16)) * 0.95))
        bsize = max(4, round(real_b * z))
        fnt = self.tkfont(*fargs)
        color = el.get("color") or self.page["text_color"]
        lh = max(fnt.metrics("linespace"), bsize)
        gap = int(real.get("spacing", 6)) * z
        photos, dur, ids = None, 100, []
        if kind != "number":
            frames, dur = art.bullet_frames(kind, real_b)
            photos = self.frames_photos(("bullet", kind, real_b, bsize), frames, bsize, bsize, smooth=True)
        y = y0
        for i, text in enumerate(model.list_items(real)):
            cy = y + lh / 2
            if photos:
                ids.append(c.create_image(x0, cy, image=photos[0], anchor="w", tags=tags))
            else:
                c.create_text(x0, cy, text=f"{i + 1}.", anchor="w", fill=color, tags=tags,
                              font=self.tkfont(fargs[0], fargs[1], True, fargs[3]))
            c.create_text(x0 + bsize + 8 * z, cy, text=text, anchor="w", fill=color, font=fnt, tags=tags,
                          width=max(1, x1 - x0 - bsize - 8 * z))
            y += lh + gap
        if photos:
            self._anim_frames(el, ids, photos, dur)

    def _draw_bloglist(self, el, real, x0, y0, x1, y1, z, fargs, tags):
        c = self.canvas
        page = self.page
        entries = model.blog_entries(self.project, real)
        color = el.get("color") or page["text_color"]
        fam, px, bold, italic = fargs
        if not entries:
            c.create_rectangle(x0, y0, x1, y1, outline=DARK, dash=(4, 3), tags=tags)
            msg = ("Blog Posts\n(no blog yet - make one with Pages > + Add > New Blog)" if entries is None
                   else "Blog Posts\n(no posts yet - add one with Pages > + Add > New Blog Post)")
            self._center_text(x0, y0, x1, y1, msg, self.tkfont(fam, max(6, round(12 * z)), False, True), color,
                              tags)
            return
        kind = el.get("bullet", "arrow")
        real_b = max(8, round(int(real.get("size", 18)) * 0.95))
        bsize = max(4, round(real_b * z))
        photos, dur, ids = None, 100, []
        if kind != "number":
            frames, dur = art.bullet_frames(kind, real_b)
            photos = self.frames_photos(("bullet", kind, real_b, bsize), frames, bsize, bsize, smooth=True)
        tfont = self.tkfont(fam, px, bold, italic, True)
        dfont = self.tkfont(fam, max(4, round(px * 0.8)))
        xfont = self.tkfont(fam, max(4, round(px * 0.85)))
        link = page["link_color"]
        tx = x0 + bsize + 8 * z
        width = max(10, x1 - tx)
        gap = int(real.get("spacing", 12)) * z
        y = y0
        for i, (_post, title, date, excerpt) in enumerate(entries):
            lh = tfont.metrics("linespace")
            if photos:
                ids.append(c.create_image(x0, y + lh / 2, image=photos[0], anchor="w", tags=tags))
            else:
                c.create_text(x0, y, text=f"{i + 1}.", anchor="nw", fill=color, tags=tags,
                              font=self.tkfont(fam, px, True, italic))
            lines = self._wrap_lines(title, tfont, width) or [""]
            for line in lines:
                c.create_text(tx, y, text=line, anchor="nw", fill=link, font=tfont, tags=tags)
                y += lh
            if date:
                dtext = f"- {date}"
                lw = tfont.measure(lines[-1]) + dfont.measure(" ")
                if lw + dfont.measure(dtext) <= width:
                    c.create_text(tx + lw, y - lh / 2, text=dtext, anchor="w", fill=color, font=dfont, tags=tags)
                else:
                    c.create_text(tx, y, text=dtext, anchor="nw", fill=color, font=dfont, tags=tags)
                    y += dfont.metrics("linespace")
            if excerpt:
                y += 2 * z
                xl = xfont.metrics("linespace")
                xlines = self._wrap_lines(excerpt, xfont, width) or [""]
                for line in xlines:
                    c.create_text(tx, y, text=line, anchor="nw", fill=color, font=xfont, tags=tags)
                    y += xl
                more, lw = "Read more", xfont.measure(xlines[-1] + " ")
                ufont = self.tkfont(fam, max(4, round(px * 0.85)), False, False, True)
                if lw + ufont.measure(more) <= width:
                    c.create_text(tx + lw, y - xl, text=more, anchor="nw", fill=link, font=ufont, tags=tags)
                else:
                    c.create_text(tx, y, text=more, anchor="nw", fill=link, font=ufont, tags=tags)
                    y += xl
            y += gap
        if photos:
            self._anim_frames(el, ids, photos, dur)
        need = int((y - gap - y0) / z) + 4
        if need > real["h"]:  # more posts than room: grow, so nothing gets cut off on the web page
            real["h"] = need
            self.mark_dirty()
            self.after_idle(lambda: (self._grow_page(real), self.redraw()))

    def _countdown_now(self, real):
        """(before, number, after) as the countdown shows it right now."""
        n = model.days_until(real.get("date", ""))
        before, num, after = model.countdown_words(real, n)
        if n and n > 0 and real.get("show") == "days + time":
            import datetime as _dt
            target = _dt.datetime.fromisoformat(real["date"].strip())
            secs = max(0, int((target - _dt.datetime.now()).total_seconds()))
            num = f"{secs // 86400}d {secs // 3600 % 24:02d}h {secs // 60 % 60:02d}m {secs % 60:02d}s"
            after = model.countdown_after_time(real)
        return before, num, after, n

    def _draw_countdown(self, el, real, x0, y0, x1, y1, z, fargs, tags):
        c = self.canvas
        fnt = self.tkfont(*fargs)
        color = el.get("color") or self.page["text_color"]
        before, num, after, n = self._countdown_now(real)
        gap = 8 * z
        style = real.get("style", "text")
        digits = style != "text" and n and n > 0 and real.get("show") != "days + time"
        parts = []  # (kind, value, width)
        if before:
            parts.append(("text", before, fnt.measure(before)))
        if digits:
            hh = max(12, min(int(real["h"]) - 8, int(real.get("size", 22)) + 8))
            img = art.counter_image(int(num), len(num), style, hh)
            w, h = max(1, round(img.width * z)), max(1, round(img.height * z))
            ph = self.photo(("cdimg", num, style, hh, w), lambda: ImageTk.PhotoImage(img.resize((w, h), Image.NEAREST)))
            parts.append(("img", ph, w))
        elif num:
            parts.append(("num", num, fnt.measure(num)))
        if after:
            parts.append(("text", after, fnt.measure(after)))
        total = sum(p[2] for p in parts) + gap * max(0, len(parts) - 1)
        align = el.get("align", "center")
        x = {"left": x0, "right": x1 - total}.get(align, (x0 + x1 - total) / 2)
        cy = (y0 + y1) / 2
        num_item = None
        for kind, val, w in parts:
            if kind == "img":
                c.create_image(x, cy, image=val, anchor="w", tags=tags)
            else:
                it = c.create_text(x, cy, text=val, anchor="w", fill=color, font=fnt, tags=tags)
                if kind == "num":
                    num_item = it
            x += w + gap
        if num_item and real.get("show") == "days + time":
            state = {"s": None}

            def tick(_t, item=num_item, r=dict(real)):
                sec = int(time.time())
                if sec != state["s"]:
                    state["s"] = sec
                    self.canvas.itemconfigure(item, text=self._countdown_now(r)[1])
            self._anims[el["id"]] = tick

    def _draw_gallery(self, el, real, x0, y0, x1, y1, z, tags):
        c = self.canvas
        pics = real.get("pictures") or []
        if el.get("bg"):
            c.create_rectangle(x0, y0, x1, y1, fill=el["bg"], outline="", tags=tags)
        if not pics:
            c.create_rectangle(x0, y0, x1, y1, fill="#e0e0e0", outline="#808080", dash=(4, 2), tags=tags)
            self._center_text(x0, y0, x1, y1, "Double-click to add pictures\n(or drop them here)",
                              self.tkfont("Arial", 12), "#404040", tags)
            return
        cw, ch, pos, _ = model.gallery_layout(real)
        frame = real.get("frame", "3D")
        bw = model.GALLERY_FRAME_WIDTH.get(frame, 0)
        fc = real.get("frame_color") or GRAY
        for path, (px, py) in zip(pics, pos):
            cx0, cy0 = x0 + px * z, y0 + py * z
            cx1, cy1 = cx0 + cw * z, cy0 + ch * z
            b = max(1, round(bw * z)) if bw else 0
            if frame in ("3D", "sunken"):
                self._bevel(cx0, cy0, cx1 - 1, cy1 - 1, tags, raised=frame == "3D", width=b, fill=fc,
                            light=self._shade(fc, 1.6), dark=self._shade(fc, 0.4))
            elif frame == "solid":
                c.create_rectangle(cx0, cy0, cx1 - 1, cy1 - 1, fill=fc, outline="", tags=tags)
            tw, th = max(1, int(cx1 - cx0 - 2 * b)), max(1, int(cy1 - cy0 - 2 * b))
            try:
                mt = os.path.getmtime(path)

                def make(path=path, tw=tw, th=th):
                    frames, _ = imagefx.load(path)
                    return ImageTk.PhotoImage(ImageOps.fit(frames[0].convert("RGB"), (tw, th), Image.LANCZOS))
                c.create_image(cx0 + b, cy0 + b, image=self.photo(("gthumb", path, mt, tw, th), make), anchor="nw",
                               tags=tags)
            except Exception:
                c.create_rectangle(cx0 + b, cy0 + b, cx1 - b, cy1 - b, fill="#e0e0e0", outline="", tags=tags)
                self._center_text(cx0, cy0, cx1, cy1, "missing", self.tkfont("Arial", 10), "#800000", tags)

    def _draw_rich(self, el, x0, y0, width, fargs, color, align, tags, measure=False):
        """Lay out formatted text (bold/italic/underline/links) word by word.
        With measure=True nothing is drawn; it just returns how tall the text is."""
        c = self.canvas
        fam, px, bold, italic = fargs
        width = max(8, width)

        def fnt(st):
            return self.tkfont(fam, px, bold or st.get("b"), italic or st.get("i"),
                               bool(st.get("u") or st.get("link")))
        lines, lw, wrapped = [[]], 0, False
        for text, st in model.rich_runs(el):
            f = fnt(st)
            for tok in re.split(r"(\n| )", text):
                if not tok:
                    continue
                if tok == "\n":
                    lines.append([])
                    lw, wrapped = 0, False
                    continue
                w = f.measure(tok)
                if tok == " " and not lines[-1] and wrapped:
                    continue
                if tok != " " and lines[-1] and lw + w > width:
                    lines.append([])
                    lw, wrapped = 0, True
                lines[-1].append((tok, st, f, w))
                lw += w
        base_lh = fnt({}).metrics("linespace")
        y = y0
        for line in lines:
            while line and line[-1][0] == " ":
                line = line[:-1]
            total = sum(t[3] for t in line)
            x = {"left": x0, "right": x0 + width - total}.get(align, x0 + (width - total) / 2)
            for tok, st, f, w in line:
                if measure:
                    break
                if tok != " " or st.get("u") or st.get("link"):
                    c.create_text(x, y, text=tok, font=f, anchor="nw", tags=tags,
                                  fill=self.page["link_color"] if st.get("link") else color)
                x += w
            lh = max([t[2].metrics("linespace") for t in line] or [base_lh])
            y += max(lh, px * 1.3) if measure else lh  # web pages space lines at 1.3 x the size
        return y - y0

    @staticmethod
    def _shade(color, k):
        try:
            r, g, b = art._hex(color)
        except Exception:
            r, g, b = 192, 192, 192
        f = (lambda v: min(255, int(v + (255 - v) * (k - 1)))) if k > 1 else (lambda v: int(v * k))
        return "#%02x%02x%02x" % (f(r), f(g), f(b))

    def draw_selection(self):
        c = self.canvas
        c.delete("sel")
        el = self.sel_el()
        self._highlight_layers()
        if not el:
            return
        group = self.sel_els()
        if len(group) > 1:
            for g in group:
                x0, y0 = self.to_canvas(g["x"], g["y"])
                x1, y1 = x0 + g["w"] * self.zoom, y0 + g["h"] * self.zoom
                c.create_rectangle(x0 - 1, y0 - 1, x1 + 1, y1 + 1, outline="#ffffff", tags="sel")
                c.create_rectangle(x0 - 1, y0 - 1, x1 + 1, y1 + 1, dash=(3, 3), tags="sel",
                                   outline="#ff0000" if g.get("locked") else "#0000ff" if g is el else "#000000")
            bx0, by0, bx1, by1 = self._bounds(group)
            x0, y0 = self.to_canvas(bx0, by0)
            x1, y1 = self.to_canvas(bx1, by1)
            c.create_rectangle(x0 - 4, y0 - 4, x1 + 4, y1 + 4, outline="#ff00ff", dash=(6, 3), tags="sel")
            return
        x0, y0 = self.to_canvas(el["x"], el["y"])
        x1, y1 = x0 + el["w"] * self.zoom, y0 + el["h"] * self.zoom
        c.create_rectangle(x0 - 1, y0 - 1, x1 + 1, y1 + 1, outline="#ffffff", tags="sel")
        c.create_rectangle(x0 - 1, y0 - 1, x1 + 1, y1 + 1, outline="#ff0000" if el.get("locked") else "#000000",
                           dash=(3, 3), tags="sel")
        if el.get("locked") or el.get("hidden"):
            return
        for name, (hx, hy) in self._handles(el).items():
            c.create_rectangle(hx - HANDLE / 2, hy - HANDLE / 2, hx + HANDLE / 2, hy + HANDLE / 2,
                               fill=NAVY, outline=WHITE, tags="sel")

    @staticmethod
    def _bounds(els):
        return (min(e["x"] for e in els), min(e["y"] for e in els), max(e["x"] + e["w"] for e in els),
                max(e["y"] + e["h"] for e in els))

    def _handles(self, el):
        x0, y0 = self.to_canvas(el["x"], el["y"])
        x1, y1 = x0 + el["w"] * self.zoom, y0 + el["h"] * self.zoom
        xm, ym = (x0 + x1) / 2, (y0 + y1) / 2
        return {"nw": (x0, y0), "n": (xm, y0), "ne": (x1, y0), "e": (x1, ym),
                "se": (x1, y1), "s": (xm, y1), "sw": (x0, y1), "w": (x0, ym)}

    # ------------------------------------------------------------ animation
    def _animate(self):
        self._deliver_thumbs()
        t = (time.time() - self._t0) * 1000
        for fn in list(self._anims.values()):
            try:
                fn(t)
            except tk.TclError:
                pass
        self.after(50, self._animate)

    # ------------------------------------------------------------ canvas mouse
    def _hit(self, px, py):
        for el in reversed(self.page["elements"]):
            if el.get("hidden") or el.get("locked"):
                continue
            if el["x"] - 2 <= px <= el["x"] + el["w"] + 2 and el["y"] - 2 <= py <= el["y"] + el["h"] + 2:
                return el
        return None

    def _hit_handle(self, ex, ey):
        el = self.sel_el()
        if not el or el.get("locked") or el.get("hidden"):
            return None
        cx, cy = self.canvas.canvasx(ex), self.canvas.canvasy(ey)
        for name, (hx, hy) in self._handles(el).items():
            if abs(cx - hx) <= HANDLE and abs(cy - hy) <= HANDLE:
                return name
        return None

    CURSORS = {"nw": "top_left_corner", "ne": "top_right_corner", "sw": "bottom_left_corner",
               "se": "bottom_right_corner", "n": "top_side", "s": "bottom_side", "e": "right_side",
               "w": "left_side"}

    def _on_hover(self, e):
        px, py = self.to_page(e.x, e.y)
        self.coords.configure(text=f"x: {int(px)}   y: {int(py)}")
        if self._act:
            return
        h = self._hit_handle(e.x, e.y)
        if h:
            self.canvas.configure(cursor=self.CURSORS[h])
        elif self._page_grip_hit(e.x, e.y):
            self.canvas.configure(cursor="sb_v_double_arrow")
        elif self._hit(px, py):
            self.canvas.configure(cursor="fleur")
        else:
            self.canvas.configure(cursor="arrow")

    def _on_press(self, e):
        self.canvas.focus_set()
        shift = bool(e.state & 0x1)
        h = None if (shift or self.extra) else self._hit_handle(e.x, e.y)
        px, py = self.to_page(e.x, e.y)
        if not h and self._page_grip_hit(e.x, e.y):
            self._act = dict(mode="length", start=self.page["height"], py=py, new=self.page["height"],
                             changed=False)
            self.hint("Drag down to make the page longer, up to make it shorter.")
            return
        if h:
            el = self.sel_el()
        else:
            el = self._hit(px, py)
            if not el:  # empty spot: drag a box to select several things
                base = [x["id"] for x in self.sel_els()] if shift else []
                if self.selected and not shift:
                    self.select_none()
                self._act = dict(mode="band", px=px, py=py, base=base, changed=False)
                return
            if shift:
                self._toggle_sel(el)
                self._act = None
                return
            if el["id"] not in [x["id"] for x in self.sel_els()]:
                self.selected = el["id"]
                self.draw_selection()
                self.show_props()
        group = [el] if h else [x for x in self.sel_els() if not x.get("locked")]
        self._act = dict(mode="resize" if h else "move", handle=h, el=el, px=px, py=py, group=group,
                         origs={x["id"]: (x["x"], x["y"]) for x in group},
                         orig=(el["x"], el["y"], el["w"], el["h"]), before=self._snapshot(), changed=False)

    def _on_motion(self, e):
        a = self._act
        if not a:
            return
        px, py = self.to_page(e.x, e.y)
        if a["mode"] == "length":  # show where the new bottom will be; applied on release
            low = self._content_bottom()
            new = int(max(low, self.MIN_PAGE_H, min(self.MAX_PAGE_H, a["start"] + py - a["py"])))
            new = (new + 9) // 10 * 10
            a["new"], a["changed"] = new, new != a["start"]
            c = self.canvas
            c.delete("lengthguide")
            ox, oy = self._page_origin()
            y = oy + new * self.zoom
            W = int(self.page["width"]) * self.zoom
            c.create_line(ox, y, ox + W, y, fill="#ff0000", width=2, dash=(6, 3), tags="lengthguide")
            c.create_text(ox + W / 2, y - 4, anchor="s", fill="#ff0000", font=UI_BOLD,
                          text=f" {new} px ", tags="lengthguide")
            c.create_text(ox + W / 2 + 1, y - 3, anchor="s", fill="#ffffff", font=UI_BOLD,
                          text=f" {new} px ", tags="lengthguide")
            c.tag_raise("lengthguide")
            msg = f"New page length: {new} pixels"
            if new == low and a["start"] + py - a["py"] < low:
                msg += "  (can't go shorter: items are in the way)"
            self.hint(msg)
            self._update_scrollregion_for(new)
            return
        if a["mode"] == "band":
            c = self.canvas
            c.delete("band")
            x0, y0 = self.to_canvas(min(a["px"], px), min(a["py"], py))
            x1, y1 = self.to_canvas(max(a["px"], px), max(a["py"], py))
            c.create_rectangle(x0, y0, x1, y1, outline="#ffffff", tags="band")
            c.create_rectangle(x0, y0, x1, y1, outline="#000080", dash=(4, 3), tags="band")
            a["box"] = (min(a["px"], px), min(a["py"], py), max(a["px"], px), max(a["py"], py))
            a["changed"] = True
            return
        dx, dy = px - a["px"], py - a["py"]
        el = a["el"]
        ox, oy, ow, oh = a["orig"]
        if a["mode"] == "move":
            nx, ny = self._snap(ox + dx), self._snap(oy + dy)
            if (nx, ny) == (el["x"], el["y"]):
                return
            ddx, ddy = nx - ox, ny - oy
            for g in a["group"]:
                gx, gy = a["origs"][g["id"]]
                g["x"], g["y"] = gx + ddx, gy + ddy
                if g is not el:
                    self.redraw_element(g)
            if el.get("locked"):  # dragging a locked item in a group moves only the others
                el["x"], el["y"] = ox, oy
            self.hint("Moving...  (tip: arrow keys nudge, Shift+arrows nudge further)")
        else:
            h = a["handle"]
            x0, y0, x1, y1 = ox, oy, ox + ow, oy + oh
            if "w" in h:
                x0 = min(self._snap(ox + dx), x1 - 8)
            if "e" in h:
                x1 = max(self._snap(ox + ow + dx), x0 + 8)
            if "n" in h:
                y0 = min(self._snap(oy + dy), y1 - 8)
            if "s" in h:
                y1 = max(self._snap(oy + oh + dy), y0 + 8)
            keep = (e.state & 0x1) or el["type"] in ("clipart", "badge")
            if keep and len(h) == 2 and ow and oh:  # corner + aspect lock
                ratio = ow / oh
                nw, nh = x1 - x0, y1 - y0
                if nw / max(1, nh) > ratio:
                    nw = int(nh * ratio)
                else:
                    nh = int(nw / ratio)
                if "w" in h:
                    x0 = x1 - nw
                else:
                    x1 = x0 + nw
                if "n" in h:
                    y0 = y1 - nh
                else:
                    y1 = y0 + nh
            new = (int(x0), int(y0), int(x1 - x0), int(y1 - y0))
            if new == (el["x"], el["y"], el["w"], el["h"]):
                return
            el["x"], el["y"], el["w"], el["h"] = new
            self.hint("Resizing...  (hold Shift on a corner to keep the shape)")
        a["changed"] = True
        self.redraw_element(el)
        self._sync_geometry(el)
        self.coords.configure(text=f"x: {el['x']}  y: {el['y']}  {el['w']}x{el['h']}")

    def _on_release(self, e):
        a, self._act = self._act, None
        if a and a["mode"] == "length":
            self.canvas.delete("lengthguide")
            if a["changed"]:
                self.set_page_height(a["new"])
            else:
                self._update_scrollregion()
            return
        if a and a["mode"] == "band":
            self.canvas.delete("band")
            if a["changed"] and a.get("box"):
                bx0, by0, bx1, by1 = a["box"]
                inside = [el["id"] for el in self.page["elements"]
                          if not el.get("hidden") and not el.get("locked")
                          and el["x"] < bx1 and el["x"] + el["w"] > bx0 and el["y"] < by1 and el["y"] + el["h"] > by0]
                self.set_selection(a["base"] + [i for i in inside if i not in a["base"]])
            return
        if not a or not a["changed"]:
            return
        self.undo_stack.append(a["before"])
        self.redo_stack.clear()
        self._undo_key = None
        old_h = self.page["height"]
        for g in a.get("group") or [a["el"]]:
            if a["mode"] == "resize" and g.get("type") == "gallery":
                self._fit_gallery(g)
                self.redraw_element(g)
            self._grow_page(g)
        self.mark_dirty()
        if self.page["height"] != old_h:
            self.redraw()
            if self.sel_el() is None:
                self.show_props()
        self.hint("Click an item to select it. Double-click pictures to pick a file.")

    def _on_double(self, e):
        px, py = self.to_page(e.x, e.y)
        el = self._hit(px, py)
        if not el:
            return
        self._act = None
        if el["type"] == "image":
            self.choose_file(el, "src", "image")
        elif el["type"] == "gallery":
            self.add_gallery_pictures(el)
        elif el["type"] == "music":
            self.choose_file(el, "src", "audio")
        elif getattr(self, "_text_widget", None) is not None:
            w = self._text_widget
            w.focus_set()
            if isinstance(w, tk.Entry):
                w.select_range(0, "end")

    def _on_context(self, e):
        px, py = self.to_page(e.x, e.y)
        el = self._hit(px, py)
        m = tk.Menu(self, tearoff=0, bg=GRAY, activebackground=NAVY, activeforeground=WHITE)
        if el:
            if el["id"] not in [x["id"] for x in self.sel_els()]:
                self.selected = el["id"]
                self.draw_selection()
                self.show_props()
            m.add_command(label="Cut", command=self.cut)
            m.add_command(label="Copy", command=self.copy)
            m.add_command(label="Duplicate", command=self.duplicate)
            m.add_command(label="Delete", command=self.delete_selected)
            m.add_separator()
            m.add_command(label="Bring to Front", command=lambda: self.restack("front"))
            m.add_command(label="Bring Forward", command=lambda: self.restack("up"))
            m.add_command(label="Send Backward", command=lambda: self.restack("down"))
            m.add_command(label="Send to Back", command=lambda: self.restack("back"))
            m.add_separator()
            m.add_command(label="Center Horizontally", command=self.center_selected)
            m.add_cascade(label="Arrange", menu=self._arrange_menu(m))
            if el["type"] in ("image", "clipart", "badge"):
                m.add_command(label="Reset to Natural Size", command=self.natural_size)
            if self.project["pages"][1:]:
                sub = tk.Menu(m, tearoff=0, bg=GRAY, activebackground=NAVY, activeforeground=WHITE)
                for i, pg in enumerate(self.project["pages"]):
                    if i != self.page_idx:
                        sub.add_command(label=pg["title"], command=lambda i=i: self.copy_to_page(i))
                m.add_cascade(label="Copy to Page", menu=sub)
        else:
            self.select_none()
            m.add_command(label="Paste", command=lambda: self.paste(at=(px, py)),
                          state="normal" if self.clipboard else "disabled")
            m.add_command(label="Page Settings", command=self.select_none)
        m.tk_popup(e.x_root, e.y_root)

    def _wheel(self, e, amount):
        if e.state & 0x1:
            self.canvas.xview_scroll(amount, "units")
        else:
            self.canvas.yview_scroll(amount, "units")

    # ------------------------------------------------------------ keys
    def _bind_keys(self):
        def guard(fn):
            def h(e):
                w = self.focus_get()
                if isinstance(w, (tk.Entry, tk.Text, tk.Spinbox, ttk.Entry, ttk.Combobox)):
                    return None
                fn()
                return "break"
            return h

        b = self.bind_all
        b("<Control-n>", lambda e: self.new_site())
        b("<Control-o>", lambda e: self.open_site())
        b("<Control-s>", lambda e: self.save())
        b("<Control-S>", lambda e: self.save_as())
        b("<Control-e>", lambda e: self.export())
        b("<Control-q>", lambda e: self.quit_app())
        b("<F5>", lambda e: self.preview())
        b("<F1>", lambda e: self.show_help())
        for k in ("<Control-plus>", "<Control-equal>", "<Control-KP_Add>"):
            b(k, lambda e: self.zoom_step(1))
        for k in ("<Control-minus>", "<Control-KP_Subtract>"):
            b(k, lambda e: self.zoom_step(-1))
        b("<Control-0>", lambda e: self.set_zoom(1.0))
        b("<Control-z>", guard(self.undo))
        b("<Control-y>", guard(self.redo))
        b("<Control-Z>", guard(self.redo))
        b("<Control-c>", guard(self.copy))
        b("<Control-x>", guard(self.cut))
        b("<Control-v>", guard(self.paste))
        b("<Control-d>", guard(self.duplicate))
        b("<Control-a>", guard(self.select_all))
        b("<Delete>", guard(self.delete_selected))
        b("<BackSpace>", guard(self.delete_selected))
        b("<Escape>", guard(self.select_none))
        b("<Prior>", guard(lambda: self.restack("front")))
        b("<Next>", guard(lambda: self.restack("back")))
        for key, (dx, dy) in {"Left": (-1, 0), "Right": (1, 0), "Up": (0, -1), "Down": (0, 1)}.items():
            b(f"<{key}>", guard(lambda dx=dx, dy=dy: self.nudge(dx, dy)))
            b(f"<Shift-{key}>", guard(lambda dx=dx, dy=dy: self.nudge(dx * GRID * 2, dy * GRID * 2)))

    # ------------------------------------------------------------ edit ops
    def select_none(self):
        self.selected = None
        self.draw_selection()
        self.show_props()

    def nudge(self, dx, dy):
        group = [g for g in self.sel_els() if not g.get("locked")]
        if not group:
            return
        self.push_undo(("nudge", tuple(g["id"] for g in group)))
        for g in group:
            g["x"] += dx
            g["y"] += dy
            self._grow_page(g)
            self.redraw_element(g)
        self.mark_dirty()
        self._sync_geometry(group[0])

    def delete_selected(self):
        group = self.sel_els()
        if not group:
            return
        self.push_undo()
        for el in group:
            self.page["elements"].remove(el)
        self.selected = None
        self.mark_dirty()
        self.redraw()
        self.show_props()
        self.hint("Deleted. (Ctrl+Z brings it back)")

    def copy(self):
        group = self.sel_els()
        if group:
            order = {e["id"]: i for i, e in enumerate(self.page["elements"])}
            self.clipboard = copy.deepcopy(sorted(group, key=lambda g: order[g["id"]]))
            self.hint("Copied. Paste with Ctrl+V - even on another page!")

    def cut(self):
        if self.sel_el():
            self.copy()
            self.delete_selected()

    def paste(self, at=None):
        if not self.clipboard:
            return
        els = copy.deepcopy(self.clipboard)
        for el in els:
            model.renew(el)
        bx0, by0, bx1, by1 = self._bounds(els)
        if at:
            dx = self._snap(at[0] - (bx1 - bx0) / 2) - bx0
            dy = self._snap(at[1] - (by1 - by0) / 2) - by0
        elif any(e["x"] == els[0]["x"] and e["y"] == els[0]["y"] for e in self.page["elements"]):
            dx = dy = GRID * 2
        else:
            dx = dy = 0
        for el in els:
            el["x"] += dx
            el["y"] += dy
        self.clipboard = copy.deepcopy(els)
        self.push_undo()
        for el in els:
            self.page["elements"].append(el)
            self._grow_page(el)
        self.mark_dirty()
        self.redraw()
        self.set_selection([el["id"] for el in els])

    def duplicate(self):
        group = self.sel_els()
        if not group:
            return
        order = {e["id"]: i for i, e in enumerate(self.page["elements"])}
        self.push_undo()
        new_ids = []
        for el in sorted(group, key=lambda g: order[g["id"]]):
            new = copy.deepcopy(el)
            model.renew(new)
            new["x"] += GRID * 2
            new["y"] += GRID * 2
            self.page["elements"].append(new)
            self._grow_page(new)
            new_ids.append(new["id"])
        self.mark_dirty()
        self.redraw()
        self.set_selection(new_ids)

    def copy_to_page(self, idx):
        group = self.sel_els()
        if not group:
            return
        self.push_undo()
        for el in group:
            new = copy.deepcopy(el)
            model.renew(new)
            self.project["pages"][idx]["elements"].append(new)
        self.mark_dirty()
        self.hint(f"Copied to page '{self.project['pages'][idx]['title']}'.")

    def restack(self, where):
        el = self.sel_el()
        if not el:
            return
        els = self.page["elements"]
        group = self.sel_els()
        if len(group) > 1 and where in ("front", "back"):
            self.push_undo()
            keep = [e for e in els if e in group]  # keep their order among themselves
            rest = [e for e in els if e not in group]
            els[:] = rest + keep if where == "front" else keep + rest
            self.mark_dirty()
            self.redraw()
            return
        i = els.index(el)
        self.push_undo()
        els.remove(el)
        if where == "front":
            els.append(el)
        elif where == "back":
            els.insert(0, el)
        elif where == "up":
            els.insert(min(len(els), i + 1), el)
        else:
            els.insert(max(0, i - 1), el)
        self.mark_dirty()
        self.redraw()

    def align(self, kind):
        """Line up the selected items with each other (or with the page, if only one is selected)."""
        group = [g for g in self.sel_els() if not g.get("locked")]
        if not group:
            self.hint("Select some items first (Shift+click, or drag a box around them).")
            return
        first = self.sel_els()[0]
        pw = int(self.page["width"])
        if len(group) == 1 or kind == "center_page":
            rx0, ry0, rx1, ry1 = 0, 0, pw, self.page["height"]
        else:
            rx0, ry0, rx1, ry1 = self._bounds(group)
        if kind in ("dist_h", "dist_v") and len(group) < 3:
            self.hint("Spacing needs 3 or more items selected.")
            return
        self.push_undo()
        if kind == "left":
            for g in group:
                g["x"] = rx0
        elif kind == "right":
            for g in group:
                g["x"] = rx1 - g["w"]
        elif kind == "hcenter":
            for g in group:
                g["x"] = int(round((rx0 + rx1 - g["w"]) / 2))
        elif kind == "top":
            for g in group:
                g["y"] = ry0
        elif kind == "bottom":
            for g in group:
                g["y"] = ry1 - g["h"]
        elif kind == "vmiddle":
            for g in group:
                g["y"] = int(round((ry0 + ry1 - g["h"]) / 2))
        elif kind == "center_page":
            bx0, _, bx1, _ = self._bounds(group)
            dx = int(round((pw - (bx1 - bx0)) / 2)) - bx0
            for g in group:
                g["x"] += dx
        elif kind in ("dist_h", "dist_v"):
            pos, size, lo, hi = ("x", "w", rx0, rx1) if kind == "dist_h" else ("y", "h", ry0, ry1)
            order = sorted(group, key=lambda g: g[pos] + g[size] / 2)
            gap = (hi - lo - sum(g[size] for g in order)) / (len(order) - 1)
            at = lo
            for g in order:
                g[pos] = int(round(at))
                at += g[size] + gap
        elif kind in ("same_w", "same_h", "same_size"):
            for g in group:
                if kind in ("same_w", "same_size"):
                    g["w"] = first["w"]
                if kind in ("same_h", "same_size"):
                    g["h"] = first["h"]
        for g in group:
            self._grow_page(g)
        self.mark_dirty()
        self.redraw()
        if self.sel_el():
            self._sync_geometry(self.sel_el())
        label = next(lbl for k, lbl, _ in art.ALIGN_TOOLS if k == kind)
        self.hint(f"{label}: done." + ("  (Lined up with the page; select more items to line them up with each "
                                       "other.)" if len(group) == 1 and kind not in ("center_page",) else ""))

    def _arrange_menu(self, parent):
        m = tk.Menu(parent, tearoff=0, bg=GRAY, activebackground=NAVY, activeforeground=WHITE)
        self._align_icons = getattr(self, "_align_icons", None) or {
            k: ImageTk.PhotoImage(art.align_icon(k)) for k, _, _ in art.ALIGN_TOOLS}
        names = {"left": "Align Left Edges", "hcenter": "Align Centres", "right": "Align Right Edges",
                 "top": "Align Tops", "vmiddle": "Align Middles", "bottom": "Align Bottoms",
                 "dist_h": "Space Evenly Across", "dist_v": "Space Evenly Down",
                 "center_page": "Centre on Page", "same_w": "Same Width", "same_h": "Same Height",
                 "same_size": "Same Size"}
        for i, (k, _, _) in enumerate(art.ALIGN_TOOLS):
            if i in (6, 8, 9):
                m.add_separator()
            m.add_command(label=names[k], image=self._align_icons[k], compound="left",
                          command=lambda k=k: self.align(k))
        return m

    def _align_buttons(self, parent, kinds, cols=6):
        self._align_icons = getattr(self, "_align_icons", None) or {
            k: ImageTk.PhotoImage(art.align_icon(k)) for k, _, _ in art.ALIGN_TOOLS}
        tips = {k: (lbl, tip) for k, lbl, tip in art.ALIGN_TOOLS}
        for i, k in enumerate(kinds):
            b = tk.Button(parent, image=self._align_icons[k], bg=GRAY, relief="raised", bd=2,
                          activebackground="#d4d0c8", highlightthickness=0, command=lambda k=k: self.align(k))
            b.grid(row=i // cols, column=i % cols, padx=1, pady=1)
            Tooltip(b, f"{tips[k][0]}: {tips[k][1]}")

    def center_selected(self):
        if len(self.sel_els()) > 1:
            self.align("center_page")
            return
        el = self.sel_el()
        if not el:
            return
        self.push_undo()
        el["x"] = (int(self.page["width"]) - el["w"]) // 2
        self.mark_dirty()
        self.redraw_element(el)
        self._sync_geometry(el)

    def natural_size(self):
        el = self.sel_el()
        if not el:
            return
        if el["type"] == "clipart":
            size = art.CLIPART[el["art"]][1]
        elif el["type"] == "badge":
            size = (88, 31)
        else:
            try:
                size = imagefx.source_size(el)  # after any crop or turn
            except (OSError, KeyError, AttributeError, TypeError):
                return
            if el.get("frame", "none") != "none":
                l, t, r, b = imagefx._insets(el["frame"], el.get("frame_size", 10), *size)
                size = (size[0] + l + r, size[1] + t + b)
            mw = int(self.page["width"])
            if size[0] > mw:
                size = (mw, int(size[1] * mw / size[0]))
        self.push_undo()
        el["w"], el["h"] = size
        self._grow_page(el)
        self.mark_dirty()
        self.redraw()
        self._sync_geometry(el)

    # ------------------------------------------------------------ pages
    def _on_page_pick(self, _e=None):
        sel = self.page_list.curselection()
        if sel and sel[0] != self.page_idx:
            self.page_idx = sel[0]
            self.selected = None
            self.theme_var.set(self.page.get("theme", ""))
            self.redraw()
            self.show_props()
            self.canvas.yview_moveto(0)

    def add_page(self):
        name = simpledialog.askstring(APP, "Name of the new page:", parent=self,
                                      initialvalue=f"Page {len(self.project['pages']) + 1}")
        if not name:
            return
        self.push_undo()
        page = self._new_page_like(self.page, name.strip() or "Page")
        self.project["pages"].append(page)
        self.page_idx = len(self.project["pages"]) - 1
        self.selected = None
        self.mark_dirty()
        self.refresh_all()
        self.hint(f"Added page '{name}'. Nav Bars link to every page automatically.")

    def _add_menu(self):
        kw = dict(tearoff=0, bg=GRAY, activebackground=NAVY, activeforeground=WHITE)
        m = tk.Menu(self, **kw)
        m.add_command(label="New Page", command=self.add_page)
        m.add_separator()
        m.add_command(label="New Blog...", command=self.add_blog)
        blog = model.blog_of(self.project, self.page) or (model.blogs(self.project) or [None])[0]
        m.add_command(label=f"New Blog Post in '{blog['title']}'" if blog else "New Blog Post",
                      command=self.add_post, state="normal" if blog else "disabled")
        w = self.page_list
        m.tk_popup(w.winfo_rootx(), w.winfo_rooty() + w.winfo_height())

    def _new_page_like(self, cur, title):
        """A new page with the same look as `cur`, and copies of its Nav Bars."""
        page = model.new_page(title)
        for k in ("theme", "bg_pattern", "bg_image", "bg_mode", "bg_fixed", "bg_color", "text_color", "link_color",
                  "vlink_color", "heading_color", "font", "effect", "width", "layout", "side_size", "top_size",
                  "side_color", "side_pattern", "side_edge"):
            page[k] = cur[k]
        if cur.get("role") == "menu":  # a new ordinary page shouldn't be menu-sized
            page["width"] = model.content_pages(self.project)[0]["width"]
            return page
        for el in cur["elements"]:
            if el["type"] == "navbar":
                n = copy.deepcopy(el)
                model.renew(n)
                page["elements"].append(n)
        return page

    @staticmethod
    def _free_area(page):
        """(x0, y0, x1) of the main writing column: beside any sidebar, below any banner and nav bars."""
        W = int(page["width"])
        x0, y0, x1 = 24, 24, W - 24
        for name, bx0, by0, bx1, by1 in model.layout_boxes(page):
            if name == "top":
                y0 = max(y0, by1 + 20)
            elif bx0 == 0:
                x0 = max(x0, bx1 + 20)
            else:
                x1 = min(x1, bx0 - 20)
        for el in page["elements"]:
            if el["x"] < x1 and el["x"] + el["w"] > x0 and el["y"] + el["h"] + 16 > y0:
                y0 = el["y"] + el["h"] + 16
        return x0, y0, x1

    def add_blog(self):
        name = simpledialog.askstring(APP, "Name of your blog:", parent=self, initialvalue="My Blog")
        if not name or not name.strip():
            return
        name = name.strip()
        self.push_undo()
        blog = self._new_page_like(self.page, name)
        blog["role"] = "blog"
        x0, y0, x1 = self._free_area(blog)
        h = model.new_element("heading", x0, y0)
        h.update(w=x1 - x0, text=name, post_role="title")
        blog["elements"].append(h)
        lst = model.new_element("bloglist", x0, y0 + h["h"] + 20)
        lst.update(w=x1 - x0, blog=blog["id"])
        blog["elements"].append(lst)
        blog["height"] = max(int(blog["height"]), lst["y"] + 400)
        self.project["pages"].append(blog)
        self._make_post(blog, "My first post!", "Welcome to my brand new blog! This is where I'll write about "
                        "what I'm up to. To write a new post, press + Add under Pages and pick New Blog Post. "
                        "Posts are listed on the blog page by themselves, newest first.")
        self.page_idx = self.project["pages"].index(blog)
        self.selected = None
        self.mark_dirty()
        self.refresh_all()
        self.hint(f"Made the blog '{name}' with a first post. Nav Bars link to the blog; "
                  "the blog page lists its posts by itself.")

    def add_post(self):
        blog = model.blog_of(self.project, self.page) or (model.blogs(self.project) or [None])[0]
        if blog is None:
            if messagebox.askyesno(APP, "You don't have a blog yet. Make one now?", parent=self):
                self.add_blog()
            return
        title = simpledialog.askstring(APP, f"Title of your new post in '{blog['title']}':", parent=self,
                                       initialvalue="")
        if not title or not title.strip():
            return
        self.push_undo()
        post = self._make_post(blog, title.strip(), "Write your post here! Tip: press \"Write in a big window\" "
                                                     "on the right to have lots of room.")
        self.page_idx = self.project["pages"].index(post)
        body = next(el for el in post["elements"] if el["type"] == "text" and not el.get("post_role"))
        self.selected = body["id"]
        self.mark_dirty()
        self.refresh_all()
        self.hint(f"Added the post '{title.strip()}'. It's listed on '{blog['title']}' by itself.")

    def _make_post(self, blog, title, text):
        """Make a post page in the blog, dated today, and put it after the blog's other posts."""
        post = self._new_page_like(blog, title)
        today = __import__("datetime").date.today()
        post["blog"], post["date"] = blog["id"], today.isoformat()
        x0, y0, x1 = self._free_area(post)
        w = x1 - x0
        add = post["elements"].append
        h = model.new_element("heading", x0, y0)
        h.update(w=w, h=52, size=30, align="left", text=title, post_role="title")
        add(h)
        d = model.new_element("text", x0, y0 + 56)
        d.update(w=w, h=26, size=13, italic=True, text="Posted on " + model.format_date(today), post_role="date")
        add(d)
        body = model.new_element("text", x0, y0 + 96)
        body.update(w=w, h=260, text=text)
        add(body)
        back = model.new_element("link", x0, y0 + 372)
        back.update(w=240, h=30, style="text", bold=False, text=f"<< Back to {blog['title']}",
                    target="page:" + blog["id"], post_role="back")
        add(back)
        post["height"] = max(600, y0 + 440)
        pages = self.project["pages"]
        last = max([pages.index(p) for p in pages if p.get("blog") == blog["id"]] + [pages.index(blog)])
        pages.insert(last + 1, post)
        return post

    def _post_date_changed(self, page, old):
        """Keep the 'Posted on ...' line in step with the post's date."""
        new = model.post_date(page)
        if not new:
            return
        for el in page["elements"]:
            if el.get("post_role") == "date" and el.get("text") == "Posted on " + model.format_date(old):
                el["text"] = "Posted on " + model.format_date(new)
                el["rich"] = []
        self._refresh_pages()
        self.redraw()

    def duplicate_page(self):
        self.push_undo()
        page = copy.deepcopy(self.page)
        page["id"] = model.uid()
        page["title"] += " (copy)"
        page.pop("role", None)  # only one Menu frame per site
        for el in page["elements"]:
            model.renew(el)
        self.project["pages"].insert(self.page_idx + 1, page)
        self.page_idx += 1
        self.selected = None
        self.mark_dirty()
        self.refresh_all()

    def rename_page(self):
        name = simpledialog.askstring(APP, "New page name:", parent=self, initialvalue=self.page["title"])
        if name and name.strip():
            self.push_undo()
            self._retitle(self.page, name.strip())
            self.mark_dirty()
            self.refresh_all()

    def _retitle(self, page, title):
        """Rename a page; a blog or post's own title heading follows along."""
        old = page["title"]
        page["title"] = title
        for el in page["elements"]:
            if el.get("post_role") == "title" and el.get("text") == old:
                el["text"] = title
        for p in self.project["pages"]:  # "<< Back to My Blog" links
            for el in p["elements"]:
                if el.get("post_role") == "back" and el.get("target") == "page:" + page["id"] \
                        and el.get("text") == f"<< Back to {old}":
                    el["text"] = f"<< Back to {title}"

    def delete_page(self):
        if len(model.content_pages(self.project)) == 1 and self.page in model.content_pages(self.project):
            messagebox.showinfo(APP, "A web site needs at least one page!", parent=self)
            return
        page = self.page
        kids = model.posts(self.project, page) if page.get("role") == "blog" else []
        if kids:
            n = len(kids)
            ans = messagebox.askyesnocancel(
                APP, f"Delete the blog '{page['title']}'?\n\nIt has {n} post{'s' if n != 1 else ''}. "
                     f"Delete {'them' if n != 1 else 'it'} too?\n\nYes: delete the posts as well\n"
                     f"No: keep the posts as ordinary pages", parent=self)
            if ans is None:
                return
        elif not messagebox.askyesno(APP, f"Delete the page '{page['title']}'?", parent=self):
            return
        self.push_undo()
        if page.get("role") == "menu":
            self.project["frames"] = "off"
        for k in kids:
            if ans:
                self.project["pages"].remove(k)
            else:
                k.pop("blog", None)
        self.page_idx = self.project["pages"].index(page)
        del self.project["pages"][self.page_idx]
        self.page_idx = max(0, self.page_idx - 1)
        self.selected = None
        self.mark_dirty()
        self.refresh_all()

    def move_page(self, d):
        i, j = self.page_idx, self.page_idx + d
        pages = self.project["pages"]
        if 0 <= j < len(pages):
            self.push_undo()
            pages[i], pages[j] = pages[j], pages[i]
            self.page_idx = j
            self.mark_dirty()
            self.refresh_all()
            if j == 0 or i == 0:
                self.hint("Note: the first page in the list is your home page (index.html).")

    def set_theme(self, name):
        if name not in model.THEMES:
            return
        self.push_undo()
        model.apply_theme(self.page, name)
        self.mark_dirty()
        self.theme_var.set(name)
        self.redraw()
        self.show_props()
        self.hint(f"Theme '{name}' applied to this page. (Themes > Apply to All Pages to match the rest)")

    # ------------------------------------------------------------ layouts and frames
    def set_layout(self, kind):
        if self.page.get("layout", "none") == kind:
            return
        self.push_undo()
        self.page["layout"] = kind
        self.mark_dirty()
        self.redraw()
        self.after_idle(self.show_props)
        names = {k: lbl for k, lbl, _ in model.PAGE_LAYOUTS}
        self.hint(f"Page layout: {names[kind]}. Change its colour, pattern and size below. "
                  "Drop things on the sidebar like anywhere else.")

    def navbar_to_sidebar(self):
        boxes = {n: (x0, y0, x1, y1) for n, x0, y0, x1, y1 in model.layout_boxes(self.page)}
        if "side" not in boxes:
            return
        x0, y0, x1, y1 = boxes["side"]
        nav = next((e for e in self.page["elements"] if e["type"] == "navbar"), None)
        self.push_undo()
        if nav is None:
            nav = model.new_element("navbar")
            self.page["elements"].append(nav)
        n = max(1, len(model.content_pages(self.project)))
        nav.update(orientation="vertical", x=x0 + 12, y=y0 + 20, w=max(40, x1 - x0 - 24), h=min(n * 44, y1 - y0 - 40))
        self.mark_dirty()
        self.redraw()
        self.selected = nav["id"]
        self.draw_selection()
        self.show_props()
        self.hint("Nav Bar moved into the sidebar and turned to run downwards.")

    def go_to_menu_page(self):
        menu = model.menu_page(self.project)
        if menu:
            self.page_idx = self.project["pages"].index(menu)
            self.selected = None
            self.refresh_all()

    def set_frames(self, mode):
        proj = self.project
        menu = model.menu_page(proj)
        cur = proj.get("frames", "off") if menu else "off"
        if mode == cur:
            return
        if mode == "off":
            if menu is not None:
                r = messagebox.askyesnocancel(
                    APP, "Turn frames off.\n\nDelete the Menu page too?\n\n"
                         "Yes = delete it.  No = keep it as an ordinary page.", parent=self)
                if r is None:
                    return
                self.push_undo()
                if r:
                    proj["pages"].remove(menu)
                else:
                    menu.pop("role", None)
                    menu["width"] = self.page["width"] if self.page is not menu else "800"
            else:
                self.push_undo()
            proj["frames"] = "off"
            self.page_idx = min(self.page_idx, len(proj["pages"]) - 1)
            self.selected = None
            self.mark_dirty()
            self.refresh_all()
            self.hint("Frames are off. Each page stands on its own again.")
            return
        self.push_undo()
        proj["frames"] = mode
        home = model.content_pages(proj)[0]
        created = menu is None
        if created:
            menu = model.new_page("Menu")
            for k in ("theme", "bg_pattern", "bg_image", "bg_mode", "bg_color", "text_color", "link_color",
                      "vlink_color", "heading_color", "font"):
                menu[k] = home[k]
            menu["role"] = "menu"
            heading = model.new_element("heading", 0, 12)
            heading.update(text="Menu", size=24, effect="shadow")
            menu["elements"] += [heading, model.new_element("navbar")]
            proj["pages"].append(menu)
        n = max(1, len(model.content_pages(proj)))
        heading = next((e for e in menu["elements"] if e["type"] == "heading"), None)
        nav = next((e for e in menu["elements"] if e["type"] == "navbar"), None)
        if mode == "left":
            menu["width"], menu["height"] = "180", max(600, n * 44 + 100)
            if heading:
                heading.update(x=10, y=12, w=160, h=40)
            if nav:
                nav.update(orientation="vertical", x=15, y=70, w=150, h=n * 44)
        else:
            menu["width"], menu["height"] = str(home["width"]), 110
            if heading:
                heading.update(x=20, y=8, w=int(home["width"]) - 40, h=40)
            if nav:
                nav.update(orientation="horizontal", x=20, y=60, w=int(home["width"]) - 40, h=40)
        self.mark_dirty()
        self.refresh_all()
        names = {k: lbl for k, lbl, _ in model.FRAME_MODES}
        self.hint(f"Frames: {names[mode]}. " + ("A 'Menu' page was added - it's the frame that stays put. "
                                                "Edit it in the Pages list." if created else ""))

    def theme_all_pages(self):
        cur = self.page
        others = len(self.project["pages"]) - 1
        if not others:
            self.hint("There's only one page, so it already has this look.")
            return
        theme = cur.get("theme") or "(custom)"
        if not messagebox.askyesno(
                APP, f"Are you sure?\n\nThis gives {'the other page' if others == 1 else f'all {others} other pages'} "
                     f"this page's theme ({theme}): its background, colours, font and mouse effect.\n\n"
                     "(You can undo it with Ctrl+Z.)", parent=self):
            return
        self.push_undo()
        for p in self.project["pages"]:
            for k in ("theme", "bg_pattern", "bg_image", "bg_mode", "bg_fixed", "bg_color", "text_color",
                      "link_color", "vlink_color", "heading_color", "font", "effect"):
                p[k] = cur[k]
        self.mark_dirty()
        self.hint("All pages now share this page's look.")

    # ------------------------------------------------------------ properties panel
    def show_props(self):
        self._loading = True
        inner = self.props.inner
        for w in inner.winfo_children():
            w.destroy()
        self._geom_vars = {}
        self._text_widget = None
        self._prop_imgs = []
        el = self.sel_el()
        group = self.sel_els()
        if len(group) > 1:
            self._multi_props(inner, group)
            inner.columnconfigure(1, weight=1)
            self.props.top()
            self._loading = False
            return
        if el:
            spec = model.ELEMENTS[el["type"]]
            self.props_title.winfo_children()[0].configure(text=f" Properties - {spec['label']}")
            tk.Label(inner, text=spec["hint"], bg=GRAY, fg="#404040", wraplength=280, justify="left").grid(
                row=0, column=0, columnspan=2, sticky="w", padx=4, pady=(4, 2))
            schema = spec["schema"] + model.GEOMETRY_SCHEMA
            target = el
        else:
            self.props_title.winfo_children()[0].configure(text=" Page Settings")
            tk.Label(inner, text="Click an item on the page to change it.\nThese settings are for the whole page.",
                     bg=GRAY, fg="#404040", justify="left").grid(row=0, column=0, columnspan=2, sticky="w",
                                                                   padx=4, pady=(4, 2))
            schema = model.PAGE_SCHEMA
            if self.page.get("role") == "menu":
                schema = model.MENU_PAGE_SCHEMA
            elif self.page.get("role") == "blog":
                schema = model.BLOG_SCHEMA
            elif self.page.get("blog"):
                schema = model.POST_SCHEMA
            target = self.page
        row = 1
        for key, kind, label, opts in schema:
            if el and el["type"] == "wordart":
                if key in ("color1", "color2") and el.get("fill") != "custom":
                    continue
                if key == "outline_color" and not el.get("outline"):
                    continue
            if el and el["type"] == "countdown" and key == "style" and el.get("show") == "days + time":
                continue
            if el and el["type"] == "table":
                if key == "border_width" and el.get("border") != "3D":
                    continue
                if key in ("header_bg", "header_color") and not el.get("header"):
                    continue
            if el and el["type"] == "image":
                if key in ("frame_size", "frame_color") and el.get("frame", "none") == "none":
                    continue
                if key == "frame_color" and el.get("frame") in imagefx.FRAMES_WITHOUT_COLOR:
                    continue
            if not el:
                if key == "height" and self.page.get("role") == "menu" and self.project.get("frames") == "top":
                    continue  # "Menu size" sets it
                lay = self.page.get("layout", "none")
                if key.startswith("side_") and lay == "none":
                    continue
                if key == "side_size" and lay not in ("left", "right", "top-left"):
                    continue
                if key == "top_size" and lay not in ("top", "top-left"):
                    continue
                if key in ("layout", "frames"):
                    tk.Frame(inner, height=2, bd=1, relief="sunken").grid(row=row, column=0, columnspan=2,
                                                                          sticky="ew", pady=6, padx=4)
                    row += 1
            if key == "x":
                tk.Frame(inner, height=2, bd=1, relief="sunken").grid(row=row, column=0, columnspan=2,
                                                                      sticky="ew", pady=6, padx=4)
                row += 1
            self._prop_row(inner, row, target, key, kind, label, opts)
            row += 1
        if el:
            tk.Frame(inner, height=2, bd=1, relief="sunken").grid(row=row, column=0, columnspan=2, sticky="ew",
                                                                  pady=6, padx=4)
            row += 1
            bar = tk.Frame(inner, bg=GRAY)
            bar.grid(row=row, column=0, columnspan=2, sticky="w", padx=4)
            for txt, cmd in [("Front", lambda: self.restack("front")), ("Back", lambda: self.restack("back")),
                             ("Centre", self.center_selected), ("Copy", self.duplicate),
                             ("Delete", self.delete_selected)]:
                bevel_button(bar, txt, cmd).pack(side="left", padx=1)
            row += 1
            tk.Label(inner, text="Line up with the page:", bg=GRAY, fg="#404040").grid(
                row=row, column=0, columnspan=2, sticky="w", padx=4, pady=(6, 0))
            row += 1
            ab = tk.Frame(inner, bg=GRAY)
            ab.grid(row=row, column=0, columnspan=2, sticky="w", padx=4, pady=(0, 6))
            self._align_buttons(ab, ["left", "hcenter", "right", "top", "vmiddle", "bottom"])
        inner.columnconfigure(1, weight=1)
        self.props.top()
        self._loading = False

    def _multi_props(self, inner, group):
        self.props_title.winfo_children()[0].configure(text=f" Properties - {len(group)} items")
        kinds = {}
        for g in group:
            label = model.ELEMENTS[g["type"]]["label"]
            kinds[label] = kinds.get(label, 0) + 1
        what = ", ".join(f"{n} {k}" for k, n in kinds.items())
        tk.Label(inner, text=f"Selected: {what}.\nShift+click to add or remove items. Drag any of them to "
                             "move them all.", bg=GRAY, fg="#404040", wraplength=270, justify="left").grid(
            row=0, column=0, columnspan=2, sticky="w", padx=4, pady=(4, 6))
        sections = [("Line up", ["left", "hcenter", "right", "top", "vmiddle", "bottom"]),
                    ("Spread out", ["dist_h", "dist_v", "center_page"]),
                    ("Match size (to the blue-outlined one)", ["same_w", "same_h", "same_size"])]
        row = 1
        for title, kinds_ in sections:
            tk.Label(inner, text=title + ":", bg=GRAY, font=UI_BOLD).grid(row=row, column=0, columnspan=2,
                                                                          sticky="w", padx=4)
            row += 1
            f = tk.Frame(inner, bg=GRAY)
            f.grid(row=row, column=0, columnspan=2, sticky="w", padx=4, pady=(0, 6))
            self._align_buttons(f, kinds_)
            row += 1
        tk.Frame(inner, height=2, bd=1, relief="sunken").grid(row=row, column=0, columnspan=2, sticky="ew",
                                                              pady=6, padx=4)
        row += 1
        bar = tk.Frame(inner, bg=GRAY)
        bar.grid(row=row, column=0, columnspan=2, sticky="w", padx=4)
        for txt, cmd in [("Front", lambda: self.restack("front")), ("Back", lambda: self.restack("back")),
                         ("Copy", self.duplicate), ("Delete", self.delete_selected)]:
            bevel_button(bar, txt, cmd).pack(side="left", padx=1)

    def _prop_row(self, parent, row, target, key, kind, label, opts):
        tk.Label(parent, text=label + ":", bg=GRAY, anchor="e").grid(row=row, column=0, sticky="ne", padx=(4, 4),
                                                                     pady=3)
        cell = tk.Frame(parent, bg=GRAY)
        cell.grid(row=row, column=1, sticky="ew", padx=(0, 6), pady=2)
        val = target.get(key)

        def setter(v):
            self.set_prop(target, key, v)

        if kind == "text":
            var = tk.StringVar(value=val or "")
            e = tk.Entry(cell, textvariable=var, bg=WHITE, relief="sunken", bd=2)
            e.pack(fill="x")
            var.trace_add("write", lambda *a: setter(var.get()))
            if key in ("text", "title") and self._text_widget is None:
                self._text_widget = e

        elif kind == "multiline":
            self._rich_editor(cell, target)

        elif kind == "int":
            lo, hi = opts
            var = tk.StringVar(value=str(val))
            s = tk.Spinbox(cell, from_=lo, to=hi, textvariable=var, width=8, bg=WHITE, relief="sunken", bd=2)
            s.pack(side="left")

            def on_int(*a):
                try:
                    v = int(var.get())
                except ValueError:
                    return
                if v >= lo:  # wait while a number is still being typed ("1" on the way to "150")
                    setter(min(hi, v))
            var.trace_add("write", on_int)
            if key in ("x", "y", "w", "h"):
                self._geom_vars[key] = var

        elif kind == "pageheight":
            lo, hi = opts
            var = tk.StringVar(value=str(val))
            top, btns = tk.Frame(cell, bg=GRAY), tk.Frame(cell, bg=GRAY)
            top.pack(anchor="w")
            btns.pack(anchor="w", pady=(2, 0))
            s = tk.Spinbox(top, from_=lo, to=hi, increment=100, textvariable=var, width=6, bg=WHITE,
                           relief="sunken", bd=2)
            s.pack(side="left")
            tk.Label(top, text="pixels", bg=GRAY).pack(side="left", padx=(3, 0))

            def on_height(*a):
                try:
                    v = int(var.get())
                except ValueError:
                    return
                if lo <= v <= hi and v != self.page["height"]:
                    self.push_undo(("page-height", self.page["id"]))
                    self.page["height"] = v
                    self.mark_dirty()
                    self.redraw()
            var.trace_add("write", on_height)
            for txt, cmd, tip in [("Longer", self.page_longer, "Add 500 pixels to the bottom of the page"),
                                  ("Fit", self.page_fit, "Make the page just long enough for what's on it")]:
                b = bevel_button(btns, txt, cmd, tip=tip)
                b.configure(padx=3)
                b.pack(side="left", padx=(0, 2))

        elif kind == "bool":
            var = tk.BooleanVar(value=bool(val))
            tk.Checkbutton(cell, variable=var, bg=GRAY, activebackground=GRAY,
                           command=lambda: setter(var.get())).pack(side="left")

        elif kind in ("choice", "font", "theme"):
            if kind == "font":
                values = model.FONTS if target is not self.page else model.FONTS[1:]
                shown = val or "(theme default)"
            elif kind == "theme":
                values = list(model.THEMES)
                shown = val
            else:
                values, shown = opts, str(val)
            var = tk.StringVar(value=shown)
            cb = ttk.Combobox(cell, textvariable=var, values=values, state="readonly")
            cb.pack(fill="x")

            def on_choice(_e=None):
                v = var.get()
                if kind == "font" and v == "(theme default)":
                    v = ""
                if kind == "theme":
                    self.after_idle(lambda: self.set_theme(v))
                    return
                if key == "width":
                    v = str(v)
                setter(v)
            cb.bind("<<ComboboxSelected>>", on_choice)

        elif kind == "color":
            self._color_row(cell, target, key, val, opts)

        elif kind in ("image", "audio"):
            top = tk.Frame(cell, bg=GRAY)
            top.pack(fill="x")
            tk.Label(top, text=os.path.basename(val) if val else "(none)", bg=WHITE, relief="sunken", bd=2,
                     anchor="w", width=7).pack(side="left", fill="x", expand=True)
            bevel_button(top, "Browse...", lambda: self.choose_file(target, key, kind)).pack(side="left", padx=2)
            bevel_button(top, "x", lambda: self.set_prop(target, key, "", rebuild=True), tip="Remove").pack(
                side="left")
            if kind == "image" and target is not self.page and val:
                bevel_button(cell, "Use picture's real size", self.natural_size).pack(anchor="w", pady=(2, 0))

        elif kind == "link":
            self._link_row(cell, target, key, val)

        elif kind in ("pagelayout", "frames"):
            if kind == "pagelayout":
                options, cur = model.PAGE_LAYOUTS, val or "none"
            else:
                options, cur = model.FRAME_MODES, self.project.get("frames", "off") if \
                    model.menu_page(self.project) else "off"
            grid = tk.Frame(cell, bg=GRAY)
            grid.pack(anchor="w")
            for i, (k, label, tip) in enumerate(options):
                ph = ImageTk.PhotoImage(art.layout_icon(k, frames=kind == "frames"))
                self._prop_imgs.append(ph)
                on = k == cur
                cmd = (lambda k=k: self.set_layout(k)) if kind == "pagelayout" else (lambda k=k: self.set_frames(k))
                b = tk.Button(grid, image=ph, text=label, compound="top", font=("DejaVu Sans", 7),
                              relief="sunken" if on else "raised", bd=2, bg=NAVY if on else GRAY,
                              fg=WHITE if on else "#000000", activebackground="#d4d0c8", highlightthickness=0,
                              padx=1, pady=1, width=44, command=cmd)
                b.grid(row=i // 3, column=i % 3, padx=1, pady=1)
                Tooltip(b, tip)
            if kind == "pagelayout" and cur in ("left", "right", "top-left"):
                bevel_button(cell, "Nav Bar into sidebar", self.navbar_to_sidebar,
                             tip="Put a Nav Bar down the sidebar (makes one if there isn't one)").pack(
                    anchor="w", pady=(3, 0))
            if kind == "frames":
                if cur != "off":
                    var = tk.BooleanVar(value=bool(self.project.get("frame_border", True)))

                    def on_border():
                        self.push_undo()
                        self.project["frame_border"] = var.get()
                        self.mark_dirty()
                    tk.Checkbutton(cell, text="Frame borders", variable=var, bg=GRAY,
                                   activebackground=GRAY, command=on_border).pack(anchor="w")
                    if self.page.get("role") != "menu":
                        bevel_button(cell, "Edit the Menu frame", self.go_to_menu_page).pack(anchor="w")
                tk.Label(cell, text="(for the whole site)", bg=GRAY, fg="#606060",
                         font=("DejaVu Sans", 8)).pack(anchor="w")

        elif kind == "sidepattern":
            items = [("none", Image.new("RGB", (40, 30), target.get("side_color") or "#000080"), "No pattern")]
            for k, lbl in art.BACKGROUNDS.items():
                tile = art.background(k)
                img = Image.new("RGB", (40, 30), target.get("side_color") or "#000080")
                if tile:
                    for x in range(0, 40, tile.width):
                        for y in range(0, 30, tile.height):
                            img.paste(tile, (x, y))
                items.append((k, img, lbl))
            self._image_grid(cell, items, val or "none", 4, (32, 24),
                             lambda k: self.set_prop(target, "side_pattern", k, rebuild=True))

        elif kind == "menusize":
            mode = self.project.get("frames", "left")
            k, lo, hi, label = ("height", 30, 600, "tall") if mode == "top" else ("width", 60, 500, "wide")
            var = tk.StringVar(value=str(int(target[k])))
            sp = tk.Spinbox(cell, from_=lo, to=hi, increment=10, textvariable=var, width=6, bg=WHITE,
                            relief="sunken", bd=2)
            sp.pack(side="left")
            tk.Label(cell, text=f"pixels {label}", bg=GRAY).pack(side="left", padx=3)

            def on_size(*a):
                try:
                    v = int(var.get())
                except ValueError:
                    return
                if lo <= v <= hi:
                    self.push_undo(("menu-size", target["id"]))
                    target[k] = str(v) if k == "width" else v
                    self.mark_dirty()
                    self.redraw()
            var.trace_add("write", on_size)

        elif kind in ("wa_shape", "wa_fill", "bullet"):
            if kind == "wa_shape":
                items = [(k, wordart.shape_icon(k), lbl, tip) for k, lbl, tip in wordart.SHAPES]
            elif kind == "wa_fill":
                items = [(k, wordart.fill_icon(k, target.get("color1"), target.get("color2")), lbl, lbl)
                         for k, lbl, *_ in wordart.FILLS]
            else:
                items = []
                for k, lbl in art.BULLETS:
                    if k == "number":
                        img = Image.new("RGBA", (24, 24), (0, 0, 0, 0))
                        from PIL import ImageDraw as _D
                        _D.Draw(img).text((2, 4), "1.", font=art.font(15, "bold"), fill=(0, 0, 0))
                    else:
                        img = art.bullet_frames(k, 24)[0][0]
                    items.append((k, img, lbl.split()[-1] if k != "number" else "1. 2.", lbl))
            grid = tk.Frame(cell, bg=GRAY)
            grid.pack(anchor="w")
            cols = 3
            for i, (k, img, lbl, tip) in enumerate(items):
                ph = ImageTk.PhotoImage(img)
                self._prop_imgs.append(ph)
                on = k == val
                b = tk.Button(grid, image=ph, text=lbl, compound="top", font=("DejaVu Sans", 7),
                              relief="sunken" if on else "raised", bd=2, bg=NAVY if on else GRAY,
                              fg=WHITE if on else "#000000", activebackground="#d4d0c8", highlightthickness=0,
                              padx=1, pady=1, width=50,
                              command=lambda k=k: self.set_prop(target, key, k, rebuild=True))
                b.grid(row=i // cols, column=i % cols, padx=1, pady=1)
                Tooltip(b, tip)

        elif kind == "lines":
            box = tk.Text(cell, height=6, width=24, bg=WHITE, relief="sunken", bd=2, wrap="none", undo=True,
                          font=UI_FONT)
            box.insert("1.0", val or "")
            box.pack(fill="x")
            tk.Label(cell, text="One item on each line", bg=GRAY, fg="#606060",
                     font=("DejaVu Sans", 8)).pack(anchor="w")
            box.bind("<KeyRelease>", lambda e: self.set_prop(target, key, box.get("1.0", "end-1c")))
            SpellCheck(self, box, on_change=lambda: self.set_prop(target, key, box.get("1.0", "end-1c")))
            if self._text_widget is None:
                self._text_widget = box

        elif kind == "date":
            self._date_row(cell, target, key, val)

        elif kind == "postdate":
            self._post_date_row(cell, target, key, val)

        elif kind == "blogpick":
            self._blog_pick_row(cell, target, key, val)

        elif kind == "blogposts":
            ps = model.posts(self.project, target)
            tk.Label(cell, text=f"{len(ps)} post{'s' if len(ps) != 1 else ''}", bg=GRAY).pack(side="left")
            bevel_button(cell, "+ New Post", self.add_post, tip="Write a new post for this blog").pack(
                side="left", padx=6)

        elif kind == "cells":
            self._cells_editor(cell, target)

        elif kind == "pictures":
            self._pictures_editor(cell, target)

        elif kind == "picedit":
            self._picedit_row(cell, target)

        elif kind in ("filter", "frame"):
            if kind == "filter":
                items = imagefx.filter_previews(target)
            else:
                items = imagefx.frame_previews(target)
            grid = tk.Frame(cell, bg=GRAY)
            grid.pack(anchor="w")
            labels = {k: lbl for k, lbl, *_ in (imagefx.FILTERS if kind == "filter" else imagefx.FRAMES)}
            cur = val or "none"
            for i, (k, img, tip) in enumerate(items):
                ph = ImageTk.PhotoImage(img)
                self._prop_imgs.append(ph)
                on = k == cur
                b = tk.Button(grid, image=ph, text=labels[k], compound="top", font=("DejaVu Sans", 7),
                              relief="sunken" if on else "raised", bd=2, bg=NAVY if on else GRAY,
                              fg=WHITE if on else "#000000", activebackground="#d4d0c8", highlightthickness=0,
                              padx=1, pady=1, width=50,
                              command=lambda k=k: self._pick_fx(target, key, k))
                b.grid(row=i // 3, column=i % 3, padx=1, pady=1)
                Tooltip(b, tip)
            if kind == "filter" and not target.get("src"):
                tk.Label(cell, text="(choose a picture first)", bg=GRAY, fg="#606060",
                         font=("DejaVu Sans", 8)).pack(anchor="w")

        elif kind == "bgmode":
            cur = val or "tile"
            grid = tk.Frame(cell, bg=GRAY)
            grid.pack(anchor="w")
            for i, (mode, label, _css) in enumerate(model.BG_MODES):
                ph = ImageTk.PhotoImage(art.bg_mode_icon(mode))
                self._prop_imgs.append(ph)
                on = mode == cur
                b = tk.Button(grid, image=ph, text=label, compound="top", font=("DejaVu Sans", 7),
                              relief="sunken" if on else "raised", bd=2, bg=NAVY if on else GRAY,
                              fg=WHITE if on else "#000000", activebackground="#d4d0c8", highlightthickness=0,
                              padx=1, pady=1, width=44,
                              command=lambda m=mode: self.set_prop(target, "bg_mode", m, rebuild=True))
                b.grid(row=i // 3, column=i % 3, padx=1, pady=1)
                Tooltip(b, model.BG_MODE_HINTS[mode])
            if not (target.get("bg_image") or target.get("bg_pattern") not in (None, "", "none")):
                tk.Label(cell, text="(choose a background picture first)", bg=GRAY, fg="#606060",
                         font=("DejaVu Sans", 8)).pack(anchor="w")

        elif kind in ("clipart", "badge", "background"):
            if kind == "clipart":
                items = [(k, art.clipart(k)[0][0], v[0]) for k, v in art.CLIPART.items()]
                cols, size = 3, (40, 40)
            elif kind == "badge":
                items = [(k, art.badge_image(k), f"{v[0].title()} {v[1]}") for k, v in art.BADGES.items()]
                cols, size = 2, (88, 31)
            else:
                items = []
                for k, lbl in art.BACKGROUNDS.items():
                    tile = art.background(k)
                    img = Image.new("RGB", (40, 30), target.get("bg_color", "#ffffff"))
                    if tile:
                        for x in range(0, 40, tile.width):
                            for y in range(0, 30, tile.height):
                                img.paste(tile, (x, y))
                    items.append((k, img, lbl))
                cols, size = 3, (40, 30)
            self._image_grid(cell, items, val, cols, size, lambda k: self._pick_art(target, key, kind, k))

    # ---- countdown date
    def _date_row(self, cell, target, key, val):
        var = tk.StringVar(value=val or "")
        top = tk.Frame(cell, bg=GRAY)
        top.pack(anchor="w")
        tk.Entry(top, textvariable=var, width=11, bg=WHITE, relief="sunken", bd=2).pack(side="left")
        tk.Label(top, text="year-month-day", bg=GRAY, fg="#606060", font=("DejaVu Sans", 8)).pack(side="left",
                                                                                                padx=4)
        info = tk.Label(cell, bg=GRAY, fg="#404040", font=("DejaVu Sans", 8))
        info.pack(anchor="w")
        quick = tk.Frame(cell, bg=GRAY)
        quick.pack(anchor="w", pady=(2, 0))

        def show():
            n = model.days_until(var.get())
            info.configure(text="Not a date yet - like 2026-12-25" if n is None else
                           "That's today!" if n == 0 else f"{abs(n)} day{'s' if abs(n) != 1 else ''} "
                           f"{'from today' if n > 0 else 'ago'}")

        def on_write(*a):
            show()
            if model.days_until(var.get()) is not None:
                self.set_prop(target, key, var.get().strip())
        var.trace_add("write", on_write)
        show()
        today = __import__("datetime").date.today()

        def next_date(m, d):
            dt = today.replace(month=m, day=d)
            return (dt if dt >= today else dt.replace(year=today.year + 1)).isoformat()
        for label, (m, d), words in [("Christmas", (12, 25), ("days until Christmas!", "Merry Christmas!!!")),
                                     ("Halloween", (10, 31), ("days until Halloween!", "Happy Halloween!!!")),
                                     ("New Year", (1, 1), ("days until the New Year!", "Happy New Year!!!"))]:
            def pick(m=m, d=d, words=words):
                self.push_undo()
                target["date"] = next_date(m, d)
                target["after"], target["done"] = words
                self.mark_dirty()
                self.redraw_element(target)
                self.after_idle(self.show_props)
            b = bevel_button(quick, label, pick, tip=f"Count down to {label} (sets the words too)")
            b.configure(padx=3)
            b.pack(side="left", padx=(0, 2))

    def _post_date_row(self, cell, target, key, val):
        var = tk.StringVar(value=val or "")
        top = tk.Frame(cell, bg=GRAY)
        top.pack(anchor="w")
        tk.Entry(top, textvariable=var, width=11, bg=WHITE, relief="sunken", bd=2).pack(side="left")
        info = tk.Label(cell, bg=GRAY, fg="#404040", font=("DejaVu Sans", 8))
        info.pack(anchor="w")

        def show():
            d = model.post_date({"date": var.get()})
            info.configure(text=model.format_date(d) if d else "Not a date - like 2026-12-25 (year-month-day)")

        def on_write(*a):
            show()
            d = model.post_date({"date": var.get()})
            if d and d.isoformat() != target.get(key):
                old = model.post_date(target)
                self.set_prop(target, key, d.isoformat())
                self._post_date_changed(target, old)
        var.trace_add("write", on_write)
        show()

        def today():
            var.set(__import__("datetime").date.today().isoformat())
        b = bevel_button(top, "Today", today, tip="Date the post today")
        b.configure(padx=3)
        b.pack(side="left", padx=4)

    def _blog_pick_row(self, cell, target, key, val):
        bl = model.blogs(self.project)
        if not bl:
            tk.Label(cell, text="You don't have a blog yet.", bg=GRAY, fg="#404040").pack(anchor="w")
            bevel_button(cell, "Make a Blog...", self.add_blog).pack(anchor="w", pady=(2, 0))
            return
        titles = [b["title"] for b in bl]
        cur = model.find_page(self.project, val) if val else None
        if cur not in bl:
            cur = bl[0]
        var = tk.StringVar(value=cur["title"])
        cb = ttk.Combobox(cell, textvariable=var, values=titles, state="readonly")
        cb.pack(fill="x")

        def pick(_e=None):
            b = bl[titles.index(var.get())]
            self.set_prop(target, key, b["id"])
            if target is self.page:
                self._refresh_pages()
        cb.bind("<<ComboboxSelected>>", pick)

    # ---- table cells
    def _cells_editor(self, cell, el):
        rows = model.table_rows(el)
        el["cells"] = rows
        nc = len(rows[0])
        grid = tk.Frame(cell, bg=GRAY)
        grid.pack(anchor="w")
        width = max(2, min(12, 23 // nc - 1))  # fits the panel with up to 8 columns
        for i, row in enumerate(rows):
            for j, text in enumerate(row):
                var = tk.StringVar(value=text)
                e = tk.Entry(grid, textvariable=var, width=width, bg="#ffffcc" if i == 0 and el.get("header") else WHITE,
                             relief="sunken", bd=1, font=("DejaVu Sans", 8, "bold" if i == 0 and el.get("header")
                                                          else "normal"))
                e.grid(row=i, column=j, padx=0, pady=0, sticky="ew")

                def on_write(*a, i=i, j=j, var=var):
                    if self._loading or el["cells"][i][j] == var.get():
                        return
                    self.push_undo(("cell", el["id"], i, j))
                    el["cells"][i][j] = var.get()
                    self.mark_dirty()
                    self.redraw_element(el)
                    if i == 0:
                        self._update_layer_name(el)
                var.trace_add("write", on_write)
                if i == 0 and j == 0 and self._text_widget is None:
                    self._text_widget = e
        bar = tk.Frame(cell, bg=GRAY)
        bar.pack(anchor="w", pady=(3, 0))
        for txt, cmd, tip in [("+ Row", lambda: self._table_change(el, 1, 0), "Add a row at the bottom"),
                              ("- Row", lambda: self._table_change(el, -1, 0), "Remove the bottom row"),
                              ("+ Col", lambda: self._table_change(el, 0, 1), "Add a column on the right"),
                              ("- Col", lambda: self._table_change(el, 0, -1), "Remove the right-hand column")]:
            b = bevel_button(bar, txt, cmd, tip=tip)
            b.configure(padx=3)
            b.pack(side="left", padx=(0, 2))

    def _table_change(self, el, drows, dcols):
        rows = model.table_rows(el)
        nr, nc = len(rows), len(rows[0])
        if not (1 <= nr + drows <= 40 and 1 <= nc + dcols <= 8):
            self.bell()
            return
        self.push_undo()
        if drows > 0:
            rows.append([""] * nc)
            el["h"] += max(20, el["h"] // max(1, nr))
        elif drows < 0:
            rows.pop()
            el["h"] = max(20, el["h"] - el["h"] // max(1, nr))
        if dcols > 0:
            for r in rows:
                r.append("")
        elif dcols < 0:
            for r in rows:
                r.pop()
        el["cells"] = rows
        self._grow_page(el)
        self.mark_dirty()
        self.redraw()
        self.after_idle(self.show_props)

    # ---- gallery pictures
    def _pictures_editor(self, cell, el):
        pics = el.setdefault("pictures", [])
        lb = tk.Listbox(cell, height=min(8, max(3, len(pics))), bg=WHITE, relief="sunken", bd=2,
                        activestyle="none", selectbackground=NAVY, exportselection=False)
        for p in pics:
            lb.insert("end", os.path.basename(p) + ("" if os.path.isfile(p) else "  (missing!)"))
        lb.pack(fill="x")

        def chosen():
            sel = lb.curselection()
            return sel[0] if sel else None

        def move(d):
            i = chosen()
            if i is None or not 0 <= i + d < len(pics):
                return
            self.push_undo()
            pics[i], pics[i + d] = pics[i + d], pics[i]
            self.mark_dirty()
            self.redraw_element(el)
            self.after_idle(lambda: (self.show_props(), self._select_gallery_row(i + d)))

        def remove():
            i = chosen()
            if i is None:
                return
            self.push_undo()
            del pics[i]
            self._fit_gallery(el)
            self.mark_dirty()
            self.redraw()
            self.after_idle(self.show_props)
        bar = tk.Frame(cell, bg=GRAY)
        bar.pack(anchor="w", pady=(3, 0))
        for txt, cmd, tip in [("Add...", lambda: self.add_gallery_pictures(el), "Add pictures from your computer"),
                              ("Remove", remove, "Take the selected picture out"),
                              ("\u25b2", lambda: move(-1), "Move earlier"), ("\u25bc", lambda: move(1), "Move later")]:
            b = bevel_button(bar, txt, cmd, tip=tip)
            b.configure(padx=3)
            b.pack(side="left", padx=(0, 2))
        tk.Label(cell, text="Clicking a thumbnail on your web page\nshows the full picture.", bg=GRAY,
                 fg="#606060", font=("DejaVu Sans", 8), justify="left").pack(anchor="w")
        self._gallery_list = lb

    def _select_gallery_row(self, i):
        lb = getattr(self, "_gallery_list", None)
        try:
            lb.selection_set(i)
            lb.see(i)
        except (tk.TclError, AttributeError):
            pass

    def _fit_gallery(self, el):
        """Make the gallery exactly as tall as its rows of thumbnails."""
        if el.get("pictures"):
            el["h"] = model.gallery_layout(el)[3]
            self._grow_page(el)

    def add_gallery_pictures(self, el, paths=None):
        if paths is None:
            paths = ask_open_many(self, "Add pictures to the gallery", "Pictures",
                                  ["*.png", "*.gif", "*.jpg", "*.jpeg", "*.bmp", "*.webp", "*.PNG", "*.GIF",
                                   "*.JPG", "*.JPEG"], self.recent_dir)
        if not paths:
            return
        self.recent_dir = os.path.dirname(paths[0])
        self._save_settings()
        self.push_undo()
        el.setdefault("pictures", []).extend(p for p in paths if p not in el["pictures"])
        self._fit_gallery(el)
        self.mark_dirty()
        self.redraw()
        self.after_idle(self.show_props)
        self.hint(f"Gallery: {len(el['pictures'])} pictures.")

    # ---- picture editing
    def _pick_fx(self, el, key, value):
        if el.get(key) == value:
            return
        self.push_undo()
        el[key] = value
        if key == "frame" and value != "none":
            el["frame_color"] = imagefx.FRAME_COLORS[value]
        self.mark_dirty()
        self.redraw_element(el)
        self.after_idle(self.show_props)
        names = {k: lbl for k, lbl, *_ in (imagefx.FILTERS if key == "filter" else imagefx.FRAMES)}
        self.hint(f"{'Filter' if key == 'filter' else 'Frame'}: {names[value]}")

    def _picedit_row(self, cell, el):
        top, bot = tk.Frame(cell, bg=GRAY), tk.Frame(cell, bg=GRAY)
        top.pack(anchor="w")
        bot.pack(anchor="w", pady=(2, 0))
        has = bool(el.get("src"))
        for parent, txt, cmd, tip in [
                (top, "Crop...", lambda: self.crop_picture(el), "Cut away the edges of the picture"),
                (top, "⟲", lambda: self.rotate_picture(el, -90), "Turn left"),
                (top, "⟳", lambda: self.rotate_picture(el, 90), "Turn right"),
                (top, "↔", lambda: self.flip_picture(el, "flip_h"), "Flip left-right (mirror)"),
                (top, "↕", lambda: self.flip_picture(el, "flip_v"), "Flip upside down"),
                (bot, "Undo edits", lambda: self.reset_picture(el), "Remove crop, turns, flips, filter and frame")]:
            b = bevel_button(parent, txt, cmd, tip=tip)
            b.configure(padx=3, state="normal" if has else "disabled")
            b.pack(side="left", padx=(0, 2))

    def _keep_shape(self, el, keep="w"):
        """After a crop or turn, change the picture's height (or width) to match its new shape."""
        try:
            sw, sh = imagefx.source_size(el)
        except (OSError, KeyError):
            return
        l, t, r, b = imagefx._insets(el.get("frame", "none"), el.get("frame_size", 10), el["w"], el["h"]) \
            if el.get("frame", "none") != "none" else (0, 0, 0, 0)
        if keep == "w":
            iw = el["w"] - l - r
            el["h"] = max(8, int(round(iw * sh / max(1, sw))) + t + b)
        else:
            ih = el["h"] - t - b
            el["w"] = max(8, int(round(ih * sw / max(1, sh))) + l + r)

    def rotate_picture(self, el, deg):
        self.push_undo()
        el["rotate"] = (int(el.get("rotate") or 0) + deg) % 360
        cx, cy = el["x"] + el["w"] / 2, el["y"] + el["h"] / 2
        el["w"], el["h"] = el["h"], el["w"]
        el["x"], el["y"] = int(cx - el["w"] / 2), int(cy - el["h"] / 2)
        self._keep_shape(el)
        self._grow_page(el)
        self.mark_dirty()
        self.redraw()
        self.after_idle(self.show_props)

    def flip_picture(self, el, key):
        self.push_undo()
        el[key] = not el.get(key)
        self.mark_dirty()
        self.redraw_element(el)

    def reset_picture(self, el):
        self.push_undo()
        turned = int(el.get("rotate") or 0) % 180 == 90
        el.update(crop=[0, 0, 1, 1], rotate=0, flip_h=False, flip_v=False, filter="none", frame="none")
        if turned:
            el["w"], el["h"] = el["h"], el["w"]
        self._keep_shape(el)
        self.mark_dirty()
        self.redraw()
        self.after_idle(self.show_props)
        self.hint("Picture is back to how it was.")

    def crop_picture(self, el):
        if not el.get("src") or not os.path.isfile(el["src"]):
            return
        CropDialog(self, el)

    def _image_grid(self, parent, items, current, cols, size, on_pick):
        for i, (k, img, tip) in enumerate(items):
            im = img.copy()
            im.thumbnail(size)
            ph = ImageTk.PhotoImage(im)
            self._prop_imgs.append(ph)
            b = tk.Button(parent, image=ph, bg=NAVY if k == current else GRAY, relief="sunken" if k == current
                          else "raised", bd=2, command=lambda k=k: on_pick(k), highlightthickness=0,
                          activebackground="#d4d0c8")
            b.grid(row=i // cols, column=i % cols, padx=1, pady=1)
            Tooltip(b, tip)

    def _pick_art(self, target, key, kind, value):
        if kind == "background":
            self.push_undo()
            target["bg_pattern"] = value
            target["bg_image"] = ""
            target["theme"] = "(custom)"
            self.mark_dirty()
            self.redraw()
            self.after_idle(self.show_props)
            return
        self.push_undo()
        if kind == "clipart" and target.get("art") != value:
            ow, oh = art.CLIPART[target["art"]][1]
            scale = max(0.25, target["w"] / ow)
            nw, nh = art.CLIPART[value][1]
            target["w"], target["h"] = int(nw * scale), int(nh * scale)
        target[key] = value
        self.mark_dirty()
        self.redraw_element(target)
        self.after_idle(self.show_props)

    def _color_row(self, cell, target, key, val, opts):
        page = self.page
        fallback = {"color": page["text_color"]}.get(key)
        if target is not page and key == "color" and target["type"] == "heading":
            fallback = page["heading_color"]
        if target is not page and key == "color" and target["type"] in ("link", "email"):
            fallback = page["link_color"]
        var = tk.StringVar(value=val or "")
        sw = tk.Label(cell, width=3, relief="sunken", bd=2, cursor="hand2")
        sw.pack(side="left")

        def paint():
            v = var.get()
            col = v if v else (fallback if opts == "theme" else None)
            try:
                sw.configure(bg=col or GRAY, text="" if col else "none", fg="#000000")
            except tk.TclError:
                sw.configure(bg=GRAY, text="?")
        paint()
        e = tk.Entry(cell, textvariable=var, width=9, bg=WHITE, relief="sunken", bd=2)
        e.pack(side="left", padx=2)

        def on_write(*a):
            v = var.get().strip()
            if v and not self._valid_color(v):
                return
            paint()
            self.set_prop(target, key, v)
        var.trace_add("write", on_write)

        def pick(_e=None):
            res = colorchooser.askcolor(color=var.get() or fallback or "#ffffff", parent=self,
                                        title="Pick a colour")
            if res and res[1]:
                var.set(res[1])
        sw.bind("<Button-1>", pick)
        bevel_button(cell, "Pick...", pick).pack(side="left")
        if opts in ("theme", "none"):
            bevel_button(cell, "x", lambda: var.set(""),
                         tip="Use theme colour" if opts == "theme" else "No colour (see-through)").pack(side="left",
                                                                                                        padx=1)
        # quick web-safe swatches
        quick = tk.Frame(cell, bg=GRAY)
        quick.pack(side="bottom", anchor="w", pady=(2, 0), before=sw)
        for col in ["#000000", "#ffffff", "#ff0000", "#ffff00", "#00ff00", "#00ffff", "#0000ff", "#ff00ff",
                    "#ff8000", "#800080", "#008000", "#000080", "#808080", "#c0c0c0"]:
            q = tk.Label(quick, bg=col, width=1, relief="raised", bd=1, cursor="hand2")
            q.pack(side="left")
            q.bind("<Button-1>", lambda e, col=col: var.set(col))

    def _valid_color(self, v):
        try:
            self.winfo_rgb(v)
            return True
        except tk.TclError:
            return False

    def _link_choices(self):
        return ["(nothing)"] + [f"Page: {p['title']}" for p in self.project["pages"]] + ["http://", "mailto:"]

    def _link_to_display(self, v):
        if not v:
            return "(nothing)"
        if v.startswith("page:"):
            for p in self.project["pages"]:
                if p["id"] == v[5:]:
                    return f"Page: {p['title']}"
            return "(nothing)"
        return v

    def _link_from_display(self, v):
        v = v.strip()
        if v == "(nothing)":
            return ""
        if v.startswith("Page: "):
            for p in self.project["pages"]:
                if p["title"] == v[6:]:
                    return "page:" + p["id"]
        return v

    def _link_row(self, cell, target, key, val):
        var = tk.StringVar(value=self._link_to_display(val))
        cb = ttk.Combobox(cell, textvariable=var, values=self._link_choices())
        cb.pack(fill="x")
        tk.Label(cell, text="Pick a page, or type a web address", bg=GRAY, fg="#404040",
                 font=("DejaVu Sans", 8)).pack(anchor="w")
        var.trace_add("write", lambda *a: self.set_prop(target, key, self._link_from_display(var.get())))

    # ---- formatted-text editor (B / I / U / Link)
    def _rich_editor(self, cell, target):
        box = RichBox(self, cell, target)
        bevel_button(cell, "Write in a big window \u2197", lambda: self.pop_out_text(target),
                     tip="Opens a big window for writing - handy for long text").pack(anchor="w", pady=(3, 0))
        tk.Label(cell, text="Highlight words, then press B / I / U / Link", bg=GRAY, fg="#404040",
                 font=("DejaVu Sans", 8), wraplength=190, justify="left").pack(anchor="w")
        self._text_widget = box.t

    def rich_changed(self, target, source):
        """A RichBox changed `target`: show it in every other box editing the same thing."""
        for box in list(self._rich_boxes):
            if box is not source and box.target is target and box.alive():
                box.load()
        if source.big and target.get("type") in ("text", "box", "window"):
            self._fit_text_box(target, grow_only=True)

    def pop_out_text(self, target):
        old = self._popouts.get(target["id"])
        if old and old[0].winfo_exists():
            old[0].deiconify()
            old[0].lift()
            old[1].t.focus_set()
            return
        win = tk.Toplevel(self, bg=GRAY)
        win.title(f"Write - {self._layer_name(target)} - {APP}")
        win.geometry("780x580")
        win.minsize(420, 260)
        try:
            win.iconphoto(False, self._keep_icon)
        except (tk.TclError, AttributeError):
            pass
        status = tk.Frame(win, bg=GRAY, bd=1, relief="sunken")
        status.pack(side="bottom", fill="x")
        count = tk.Label(status, bg=GRAY, anchor="w")
        count.pack(side="left", padx=6)
        tk.Label(status, text="Goes straight onto your page.  Right-click a red word for spelling ideas.",
                 bg=GRAY, fg="#404040").pack(side="left", padx=10)
        body = tk.Frame(win, bg=GRAY)
        body.pack(fill="both", expand=True, padx=6, pady=6)
        box = RichBox(self, body, target, big=True)
        self._popouts[target["id"]] = (win, box)

        def words():
            n = len(re.findall(r"\S+", box.t.get("1.0", "end-1c")))
            count.configure(text=f"{n} word{'s' if n != 1 else ''}")
            return n

        box.on_edit = words
        words()

        def close():
            self._popouts.pop(box.target["id"], None)
            win.destroy()

        def fit():
            if box.target.get("type") in ("text", "box", "window"):
                self._fit_text_box(box.target)
                self.hint("The box on your page is now just tall enough for the text.")
        bevel_button(status, "Close", close).pack(side="right", padx=4, pady=2)
        if target.get("type") in ("text", "box", "window"):
            bevel_button(status, "Fit box to text", fit,
                         tip="Make the box on your page exactly as tall as the writing").pack(side="right",
                                                                                              pady=2)
        win.protocol("WM_DELETE_WINDOW", close)
        win.bind("<Escape>", lambda e: close())
        box.t.focus_set()
        box.t.mark_set("insert", "end-1c")
        box.t.see("insert")

    def _rebind_popouts(self):
        """After undo / open, point each pop-out at the element with its id, or close it."""
        found = {el["id"]: el for p in self.project["pages"] for el in p["elements"]}
        for eid, (win, box) in list(self._popouts.items()):
            el = found.get(eid)
            if el is None or not win.winfo_exists():
                self._popouts.pop(eid, None)
                if win.winfo_exists():
                    win.destroy()
            elif el is not box.target:
                box.target = el
                box.load()

    def _fit_text_box(self, el, grow_only=False):
        """Set a text / box / window's height to fit its writing."""
        fargs = (el.get("font", ""), el.get("size", 16), el.get("bold"), el.get("italic"))
        t, w = el["type"], int(el["w"])
        if t == "text":
            pad = 4 if el.get("bg") else 0
            need = self._draw_rich(el, 0, 0, w - pad * 2, fargs, "", el["align"], (), measure=True) + pad * 2 + 4
        elif t == "box":
            bw = int(el["border_width"]) if el["border"] != "none" else 0
            need = self._draw_rich(el, 0, 0, w - 2 * bw - 16, fargs, "", "left", (), measure=True) + 2 * bw + 20
        else:
            need = self._draw_rich(el, 0, 0, w - 24, fargs, "", "left", (), measure=True) + 50
        need = max(20, int(need))
        if need == el["h"] or (grow_only and need < el["h"]):
            return
        if not grow_only:
            self.push_undo()
        delta, bottom = need - el["h"], el["y"] + el["h"]
        el["h"] = need
        page = next((p for p in self.project["pages"] if any(e is el for e in p["elements"])), None)
        if page and delta > 0:  # like a word processor: whatever sits below moves down to make room
            for other in page["elements"]:
                if other is not el and other["y"] >= bottom - 4 and other["x"] < el["x"] + el["w"] \
                        and other["x"] + other["w"] > el["x"]:
                    other["y"] += delta
            low = max(e["y"] + e["h"] for e in page["elements"])
            if low + 20 > int(page["height"]):
                page["height"] = low + 40
        self.mark_dirty()
        if page is self.page:
            self.redraw()
            self._sync_geometry(el)

    def _ask_link(self, current="", parent=None):
        """Small dialog: returns a link target, "" to remove the link, or None if cancelled."""
        parent = parent or self
        win = tk.Toplevel(parent)
        win.title("Make a Link")
        win.configure(bg=GRAY)
        win.transient(parent)
        win.resizable(False, False)
        title_bar(win, "Make a Link").pack(fill="x")
        body = tk.Frame(win, bg=GRAY)
        body.pack(padx=10, pady=8)
        tk.Label(body, text="Link the highlighted words to a page, or type a web address\n"
                            "(like http://www.example.com or mailto:me@example.com):",
                 bg=GRAY, justify="left").pack(anchor="w")
        var = tk.StringVar(value=self._link_to_display(current) if current else "http://")
        cb = ttk.Combobox(body, textvariable=var, values=self._link_choices()[1:], width=44)
        cb.pack(fill="x", pady=6)
        cb.focus_set()
        cb.selection_range(0, "end")
        result = {"v": None}

        def ok(_e=None):
            v = self._link_from_display(var.get())
            result["v"] = "" if v in ("http://", "https://", "mailto:") else v
            win.destroy()

        def remove():
            result["v"] = ""
            win.destroy()
        row = tk.Frame(win, bg=GRAY)
        row.pack(pady=(0, 8))
        bevel_button(row, "OK", ok, width=8).pack(side="left", padx=3)
        if current:
            bevel_button(row, "Remove Link", remove).pack(side="left", padx=3)
        bevel_button(row, "Cancel", win.destroy, width=8).pack(side="left", padx=3)
        cb.bind("<Return>", ok)
        win.bind("<Escape>", lambda e: win.destroy())
        win.update_idletasks()
        win.geometry(f"+{parent.winfo_rootx() + parent.winfo_width() // 2 - win.winfo_width() // 2}"
                     f"+{parent.winfo_rooty() + min(200, parent.winfo_height() // 3)}")
        win.grab_set()
        self.wait_window(win)
        return result["v"]

    def _sync_geometry(self, el):
        if not self._geom_vars or self.sel_el() is not el:
            return
        self._loading = True
        for k, var in self._geom_vars.items():
            if var.get() != str(el[k]):
                var.set(str(el[k]))
        self._loading = False

    def set_prop(self, target, key, value, rebuild=False):
        if self._loading or target.get(key) == value:
            return
        self.push_undo((id(target), key))
        if target is self.page and key == "title":
            self._retitle(target, value)
        target[key] = value
        self.mark_dirty()
        if target is self.page:
            if key in ("bg_pattern", "bg_image", "bg_color", "text_color", "link_color", "vlink_color",
                       "heading_color", "font"):
                if key in ("bg_pattern", "bg_image", "bg_color"):
                    target["theme"] = "(custom)"
                    self.theme_var.set("(custom)")
            if key == "title":
                self._refresh_pages()
            self.redraw()
        else:
            if target.get("type") == "gallery" and key in ("columns", "gap", "w"):
                self._fit_gallery(target)
                self.redraw()
                return
            if key in ("x", "y", "w", "h"):
                old_h = self.page["height"]
                self._grow_page(target)
                if self.page["height"] != old_h:
                    self.redraw()
                    return
            self.redraw_element(target)
            if key in ("text", "label", "name", "art", "preset", "src", "title", "items", "after"):
                self._update_layer_name(target)
        if rebuild:
            self.after_idle(self.show_props)

    def choose_file(self, target, key, kind):
        if kind == "image":
            path = ask_open(self, "Choose a picture", "Pictures",
                            ["*.png", "*.gif", "*.jpg", "*.jpeg", "*.bmp", "*.webp", "*.PNG", "*.GIF", "*.JPG",
                             "*.JPEG"], self.recent_dir)
        else:
            path = ask_open(self, "Choose a music file", "Music",
                            ["*.mid", "*.midi", "*.mp3", "*.ogg", "*.wav", "*.MID", "*.MP3"], self.recent_dir)
        if not path:
            return
        self.recent_dir = os.path.dirname(path)
        self._save_settings()
        if target is not self.page and kind == "image" and not target.get("src"):
            # first picture: size the element to match the picture's shape
            try:
                with Image.open(path) as im:
                    w, h = im.size
                maxw = min(int(self.page["width"]), 400)
                if w > maxw:
                    w, h = maxw, int(h * maxw / w)
                self.push_undo()
                target["w"], target["h"] = max(8, w), max(8, h)
            except OSError:
                messagebox.showerror(APP, "Sorry, that file doesn't look like a picture.", parent=self)
                return
        self.push_undo()
        target[key] = path
        if target is not self.page and kind == "image":
            target.update(crop=[0, 0, 1, 1], rotate=0, flip_h=False, flip_v=False)
        if target is self.page:
            target["theme"] = "(custom)"
        self.mark_dirty()
        if target is self.page:
            self.redraw()
        else:
            self._grow_page(target)
            self.redraw()
        self.after_idle(self.show_props)

    # ------------------------------------------------------------ files
    def _confirm_discard(self):
        if not self.dirty:
            return True
        r = messagebox.askyesnocancel(APP, "Save changes to your site first?", parent=self)
        if r is None:
            return False
        if r:
            return self.save()
        return True

    def new_site(self, sample=False):
        if not self._confirm_discard():
            return
        self.project = model.new_project(sample=sample)
        self.page_idx, self.selected, self.path = 0, None, None
        self.undo_stack.clear()
        self.redo_stack.clear()
        self.mark_dirty(False)
        self.refresh_all()

    def open_site(self):
        if not self._confirm_discard():
            return
        path = ask_open(self, "Open a WebMaker site", "WebMaker sites", ["*" + EXT], self.recent_dir)
        if path:
            self.open_path(path)

    def open_path(self, path):
        try:
            with open(path, encoding="utf-8") as fh:
                proj = json.load(fh)
            if not proj.get("pages"):
                raise ValueError("no pages")
            self.project = model.ensure_defaults(proj)
        except (OSError, ValueError, KeyError, TypeError) as ex:
            messagebox.showerror(APP, f"Couldn't open that file:\n{ex}", parent=self)
            return
        self.path = os.path.abspath(path)
        self.recent_dir = os.path.dirname(self.path)
        self._save_settings()
        self.page_idx, self.selected = 0, None
        self.undo_stack.clear()
        self.redo_stack.clear()
        self.mark_dirty(False)
        self.refresh_all()
        self.hint(f"Opened {os.path.basename(path)}")

    def save(self):
        if not self.path:
            return self.save_as()
        try:
            tmp = self.path + ".tmp"
            with open(tmp, "w", encoding="utf-8") as fh:
                json.dump(self.project, fh, indent=1)
            os.replace(tmp, self.path)
        except OSError as ex:
            messagebox.showerror(APP, f"Couldn't save:\n{ex}", parent=self)
            return False
        self.mark_dirty(False)
        self.hint(f"Saved {self.path}")
        return True

    def save_as(self):
        default = model.slug(self.project["pages"][0]["title"]) + EXT
        path = ask_save(self, "Save your site", default, EXT, self.recent_dir)
        if not path:
            return False
        self.path = path
        self.recent_dir = os.path.dirname(path)
        self._save_settings()
        return self.save()

    def preview(self):
        out = os.path.join(CACHE_DIR, "preview")
        try:
            if os.path.isdir(out):
                shutil.rmtree(out)
            _, files, warnings = export.export_site(self.project, out, preview=True)
        except Exception as ex:
            messagebox.showerror(APP, f"Preview failed:\n{ex}", parent=self)
            return
        target = os.path.join(out, files[self.page["id"]])
        if model.frames_on(self.project):  # show the pages inside their frames
            target = os.path.join(out, "index.html")
        self._open_browser(target)
        self.hint("Opened a preview in your web browser." + (" (some files were missing)" if warnings else ""))

    def _open_browser(self, path):
        url = "file://" + path
        if shutil.which("xdg-open"):
            subprocess.Popen(["xdg-open", url], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        else:
            webbrowser.open(url)

    def export(self):
        base = ask_dir(self, "Choose a folder to put your web site in", self.recent_dir)
        if not base:
            return
        name = model.slug(self.project["pages"][0]["title"]) + "-site"
        out = base
        if os.listdir(base):
            out = os.path.join(base, name)
            if os.path.exists(out) and not messagebox.askyesno(
                    APP, f"The folder\n{out}\nalready exists. Replace the web pages in it?", parent=self):
                return
        try:
            index, files, warnings = export.export_site(self.project, out)
        except Exception as ex:
            messagebox.showerror(APP, f"Export failed:\n{ex}", parent=self)
            return
        self.recent_dir = base
        self._save_settings()
        msg = (f"Your web site is ready!\n\n{out}\n\n{len(files)} page(s) made. Upload everything in that "
               f"folder to any web host (Neocities, a free host, your ISP's space...).")
        if warnings:
            msg += "\n\nWarnings:\n" + "\n".join(warnings[:8])
        msg += "\n\nOpen it in your web browser now?"
        if messagebox.askyesno(APP, msg, parent=self):
            self._open_browser(index)
        self.hint(f"Exported to {out}")

    def quit_app(self):
        if self._confirm_discard():
            self._save_settings()
            self.destroy()

    # ------------------------------------------------------------ help
    def show_help(self):
        win = tk.Toplevel(self)
        win.title("How to use WebMaker 98")
        win.configure(bg=GRAY)
        win.geometry("560x520")
        title_bar(win, "How to use WebMaker 98").pack(fill="x")
        t = tk.Text(win, wrap="word", bg="#ffffe1", relief="sunken", bd=2, padx=10, pady=8,
                    font=("DejaVu Sans", 10))
        t.pack(fill="both", expand=True, padx=6, pady=6)
        t.insert("1.0", HELP_TEXT)
        t.configure(state="disabled")
        bevel_button(win, "OK", win.destroy, width=10).pack(pady=(0, 8))

    def show_about(self):
        from . import __version__
        messagebox.showinfo("About", f"WebMaker 98  (version {__version__})\n\nBuild a totally radical 90s home page\n"
                                     "without writing a single <TAG>.\n\nBest viewed at 800x600.\n\n"
                                     "Copyright (C) 2026 Libre Life\n"
                                     "Free software under the GNU GPL v3 or later.\n"
                                     "https://github.com/librelifecode/webmaker98", parent=self)


HELP_TEXT = """\
ADDING THINGS
  * Drag anything from the Toolbox (left) onto your page. Or just click it to drop it in the middle.
  * The Clip Art tab has animated GIFs and 88x31 badges. The Backgrounds tab has tiled patterns -
    drag one onto the page.

CHANGING THINGS
  * Click an item to select it. Its settings appear on the right - text, colours, fonts, links...
  * Drag an item to move it. Drag the little blue squares to resize it
    (hold Shift on a corner to keep its shape).
  * Double-click a Picture or Music box to choose a file.
  * In a Text or Box, highlight some words and press B, I, U or Link (or Ctrl+B / I / U / K).
  * Right-click an item for more: front/back, copy to another page, etc.
  * Click on empty page space to see the Page Settings: title, theme, colours, mouse effects.

MORE ELEMENTS
  * WordArt: big text bent into an arch, wave, slant and more, in rainbow, gold, fire, chrome...
  * Window: a Windows 95 window for text. On your web page people can drag it by its title bar,
    shrink it with _, bring it back with the square, and close it with X.
  * Table: type into the little grid on the right. + Row / + Col add more.
  * List: one item per line, with spinning stars, flames, arrows and other animated bullets.
  * Countdown: "Only 22 days until Christmas!" - it counts down by itself on your web page,
    using each visitor's own clock. Try the Christmas / Halloween / New Year buttons.
  * Gallery: double-click it (or drop pictures on it) to add pictures. On your web page,
    clicking a thumbnail shows the full picture.
  * Blog Posts: lists the posts of one of your blogs, newest first, with their dates and
    first few words. Put one on your home page set to "newest 3" for a "What's new" box.

WRITING
  * Words the spell checker doesn't know get a red line. Right-click one for suggestions,
    or to add it to your own dictionary. Turn it off in Edit > Check Spelling as You Type.
  * For long text, press "Write in a big window" under the text box. What you type there
    goes straight onto your page, and the box grows (pushing things below it down).

SELECTING SEVERAL THINGS
  * Shift+click items (on the page or in Layers) to select more than one, or drag a box
    around them on an empty part of the page. Ctrl+A selects everything.
  * Drag any of them to move them all. Arrow keys, Delete, Copy and Duplicate work on all of them.
  * Line them up with the buttons on the right, or the Arrange menu: left / centre / right edges,
    tops / middles / bottoms, equal spacing, the same size, or centred on the page.
  * With just one item selected, the line-up buttons line it up with the page instead.

PICTURES
  * Click a Picture to edit it on the right: Crop..., turn left / right, flip, and Undo edits.
  * Filter gives it a retro look: web-safe or 16-colour dithering, CGA, Game Boy, 1-bit,
    sepia, pixelate, posterize, a "crunchy" JPEG, or CRT scanlines.
  * Frame puts a border round it: 3D, ridge, gold, wood, Polaroid, film strip, stamp, neon,
    rainbow, drop shadow and more. Pick its size and colour underneath.
  * Your picture file is never changed. The edited copy is made when you export.

KEYBOARD
  Arrow keys nudge (Shift = further)   Del deletes   Ctrl+D duplicates
  Ctrl+C / Ctrl+V copy & paste         Ctrl+Z undo   Ctrl+Y redo   Ctrl+A select all
  PgUp / PgDn bring to front / send to back          F5 preview

ZOOM
  * Use the Zoom - / + buttons, Ctrl+mouse wheel, or Ctrl++ / Ctrl+- (Ctrl+0 = 100%).
    View > Fit Page Width makes the whole page fit the window.

LAYERS (bottom right)
  * Every item on the page is a layer. The top of the list is in front.
  * Drag layers up and down to change what's in front. Click one to select it.
  * The eye hides a layer (hidden layers are left out of your web site too).
  * The padlock locks a layer so you can't move it by accident.
  * Double-click a layer to give it a name.

PAGE LENGTH
  * Drag the grey handle under the bottom of the page down to make the page longer.
  * Or use "Page length" at the top of Page Settings: type a number, or press Longer
    (+500 pixels) or Fit (just long enough for what's on it). These are in the Page menu too.
  * Dropping or moving something near the bottom makes the page longer by itself.

BACKGROUNDS
  * Drop a background onto the page, then pick its Layout in Page Settings (right):
    Tile, Stretch, Fill, Fit, Center, Tile across or Tile down.
  * Tick "Fixed background" so the background stays still while the page scrolls.

MY LIBRARY
  * Library > Add Folder... (or the "+ Add a folder" buttons at the bottom of the Clip Art and
    Backgrounds tabs) adds a folder from your computer. Its pictures, GIFs or textures then
    show up in the toolbox, ready to drag onto your page.
  * Things you use from GifCities and Texture Station are saved there automatically too.

FROM THE WEB
  * "Find GIFs" searches GifCities - millions of animated GIFs saved from GeoCities by the
    Internet Archive. Drag one onto the page (or onto a Picture to swap it).
  * "Textures" browses Texture Station's classic tiling backgrounds. Drag one onto the page.
  * Downloaded pictures are kept in ~/.local/share/webmaker98/library.

PAGE LAYOUTS (TABLES)
  * In Page Settings, "Page layout" adds a coloured sidebar down the left or right, a banner
    across the top, or both - exported as an old-school HTML table behind your page.
  * Set its width, colour, pattern and edge underneath. "Nav Bar into sidebar" puts your
    Nav Bar down the sidebar.

FRAMES
  * "Site frames" (at the bottom of Page Settings) splits the browser window into two frames:
    a Menu that stays put, and your pages, which change beside it (or under it).
  * Turning frames on adds a "Menu" page. Edit it like any page - its Nav Bar's links open in
    the main frame. Turning frames off lets you delete the Menu page or keep it.
  * With frames on, index.html holds the frames and your home page is home.html.

PAGES
  * Use the Pages list (bottom left) to add pages. The first page is your home page (index.html).
  * A Nav Bar automatically links to every page. Links and Buttons can point to any page
    or to a web address.

BLOGS
  * Pages > + Add > New Blog makes a blog page with a Blog Posts list and a first post.
  * + Add > New Blog Post adds a post, dated today. Posts sit under their blog in the
    Pages list. Change a post's date in its Page Settings.
  * The blog page lists its posts by date by itself. Nav Bars link to the blog, not to
    every post.

PUBLISHING
  * File > Save keeps your project (.wm98) so you can work on it later.
  * Preview (F5) shows the page in your real web browser.
  * Export Site writes plain HTML pages + an images folder. Upload the whole folder to any
    web host and you're on the information superhighway!

HIT COUNTERS
  * A "live" Hit Counter counts real visits to your published site, using the free Abacus
    counter service (abacus.jasoncameron.dev). Visitors need to be online, and if the service
    can't be reached the counter just shows your "Start at" number.
  * Previews (F5) only read the count, so testing your own pages doesn't add visits.
  * "Each visitor once" stops the same person adding to the count by reloading the page.
  * Copies of a counter get their own separate count.

NOTE: browsers may wait for a click before playing music.
"""


def main():
    path = sys.argv[1] if len(sys.argv) > 1 else None
    app = App(path)
    app.mainloop()


if __name__ == "__main__":
    main()
