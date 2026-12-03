# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Libre Life
"""Fetching retro graphics from the web.

* GifCities (https://gifcities.org) - the Internet Archive's search engine for
  animated GIFs rescued from GeoCities.
* Texture Station (https://thejang.com/textures/) - a 1996 collection of tiling
  background textures.

Downloads are cached in ~/.cache/webmaker98/web.  Anything actually placed on a
page is copied into ~/.local/share/webmaker98/library so projects keep working
even if the cache is cleared.
"""
import hashlib
import html
import os
import re
import shutil
import tempfile
import urllib.parse
import urllib.request

UA = "WebMaker98/1.0 (retro homepage builder)"
CACHE = os.path.join(os.path.expanduser("~"), ".cache", "webmaker98", "web")
LIBRARY = os.path.join(os.path.expanduser("~"), ".local", "share", "webmaker98", "library")
GIFCITIES = "https://gifcities.org"
TEXTURES = "https://thejang.com/textures/"


def fetch(url, timeout=25):
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def _key(url):
    return hashlib.sha1(url.encode()).hexdigest()


def _ext(url):
    ext = os.path.splitext(urllib.parse.urlparse(url).path)[1].lower()
    return ext if ext in (".gif", ".jpg", ".jpeg", ".png", ".webp", ".bmp") else ".img"


def cached(url):
    """Download url (once) and return the local cache path."""
    os.makedirs(CACHE, exist_ok=True)
    path = os.path.join(CACHE, _key(url)[:20] + _ext(url))
    if not os.path.exists(path):
        data = fetch(url)
        fd, tmp = tempfile.mkstemp(dir=CACHE)
        with os.fdopen(fd, "wb") as fh:
            fh.write(data)
        os.replace(tmp, path)
    return path


def keep(url, sub=""):
    """Copy a downloaded file into the permanent library (optionally a sub-folder)."""
    src = cached(url)
    folder = os.path.join(LIBRARY, sub) if sub else LIBRARY
    os.makedirs(folder, exist_ok=True)
    base = os.path.basename(urllib.parse.urlparse(url).path) or "image" + _ext(url)
    base = re.sub(r"[^A-Za-z0-9._-]+", "_", base)
    dest = os.path.join(folder, _key(url)[:8] + "_" + base)
    if not os.path.exists(dest):
        shutil.copy2(src, dest)
    return dest


def gifcities_search(query, offset=0, page_size=60):
    """Returns (results, has_more). Each result: dict(url, w, h, page)."""
    qs = urllib.parse.urlencode(dict(q=query, offset=offset, page_size=page_size))
    text = fetch(f"{GIFCITIES}/search?{qs}").decode("utf-8", "replace")
    results = []
    for block in text.split('<div class="result">')[1:]:
        img = re.search(r'<img[^>]*?width="(\d+)"[^>]*?height="(\d+)"[^>]*?src="([^"]+)"', block)
        if not img:
            img = re.search(r'<img[^>]*?src="([^"]+\.gif)"', block)
            if not img:
                continue
            w = h = 0
            url = img.group(1)
        else:
            w, h, url = int(img.group(1)), int(img.group(2)), img.group(3)
        page = re.search(r'<a href="(https?://web\.archive\.org[^"]+)"', block)
        results.append(dict(url=html.unescape(urllib.parse.urljoin(GIFCITIES, url)), w=w, h=h,
                            page=html.unescape(page.group(1)) if page else ""))
    has_more = "next page" in text and len(results) >= page_size
    return results, has_more


def texture_categories():
    """Returns [(label, page_url)] for Texture Station's colour categories."""
    text = fetch(TEXTURES).decode("latin-1")
    seen, cats = set(), []
    for href, label in re.findall(r'<a href="(backgrounds_[^"]+\.htm)"[^>]*>([^<]+)</a>', text, re.I):
        if href.lower() in seen:
            continue
        seen.add(href.lower())
        cats.append((html.unescape(label).replace("\xa0", " ").strip(), urllib.parse.urljoin(TEXTURES, href)))
    return cats


def texture_list(page_url):
    text = fetch(page_url).decode("latin-1")
    urls = []
    for src in re.findall(r'src="([^"]+\.(?:jpg|jpeg|gif|png))"', text, re.I):
        if "/" in src and not src.lower().startswith(("http://pagead", "sphere")) and "Texture" in src:
            u = urllib.parse.urljoin(page_url, src)
            if u not in urls:
                urls.append(u)
    return urls
