# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Libre Life
"""The Web Gallery window: search GifCities and browse Texture Station, then
drag results straight onto the page."""
import queue
import threading
import time
import tkinter as tk
from tkinter import ttk

from PIL import Image, ImageSequence, ImageTk

from . import online
from .app import GRAY, NAVY, UI_BOLD, WHITE, ScrollFrame, Tooltip, bevel_button, title_bar

THUMB = 72
COLS = 8
QUICK = ["under construction", "welcome", "new", "email", "flames", "star", "dancing", "cat", "dragon",
         "computer", "music", "rainbow", "alien", "skull", "counter", "button"]


def _load_thumb(url, texture):
    path = online.cached(url)
    frames, dur = [], 100
    with Image.open(path) as im:
        dur = im.info.get("duration", 100) or 100
        for i, f in enumerate(ImageSequence.Iterator(im)):
            fr = f.convert("RGBA")
            if texture:
                fr = fr.resize((THUMB, THUMB), Image.LANCZOS)
            else:
                fr.thumbnail((THUMB, THUMB), Image.LANCZOS)
            frames.append(fr)
            if texture or i >= 40:
                break
        size = im.size
    return frames, max(30, dur), size


class WebGallery(tk.Toplevel):
    def __init__(self, app, tab="gif"):
        super().__init__(app)
        self.app = app
        self.title("Web Gallery - WebMaker 98")
        self.geometry("760x640")
        self.configure(bg=GRAY)
        self.q = queue.Queue()
        self.jobs = queue.Queue()
        self.closed = False
        for _ in range(6):  # daemon threads: never keep the app from quitting
            threading.Thread(target=self._worker, daemon=True).start()
        self.gen = {"gif": 0, "tex": 0}
        self.count = {"gif": 0, "tex": 0}
        self.anim = []
        self.gif_offset = 0
        self.categories = None
        blank = Image.new("RGBA", (THUMB, THUMB), (255, 255, 255, 0))
        self.blank = ImageTk.PhotoImage(blank)

        title_bar(self, "Web Gallery  -  drag anything onto your page").pack(fill="x")
        self.nb = ttk.Notebook(self)
        self.nb.pack(fill="both", expand=True, padx=3, pady=3)
        self._build_gif_tab()
        self._build_tex_tab()
        tk.Label(self, text="Drag a GIF onto the page (drop it on a Picture to swap it). Drag a texture onto "
                            "the page to make it the background. Double-click also works.",
                 bg=GRAY, fg="#404040", wraplength=740, justify="left").pack(fill="x", padx=6, pady=(0, 4))
        self.nb.bind("<<NotebookTabChanged>>", self._tab_changed)
        self.protocol("WM_DELETE_WINDOW", self.close)
        self.after(50, self._poll)
        self.after(100, self._animate)
        self.show(tab)

    def show(self, tab):
        self.nb.select(0 if tab == "gif" else 1)
        self.lift()
        if tab == "gif":
            self.entry.focus_set()

    def close(self):
        self.closed = True
        self.app._gallery = None
        self.destroy()

    # ------------------------------------------------------------ threading
    def run_bg(self, fn, cb):
        def job():
            try:
                res, err = fn(), None
            except Exception as ex:  # network trouble etc.
                res, err = None, ex
            self.q.put((cb, res, err))
        self.jobs.put(job)

    def _worker(self):
        while not self.closed:
            job = self.jobs.get()
            if not self.closed:
                job()

    def _poll(self):
        try:
            while True:
                cb, res, err = self.q.get_nowait()
                try:
                    cb(res, err)
                except tk.TclError:
                    pass
        except queue.Empty:
            pass
        if self.winfo_exists():
            self.after(50, self._poll)

    def _animate(self):
        if not self.winfo_exists():
            return
        t = time.time() * 1000
        alive = []
        for lbl, photos, dur in self.anim:
            if lbl.winfo_exists():
                lbl.configure(image=photos[int(t / dur) % len(photos)])
                alive.append((lbl, photos, dur))
        self.anim = alive
        self.after(90, self._animate)

    # ------------------------------------------------------------ tiles
    def _clear(self, sf, kind):
        for w in sf.inner.winfo_children():
            w.destroy()
        self.count[kind] = 0
        self.gen[kind] += 1
        sf.top()

    def _add_tile(self, sf, kind, url, payload, tip):
        n = self.count[kind]
        self.count[kind] += 1
        lbl = tk.Label(sf.inner, image=self.blank, bg=WHITE, relief="raised", bd=2, width=THUMB, height=THUMB,
                       cursor="hand2", text="")
        lbl.grid(row=n // COLS, column=n % COLS, padx=2, pady=2)
        lbl._photo = self.blank
        lbl.bind("<ButtonPress-1>", lambda e: self.app._drag_start(e, payload, lbl))
        lbl.bind("<B1-Motion>", self.app._drag_motion)
        lbl.bind("<ButtonRelease-1>", self.app._drag_end)
        lbl.bind("<Double-Button-1>", lambda e: self.app.drop_center(payload))
        tt = Tooltip(lbl, tip)
        gen = self.gen[kind]

        def done(res, err):
            if gen != self.gen[kind] or not lbl.winfo_exists():
                return
            if err:
                lbl.configure(text="x", image="", width=9, height=4)
                tt.text = f"Couldn't load this one: {err}"
                return
            frames, dur, size = res
            photos = [ImageTk.PhotoImage(f) for f in frames]
            lbl._photos = photos
            lbl._photo = photos[0]
            lbl.configure(image=photos[0])
            tt.text = f"{tip}\n{size[0]} x {size[1]} pixels"
            if len(photos) > 1:
                self.anim.append((lbl, photos, dur))
        self.run_bg(lambda: _load_thumb(url, kind == "tex"), done)

    # ------------------------------------------------------------ GifCities
    def _build_gif_tab(self):
        f = tk.Frame(self.nb, bg=GRAY)
        self.nb.add(f, text="  GifCities - GeoCities GIF search  ")
        row = tk.Frame(f, bg=GRAY)
        row.pack(fill="x", padx=4, pady=4)
        tk.Label(row, text="Search for GIFs:", bg=GRAY, font=UI_BOLD).pack(side="left")
        self.qvar = tk.StringVar()
        self.entry = tk.Entry(row, textvariable=self.qvar, bg=WHITE, relief="sunken", bd=2, width=34)
        self.entry.pack(side="left", padx=4)
        self.entry.bind("<Return>", lambda e: self.search())
        bevel_button(row, "Search", self.search).pack(side="left")
        quick = tk.Frame(f, bg=GRAY)
        quick.pack(fill="x", padx=4)
        tk.Label(quick, text="Try:", bg=GRAY).pack(side="left")
        for word in QUICK:
            lab = tk.Label(quick, text=word, fg="#0000ee", bg=GRAY, cursor="hand2", font=("DejaVu Sans", 8, "underline"))
            lab.pack(side="left", padx=2)
            lab.bind("<Button-1>", lambda e, w=word: self.search(w))
        self.gif_grid = ScrollFrame(f)
        self.gif_grid.configure(bd=2, relief="sunken")
        self.gif_grid.pack(fill="both", expand=True, padx=4, pady=4)
        bottom = tk.Frame(f, bg=GRAY)
        bottom.pack(fill="x", padx=4, pady=(0, 4))
        self.gif_status = tk.Label(bottom, text="Type something and press Search. Millions of GIFs rescued "
                                                "from GeoCities by the Internet Archive.", bg=GRAY, anchor="w")
        self.gif_status.pack(side="left", fill="x", expand=True)
        self.more_btn = bevel_button(bottom, "More results >>", lambda: self.search(more=True))
        self.more_btn.pack(side="right")
        self.more_btn.configure(state="disabled")

    def search(self, word=None, more=False):
        if word:
            self.qvar.set(word)
        query = self.qvar.get().strip()
        if not query:
            return
        if not more:
            self._clear(self.gif_grid, "gif")
            self.gif_offset = 0
        self.more_btn.configure(state="disabled")
        self.gif_status.configure(text=f"Searching GifCities for '{query}'...")
        gen, off = self.gen["gif"], self.gif_offset

        def done(res, err):
            if gen != self.gen["gif"]:
                return
            if err:
                self.gif_status.configure(text=f"Couldn't reach GifCities ({err}). Are you online?")
                return
            items, has_more = res
            for it in items:
                self._add_tile(self.gif_grid, "gif", it["url"], ("webimg", it["url"]),
                               "Drag onto your page" + (f"\nFound on: {it['page'][:90]}" if it["page"] else ""))
            self.gif_offset += len(items)
            self.more_btn.configure(state="normal" if has_more else "disabled")
            if not self.count["gif"]:
                self.gif_status.configure(text=f"No GIFs found for '{query}'. Try another word!")
            else:
                self.gif_status.configure(text=f"{self.count['gif']} GIFs for '{query}'. Drag one onto your page.")
        self.run_bg(lambda: online.gifcities_search(query, off, 60), done)

    # ------------------------------------------------------------ Texture Station
    def _build_tex_tab(self):
        f = tk.Frame(self.nb, bg=GRAY)
        self.nb.add(f, text="  Texture Station - tiling backgrounds  ")
        left = tk.Frame(f, bg=GRAY)
        left.pack(side="left", fill="y", padx=4, pady=4)
        tk.Label(left, text="Colours:", bg=GRAY, font=UI_BOLD).pack(anchor="w")
        self.cat_list = tk.Listbox(left, width=18, bg=WHITE, relief="sunken", bd=2, exportselection=False,
                                   activestyle="none", selectbackground=NAVY, selectforeground=WHITE)
        self.cat_list.pack(fill="y", expand=True)
        self.cat_list.bind("<<ListboxSelect>>", self._pick_category)
        right = tk.Frame(f, bg=GRAY)
        right.pack(side="left", fill="both", expand=True, padx=(0, 4), pady=4)
        self.tex_grid = ScrollFrame(right)
        self.tex_grid.configure(bd=2, relief="sunken")
        self.tex_grid.pack(fill="both", expand=True)
        self.tex_status = tk.Label(right, text="Loading Texture Station...", bg=GRAY, anchor="w")
        self.tex_status.pack(fill="x")

    def _tab_changed(self, _e=None):
        if self.nb.index("current") == 1 and self.categories is None:
            self.categories = []

            def done(res, err):
                if err:
                    self.categories = None
                    self.tex_status.configure(text=f"Couldn't reach Texture Station ({err}).")
                    return
                self.categories = res
                for label, _ in res:
                    self.cat_list.insert("end", " " + label)
                if res:
                    self.cat_list.selection_set(0)
                    self._pick_category()
            self.run_bg(online.texture_categories, done)

    def _pick_category(self, _e=None):
        sel = self.cat_list.curselection()
        if not sel or not self.categories:
            return
        label, url = self.categories[sel[0]]
        self._clear(self.tex_grid, "tex")
        self.tex_status.configure(text=f"Loading '{label}' textures...")
        gen = self.gen["tex"]

        def done(res, err):
            if gen != self.gen["tex"]:
                return
            if err:
                self.tex_status.configure(text=f"Couldn't load textures ({err}).")
                return
            for u in res:
                self._add_tile(self.tex_grid, "tex", u, ("webbg", u),
                               "Drag onto the page to make it the background")
            self.tex_status.configure(text=f"{len(res)} '{label}' textures from Texture Station (1996). "
                                           "Drag one onto your page.")
        self.run_bg(lambda: online.texture_list(url), done)
