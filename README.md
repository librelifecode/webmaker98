# WebMaker 98

A drag-and-drop static site generator for making old-school, Web 1.0, 90s-style home pages, with no coding.

## Install (Debian / Ubuntu / Mint)

Download `webmaker98_<version>_all.deb` from the
[Releases page](https://github.com/librelifecode/webmaker98/releases), then run:

```
sudo apt install ./webmaker98_*_all.deb
```

WebMaker 98 then appears in your applications menu, and `.wm98` files open with it.
To build the package yourself, run `./packaging/build-deb.sh`; the result lands in `dist/`.

## Install on a Mac (Apple Silicon or Intel)

1. Install Python 3 from [python.org](https://www.python.org/downloads/macos/) (it includes the Tk
   toolkit WebMaker 98 needs; Homebrew users need `brew install python python-tk`).
2. Download `WebMaker98-<version>-macOS.zip`, unzip it, and drag **WebMaker 98** into Applications.
3. The app isn't signed by Apple, so the first time you open it macOS will block it. Open
   **System Settings > Privacy & Security**, scroll down, and click **Open Anyway** next to WebMaker 98.
4. On first start it offers to download one free picture library (Pillow). After that it starts straight away.

On a Mac, shortcuts use the Command key (Command-S, Command-Z...), right-click or Control-click
opens the item menu, and Command + scroll zooms. To build the Mac app yourself, run
`./packaging/build-mac-app.sh`; the result lands in `dist/`.

## Run it from source

```
./webmaker98.sh
```

To add it to your applications menu, run `./install.sh`.

You need Python 3 with Tkinter and Pillow. On Debian/Ubuntu: `sudo apt install python3-tk python3-pil`.
`zenity`, if installed, gives you nicer file dialogs.

## What's in the box

- **Elements:** Heading (with rainbow, glow, 3D, outline and shadow effects), Text, Picture, Clip Art,
  Link/Button, Marquee, Blink, Divider, Under Construction banner, Hit Counter, Nav Bar, 88x31 Badge,
  E-mail Me, Music, Box/Panel and Webring.
- **Clip art:** 16 animated GIFs drawn by the program itself (spinning globe, flames, NEW! burst,
  bouncing mail and more), plus 12 badges.
- **Backgrounds:** 16 tiled patterns (starfield, nebula, clouds, hearts, code rain, neon grid and more),
  or use your own tile image.
- **Working hit counters:** a "live" Hit Counter counts real visits to your published site, using
  the free [Abacus](https://abacus.jasoncameron.dev) counter service. It can count every visit or
  each visitor once. Previews don't add visits. If the service can't be reached, the counter shows
  its "Start at" number. "Fixed number" mode just shows the number you type.
- **Background layouts:** show any background picture tiled, stretched, filling the page, fitted,
  centred, or as a strip across the top or down the side. It can also stay still while the page
  scrolls. Find these under Layout in Page Settings.
- **Themes:** 16 ready-made colour and background sets.
- **Mouse effects:** sparkle cursor trail, falling snow or falling stars.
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
- Undo/redo, copy/paste (works between pages too), snap to grid, layering, and keyboard nudging.

## Publishing

**Export Site** writes plain `.html` files plus an `images/` folder (and a `music/` folder if you added
music). Upload the whole folder to any static host, such as Neocities, GitHub Pages or your own server.
Projects save as `.wm98` files, which are JSON. Pictures are linked by their path on disk, so keep your
picture files where they are.

## License

WebMaker 98 is free software, released under the
[GNU General Public License v3.0 or later](LICENSE). You may use, share and change it.
If you share a changed version, it has to stay under the same license.

The license covers WebMaker 98's own code, and the clip art and backgrounds it draws itself.
GIFs from GifCities and textures from Texture Station belong to their original creators.
