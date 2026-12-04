# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Libre Life
"""Turns a WebMaker 98 project into a folder of plain static HTML + images."""
import hashlib
import html
import os
import shutil
import urllib.parse

from PIL import Image

from . import art, imagefx, model, wordart

RAINBOW = ["#ff0000", "#ff8000", "#ffff00", "#00ff00", "#00ffff", "#0080ff", "#8000ff", "#ff00ff"]

CSS = """
body { margin: 0; padding: 0; }
.wm-page { position: relative; margin: 0 auto; text-align: left; }
.wm-el { position: absolute; overflow: hidden; box-sizing: border-box; }
.wm-flex { display: flex; align-items: center; width: 100%; height: 100%; }
.wm-el img { display: block; }
.wm-blink { animation: wm-blink 1s step-start infinite; }
@keyframes wm-blink { 50% { visibility: hidden; } }
.wm-btn { display: flex; align-items: center; justify-content: center; width: 100%; height: 100%;
  box-sizing: border-box; text-decoration: none; background: #c0c0c0; color: #000;
  border: 2px solid; border-color: #fff #404040 #404040 #fff; }
.wm-btn:active { border-color: #404040 #fff #fff #404040; }
.wm-btn3d { display: flex; align-items: center; justify-content: center; width: 100%; height: 100%;
  box-sizing: border-box; text-decoration: none; color: #fff; border: 3px outset #6688ff;
  background: linear-gradient(#99bbff, #2244aa); text-shadow: 1px 1px 0 #000; }
.wm-btn3d:hover { background: linear-gradient(#bbddff, #3366dd); }
.wm-btn3d:active { border-style: inset; }
.wm-neon { display: flex; align-items: center; justify-content: center; width: 100%; height: 100%;
  box-sizing: border-box; text-decoration: none; border: 2px solid currentColor; border-radius: 6px;
  background: #000; }
.wm-neon:hover { background: #222; }
a.wm-text:hover { color: #ff0000 !important; }
.wm-nav { display: flex; width: 100%; height: 100%; gap: 4px; }
.wm-nav > * { flex: 1; }
.wm-blog-post { display: flex; align-items: flex-start; gap: 8px; }
.wm-blog-post img { flex: none; }
.wm-blog-date { font-weight: normal; font-style: normal; opacity: 0.85; }
.wm-blog-ex { font-weight: normal; font-style: normal; margin-top: 2px; }
.wm-win { width: 100%; height: 100%; box-sizing: border-box; background: #c0c0c0; padding: 2px;
  border: 2px solid; border-color: #dfdfdf #000 #000 #dfdfdf; box-shadow: inset 1px 1px #fff, inset -1px -1px #808080;
  display: flex; flex-direction: column; }
.wm-win-title { height: 18px; flex: none; display: flex; align-items: center; justify-content: space-between;
  padding: 0 2px 0 4px; color: #fff; font: bold 12px Tahoma, Verdana, "DejaVu Sans", sans-serif;
  user-select: none; white-space: nowrap; overflow: hidden; }
.wm-win-btns { display: flex; gap: 2px; }
.wm-win-btns b { display: block; width: 16px; height: 14px; box-sizing: border-box; background: #c0c0c0; color: #000;
  border: 1px solid; border-color: #fff #000 #000 #fff; font: bold 10px/12px Verdana, sans-serif; text-align: center; }
.wm-win-btns b:active { border-color: #000 #fff #fff #000; }
.wm-win-body { flex: 1; margin-top: 2px; padding: 6px; overflow: auto; box-sizing: border-box;
  border: 2px solid; border-color: #808080 #fff #fff #808080; }
.wm-list { margin: 0; padding: 0; list-style: none; }
.wm-list li { display: flex; align-items: center; gap: 8px; }
.wm-gallery { position: relative; width: 100%; height: 100%; }
.wm-gallery a { position: absolute; display: block; box-sizing: border-box; }
.wm-gallery img { width: 100%; height: 100%; }
"""

