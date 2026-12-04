# WebMaker 98

A drag-and-drop static site generator for making old-school, Web 1.0, 90s-style home pages, with no coding.

## Install (Debian / Ubuntu / Mint)

### With apt (recommended - you get updates automatically)

One-time setup, to add the WebMaker 98 package repository:

```
sudo wget -qO /usr/share/keyrings/webmaker98.gpg https://librelifecode.github.io/webmaker98/webmaker98.gpg
echo "deb [signed-by=/usr/share/keyrings/webmaker98.gpg] https://librelifecode.github.io/webmaker98 stable main" | sudo tee /etc/apt/sources.list.d/webmaker98.list
```

Then install it:

```
sudo apt update
sudo apt install webmaker98
```

New versions arrive with your normal `sudo apt upgrade`. The repository's signing key fingerprint is
`E163 B7F5 A121 7F7D 587A  E18F 9542 D6B4 9F0A E986`.

### Or download the package

Download `webmaker98_<version>_all.deb` from the
[Releases page](https://github.com/librelifecode/webmaker98/releases), then run:

```
sudo apt install ./webmaker98_*_all.deb
```

WebMaker 98 then appears in your applications menu, and `.wm98` files open with it.
To build the package yourself, run `./packaging/build-deb.sh`; the result lands in `dist/`.

## Run it from source

```
./webmaker98.sh
```

To add it to your applications menu, run `./install.sh`.

You need Python 3 with Tkinter and Pillow. On Debian/Ubuntu: `sudo apt install python3-tk python3-pil`.
`zenity`, if installed, gives you nicer file dialogs, and `hunspell` (or `aspell` or `enchant-2`) with a
dictionary turns on the spell checker.

## What's in the box

- **Elements:** Heading (with rainbow, glow, 3D, outline and shadow effects), WordArt, Text, List,
  Picture, Gallery, Clip Art, Link/Button, Marquee, Blink, Divider, Under Construction banner, Hit Counter,
  Countdown, Nav Bar, 88x31 Badge, E-mail Me, Music, Box/Panel, Window, Table, Blog Posts and Webring.
- **WordArt:** headline text bent into an arch, valley, wave, slant, bulge or zoom, filled with rainbow,
  gold, fire, ocean, chrome, sunset, toxic, candy or your own colours, with an outline and 3D sides.
- **Windows:** Windows 95-style windows that visitors can drag around, shrink and close.
- **Tables and lists:** tables with 3D borders, header rows and striped rows; lists with animated
  bullets (spinning stars, flames, arrows, beating hearts and more) or numbers.
- **Countdowns:** "Only 22 days until Christmas!", worked out from each visitor's own clock, in
  plain text or hit-counter digits, optionally ticking down to the second.
- **Blogs:** a blog page plus dated posts. The blog page lists its posts by date by itself, with
  the first few words of each; a "newest 3" list on your home page makes a "What's new" box.
- **Writing:** spell checking as you type (right-click a red word for suggestions), and a big
  pop-out window for writing long text.
- **Galleries:** thumbnail grids, made automatically when you export. Clicking one shows the full
  picture.
- **Clip art:** 16 animated GIFs drawn by the program itself (spinning globe, flames, NEW! burst,
  bouncing mail and more), plus 12 badges.
- **Backgrounds:** 18 tiled patterns (starfield, nebula, clouds, hearts, code rain, neon grid,
  Christmas, Halloween and more), or use your own tile image.
- **Working hit counters:** a "live" Hit Counter counts real visits to your published site, using
  the free [Abacus](https://abacus.jasoncameron.dev) counter service. It can count every visit or
  each visitor once. Previews don't add visits. If the service can't be reached, the counter shows
  its "Start at" number. "Fixed number" mode just shows the number you type.
- **Background layouts:** show any background picture tiled, stretched, filling the page, fitted,
  centred, or as a strip across the top or down the side. It can also stay still while the page
  scrolls. Find these under Layout in Page Settings.
- **Themes:** 18 ready-made colour and background sets, including Merry Christmas (with falling
  snow) and Spooky Halloween.
- **Mouse effects:** sparkle cursor trail, falling snow or falling stars.
- **Page layouts:** a sidebar down the left or right, a banner across the top, or both, with
  their own colour, pattern and edge, written out as a classic HTML table.
- **Frames:** a Menu frame down the left or across the top that stays put while your pages
  change beside it, written out as a real `<frameset>` (with a no-frames fallback).
- **Picture editing:** crop, turn, flip, and retro filters: web-safe and 16-colour dithering,
  cross-hatch, CGA, Game Boy, 1-bit, greyscale, sepia, pixelate, posterize, "crunchy" JPEG and
  CRT scanlines. Frames for pictures too: 3D, sunken, ridge, line, double, dotted, gold, wood,
  Polaroid, film strip, stamp, neon, rainbow and drop shadow. Your own picture file is never
  changed; the edited copy is written when you export.
- **Select several things:** Shift+click, drag a box, or Ctrl+A. Move them together, or line them
  up from the Arrange menu: edges, centres, equal spacing, same size, centred on the page.
- **Long pages:** drag the handle under the page to make it longer (up to 20,000 pixels), or use
  Longer / Fit next to "Page length" in Page Settings.
- **Multiple pages:** Nav Bars link to every page automatically.
- **Formatted text:** in Text and Box elements, highlight words and press B, I, U or Link
  (or Ctrl+B / Ctrl+I / Ctrl+U / Ctrl+K). Links can point to one of your pages or any web address.
- **Find GIFs:** searches [GifCities](https://gifcities.org), the Internet Archive's collection of
  animated GIFs saved from GeoCities. Drag a result onto the page, or onto a Picture to swap it.
- **Textures:** browses [Texture Station](https://thejang.com/textures/)'s classic tiling backgrounds.
  Drag one onto the page to use it as the background.
  Anything you use from the web is saved in `~/.local/share/webmaker98/library`.
- **Zoom:** 25% to 400%, using the toolbar, Ctrl+mouse wheel, or Ctrl++ / Ctrl+- / Ctrl+0.
- **Layers:** every item is listed in the Layers panel. Drag rows to change what's in front, hide
  items (hidden items are left out of the exported site), lock them, or rename them.
- **My Library:** add folders from your own computer (Library menu, or the "+ Add a folder" buttons
  in the Clip Art and Backgrounds tabs). Their pictures, GIFs and textures appear in the toolbox,
  ready to drag. Folders are remembered in `~/.config/webmaker98/settings.json`.
- Undo/redo, copy/paste (works between pages too, and for several items at once), snap to grid,
  layering, and keyboard nudging.

## Publishing

**Export Site** writes plain `.html` files plus an `images/` folder (and a `music/` folder if you added
music). Upload the whole folder to any static host, such as Neocities, GitHub Pages or your own server.
Projects save as `.wm98` files, which are JSON. Pictures are linked by their path on disk, so keep your
picture files where they are.

## Making a release

Write the release notes in a Markdown file, then run:

```
packaging/release.sh 1.0.1 notes.md
```

This sets the version, commits it, tags it and pushes. GitHub then checks the code, builds the
`.deb`, publishes the release, and updates the APT repository, so `apt upgrade` finds the new
version a couple of minutes later. Versions like `1.1.0-beta.1` become pre-releases: they're on
the Releases page but not in the APT repository. Run the Release workflow from the Actions tab
for a dry run that only builds the `.deb`.

## License

WebMaker 98 is free software, released under the
[GNU General Public License v3.0 or later](LICENSE). You may use, share and change it.
If you share a changed version, it has to stay under the same license.

The license covers WebMaker 98's own code, and the clip art and backgrounds it draws itself.
GIFs from GifCities and textures from Texture Station belong to their original creators.
