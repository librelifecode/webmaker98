# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Libre Life
"""Spell checking for the text boxes.

Uses whichever checker the computer has, in this order: enchant-2, hunspell or aspell (all speak
the old ispell "pipe" language), and falls back to the plain word list in /usr/share/dict.
Words the person adds go in ~/.config/webmaker98/words.txt.
"""
import difflib
import os
import re
import shutil
import subprocess

WORD_RE = re.compile(r"[^\W\d_]+(?:['’][^\W\d_]+)*")
# a whitespace-separated chunk that looks like a web or email address is never checked
ADDRESS_RE = re.compile(r"(://|^www\.|@|\.(com|org|net|html?|edu|gov|io|uk)\b)", re.I)


def _locale_lang():
    for var in ("LC_ALL", "LC_MESSAGES", "LANG"):
        v = os.environ.get(var, "")
        m = re.match(r"([a-z]{2,3}(_[A-Z]{2})?)", v)
        if m and v not in ("C", "POSIX"):
            return m.group(1)
    return "en_US"


class _Pipe:
    """A long-running `xxx -a` checker."""

    def __init__(self, cmd):
        self.p = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                  stderr=subprocess.DEVNULL, text=True, encoding="utf-8", bufsize=1)
        banner = self.p.stdout.readline()
        if not banner.startswith("@(#)"):
            self.close()
            raise OSError("not an ispell-style checker: " + " ".join(cmd))

    def ask(self, words):
        """{word: None if fine, else [suggestions]} for each word."""
        out = {}
        for i in range(0, len(words), 100):
            chunk = words[i:i + 100]
            # one word per line; "^" stops a word being read as a command
            self.p.stdin.write("".join(f"^{w}\n" for w in chunk))
            self.p.stdin.flush()
            for w in chunk:
                bad = None
                while True:
                    line = self.p.stdout.readline()
                    if line == "":
                        raise OSError("spell checker stopped")
                    line = line.rstrip("\n")
                    if not line:
                        break
                    if line[0] == "&":
                        bad = [s.strip() for s in line.split(":", 1)[1].split(",")] if ":" in line else []
                    elif line[0] == "#":
                        bad = []
                out[w] = bad
        return out

    def close(self):
        try:
            self.p.kill()
        except OSError:
            pass


class _WordList:
    def __init__(self, path):
        with open(path, encoding="utf-8", errors="ignore") as fh:
            self.words = {w.strip().lower() for w in fh if w.strip()}
        self.by_first = {}
        for w in self.words:
            self.by_first.setdefault(w[0], []).append(w)

    def ask(self, words):
        out = {}
        for w in words:
            lw = w.lower().replace("’", "'")
            ok = lw in self.words or (lw.endswith("'s") and lw[:-2] in self.words)
            out[w] = None if ok else difflib.get_close_matches(lw, self.by_first.get(lw[0], []), n=6,
                                                               cutoff=0.7)
        return out

    def close(self):
        pass


class Speller:
    def __init__(self, config_dir, lang=None):
        self.lang = lang or _locale_lang()
        self.own_path = os.path.join(config_dir, "words.txt")
        self.own = set()
        self.ignored = set()
        self.cache = {}
        self.backend = None
        self.name = "none"
        try:
            with open(self.own_path, encoding="utf-8") as fh:
                self.own = {w.strip() for w in fh if w.strip()}
        except OSError:
            pass
        self._start()

    def _start(self):
        tries = []
        for prog in ("enchant-2", "hunspell", "aspell"):
            if shutil.which(prog):
                flag = ["-l", self.lang] if prog == "aspell" else ["-d", self.lang]
                tries += [[prog, "-a"] + flag, [prog, "-a"]]
        for cmd in tries:
            try:
                self.backend = _Pipe(cmd)
                # make sure it can actually check (no dictionary => everything comes back wrong)
                if self.backend.ask(["the", "house"]) == {"the": None, "house": None}:
                    self.name = cmd[0]
                    return
                self.backend.close()
            except OSError:
                pass
            self.backend = None
        for path in ("/usr/share/dict/words", "/usr/share/dict/american-english", "/usr/share/dict/british-english"):
            if os.path.isfile(path):
                try:
                    self.backend = _WordList(path)
                    self.name = "word list"
                    return
                except OSError:
                    pass

    @property
    def available(self):
        return self.backend is not None

    def _known(self, w):
        return w in self.own or w.lower() in self.own or w in self.ignored or len(w) < 2

    def misspelled(self, words):
        """The words from `words` that look wrong."""
        if not self.backend:
            return set()
        todo = list({w for w in words if w not in self.cache and not self._known(w)})
        if todo:
            try:
                self.cache.update(self.backend.ask(todo))
            except OSError:
                self.backend.close()
                self.backend = None
                return set()
        return {w for w in words if not self._known(w) and self.cache.get(w) is not None}

    def suggest(self, word):
        self.misspelled([word])
        return (self.cache.get(word) or [])[:8]

    def add(self, word):
        self.own.add(word)
        try:
            os.makedirs(os.path.dirname(self.own_path), exist_ok=True)
            with open(self.own_path, "w", encoding="utf-8") as fh:
                fh.write("\n".join(sorted(self.own)) + "\n")
        except OSError:
            pass

    def ignore(self, word):
        self.ignored.add(word)


def words_in(text):
    """(word, start, end) for every word worth checking in the text."""
    for chunk in re.finditer(r"\S+", text):
        if ADDRESS_RE.search(chunk.group()):
            continue
        c = chunk.group()
        for m in WORD_RE.finditer(c):
            if c[m.start() - 1:m.start()].isdigit() or c[m.end():m.end() + 1].isdigit():
                continue  # 2nd, 90s, mp3
            yield m.group(), chunk.start() + m.start(), chunk.start() + m.end()