# Bits of JavaScript that only go on pages that use them
WIDGET_JS = {
    # Windows: drag by the title bar; _ shrinks, the square restores, X closes
    "window": """
(function(){var ws=document.querySelectorAll('.wm-win[data-drag]');for(var i=0;i<ws.length;i++)(function(w){
var el=w.parentNode,t=w.querySelector('.wm-win-title'),body=w.querySelector('.wm-win-body'),h0=el.style.height;
t.style.cursor='move';t.addEventListener('pointerdown',function(e){if(e.target.tagName=='B')return;e.preventDefault();
var sx=e.clientX-el.offsetLeft,sy=e.clientY-el.offsetTop;window.wmZ=(window.wmZ||100)+1;el.style.zIndex=window.wmZ;
function mv(e){el.style.left=(e.clientX-sx)+'px';el.style.top=(e.clientY-sy)+'px';}
function up(){document.removeEventListener('pointermove',mv);document.removeEventListener('pointerup',up);}
document.addEventListener('pointermove',mv);document.addEventListener('pointerup',up);});
var b=w.querySelectorAll('.wm-win-btns b');if(b.length==3){
b[0].onclick=function(){body.style.display='none';el.style.height=(t.offsetHeight+10)+'px';};
b[1].onclick=function(){body.style.display='';el.style.height=h0;};
b[2].onclick=function(){el.style.display='none';};}})(ws[i]);})();""",
    # Countdowns: work out the days (and time) from the visitor's own clock
    "countdown": """
(function(){var cs=document.querySelectorAll('.wm-countdown');for(var i=0;i<cs.length;i++)(function(c){
var p=c.getAttribute('data-date').split('-'),target=new Date(+p[0],p[1]-1,+p[2]),
time=c.getAttribute('data-show')=='days + time',imgs=c.getAttribute('data-imgs'),
b=c.querySelector('.wm-cd-b'),n=c.querySelector('.wm-cd-n'),a=c.querySelector('.wm-cd-a'),tm=null;
function two(v){return(v<10?'0':'')+v;}
function draw(){var now=new Date(),today=new Date(now.getFullYear(),now.getMonth(),now.getDate()),
days=Math.round((target-today)/864e5);
if(days<=0){b.textContent='';n.textContent='';a.textContent=c.getAttribute('data-done');if(tm)clearInterval(tm);return;}
if(time){var ms=target-now;n.textContent=Math.floor(ms/864e5)+'d '+two(Math.floor(ms/36e5)%24)+'h '+
two(Math.floor(ms/6e4)%60)+'m '+two(Math.floor(ms/1e3)%60)+'s';return;}
if(imgs){var im=imgs.split('|'),s=String(days),h='';for(var j=0;j<s.length;j++)h+='<img src="'+im[+s.charAt(j)]+'" alt="'+
s.charAt(j)+'">';n.innerHTML=h;}else n.textContent=days;
a.textContent=c.getAttribute(days==1?'data-after1':'data-after');}
draw();if(time)tm=setInterval(draw,1000);})(cs[i]);})();""",
    # Galleries: show the full picture over the page; click anywhere to close it
    "gallery": """
(function(){var as=document.querySelectorAll('.wm-gallery a');for(var i=0;i<as.length;i++)as[i].onclick=function(e){
e.preventDefault();var o=document.createElement('div');o.title='Click to close';
o.style.cssText='position:fixed;left:0;top:0;right:0;bottom:0;background:rgba(0,0,0,.85);z-index:10000;'+
'display:flex;align-items:center;justify-content:center;cursor:pointer';var im=document.createElement('img');
im.src=this.href;im.style.cssText='max-width:92%;max-height:92%;border:4px ridge #c0c0c0;background:#fff';
o.appendChild(im);o.onclick=function(){document.body.removeChild(o);};document.body.appendChild(o);};})();""",
}

EFFECT_JS = {
    "sparkle trail": """
(function(){var c=['#ffff00','#ff00ff','#00ffff','#ffffff','#ff8800'],n=0;
document.addEventListener('mousemove',function(e){if(n++%2)return;var s=document.createElement('div');
s.textContent='\\u2726';s.style.cssText='position:absolute;pointer-events:none;z-index:9999;left:'+(e.pageX-6)+
'px;top:'+(e.pageY-6)+'px;font-size:'+(8+Math.random()*12)+'px;color:'+c[Math.floor(Math.random()*c.length)]+
';transition:all .9s linear;';document.body.appendChild(s);
setTimeout(function(){s.style.top=(e.pageY+30)+'px';s.style.opacity=0;},20);
setTimeout(function(){s.parentNode.removeChild(s);},950);});})();""",
    "falling snow": """
(function(){var f=[],W=window.innerWidth,H=window.innerHeight;for(var i=0;i<40;i++){var s=document.createElement('div');
s.textContent=Math.random()<.5?'*':'\\u2744';s.style.cssText='position:fixed;pointer-events:none;z-index:9998;color:#fff;'+
'font-size:'+(10+Math.random()*14)+'px;text-shadow:0 0 2px #88f';document.body.appendChild(s);
f.push({e:s,x:Math.random()*W,y:Math.random()*H,v:.5+Math.random()*1.5,p:Math.random()*6});}
setInterval(function(){W=window.innerWidth;H=window.innerHeight;f.forEach(function(o){o.y+=o.v;o.p+=.03;
if(o.y>H)o.y=-20;o.e.style.top=o.y+'px';o.e.style.left=(o.x+Math.sin(o.p)*20)+'px';});},30);})();""",
    "falling stars": """
(function(){var f=[],W=window.innerWidth,H=window.innerHeight,c=['#ff0','#f0f','#0ff','#fff'];for(var i=0;i<25;i++){
var s=document.createElement('div');s.textContent='\\u2605';s.style.cssText='position:fixed;pointer-events:none;'+
'z-index:9998;font-size:'+(10+Math.random()*16)+'px;color:'+c[i%4];document.body.appendChild(s);
f.push({e:s,x:Math.random()*W,y:Math.random()*H,v:1+Math.random()*2});}
setInterval(function(){H=window.innerHeight;f.forEach(function(o){o.y+=o.v;if(o.y>H){o.y=-20;
o.x=Math.random()*window.innerWidth;}o.e.style.top=o.y+'px';o.e.style.left=o.x+'px';});},30);})();""",
}
EFFECT_JS["sparkles + snow"] = EFFECT_JS["sparkle trail"] + EFFECT_JS["falling snow"]


# Live hit counters: ask the free Abacus service to add one ("hit") and return the total,
# then draw it with the counter's own digit pictures. Previews and repeat visitors (when
# "each visitor once" is on) only read the total ("get"). On any failure the starting
# number that is already on the page stays.
COUNTER_JS = """
(function(){var cs=document.querySelectorAll('.wm-counter');
for(var i=0;i<cs.length;i++)(function(c){var key=c.getAttribute('data-key'),once=c.getAttribute('data-once')=='1',
seen=false;try{seen=localStorage.getItem('wm98-seen-'+key)=='1';}catch(e){}
var op=(@PREVIEW@||(once&&seen))?'get':'hit',x=new XMLHttpRequest();
x.open('GET','@SERVICE@/'+op+'/@NS@/'+key,true);
x.onload=function(){if(x.status!=200)return;var v;try{v=JSON.parse(x.responseText).value;}catch(e){return;}
if(typeof v!='number')return;if(op=='hit'&&once){try{localStorage.setItem('wm98-seen-'+key,'1');}catch(e){}}
var n=String(parseInt(c.getAttribute('data-start'),10)+v),d=parseInt(c.getAttribute('data-digits'),10),
imgs=c.getAttribute('data-imgs').split('|');while(n.length<d)n='0'+n;
var h='';for(var j=0;j<n.length;j++)h+='<img src="'+imgs[+n.charAt(j)]+'" alt="'+n.charAt(j)+'">';
c.innerHTML=h;c.title=n+' visits';};x.send();})(cs[i]);})();"""


def imagefx_thumb(path, w, h):
    """A thumbnail that fills w x h (cropping the edges if the shape differs)."""
    from PIL import ImageOps
    frames, _ = imagefx.load(path)
    return ImageOps.fit(frames[0].convert("RGB"), (max(1, w), max(1, h)), Image.LANCZOS)


def esc(s):
    return html.escape(str(s), quote=True)


def text_html(s):
    return esc(s).replace("\n", "<br>\n")


class Exporter:
    def __init__(self, project, outdir, preview=False):
        self.preview = preview
        self.live_counters = False
        self.p = project
        self.out = outdir
        self.img_dir = os.path.join(outdir, "images")
        self.files = model.page_filenames(project)
        self.page_titles = {pg["id"]: pg["title"] for pg in project["pages"]}
        self.copied = {}
        self.warnings = []

    # --------------------------------------------------------- assets
    def _save_frames(self, stem, frames, duration):
        os.makedirs(self.img_dir, exist_ok=True)
        if len(frames) > 1:
            name = stem + ".gif"
            path = os.path.join(self.img_dir, name)
            if not os.path.exists(path):
                fr = [f.convert("RGBA") for f in frames]
                fr[0].save(path, save_all=True, append_images=fr[1:], duration=duration, loop=0, disposal=2,
                           optimize=False)
        else:
            name = stem + ".png"
            path = os.path.join(self.img_dir, name)
            if not os.path.exists(path):
                frames[0].save(path)
        return "images/" + name

    def asset(self, key, frames, duration=100):
        stem = "wm_" + hashlib.md5(repr(key).encode()).hexdigest()[:10]
        return self._save_frames(stem, list(frames), duration)

    def user_file(self, src, folder="images"):
        if not src:
            return None
        if src in self.copied:
            return self.copied[src]
        if not os.path.isfile(src):
            self.warnings.append(f"Missing file: {src}")
            return None
        d = os.path.join(self.out, folder)
        os.makedirs(d, exist_ok=True)
        base = os.path.basename(src).replace(" ", "_")
        stem, ext = os.path.splitext(base)
        name, n = base, 2
        taken = set(self.copied.values())
        while f"{folder}/{name}" in taken:
            name = f"{stem}_{n}{ext}"
            n += 1
        shutil.copy2(src, os.path.join(d, name))
        self.copied[src] = f"{folder}/{name}"
        return self.copied[src]

    # --------------------------------------------------------- helpers
    def href(self, target):
        target = (target or "").strip()
        if not target or target in ("http://", "https://"):
            return ""
        if target.startswith("page:"):
            return self.files.get(target[5:], "")
        return target

    def rich_html(self, el):
        out = []
        for text, st in model.rich_runs(el):
            s = text_html(text)
            if st.get("b"):
                s = f"<b>{s}</b>"
            if st.get("i"):
                s = f"<i>{s}</i>"
            if st.get("u"):
                s = f"<u>{s}</u>"
            h = self.href(st.get("link"))
            if h:
                s = f'<a href="{esc(h)}">{s}</a>'
            out.append(s)
        return "".join(out)

    def font_css(self, page, el, color_default=None):
        fam = el.get("font") or page["font"]
        stack = model.FONT_STACKS.get(fam, f"'{fam}', sans-serif")
        color = el.get("color") or color_default or page["text_color"]
        css = f"font-family:{stack};font-size:{int(el.get('size', 16))}px;color:{color};"
        css += "font-weight:bold;" if el.get("bold") else "font-weight:normal;"
        if el.get("italic"):
            css += "font-style:italic;"
        return css

    @staticmethod
    def justify(align):
        return {"left": "flex-start", "right": "flex-end"}.get(align, "center")

    def wrap_link(self, inner, link):
        h = self.href(link)
        return f'<a href="{esc(h)}">{inner}</a>' if h else inner

    def link_html(self, page, el, text, href, style):
        fcss = self.font_css(page, el, page["link_color"])
        if style == "button":
            fcss = fcss.replace(f"color:{el.get('color') or page['link_color']};",
                                f"color:{el.get('color') or '#000000'};")
            return f'<a class="wm-btn" href="{esc(href)}" style="{fcss}">{text_html(text)}</a>'
        if style == "3D button":
            fcss = fcss.replace(f"color:{el.get('color') or page['link_color']};",
                                f"color:{el.get('color') or '#ffffff'};")
            return f'<a class="wm-btn3d" href="{esc(href)}" style="{fcss}">{text_html(text)}</a>'
        if style == "neon":
            col = el.get("color") or page["link_color"]
            return (f'<a class="wm-neon" href="{esc(href)}" style="{fcss}text-shadow:0 0 6px {col},0 0 12px {col};'
                    f'box-shadow:0 0 8px {col};">{text_html(text)}</a>')
        return (f'<div class="wm-flex" style="justify-content:center"><a class="wm-text" href="{esc(href)}" '
                f'style="{fcss}">{text_html(text)}</a></div>')

    # --------------------------------------------------------- elements
    def el_heading(self, page, el):
        color = el.get("color") or page["heading_color"]
        css = self.font_css(page, el, color) + f"margin:0;width:100%;text-align:{el['align']};line-height:1.1;"
        eff = el.get("effect")
        text = esc(el["text"])
        if eff == "shadow":
            css += "text-shadow:3px 3px 0 #000;"
        elif eff == "outline":
            css += "text-shadow:-2px -2px 0 #000,2px -2px 0 #000,-2px 2px 0 #000,2px 2px 0 #000;"
        elif eff == "glow":
            css += f"text-shadow:0 0 6px {color},0 0 14px {color},0 0 22px #fff;"
        elif eff == "3D":
            css += "text-shadow:1px 1px 0 #888,2px 2px 0 #777,3px 3px 0 #666,4px 4px 0 #555,5px 5px 0 #333;"
        elif eff == "rainbow":
            css += "text-shadow:2px 2px 0 #000;"
            out, i = [], 0
            for ch in el["text"]:
                if ch.isspace():
                    out.append(esc(ch))
                else:
                    out.append(f'<font color="{RAINBOW[i % len(RAINBOW)]}">{esc(ch)}</font>')
                    i += 1
            text = "".join(out)
        return f'<div class="wm-flex"><h1 style="{css}">{text}</h1></div>'

    def el_text(self, page, el):
        css = self.font_css(page, el) + f"text-align:{el['align']};width:100%;height:100%;line-height:1.3;"
        if el.get("bg"):
            css += f"background:{el['bg']};padding:4px;box-sizing:border-box;"
        return f'<div style="{css}">{self.rich_html(el)}</div>'

    def el_image(self, page, el):
        if el.get("src") and os.path.isfile(el["src"]) and imagefx.is_edited(el):
            # cropped / turned / filtered / framed: write the finished picture at its page size
            try:
                frames, dur = imagefx.render(el, el["w"], el["h"])
                key = ("imgfx", el["src"], os.path.getmtime(el["src"]), el["w"], el["h"], imagefx.edit_key(el))
                src = self.asset(key, frames, dur)
            except Exception as ex:  # fall back to the plain picture
                self.warnings.append(f"Couldn't apply picture edits to {os.path.basename(el['src'])}: {ex}")
                src = self.user_file(el.get("src"))
        else:
            src = self.user_file(el.get("src"))
        if not src:
            return "<!-- picture: no image chosen -->"
        img = (f'<img src="{esc(src)}" width="{el["w"]}" height="{el["h"]}" alt="{esc(el.get("alt", ""))}" '
               f'border="{int(el.get("border", 0))}" style="width:100%;height:100%;box-sizing:border-box;'
               f'border:{int(el.get("border", 0))}px solid {page["link_color"] if el.get("link") else "#000"}">')
        return self.wrap_link(img, el.get("link"))

    def el_clipart(self, page, el):
        frames, dur = art.clipart(el["art"])
        src = self.asset(("clip", el["art"]), frames, dur)
        img = f'<img src="{src}" width="{el["w"]}" height="{el["h"]}" alt="{esc(el["art"])}" border="0" ' \
              f'style="width:100%;height:100%;image-rendering:pixelated">'
        return self.wrap_link(img, el.get("link"))

    def el_link(self, page, el):
        return self.link_html(page, el, el["text"], self.href(el.get("target")) or "#", el["style"])

    def el_marquee(self, page, el):
        css = self.font_css(page, el) + f"line-height:{el['h']}px;height:{el['h']}px;"
        if el.get("bg"):
            css += f"background:{el['bg']};"
        d = el["direction"]
        attrs = 'behavior="alternate"' if d == "bounce" else f'direction="{d}"'
        return (f'<marquee {attrs} scrollamount="{int(el["speed"])}" style="{css}">'
                f'{esc(el["text"])}</marquee>')

    def el_blink(self, page, el):
        css = self.font_css(page, el)
        return (f'<div class="wm-flex" style="justify-content:{self.justify(el["align"])}">'
                f'<span class="wm-blink" style="{css}">{esc(el["text"])}</span></div>')

    def el_hr(self, page, el):
        if el["style"] == "groove":
            return (f'<div class="wm-flex"><hr size="{max(2, el["h"] // 2)}" style="width:100%;margin:0;'
                    f'border:2px groove {el["color"]};"></div>')
        img = art.hr_image(el["style"], el["w"], el["h"], el["color"])
        src = self.asset(("hr", el["style"], el["w"], el["h"], el["color"]), [img])
        return f'<img src="{src}" width="{el["w"]}" height="{el["h"]}" alt="----">'

    def el_construction(self, page, el):
        frames, dur = art.construction_frames(el["w"], el["h"], el["text"])
        src = self.asset(("uc", el["w"], el["h"], el["text"]), frames, dur)
        return f'<img src="{src}" width="{el["w"]}" height="{el["h"]}" alt="{esc(el["text"])}">'

    def el_counter(self, page, el):
        hh = max(12, min(el["h"] - 6, 60))
        img = art.counter_image(el["number"], el["digits"], el["style"], hh)
        src = self.asset(("ctr", el["number"], el["digits"], el["style"], hh), [img])
        still = f'<img src="{src}" width="{img.width}" height="{img.height}" alt="{el["number"]}">'
        if el.get("mode", "live") == "live" and el.get("counter_key"):
            digits = [self.asset(("ctrd", d, el["style"], hh), [im])
                      for d, im in enumerate(art.counter_digit_images(el["style"], hh))]
            self.live_counters = True
            still = (f'<span class="wm-counter" data-key="{esc(el["counter_key"])}" '
                     f'data-start="{int(el["number"])}" data-digits="{int(el["digits"])}" '
                     f'data-once="{1 if el.get("count_once") else 0}" data-imgs="{"|".join(digits)}" '
                     f'style="display:inline-flex">{still}</span>')
        return (f'<div class="wm-flex" style="justify-content:center;gap:8px">'
                f'<span style="{self.font_css(page, el)}">{esc(el["label"])}</span>{still}</div>')

    def el_navbar(self, page, el):
        direction = "row" if el["orientation"] == "horizontal" else "column"
        items = []
        for pg in model.content_pages(self.p):
            items.append(f'<div>{self.link_html(page, el, pg["title"], self.files[pg["id"]], el["style"])}</div>')
        return f'<div class="wm-nav" style="flex-direction:{direction}">{"".join(items)}</div>'

    def el_badge(self, page, el):
        img = art.badge_image(el["preset"])
        src = self.asset(("badge", el["preset"]), [img])
        tag = f'<img src="{src}" width="{el["w"]}" height="{el["h"]}" alt="{esc(el["preset"])}" border="0">'
        return self.wrap_link(tag, el.get("link"))

    def _mail(self, page, el, art_name, subject=None):
        frames, dur = art.clipart(art_name)
        src = self.asset(("clip", art_name), frames, dur)
        href = "mailto:" + el["address"]
        if subject:
            href += "?subject=" + urllib.parse.quote(subject)
        ih = max(16, el["h"] - 4)
        iw = int(frames[0].width * ih / frames[0].height)
        fcss = self.font_css(page, el, page["link_color"])
        return (f'<a href="{esc(href)}" class="wm-flex" style="justify-content:center;gap:6px;{fcss}">'
                f'<img src="{src}" width="{iw}" height="{ih}" border="0" alt="mail">'
                f'<span>{esc(el["text"])}</span></a>')

    def el_email(self, page, el):
        return self._mail(page, el, "mail")

    def el_music(self, page, el):
        src = self.user_file(el.get("src"), "music")
        if not src:
            return "<!-- music: no file chosen -->"
        attrs = " autoplay" if el.get("autoplay") else ""
        attrs += " loop" if el.get("loop") else ""
        return (f'<audio src="{esc(src)}" controls{attrs} style="width:100%;height:100%">'
                f'<embed src="{esc(src)}" autostart="{str(bool(el.get("autoplay"))).lower()}" '
                f'loop="{str(bool(el.get("loop"))).lower()}"></audio>')

    def el_box(self, page, el):
        css = self.font_css(page, el) + "width:100%;height:100%;box-sizing:border-box;padding:8px;"
        if el.get("bg"):
            css += f"background:{el['bg']};"
        if el["border"] != "none" and el["border_width"]:
            css += f"border:{el['border_width']}px {el['border']} {el['border_color']};"
        return f'<div style="{css}">{self.rich_html(el)}</div>'

    # --------------------------------------------------------- newer elements
    def el_wordart(self, page, el):
        img = wordart.render(el, el["w"], el["h"])
        key = ("wordart", el["w"], el["h"]) + tuple(repr(el.get(k)) for k in model.ELEMENTS["wordart"]["props"]
                                                   if k != "link")
        src = self.asset(key, [img])
        tag = (f'<img src="{src}" width="{el["w"]}" height="{el["h"]}" alt="{esc(el["text"])}" border="0" '
               f'style="width:100%;height:100%">')
        return self.wrap_link(tag, el.get("link"))

    def el_window(self, page, el):
        tc = el.get("title_color") or "#000080"
        light = "#%02x%02x%02x" % tuple(min(255, int(v + (255 - v) * 0.45)) for v in art._hex(tc))
        btns = '<span class="wm-win-btns"><b>_</b><b>&#9633;</b><b>X</b></span>' if el.get("buttons") else ""
        drag = " data-drag" if el.get("draggable") else ""
        if el.get("draggable"):
            self.page_js.add("window")
        body = self.font_css(page, el) + f"background:{el.get('body_bg') or '#ffffff'};"
        return (f'<div class="wm-win"{drag}><div class="wm-win-title" '
                f'style="background:linear-gradient(90deg,{tc},{light})"><span>{esc(el["title"])}</span>{btns}</div>'
                f'<div class="wm-win-body" style="{body}">{self.rich_html(el)}</div></div>')

    def el_table(self, page, el):
        rows = model.table_rows(el)
        bc = el.get("border_color") or "#c0c0c0"
        bw = int(el.get("border_width", 3))
        style = el.get("border", "3D")
        fcss = self.font_css(page, el)
        if style == "3D":
            tcss = f"border:{bw}px outset {bc};border-collapse:separate;border-spacing:2px;"
            cell_border = f"border:1px inset {bc};"
            attrs = f'border="{bw}" cellspacing="2"'
        elif style == "thin":
            tcss = f"border:1px solid {bc};border-collapse:collapse;"
            cell_border = f"border:1px solid {bc};"
            attrs = 'border="1" cellspacing="0"'
        else:
            tcss = "border:0;border-collapse:collapse;"
            cell_border = ""
            attrs = 'border="0" cellspacing="0"'
        out = [f'<table {attrs} cellpadding="4" style="width:100%;height:100%;table-layout:fixed;{tcss}'
               f'{fcss}text-align:{el.get("align", "left")}">']
        for i, row in enumerate(rows):
            head = i == 0 and el.get("header")
            if head:
                bg, extra, tag = el.get("header_bg") or "#000080", f"color:{el.get('header_color') or '#fff'};", "th"
            else:
                odd = (i - (1 if el.get("header") else 0)) % 2 == 1
                bg = (el.get("stripe") if odd and el.get("stripe") else el.get("bg")) or "transparent"
                extra, tag = "", "td"
            cells = "".join(f'<{tag} style="{cell_border}background:{bg};{extra}padding:4px;overflow:hidden;'
                            f'text-align:{el.get("align", "left")}">{text_html(c) or "&nbsp;"}</{tag}>'
                            for c in row)
            out.append(f"<tr>{cells}</tr>")
        return "".join(out) + "</table>"

    def el_list(self, page, el):
        size = int(el.get("size", 16))
        kind = el.get("bullet", "star")
        bsize = max(8, round(size * 0.95))
        src = None
        if kind != "number":
            frames, dur = art.bullet_frames(kind, bsize)
            src = self.asset(("bullet", kind, bsize), frames, dur)
        items = []
        for i, text in enumerate(model.list_items(el)):
            mark = (f'<img src="{src}" width="{bsize}" height="{bsize}" alt="*">' if src
                    else f'<b style="min-width:{bsize}px">{i + 1}.</b>')
            items.append(f'<li style="margin-bottom:{int(el.get("spacing", 6))}px">{mark}'
                         f'<span>{text_html(text)}</span></li>')
        return f'<ul class="wm-list" style="{self.font_css(page, el)}">{"".join(items)}</ul>'

    def el_bloglist(self, page, el):
        entries = model.blog_entries(self.p, el)
        if not entries:
            return "<!-- blog posts: no posts yet -->"
        size = int(el.get("size", 18))
        kind = el.get("bullet", "arrow")
        bsize = max(8, round(size * 0.95))
        src = None
        if kind != "number":
            frames, dur = art.bullet_frames(kind, bsize)
            src = self.asset(("bullet", kind, bsize), frames, dur)
        color = el.get("color") or page["text_color"]
        out = []
        for i, (post, title, date, excerpt) in enumerate(entries):
            href = esc(self.files[post["id"]])
            mark = (f'<img src="{src}" width="{bsize}" height="{bsize}" alt="*" style="margin-top:{max(0, (size - bsize) // 2 + 2)}px">'
                    if src else f'<b style="min-width:{bsize}px">{i + 1}.</b>')
            line = f'<a href="{href}">{esc(title)}</a>'
            if date:
                line += f' <span class="wm-blog-date" style="font-size:{round(size * 0.8)}px;color:{color}">- {esc(date)}</span>'
            if excerpt:
                line += (f'<div class="wm-blog-ex" style="font-size:{round(size * 0.85)}px;color:{color}">'
                         f'{text_html(excerpt)} <a href="{href}">Read more</a></div>')
            out.append(f'<div class="wm-blog-post" style="margin-bottom:{int(el.get("spacing", 12))}px">'
                       f'{mark}<div>{line}</div></div>')
        return f'<div class="wm-blog" style="{self.font_css(page, el, page["link_color"])}">{"".join(out)}</div>'

    def el_countdown(self, page, el):
        n = model.days_until(el.get("date", ""))
        before, num, after = model.countdown_words(el, n)
        if n is None:
            return "<!-- countdown: no date chosen -->"
        time = el.get("show") == "days + time"
        imgs = ""
        hh = max(12, min(int(el["h"]) - 8, int(el.get("size", 22)) + 8))
        style = el.get("style", "text")
        if style != "text" and not time:
            digits = [self.asset(("ctrd", d, style, hh), [im])
                      for d, im in enumerate(art.counter_digit_images(style, hh))]
            imgs = "|".join(digits)
            num = "".join(f'<img src="{digits[int(ch)]}" alt="{ch}">' for ch in num)
        else:
            num = esc(num)
        if time and n > 0:
            after = model.countdown_after_time(el)
        one = dict(el)
        after1 = model.countdown_words(one, 1)[2]
        self.page_js.add("countdown")
        return (f'<div class="wm-flex wm-countdown" data-date="{esc(el["date"])}" data-show="{esc(el.get("show"))}" '
                f'data-after="{esc(el.get("after", ""))}" data-after1="{esc(after1)}" data-done="{esc(el.get("done", ""))}" '
                f'data-imgs="{imgs}" style="justify-content:{self.justify(el.get("align"))};gap:8px;'
                f'{self.font_css(page, el)}white-space:nowrap">'
                f'<span class="wm-cd-b">{esc(before)}</span><span class="wm-cd-n" style="display:inline-flex">{num}'
                f'</span><span class="wm-cd-a">{esc(after)}</span></div>')

    def el_gallery(self, page, el):
        pics = [p for p in (el.get("pictures") or []) if p]
        if not pics:
            return "<!-- gallery: no pictures -->"
        cw, ch, pos, _ = model.gallery_layout(el)
        frame = el.get("frame", "3D")
        bw = model.GALLERY_FRAME_WIDTH.get(frame, 0)
        fc = el.get("frame_color") or "#c0c0c0"
        border = {"3D": f"border:{bw}px outset {fc};", "sunken": f"border:{bw}px inset {fc};",
                  "solid": f"border:{bw}px solid {fc};"}.get(frame, "")
        out = []
        for path, (x, y) in zip(pics, pos):
            full = self.user_file(path)
            if not full:
                continue
            try:
                thumb = imagefx_thumb(path, cw - 2 * bw, ch - 2 * bw)
            except Exception as ex:
                self.warnings.append(f"Couldn't make a thumbnail of {os.path.basename(path)}: {ex}")
                continue
            src = self.asset(("thumb", path, os.path.getmtime(path), cw - 2 * bw, ch - 2 * bw), [thumb])
            out.append(f'<a href="{esc(full)}" target="_blank" style="left:{x}px;top:{y}px;width:{cw}px;'
                       f'height:{ch}px;{border}"><img src="{src}" alt="{esc(os.path.basename(path))}" border="0"></a>')
        self.page_js.add("gallery")
        bg = f"background:{el['bg']};" if el.get("bg") else ""
        return f'<div class="wm-gallery" style="{bg}">{"".join(out)}</div>'

    def el_webring(self, page, el):
        fam = model.FONT_STACKS.get(page["font"], "sans-serif")
        c = el["color"]

        def lnk(label, url):
            return f'<a href="{esc(self.href(url) or "#")}" style="color:{c}">{label}</a>'
        return (f'<div style="width:100%;height:100%;box-sizing:border-box;border:4px ridge #c0c0c0;'
                f'background:{el["bg"]};color:{c};font-family:{fam};font-size:13px;text-align:center;'
                f'display:flex;flex-direction:column;justify-content:center;gap:6px">'
                f'<div>This site is a proud member of the <b>{esc(el["name"])}</b> webring!</div>'
                f'<div>[ {lnk("&lt;&lt; Prev", el["prev"])} | {lnk("Ring Home", el["home"])} | '
                f'{lnk("Next &gt;&gt;", el["next"])} ]</div></div>')

    # --------------------------------------------------------- pages
    def page_html(self, page):
        width = int(page["width"])
        bg_attr, bg_css = "", f"background-color:{page['bg_color']};"
        tile = None
        if page.get("bg_image"):
            tile = self.user_file(page["bg_image"])
        elif page.get("bg_pattern") not in (None, "", "none"):
            img = art.background(page["bg_pattern"])
            if img:
                tile = self.asset(("bg", page["bg_pattern"]), [img])
        if tile:
            bg_attr = f' background="{esc(tile)}"'
            bg_css += f"background-image:url('{tile}');"
            bg_css += dict((k, css) for k, _, css in model.BG_MODES).get(page.get("bg_mode", "tile"),
                                                                       "background-repeat:repeat;")
            if page.get("bg_fixed"):
                bg_css += "background-attachment:fixed;"
        fam = model.FONT_STACKS.get(page["font"], "serif")
        self.live_counters = False
        self.page_js = set()
        body = [self.layout_table(page)] if page.get("layout", "none") != "none" else []
        for el in page["elements"]:
            fn = getattr(self, "el_" + el["type"], None)
            if not fn or el.get("hidden"):
                continue
            style = f"left:{el['x']}px;top:{el['y']}px;width:{el['w']}px;height:{el['h']}px;"
            if el["type"] == "bloglist":
                style += "overflow:visible;"  # the list can be a little taller in some browsers
            body.append(f'<div class="wm-el" style="{style}">{fn(page, el)}</div>')
        effect = EFFECT_JS.get(page.get("effect"), "")
        for k in sorted(self.page_js):
            effect += WIDGET_JS[k]
        if self.live_counters:
            effect += (COUNTER_JS.replace("@SERVICE@", model.COUNTER_SERVICE)
                       .replace("@NS@", model.COUNTER_NAMESPACE)
                       .replace("@PREVIEW@", "true" if self.preview else "false"))
        script = f"<script type=\"text/javascript\">{effect}\n</script>\n" if effect else ""
        # links in the Menu frame open in the main frame
        base = '\n<base target="main">' if page.get("role") == "menu" and model.frames_on(self.p) else ""
        return f"""<!DOCTYPE HTML PUBLIC "-//W3C//DTD HTML 4.01 Transitional//EN">
<html>
<head>
<meta http-equiv="Content-Type" content="text/html; charset=utf-8">
<meta name="generator" content="WebMaker 98">{base}
<meta name="viewport" content="width={width + 20}">
<title>{esc(page['title'])}</title>
<style type="text/css">{CSS}
html {{ min-height:100%; }}
body {{ {bg_css} color:{page['text_color']}; font-family:{fam}; }}
a {{ color:{page['link_color']}; }} a:visited {{ color:{page['vlink_color']}; }}
</style>
</head>
<body bgcolor="{page['bg_color']}" text="{page['text_color']}" link="{page['link_color']}" vlink="{page['vlink_color']}" alink="#ff0000"{bg_attr}>
<!-- Made with WebMaker 98 - no HTML was harmed in the making of this page -->
<div class="wm-page" style="width:{width}px;height:{int(page['height'])}px">
{chr(10).join(body)}
</div>
{script}</body>
</html>
"""

    def layout_table(self, page):
        """A sidebar / banner layout, done the 1997 way: a table behind everything else."""
        W, H = int(page["width"]), int(page["height"])
        boxes = {name: (x0, y0, x1, y1) for name, x0, y0, x1, y1 in model.layout_boxes(page)}
        edge = page.get("side_edge", "ridge")
        bw = model.EDGE_WIDTH.get(edge, 0)
        col = page.get("side_color") or "#000080"
        css = f"background-color:{col};"
        if page.get("side_pattern", "none") != "none":
            tile = art.background(page["side_pattern"])
            if tile:
                css += f"background-image:url('{self.asset(('bg', page['side_pattern']), [tile])}');"
        if bw:
            style = {"ridge": "ridge", "raised": "outset", "sunken": "inset", "solid": "solid"}[edge]
            css += f"border:{bw}px {style} {col if edge != 'solid' else '#000000'};"

        def cell(name, extra=""):
            x0, y0, x1, y1 = boxes[name]
            return (f'<td width="{x1 - x0 - 2 * bw}" height="{y1 - y0 - 2 * bw}" bgcolor="{col}"{extra} '
                    f'style="{css}width:{x1 - x0 - 2 * bw}px;height:{y1 - y0 - 2 * bw}px">&nbsp;</td>')
        rows, lay = [], page["layout"]
        if "top" in boxes:
            span = ' colspan="2"' if lay == "top-left" else ""
            rows.append(f"<tr>{cell('top', span)}</tr>")
        if lay in ("left", "top-left"):
            rows.append(f'<tr>{cell("side")}<td>&nbsp;</td></tr>')
        elif lay == "right":
            rows.append(f'<tr><td>&nbsp;</td>{cell("side")}</tr>')
        elif lay == "top":
            rows.append('<tr><td>&nbsp;</td></tr>')
        return (f'<table class="wm-layout" width="{W}" height="{H}" border="0" cellspacing="0" cellpadding="0" '
                f'style="position:absolute;left:0;top:0;width:{W}px;height:{H}px;border-collapse:collapse">'
                + "".join(rows) + "</table>")

    def frameset_html(self):
        menu = model.menu_page(self.p)
        home = model.content_pages(self.p)[0]
        mode = self.p.get("frames", "left")
        if mode == "top":
            split = f'rows="{int(menu["height"]) + 4},*"'
        else:
            split = f'cols="{int(menu["width"]) + 20},*"'
        if self.p.get("frame_border", True):
            border = 'frameborder="1" border="6" framespacing="6"'
        else:
            border = 'frameborder="0" border="0" framespacing="0"'
        return f"""<!DOCTYPE HTML PUBLIC "-//W3C//DTD HTML 4.01 Frameset//EN">
<html>
<head>
<meta http-equiv="Content-Type" content="text/html; charset=utf-8">
<meta name="generator" content="WebMaker 98">
<title>{esc(home['title'])}</title>
</head>
<frameset {split} {border}>
  <frame src="{self.files[menu['id']]}" name="menu" scrolling="auto">
  <frame src="{self.files[home['id']]}" name="main" scrolling="auto">
  <noframes>
  <body>
  <p>This site uses frames, but your browser doesn't show them.
  <a href="{self.files[home['id']]}">Go to the home page</a> or <a href="{self.files[menu['id']]}">the menu</a>.</p>
  </body>
  </noframes>
</frameset>
</html>
"""

    def run(self):
        os.makedirs(self.out, exist_ok=True)
        for page in self.p["pages"]:
            with open(os.path.join(self.out, self.files[page["id"]]), "w", encoding="utf-8") as fh:
                fh.write(self.page_html(page))
        if model.frames_on(self.p):
            with open(os.path.join(self.out, "index.html"), "w", encoding="utf-8") as fh:
                fh.write(self.frameset_html())
        return os.path.join(self.out, "index.html")


def export_site(project, outdir, preview=False):
    """Write the site. Returns (index_path, page_files_by_id, warnings).
    preview=True makes live hit counters only read their count instead of adding a visit."""
    ex = Exporter(project, outdir, preview)
    index = ex.run()
    return index, ex.files, ex.warnings
