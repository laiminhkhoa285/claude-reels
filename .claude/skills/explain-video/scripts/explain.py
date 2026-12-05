#!/usr/bin/env python3
"""explain.py - biến một bài báo/văn bản thành video diễn giải có lồng tiếng tiếng Việt.

Lệnh:
  fetch   URL / PDF / DOCX / TXT -> source.md (văn bản sạch để đọc và tóm tắt)
  check   Kiểm tra storyboard.json, ước lượng thời lượng từng cảnh
  slides  Vẽ thử tất cả cảnh (không cần giọng đọc) -> ảnh xem trước
  build   Tạo giọng đọc, dựng hình động, phụ đề, nhạc nền -> video MP4

Chạy `python3 explain.py <lệnh> -h` để xem tuỳ chọn.
"""
from __future__ import annotations

import argparse
import asyncio
import hashlib
import html
import json
import math
import os
import random
import re
import shutil
import subprocess
import sys
import tempfile
import unicodedata
import urllib.request
import wave
import zipfile
from dataclasses import dataclass, field
from difflib import SequenceMatcher
from html.parser import HTMLParser
from pathlib import Path
from typing import Callable

SKILL = Path(__file__).resolve().parent.parent
FONTS = SKILL / "assets" / "fonts"
FPS = 30
SR = 48000
VOICES = {"nu": "vi-VN-HoaiMyNeural", "nam": "vi-VN-NamMinhNeural"}
FORMATS = {"9:16": (1080, 1920), "16:9": (1920, 1080), "1:1": (1080, 1080)}
END_PUNCT = re.compile(r"[.!?…;:]+[\"'”’)\]]*$")
COMMA = re.compile(r"[,–—]+$")
SYL_PER_SEC = 4.0  # tốc độ đọc ước lượng của giọng AI tiếng Việt ở +5% (tính cả ngắt câu)

THEMES = {
    "dark": dict(bg1="#0B1220", bg2="#1A2547", text="#F8FAFC", muted="#9AA8BF", accent="#FFD166",
                 accent2="#5EEAD4", card="#FFFFFF", card_a=16, glow=60),
    "light": dict(bg1="#FBF7EE", bg2="#EFE6D2", text="#1C2333", muted="#6B7280", accent="#E4572E",
                  accent2="#2E86AB", card="#FFFFFF", card_a=200, glow=45),
    "ocean": dict(bg1="#05304F", bg2="#0B5A7A", text="#FFFFFF", muted="#B7D3E3", accent="#FFC857",
                  accent2="#7CE0C3", card="#FFFFFF", card_a=22, glow=55),
    "forest": dict(bg1="#0F2A1D", bg2="#1E4630", text="#F4F1E8", muted="#B8C7B0", accent="#F2C14E",
                   accent2="#F78154", card="#FFFFFF", card_a=18, glow=50),
    "sepia": dict(bg1="#120E0A", bg2="#2A2017", text="#F3EBDD", muted="#B3A48C", accent="#E2A93B",
                  accent2="#D2493A", card="#FFF3DC", card_a=16, glow=42, water="#5B8FA8", land="#3A2E22"),
}


# --------------------------------------------------------------------------- helpers
def die(msg: str) -> None:
    print(f"[explain] LỖI: {msg}", file=sys.stderr)
    sys.exit(1)


def log(msg: str) -> None:
    print(f"[explain] {msg}", file=sys.stderr)


def run(cmd: list[str]) -> subprocess.CompletedProcess:
    res = subprocess.run(cmd, capture_output=True)
    if res.returncode != 0:
        die(f"lệnh thất bại: {' '.join(cmd[:6])} ...\n{res.stderr.decode('utf-8', 'replace')[-2500:]}")
    return res


def norm(word: str) -> str:
    return re.sub(r"[^\w]", "", unicodedata.normalize("NFC", word).lower())


def rgb(hexstr: str) -> tuple[int, int, int]:
    c = hexstr.lstrip("#")
    if len(c) != 6:
        die(f"màu không hợp lệ: {hexstr} (dùng dạng #RRGGBB)")
    return tuple(int(c[i:i + 2], 16) for i in (0, 2, 4))  # type: ignore


def ease(p: float) -> float:
    p = max(0.0, min(1.0, p))
    return 1 - (1 - p) ** 3


def syllables(text: str) -> int:
    return len(re.findall(r"\w+", text))


# --------------------------------------------------------------------------- fetch
class _Extract(HTMLParser):
    BLOCK = {"p", "h1", "h2", "h3", "h4", "li", "blockquote", "figcaption", "pre", "td"}
    SKIP = {"script", "style", "noscript", "nav", "header", "footer", "aside", "form", "svg", "button",
            "iframe", "select", "template"}

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.meta: dict[str, str] = {}
        self.title = ""
        self.skip = 0
        self.in_title = False
        self.stack: list[str] = []
        self.blocks: list[tuple[str, str, bool]] = []  # (tag, text, in_article)
        self.cur: list[str] = []
        self.cur_tag = ""
        self.article = 0

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "meta":
            k = (a.get("property") or a.get("name") or "").lower()
            if k and a.get("content"):
                self.meta.setdefault(k, a["content"])
            return
        if tag in ("br",):
            self.cur.append(" ")
            return
        if tag in self.SKIP:
            self.skip += 1
        if tag == "title":
            self.in_title = True
        if tag in ("article", "main"):
            self.article += 1
        if tag in self.BLOCK and not self.skip:
            self._flush()
            self.cur_tag = tag

    def handle_endtag(self, tag):
        if tag in self.SKIP and self.skip:
            self.skip -= 1
        if tag == "title":
            self.in_title = False
        if tag in self.BLOCK:
            self._flush()
        if tag in ("article", "main") and self.article:
            self.article -= 1

    def handle_data(self, data):
        if self.in_title:
            self.title += data
        elif not self.skip and self.cur_tag:
            self.cur.append(data)

    def _flush(self):
        txt = re.sub(r"\s+", " ", "".join(self.cur)).strip()
        if txt and self.cur_tag:
            self.blocks.append((self.cur_tag, txt, self.article > 0))
        self.cur, self.cur_tag = [], ""


def fetch_wikipedia(url: str) -> tuple[str, dict] | None:
    """Wikipedia chặn User-Agent giả trình duyệt: dùng API chính thức với User-Agent mô tả công cụ."""
    from urllib.parse import unquote, urlparse, quote
    u = urlparse(url)
    m = re.match(r"/wiki/(.+)", u.path)
    if not (u.hostname or "").endswith("wikipedia.org") or not m:
        return None
    title = unquote(m.group(1))
    api = (f"{u.scheme}://{u.hostname}/w/api.php?action=parse&page={quote(title)}"
           "&prop=text|revid&format=json&formatversion=2&redirects=1&disabletoc=1")
    req = urllib.request.Request(api, headers={"User-Agent": "explain-video/1.0 (Claude Code skill; summarizer)"})
    with urllib.request.urlopen(req, timeout=40) as r:
        data = json.loads(r.read().decode("utf-8"))
    if "error" in data:
        raise RuntimeError(data["error"].get("info", "lỗi API Wikipedia"))
    return wiki_to_md(data, url)


def wiki_to_md(data: dict, url: str) -> tuple[str, dict]:
    page = data["parse"]["text"]
    # bỏ chú thích [1], bảng điều hướng, phần tham khảo
    page = re.sub(r'<sup[^>]*class="[^"]*reference[^"]*".*?</sup>', "", page, flags=re.S)
    page = re.sub(r'<(div|table)[^>]*class="[^"]*(navbox|reflist|metadata|ambox|sidebar)[^"]*".*?</\1>', "", page,
                  flags=re.S)
    page = re.split(r'<h2[^>]*id="(?:Tham_khảo|Chú_thích|Ghi_chú|Liên_kết_ngoài|Đọc_thêm)"', page)[0]
    text, _ = html_to_md(page)
    return text, {"url": url, "title": data["parse"]["title"], "site": "Wikipedia",
                  "revision": str(data["parse"].get("revid", ""))}


def fetch_url(url: str) -> tuple[str, dict]:
    wiki = fetch_wikipedia(url)
    if wiki:
        return wiki
    req = urllib.request.Request(url, headers={
        "User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124 Safari/537.36",
        "Accept-Language": "vi,en;q=0.8",
    })
    with urllib.request.urlopen(req, timeout=30) as r:
        raw = r.read()
        ctype = r.headers.get("Content-Type", "")
        charset = r.headers.get_content_charset() or "utf-8"
    if "pdf" in ctype or raw[:5] == b"%PDF-":
        tmp = Path(tempfile.mkdtemp()) / "doc.pdf"
        tmp.write_bytes(raw)
        return read_pdf(tmp), {"url": url}
    text, meta = html_to_md(raw.decode(charset, "replace"))
    meta["url"] = url
    return text, meta


def html_to_md(page: str) -> tuple[str, dict]:
    p = _Extract()
    p.feed(page)
    p._flush()
    blocks = p.blocks
    if sum(1 for b in blocks if b[2]) >= 3:  # có thẻ <article>: chỉ lấy phần trong bài
        blocks = [b for b in blocks if b[2]]
    lines = []
    for tag, txt, _ in blocks:
        if tag == "p" and len(txt) < 40 and not re.search(r"[.!?:]$", txt):
            continue  # dòng ngắn kiểu menu, nút bấm
        if tag in ("h1", "h2", "h3", "h4"):
            lines.append(f"\n## {txt}\n")
        elif tag == "li":
            lines.append(f"- {txt}")
        elif tag == "blockquote":
            lines.append(f"> {txt}")
        else:
            lines.append(txt)
    m = p.meta
    meta = {
        "title": html.unescape(m.get("og:title") or p.title.strip()),
        "site": m.get("og:site_name", ""),
        "author": m.get("author") or m.get("article:author", ""),
        "published": m.get("article:published_time") or m.get("pubdate") or m.get("date", ""),
        "description": m.get("og:description") or m.get("description", ""),
    }
    return "\n".join(lines), meta


def read_pdf(path: Path) -> str:
    if shutil.which("pdftotext"):
        return run(["pdftotext", "-enc", "UTF-8", str(path), "-"]).stdout.decode("utf-8", "replace")
    try:
        from pypdf import PdfReader  # type: ignore
    except ImportError:
        die("cần pdftotext (gói poppler-utils) hoặc thư viện pypdf để đọc PDF")
    return "\n".join((pg.extract_text() or "") for pg in PdfReader(str(path)).pages)


def read_docx(path: Path) -> str:
    with zipfile.ZipFile(path) as z:
        xml = z.read("word/document.xml").decode("utf-8")
    paras = []
    for p in re.findall(r"<w:p[ >].*?</w:p>", xml, flags=re.S):
        t = "".join(re.findall(r"<w:t[^>]*>(.*?)</w:t>", p, flags=re.S))
        if t.strip():
            paras.append(html.unescape(t))
    return "\n\n".join(paras)


def cmd_fetch(args) -> None:
    src = args.source
    meta: dict = {}
    if re.match(r"https?://", src):
        try:
            text, meta = fetch_url(src)
        except Exception as e:  # noqa
            hint = "\nWikipedia báo 429: đợi vài phút rồi thử lại." if "429" in str(e) else ""
            die(f"không tải được {src}: {e}{hint}\nNếu trang chặn bot, hãy dán nội dung bài vào file .txt rồi chạy lại.")
    else:
        p = Path(src)
        if not p.exists():
            die(f"không thấy file {p}")
        ext = p.suffix.lower()
        if ext == ".pdf":
            text = read_pdf(p)
        elif ext == ".docx":
            text = read_docx(p)
        elif ext in (".html", ".htm"):
            text, meta = html_to_md(p.read_text(encoding="utf-8", errors="replace"))
        else:
            text = p.read_text(encoding="utf-8", errors="replace")
        meta.setdefault("file", p.name)
    text = re.sub(r"\n{3,}", "\n\n", unicodedata.normalize("NFC", text)).strip()
    head = ["---"] + [f"{k}: {v}" for k, v in meta.items() if v] + ["---", ""]
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(head) + text + "\n", encoding="utf-8")
    n = len(text.split())
    log(f"đã lưu {out}: {n} chữ (đọc khoảng {max(1, round(n / 220))} phút)")
    if n < 150:
        log("cảnh báo: lấy được rất ít chữ. Trang có thể cần đăng nhập hoặc tải bằng JavaScript; "
            "hãy kiểm tra file, hoặc dán nội dung bài vào file .txt.")


# --------------------------------------------------------------------------- storyboard
def load_board(path: Path, a=None) -> dict:
    try:
        b = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as e:
        die(f"{path} không phải JSON hợp lệ: {e}")
    if not b.get("scenes"):
        die("storyboard không có cảnh nào (\"scenes\")")
    for k in ("format", "theme", "accent", "voice", "rate"):
        v = getattr(a, k, None) if a else None
        if v:
            b[k] = v
    b.setdefault("format", "9:16")
    b.setdefault("theme", "dark")
    if b["format"] not in FORMATS:
        die(f"format phải là một trong {', '.join(FORMATS)}")
    if b["theme"] not in THEMES:
        die(f"theme phải là một trong {', '.join(THEMES)}")
    for i, s in enumerate(b["scenes"]):
        s.setdefault("type", "point")
        if s["type"] not in BUILDERS:
            die(f"cảnh {i + 1}: type '{s['type']}' không hợp lệ ({', '.join(BUILDERS)})")
        say = s.get("say", "")
        s["_chunks"] = [x.strip() for x in ([say] if isinstance(say, str) else say) if x and x.strip()]
        if not s["_chunks"]:
            die(f"cảnh {i + 1} ({s['type']}) thiếu lời đọc \"say\"")
    b["_dir"] = path.parent
    return b


def cmd_check(args) -> None:
    b = load_board(Path(args.storyboard), args)
    total = 0.0
    words = 0
    for i, s in enumerate(b["scenes"]):
        syl = sum(syllables(c) for c in s["_chunks"])
        words += syl
        est = 0.4 + syl / SYL_PER_SEC + 0.35 * (len(s["_chunks"]) - 1) + 0.55 + float(s.get("hold", 0))
        total += est
        items = len(s.get("items", []) or []) + (1 if s.get("cta") and s.get("items") else 0)
        warn = ""
        if items and len(s["_chunks"]) not in (1, items, items + 1):
            warn = f"  (!) {items} ý nhưng {len(s['_chunks'])} đoạn lời: ý sẽ hiện đều nhau"
        if s["type"] == "image" and not (b["_dir"] / s.get("image", "")).is_file():
            warn += f"  (!) không thấy ảnh {s.get('image')}"
        print(f"{i + 1:2d}. {s['type']:<9} ~{est:4.1f}s  {syl:3d} tiếng | {s['_chunks'][0][:60]}{warn}")
    print(f"Tổng: {len(b['scenes'])} cảnh, {words} tiếng, khoảng {total:.0f} giây ({b['format']}, theme {b['theme']})")


# --------------------------------------------------------------------------- text rendering
_font_cache: dict = {}
FONT_FILES = {"regular": "BeVietnamPro-Regular.ttf", "semibold": "BeVietnamPro-SemiBold.ttf",
              "bold": "BeVietnamPro-Bold.ttf", "black": "BeVietnamPro-ExtraBold.ttf",
              "italic": "BeVietnamPro-Italic.ttf"}


def font(kind: str, size: int):
    from PIL import ImageFont
    key = (kind, int(size))
    if key not in _font_cache:
        _font_cache[key] = ImageFont.truetype(str(FONTS / FONT_FILES[kind]), int(size))
    return _font_cache[key]


def tokens(text: str) -> list[list[tuple[str, bool]]]:
    """'abc **nhấn mạnh**, xyz' -> mỗi chữ là list các đoạn (chữ, có nhấn mạnh không).
    Dấu câu dính liền sau phần nhấn mạnh được giữ cùng chữ để không bị tách dòng."""
    out: list[list[tuple[str, bool]]] = []
    glue = False
    for i, part in enumerate(re.split(r"\*\*", unicodedata.normalize("NFC", str(text)))):
        hl = i % 2 == 1
        words = part.split()
        for k, w in enumerate(words):
            if k == 0 and glue and out and not part[:1].isspace():
                out[-1].append((w, hl))
            else:
                out.append([(w, hl)])
        glue = bool(part) and not part[-1:].isspace()
    return out


def tok_len(f, t) -> float:
    return sum(f.getlength(x) for x, _ in t)


def wrap(toks, f, max_w: float) -> list:
    sp = f.getlength(" ")
    lines, cur, cw = [], [], 0.0
    for t in toks:
        w = tok_len(f, t)
        if cur and cw + sp + w > max_w:
            lines.append(cur)
            cur, cw = [], 0.0
        cw = cw + (sp if cur else 0) + w
        cur.append(t)
    if cur:
        lines.append(cur)
    # tránh dòng cuối chỉ có 1 chữ (mồ côi)
    if len(lines) >= 2 and len(lines[-1]) == 1 and len(lines[-2]) >= 3:
        lines[-1].insert(0, lines[-2].pop())
    return lines


@dataclass
class TextStyle:
    kind: str
    size: int
    color: tuple
    hl: tuple | None = None
    leading: float = 1.22
    align: str = "left"
    tracking: float = 0.0


def text_img(text: str, st: TextStyle, max_w: float, max_lines: int = 0, min_size: int = 0):
    """Vẽ đoạn chữ (tự xuống dòng, **nhấn mạnh** bằng màu hl). Tự thu nhỏ để không quá max_lines dòng."""
    from PIL import Image, ImageDraw
    size = st.size
    toks = tokens(text)
    while True:
        f = font(st.kind, size)
        lines = wrap(toks, f, max_w)
        sp_ = f.getlength(" ")
        too_wide = any(sum(tok_len(f, t) for t in ln) + sp_ * (len(ln) - 1) > max_w for ln in lines)
        if (not max_lines or len(lines) <= max_lines) and not too_wide:
            break
        if size <= (min_size or st.size * 0.55) and not too_wide:
            break
        if size <= 12:
            break
        size = int(size * 0.93)
    asc, desc = f.getmetrics()
    lh = int(size * st.leading)
    pad_top = max(0, asc - size) + int(size * 0.08)  # chỗ cho dấu tiếng Việt chồng lên chữ hoa
    sp = f.getlength(" ")
    widths = [sum(tok_len(f, t) for t in ln) + sp * (len(ln) - 1) for ln in lines]
    W = int(max(widths) if st.align == "left" else max_w) + 4
    H = pad_top + lh * (len(lines) - 1) + asc + desc + 4
    img = Image.new("RGBA", (max(W, 1), max(H, 1)), (0, 0, 0, 0))
    img.info["size"] = size  # cỡ chữ thực dùng sau khi tự thu nhỏ
    d = ImageDraw.Draw(img)
    for i, ln in enumerate(lines):
        x = 0.0 if st.align == "left" else (W - widths[i]) / 2
        y = pad_top + i * lh
        for t in ln:
            for w, h in t:
                d.text((x, y), w, font=f, fill=(*(st.hl if (h and st.hl) else st.color), 255))
                x += f.getlength(w)
            x += sp
    return img


def rounded(w: int, h: int, r: int, fill: tuple, outline: tuple | None = None, width: int = 0):
    from PIL import Image, ImageDraw
    img = Image.new("RGBA", (int(w), int(h)), (0, 0, 0, 0))
    ImageDraw.Draw(img).rounded_rectangle([0, 0, int(w) - 1, int(h) - 1], radius=r, fill=fill,
                                          outline=outline, width=width)
    return img


def compose(base, top, x: int, y: int):
    base.alpha_composite(top, (int(x), int(y)))
    return base


# --------------------------------------------------------------------------- scene layout
@dataclass
class El:
    img: object
    x: int = 0
    y: int = 0
    slot: int = 0          # 0 = hiện ngay đầu cảnh; k>0 = hiện khi đọc tới ý thứ k
    anim: str = "rise"     # rise | fade | pop | none
    dur: float = 0.45
    t: float = 0.0
    render: Callable | None = None   # render(p_anim, t_scene) -> ảnh (số đếm, ảnh Ken Burns)
    live: bool = False     # vẽ lại mọi khung hình
    dy: int | None = None  # vị trí dọc cố định trong hàng (cho phần tử chồng lên nhau, vd sơ đồ)


@dataclass
class Ctx:
    W: int
    H: int
    th: dict
    s: float              # hệ số cỡ chữ
    box: tuple            # x0, y0, w, h vùng nội dung
    vertical: bool
    base_dir: Path

    def c(self, k):
        return rgb(self.th[k])


def make_ctx(board: dict, scale: float = 1.0) -> Ctx:
    W, H = FORMATS[board["format"]]
    th = dict(THEMES[board["theme"]])
    if board.get("accent"):
        th["accent"] = board["accent"]
    if board.get("accent2"):
        th["accent2"] = board["accent2"]
    if board["format"] == "9:16":
        box = (90, 300, W - 180, 1030)
        s = 1.1
    elif board["format"] == "16:9":
        box = (150, 150, W - 300, 790)
        s = 1.18
    else:
        box = (90, 170, W - 180, 640)
        s = 0.8
    return Ctx(W, H, th, s * scale, box, board["format"] == "9:16", board["_dir"])


def st(ctx: Ctx, kind: str, size: float, color: str = "text", hl: str | None = "accent", **kw) -> TextStyle:
    return TextStyle(kind, int(size * ctx.s), ctx.c(color), ctx.c(hl) if hl else None, **kw)


def pill(ctx: Ctx, text: str, color: str = "accent", size: float = 34):
    t = text_img(text.upper(), st(ctx, "bold", size, hl=None), 2000)
    from PIL import Image
    t2 = Image.new("RGBA", t.size)
    bg = ctx.th["bg1"]
    # chữ màu nền trên viên thuốc màu nhấn
    t2.paste(Image.new("RGBA", t.size, (*rgb(bg), 255)), (0, 0), t)
    px, py = int(26 * ctx.s), int(10 * ctx.s)
    out = rounded(t.width + 2 * px, t.height + 2 * py, (t.height + 2 * py) // 2, (*ctx.c(color), 255))
    return compose(out, t2, px, py)


def card(ctx: Ctx, w: int, h: int, accent: str | None = None):
    th = ctx.th
    img = rounded(w, h, int(28 * ctx.s), (*rgb(th["card"]), th["card_a"]))
    if accent:
        bar = rounded(int(10 * ctx.s), h - int(36 * ctx.s), int(5 * ctx.s), (*ctx.c(accent), 255))
        compose(img, bar, int(16 * ctx.s), int(18 * ctx.s))
    return img


def marker(ctx: Ctx, label: str, color: str = "accent", d: float = 74):
    from PIL import ImageDraw
    d = int(d * ctx.s)
    img = rounded(d, d, d // 2, (*ctx.c(color), 255))
    f = font("black", int(d * 0.46))
    ImageDraw.Draw(img).text((d / 2, d / 2), label, font=f, fill=(*rgb(ctx.th["bg1"]), 255), anchor="mm")
    return img


def check_mark(ctx: Ctx, color: str = "accent", d: float = 64):
    from PIL import ImageDraw
    d = int(d * ctx.s)
    img = rounded(d, d, d // 2, (*ctx.c(color), 255))
    w = max(4, d // 9)
    ImageDraw.Draw(img).line([(d * 0.28, d * 0.52), (d * 0.44, d * 0.68), (d * 0.73, d * 0.34)],
                             fill=(*rgb(ctx.th["bg1"]), 255), width=w, joint="curve")
    return img


def item_card(ctx: Ctx, text: str, w: int, mark, size: float = 48):
    pad = int(30 * ctx.s)
    gap = int(26 * ctx.s)
    t = text_img(text, st(ctx, "semibold", size), w - 2 * pad - mark.width - gap, max_lines=4)
    h = max(t.height, mark.height) + 2 * pad
    c = card(ctx, w, h)
    compose(c, mark, pad, (h - mark.height) // 2)
    compose(c, t, pad + mark.width + gap, (h - t.height) // 2)
    return c


# Mỗi builder trả về danh sách "hàng"; mỗi hàng là list El (x tính từ mép trái vùng nội dung).
def b_title(ctx: Ctx, s: dict, board: dict):
    x0, y0, bw, bh = ctx.box
    rows = []
    if s.get("kicker", "TÓM TẮT"):
        rows.append([El(pill(ctx, s.get("kicker", "TÓM TẮT")), slot=0, anim="pop")])
    rows.append([El(text_img(s.get("title", board.get("title", "")), st(ctx, "black", 112, leading=1.14), bw,
                             max_lines=5), slot=0)])
    if s.get("subtitle"):
        rows.append([El(text_img(s["subtitle"], st(ctx, "regular", 52, "muted"), bw, max_lines=4), slot=0)])
    src = s.get("source", board.get("source"))
    if src:
        line = rounded(int(80 * ctx.s), int(6 * ctx.s), 3, (*ctx.c("accent"), 255))
        rows.append([El(line, slot=0, anim="fade")])
        rows.append([El(text_img(src, st(ctx, "semibold", 36, "muted"), bw, max_lines=2), slot=0)])
    return rows


def b_point(ctx: Ctx, s: dict, board: dict):
    bw = ctx.box[2]
    rows = []
    if s.get("label"):
        rows.append([El(pill(ctx, s["label"], s.get("color", "accent")), anim="pop")])
    if s.get("heading"):
        rows.append([El(text_img(s["heading"], st(ctx, "black", 92, leading=1.16), bw, max_lines=6))])
    if s.get("body"):
        rows.append([El(text_img(s["body"], st(ctx, "regular", 56, "text", leading=1.35), bw, max_lines=8),
                        slot=1 if len(s["_chunks"]) > 1 else 0)])
    return rows


def b_bullets(ctx: Ctx, s: dict, board: dict, mark_fn=None):
    bw = ctx.box[2]
    rows = []
    if s.get("label"):
        rows.append([El(pill(ctx, s["label"]), anim="pop")])
    if s.get("heading"):
        rows.append([El(text_img(s["heading"], st(ctx, "black", 84, leading=1.16), bw, max_lines=4))])
    items = s.get("items", [])
    numbered = s.get("numbered", True)
    for i, it in enumerate(items):
        mk = mark_fn(i) if mark_fn else (marker(ctx, str(i + 1)) if numbered else check_mark(ctx))
        rows.append([El(item_card(ctx, it, bw, mk, 50 if len(items) > 3 else 56), slot=i + 1)])
    return rows


def b_outro(ctx: Ctx, s: dict, board: dict):
    s = dict(s)
    s.setdefault("heading", "Tóm lại")
    s.setdefault("numbered", False)
    rows = b_bullets(ctx, s, board, mark_fn=lambda i: check_mark(ctx, "accent2" if i % 2 else "accent"))
    n = len(s.get("items", []))
    if s.get("cta"):
        rows.append([El(pill(ctx, s["cta"], "accent2", 36), slot=n + 1 if n else 0, anim="pop")])
    return rows


def parse_number(v: str):
    m = re.match(r"^(\D*?)(\d[\d.,]*)(.*)$", str(v).strip())
    if not m:
        return None
    pre, num, suf = m.groups()
    if "," in num:          # kiểu Việt: 1.234,5
        val = float(num.replace(".", "").replace(",", "."))
        dec = len(num.split(",")[1])
        style = "vi"
    elif re.fullmatch(r"\d{1,3}(\.\d{3})+", num):
        val, dec, style = float(num.replace(".", "")), 0, "vi"
    else:
        val = float(num)
        dec = len(num.split(".")[1]) if "." in num else 0
        style = "en"
    return pre, val, dec, style, suf


def fmt_number(val: float, dec: int, style: str) -> str:
    s = f"{val:,.{dec}f}"  # 1,234.5
    if style == "vi":
        s = s.replace(",", "§").replace(".", ",").replace("§", ".")
    elif len(str(int(val))) <= 4:
        s = s.replace(",", "")  # năm 2024 không có dấu phân cách
    return s


def b_number(ctx: Ctx, s: dict, board: dict):
    bw = ctx.box[2]
    rows = []
    if s.get("label_top"):
        rows.append([El(pill(ctx, s["label_top"]), anim="pop")])
    value = str(s.get("value", ""))
    big = st(ctx, "black", s.get("size", 300), "accent", hl=None, align="center", leading=1.0)
    final = text_img(value, big, bw, max_lines=1, min_size=60)
    num = parse_number(value)
    el = El(final, anim="pop", dur=1.1)
    if num and s.get("count", num[1] >= 10 or num[2] > 0) and "/" not in value:
        pre, val, dec, style, suf = num
        fw, fh = final.size
        fsize = final.info.get("size", big.size)

        def render(p, _t, pre=pre, val=val, dec=dec, style=style, suf=suf):
            from PIL import Image
            if p >= 1:
                return final
            txt = pre + fmt_number(val * ease(p), dec, style) + suf
            im = text_img(txt, TextStyle(big.kind, fsize, big.color, align="left", leading=1.0), 10 ** 5)
            out = Image.new("RGBA", (fw, fh))
            out.alpha_composite(im.crop((0, 0, min(im.width, fw), min(im.height, fh))),
                                (max(0, (fw - im.width) // 2), 0))
            return out
        el.render = render
        el.anim = "fade"
    rows.append([el])
    if s.get("label"):
        rows.append([El(text_img(s["label"], st(ctx, "bold", 66, align="center"), bw, max_lines=4), slot=0)])
    if s.get("note"):
        rows.append([El(text_img(s["note"], st(ctx, "regular", 46, "muted", align="center"), bw, max_lines=4),
                        slot=1 if len(s["_chunks"]) > 1 else 0)])
    return rows


def b_quote(ctx: Ctx, s: dict, board: dict):
    bw = ctx.box[2]
    q = text_img("“", TextStyle("black", int(260 * ctx.s), ctx.c("accent"), leading=0.9), bw)
    q = q.crop((0, int(q.height * 0.12), q.width, int(q.height * 0.62)))
    rows = [[El(q, anim="pop")],
            [El(text_img(s.get("text", ""), st(ctx, "semibold", 68, leading=1.3), bw, max_lines=8))]]
    if s.get("author"):
        rows.append([El(text_img("— " + s["author"], st(ctx, "regular", 46, "muted"), bw, max_lines=3),
                        anim="fade")])
    return rows


def b_compare(ctx: Ctx, s: dict, board: dict):
    bw = ctx.box[2]
    rows = []
    if s.get("heading"):
        rows.append([El(text_img(s["heading"], st(ctx, "black", 80, leading=1.16), bw, max_lines=3))])
    sides = [s.get("left", {}), s.get("right", {})]
    colors = ["accent", "accent2"]
    gap = int(36 * ctx.s)
    cw = bw if ctx.vertical else (bw - gap) // 2
    cards = []
    for k, side in enumerate(sides):
        pad = int(34 * ctx.s)
        parts = [text_img(side.get("title", ""), st(ctx, "black", 58, colors[k], hl=None), cw - 2 * pad, 2)]
        for it in side.get("items", []):
            dot = rounded(int(16 * ctx.s), int(16 * ctx.s), int(8 * ctx.s), (*ctx.c(colors[k]), 255))
            t = text_img(it, st(ctx, "regular", 48), cw - 2 * pad - int(40 * ctx.s), 4)
            from PIL import Image
            row = Image.new("RGBA", (cw - 2 * pad, t.height))
            compose(row, dot, 0, int(t.height / 2 - dot.height / 2) if t.height < 90 * ctx.s else int(26 * ctx.s))
            compose(row, t, int(40 * ctx.s), 0)
            parts.append(row)
        h = sum(p.height for p in parts) + int(18 * ctx.s) * (len(parts) - 1) + 2 * pad
        c = card(ctx, cw, h, accent=colors[k])
        y = pad
        for p in parts:
            compose(c, p, pad + int(16 * ctx.s), y)
            y += p.height + int(18 * ctx.s)
        cards.append(c)
    if ctx.vertical:
        vs = text_img("VS", st(ctx, "black", 44, "muted", hl=None), 200)
        rows += [[El(cards[0], slot=1)], [El(vs, slot=2, anim="pop", x=(bw - vs.width) // 2)], [El(cards[1], slot=2)]]
    else:
        rows.append([El(cards[0], slot=1), El(cards[1], slot=2, x=cw + gap)])
    return rows


def b_timeline(ctx: Ctx, s: dict, board: dict):
    from PIL import Image, ImageDraw
    bw = ctx.box[2]
    rows = []
    if s.get("heading"):
        rows.append([El(text_img(s["heading"], st(ctx, "black", 80, leading=1.16), bw, max_lines=3))])
    items = s.get("items", [])
    col = int(230 * ctx.s)
    dotd = int(30 * ctx.s)
    for i, it in enumerate(items):
        time_ = it.get("time", "") if isinstance(it, dict) else ""
        txt = it.get("text", "") if isinstance(it, dict) else str(it)
        tt = text_img(time_, st(ctx, "black", 56, "accent", hl=None), col - int(20 * ctx.s), 2)
        body = text_img(txt, st(ctx, "regular", 50), bw - col - int(70 * ctx.s), 5)
        h = max(tt.height, body.height) + int(44 * ctx.s)
        img = Image.new("RGBA", (bw, h))
        d = ImageDraw.Draw(img)
        lx = col + int(14 * ctx.s)
        if i < len(items) - 1:
            d.line([(lx + dotd // 2, dotd), (lx + dotd // 2, h)], fill=(*ctx.c("muted"), 120), width=max(3, int(4 * ctx.s)))
        d.ellipse([lx, int(8 * ctx.s), lx + dotd, int(8 * ctx.s) + dotd], fill=(*ctx.c("accent"), 255))
        compose(img, tt, 0, 0)
        compose(img, body, col + int(70 * ctx.s), 0)
        rows.append([El(img, slot=i + 1)])
    return rows


def b_image(ctx: Ctx, s: dict, board: dict):
    from PIL import Image, ImageOps
    bw, bh = ctx.box[2], ctx.box[3]
    p = ctx.base_dir / s.get("image", "")
    if not p.is_file():
        die(f"không thấy ảnh {p}")
    src = ImageOps.exif_transpose(Image.open(p)).convert("RGB")
    cap = text_img(s["caption"], st(ctx, "semibold", 46, align="center"), bw, 4) if s.get("caption") else None
    credit = text_img(s["credit"], st(ctx, "regular", 30, "muted", align="center"), bw, 2) if s.get("credit") else None
    gap = int(34 * ctx.s)
    ih = bh - (cap.height + gap if cap else 0) - (credit.height + gap if credit else 0) - 4
    iw = bw
    ar = src.width / src.height
    if not ctx.vertical:  # khung ngang: giữ tỉ lệ ảnh, không cắt quá nhiều
        iw = min(bw, int(ih * max(ar, 1.0)))
    else:
        ih = min(ih, int(iw / min(ar, 0.75)))
    mask = rounded(iw, ih, int(32 * ctx.s), (255, 255, 255, 255)).getchannel("A")
    zoom = float(s.get("zoom", 0.08))
    sc = max(iw / src.width, ih / src.height) * (1 + zoom)
    big = src.resize((int(src.width * sc) + 2, int(src.height * sc) + 2), Image.LANCZOS)
    dur = [10.0]

    def render(_p, t):
        k = min(1.0, t / max(dur[0], 0.1))
        z = 1 + zoom * (1 - k) if s.get("zoom_out") else 1 + zoom * k
        cw, ch = iw * (1 + zoom) / z, ih * (1 + zoom) / z
        cx = big.width / 2 + (big.width - cw) / 2 * float(s.get("pan", 0)) * (k - 0.5)
        box = (cx - cw / 2, big.height / 2 - ch / 2, cx + cw / 2, big.height / 2 + ch / 2)
        fr = big.resize((iw, ih), Image.BILINEAR, box=box).convert("RGBA")
        fr.putalpha(mask)
        return fr

    el = El(render(0, 0), anim="fade", dur=0.6, render=render, live=True, x=(bw - iw) // 2)
    el.dur_ref = dur  # type: ignore
    rows = [[el]]
    if cap:
        rows.append([El(cap)])
    if credit:
        rows.append([El(credit, anim="fade")])
    return rows


def tcolor(ctx: Ctx, c: str | None, default: str = "accent") -> tuple:
    c = c or default
    return rgb(c) if c.startswith("#") else ctx.c(c)


def b_map(ctx: Ctx, s: dict, board: dict):
    """Sơ đồ minh hoạ: nền địa hình, sông, vùng, điểm (cứ điểm), mũi tên; toạ độ x,y trong khoảng 0..1."""
    from PIL import Image, ImageDraw, ImageFilter
    bw, bh = ctx.box[2], ctx.box[3]
    rows = []
    head = None
    if s.get("heading"):
        head = text_img(s["heading"], st(ctx, "black", 64, leading=1.12), bw, max_lines=2)
        rows.append([El(head)])
    gap = int(34 * ctx.s)
    avail_h = bh - (head.height + gap if head else 0) - 4
    aspect = float(s.get("aspect", 1.0 if not ctx.vertical else 0.85))  # rộng / cao
    mh = int(min(avail_h, bw / aspect))
    mw = int(mh * aspect)
    ox = (bw - mw) // 2
    th = ctx.th
    land = rgb(th.get("land", th["bg2"]))
    water = rgb(th.get("water", "#5B8FA8"))
    S = 2  # vẽ to rồi thu nhỏ cho mịn
    base = Image.new("RGBA", (mw * S, mh * S), (0, 0, 0, 0))
    d = ImageDraw.Draw(base)
    r = int(30 * ctx.s) * S
    d.rounded_rectangle([0, 0, mw * S - 1, mh * S - 1], radius=r, fill=(*land, 235))
    # núi bao quanh: viền tối mờ dần vào trong (lòng chảo)
    rim = Image.new("L", (mw, mh), 0)
    ImageDraw.Draw(rim).rounded_rectangle([0, 0, mw - 1, mh - 1], radius=r // S, outline=255,
                                          width=int(min(mw, mh) * float(s.get("rim", 0.16))))
    rim = rim.filter(ImageFilter.GaussianBlur(min(mw, mh) * 0.07)).resize((mw * S, mh * S))
    shade = Image.new("RGBA", (mw * S, mh * S), (0, 0, 0, 150))
    shade.putalpha(Image.eval(rim, lambda v: int(v * 0.65)))
    base.alpha_composite(shade)
    grid = (*ctx.c("muted"), 28)
    for k in range(1, 8):
        d.line([(mw * S * k / 8, 0), (mw * S * k / 8, mh * S)], fill=grid, width=S)
        d.line([(0, mh * S * k / 8), (mw * S, mh * S * k / 8)], fill=grid, width=S)
    for area in s.get("areas", []):
        pts = [(x * mw * S, y * mh * S) for x, y in area["points"]]
        col = tcolor(ctx, area.get("color"), "accent2")
        d.polygon(pts, fill=(*col, int(area.get("alpha", 50))), outline=(*col, 160))
    if s.get("river"):
        pts = [(x * mw * S, y * mh * S) for x, y in s["river"]]
        d.line(pts, fill=(*water, 255), width=int(9 * ctx.s) * S, joint="curve")
    for lab in s.get("labels", []):  # chữ địa danh mờ, không có điểm
        t = text_img(lab["text"], TextStyle("semibold", int(28 * ctx.s), ctx.c("muted")), mw)
        t = t.resize((t.width * S, t.height * S))
        base.alpha_composite(t, (int(lab["x"] * mw * S - t.width / 2), int(lab["y"] * mh * S - t.height / 2)))
    # la bàn
    nx, ny = mw * S - int(48 * ctx.s) * S, mh * S - int(46 * ctx.s) * S
    a = int(22 * ctx.s) * S
    d.polygon([(nx, ny - a), (nx - a * 0.6, ny + a * 0.7), (nx, ny + a * 0.3), (nx + a * 0.6, ny + a * 0.7)],
              fill=(*ctx.c("text"), 200))
    base = base.resize((mw, mh), Image.LANCZOS)
    ImageDraw.Draw(base).text((nx / S, ny / S - a / S - 4), "B", font=font("bold", int(24 * ctx.s)),
                              fill=(*ctx.c("text"), 200), anchor="md")
    note = s.get("note", "Sơ đồ minh hoạ, không theo tỉ lệ")
    if note:
        t = text_img(note, TextStyle("italic", int(24 * ctx.s), ctx.c("muted")), mw)
        base.alpha_composite(t, (int(18 * ctx.s), mh - t.height - int(12 * ctx.s)))
    row = [El(base, x=ox, dy=0, anim="fade", dur=0.6)]
    # mũi tên
    for ar in s.get("arrows", []):
        (x1, y1), (x2, y2) = ar["from"], ar["to"]
        X1, Y1, X2, Y2 = x1 * mw, y1 * mh, x2 * mw, y2 * mh
        pad = int(30 * ctx.s)
        L, T = int(min(X1, X2)) - pad, int(min(Y1, Y2)) - pad
        img = Image.new("RGBA", (int(abs(X2 - X1)) + 2 * pad, int(abs(Y2 - Y1)) + 2 * pad))
        dd = ImageDraw.Draw(img)
        col = (*tcolor(ctx, ar.get("color"), "accent2"), 255)
        w = int(ar.get("width", 10) * ctx.s)
        ang = math.atan2(Y2 - Y1, X2 - X1)
        hl = w * 3.2
        tip = (X2 - L, Y2 - T)
        stem_end = (tip[0] - hl * 0.8 * math.cos(ang), tip[1] - hl * 0.8 * math.sin(ang))
        dd.line([(X1 - L, Y1 - T), stem_end], fill=col, width=w)
        dd.polygon([tip, (tip[0] - hl * math.cos(ang - 0.45), tip[1] - hl * math.sin(ang - 0.45)),
                    (tip[0] - hl * math.cos(ang + 0.45), tip[1] - hl * math.sin(ang + 0.45))], fill=col)
        row.append(El(img, x=ox + L, dy=T, slot=int(ar.get("slot", 0)), anim="fade", dur=0.6))
    # điểm + nhãn
    for pt in s.get("points", []):
        col = tcolor(ctx, pt.get("color"), "accent")
        dm = int(pt.get("size", 30) * ctx.s)
        mark = Image.new("RGBA", (dm + 8, dm + 8))
        dd = ImageDraw.Draw(mark)
        shape = pt.get("shape", "circle")
        box = [4, 4, dm + 3, dm + 3]
        if shape == "square":
            dd.rectangle(box, fill=(*col, 255), outline=(*rgb(th["bg1"]), 255), width=3)
        elif shape == "diamond":
            c0 = (dm + 8) / 2
            dd.polygon([(c0, 2), (dm + 6, c0), (c0, dm + 6), (2, c0)], fill=(*col, 255),
                       outline=(*rgb(th["bg1"]), 255))
        else:
            dd.ellipse(box, fill=(*col, 255), outline=(*rgb(th["bg1"]), 255), width=3)
        lab = None
        if pt.get("label"):
            lab = text_img(pt["label"], TextStyle("bold", int(pt.get("label_size", 30) * ctx.s), ctx.c("text"),
                                                   leading=1.1), int(mw * 0.45), max_lines=2)
            px_, py_ = int(10 * ctx.s), int(4 * ctx.s)
            plate = rounded(lab.width + 2 * px_, lab.height + 2 * py_, int(10 * ctx.s), (*rgb(th["bg1"]), 190))
            lab = compose(plate, lab, px_, py_)
        cx, cy = pt["x"] * mw, pt["y"] * mh
        pos = pt.get("pos", "right")
        g = int(8 * ctx.s)
        if lab is None:
            img, mx, my = mark, 0, 0
        elif pos in ("right", "left"):
            Wd, Hd = mark.width + g + lab.width, max(mark.height, lab.height)
            img = Image.new("RGBA", (Wd, Hd))
            mx = 0 if pos == "right" else lab.width + g
            my = (Hd - mark.height) // 2
            img.alpha_composite(mark, (mx, my))
            img.alpha_composite(lab, (mark.width + g if pos == "right" else 0, (Hd - lab.height) // 2))
        else:
            Wd, Hd = max(mark.width, lab.width), mark.height + g + lab.height
            img = Image.new("RGBA", (Wd, Hd))
            mx = (Wd - mark.width) // 2
            my = 0 if pos == "bottom" else lab.height + g
            img.alpha_composite(mark, (mx, my))
            img.alpha_composite(lab, ((Wd - lab.width) // 2, mark.height + g if pos == "bottom" else 0))
        ex = int(cx - mx - mark.width / 2)
        ey = int(cy - my - mark.height / 2)
        ex = max(-ox, min(ex, bw - ox - img.width))
        row.append(El(img, x=ox + ex, dy=max(0, ey), slot=int(pt.get("slot", 0)), anim="pop", dur=0.5))
    rows.append(row)
    return rows


BUILDERS = {"map": b_map, "title": b_title, "point": b_point, "bullets": b_bullets, "number": b_number, "quote": b_quote,
            "compare": b_compare, "timeline": b_timeline, "image": b_image, "outro": b_outro}


def layout_scene(board: dict, s: dict) -> tuple[Ctx, list[El]]:
    """Dựng phần tử của cảnh, tự thu nhỏ nếu tràn, rồi căn giữa theo chiều dọc."""
    scale = float(s.get("scale", 1.0))
    for _ in range(8):
        ctx = make_ctx(board, scale)
        rows = BUILDERS[s["type"]](ctx, s, board)
        gap = int(34 * ctx.s)
        heights = [max((e.dy or 0) + e.img.height for e in r) for r in rows]
        total = sum(heights) + gap * (len(rows) - 1)
        if total <= ctx.box[3] or scale < 0.5:
            break
        scale *= 0.9
    x0, y0, bw, bh = ctx.box
    centered = s["type"] in ("number", "quote") or s.get("align") == "center"
    y = y0 + max(0, (bh - total) // 2) if s.get("valign", "center") == "center" else y0
    els = []
    for r, h in zip(rows, heights):
        for e in r:
            e.x += x0 + ((bw - e.img.width) // 2 if centered and len(r) == 1 else 0)
            if e.dy is not None:
                e.y = y + e.dy
            else:
                e.y = y + (h - e.img.height) // 2 if len(r) > 1 else y
            els.append(e)
        y += h + gap
    return ctx, els


# --------------------------------------------------------------------------- backgrounds
def background(ctx: Ctx, board: dict, idx: int, n: int):
    from PIL import Image, ImageDraw, ImageFilter
    W, H = ctx.W, ctx.H
    c1, c2 = ctx.c("bg1"), ctx.c("bg2")
    grad = Image.linear_gradient("L").resize((W, H))
    if idx % 2:
        grad = grad.transpose(Image.FLIP_TOP_BOTTOM)
    img = Image.composite(Image.new("RGB", (W, H), c2), Image.new("RGB", (W, H), c1), grad)
    # quầng sáng mờ màu nhấn, đổi vị trí theo từng cảnh
    rnd = random.Random(idx * 7 + 3)
    small = Image.new("RGBA", (W // 8, H // 8), (0, 0, 0, 0))
    d = ImageDraw.Draw(small)
    for k, col in enumerate(("accent", "accent2")):
        r = rnd.uniform(0.25, 0.4) * W / 8
        cx = rnd.uniform(0.0, 1.0) * W / 8
        cy = (rnd.uniform(0.0, 0.3) if k == 0 else rnd.uniform(0.7, 1.0)) * H / 8
        d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=(*ctx.c(col), ctx.th["glow"]))
    small = small.filter(ImageFilter.GaussianBlur(W / 8 * 0.12))
    img = img.convert("RGBA")
    img.alpha_composite(small.resize((W, H), Image.BICUBIC))
    # đầu trang: tên kênh + số cảnh
    head_y = 150 if ctx.vertical else 62
    mx = ctx.box[0]
    brand = board.get("brand", "")
    if brand:
        t = text_img(brand, TextStyle("bold", int(34 * max(ctx.s, 0.85)), ctx.c("muted")), W)
        compose(img, t, mx, head_y)
    corner = board.get("corner") or (f"{idx + 1:02d}/{n:02d}" if board.get("counter", True) and n > 1 else "")
    if corner:
        t = text_img(corner, TextStyle("bold", int(34 * max(ctx.s, 0.85)), ctx.c("muted")), W)
        compose(img, t, W - mx - t.width, head_y)
    return img


# --------------------------------------------------------------------------- voice
def attach_text(words: list[dict], text: str) -> list[dict]:
    """Thay chữ của edge-tts bằng chữ trong lời đọc (giữ dấu câu, chữ hoa)."""
    toks = text.split()
    a = [norm(w["text"]) for w in words]
    b = [norm(t) for t in toks]
    out: list[dict] = []
    for tag, i1, i2, j1, j2 in SequenceMatcher(a=a, b=b, autojunk=False).get_opcodes():
        if tag == "equal" or (tag == "replace" and i2 - i1 == j2 - j1):
            for k in range(i2 - i1):
                out.append({**words[i1 + k], "text": toks[j1 + k]})
        elif tag == "replace" and i2 > i1:
            t0, t1 = words[i1]["start"], words[i2 - 1]["end"]
            seg = toks[j1:j2]
            step = (t1 - t0) / max(len(seg), 1)
            out += [{"text": t, "start": t0 + k * step, "end": t0 + (k + 1) * step} for k, t in enumerate(seg)]
        elif tag == "delete":
            out += [dict(w) for w in words[i1:i2]]
        elif tag == "insert" and out:
            out[-1]["text"] += " " + " ".join(toks[j1:j2])  # dấu câu/ký hiệu đứng riêng
    return out


def tts_chunks(chunks: list[str], voice: str, rate: str, pitch: str, cache: Path) -> list[dict]:
    """Tạo giọng đọc cho từng đoạn (có cache). Trả về [{wav, dur, words}]."""
    try:
        import edge_tts  # noqa
    except ImportError:
        die("thiếu thư viện edge-tts: chạy scripts/setup.sh")
    cache.mkdir(parents=True, exist_ok=True)
    proxy = os.environ.get("HTTPS_PROXY") or os.environ.get("https_proxy")
    jobs = []
    for text in chunks:
        key = hashlib.sha1(f"{voice}|{rate}|{pitch}|{text}".encode()).hexdigest()[:16]
        jobs.append((text, cache / f"{key}.mp3", cache / f"{key}.json"))

    async def one(text, mp3, js, sem):
        if mp3.exists() and js.exists():
            return
        async with sem:
            for attempt in range(4):
                try:
                    comm = edge_tts.Communicate(text, voice, rate=rate, pitch=pitch, boundary="WordBoundary",
                                                proxy=proxy)
                    audio, words = bytearray(), []
                    async for ch in comm.stream():
                        if ch["type"] == "audio":
                            audio.extend(ch["data"])
                        elif ch["type"] == "WordBoundary":
                            s0 = ch["offset"] / 1e7
                            words.append({"text": ch["text"], "start": round(s0, 3),
                                          "end": round(s0 + ch["duration"] / 1e7, 3)})
                    if not audio:
                        raise RuntimeError("không có âm thanh")
                    mp3.write_bytes(bytes(audio))
                    js.write_text(json.dumps(attach_text(words, text), ensure_ascii=False), encoding="utf-8")
                    return
                except Exception as e:  # noqa
                    if attempt == 3:
                        die(f"edge-tts lỗi ({e}). Kiểm tra mạng tới speech.platform.bing.com")
                    await asyncio.sleep(1.5 * (attempt + 1))

    async def all_():
        sem = asyncio.Semaphore(4)
        await asyncio.gather(*(one(t, m, j, sem) for t, m, j in jobs))

    todo = sum(1 for _, m, j in jobs if not (m.exists() and j.exists()))
    if todo:
        log(f"tạo giọng đọc {todo} đoạn ({voice}, tốc độ {rate})...")
    asyncio.run(all_())
    out = []
    for text, mp3, js in jobs:
        pcm = run(["ffmpeg", "-v", "error", "-i", str(mp3), "-f", "s16le", "-ac", "1", "-ar", str(SR), "-"]).stdout
        words = json.loads(js.read_text(encoding="utf-8"))
        pcm, shift = trim_silence(pcm)
        for w in words:
            w["start"] = round(max(0.0, w["start"] - shift), 3)
            w["end"] = round(max(0.0, w["end"] - shift), 3)
        out.append({"text": text, "pcm": pcm, "dur": len(pcm) / 2 / SR, "words": words})
    return out


def trim_silence(pcm: bytes, thresh: int = 400, keep_head: float = 0.04, keep_tail: float = 0.12):
    """Cắt khoảng lặng đầu/cuối mà edge-tts chèn vào mỗi đoạn. Trả về (pcm, số giây đã cắt ở đầu)."""
    from array import array
    a = array("h")
    a.frombytes(pcm[: len(pcm) // 2 * 2])
    if sys.byteorder == "big":
        a.byteswap()
    n = len(a)
    win = SR // 100  # 10 ms
    loud = [i for i in range(0, n, win) if max((abs(v) for v in a[i:i + win]), default=0) > thresh]
    if not loud:
        return pcm, 0.0
    i0 = max(0, loud[0] - int(keep_head * SR))
    i1 = min(n, loud[-1] + win + int(keep_tail * SR))
    return pcm[i0 * 2:i1 * 2], i0 / SR


# --------------------------------------------------------------------------- timeline
def plan_timeline(board: dict, a) -> tuple[list[dict], list[dict], bytes, float]:
    """Gán thời gian cho cảnh/đoạn lời. Trả về scenes_t, words (toàn cục), pcm, tổng thời lượng."""
    voice = VOICES.get(board.get("voice", "nu"), board.get("voice", "nu"))
    rate = board.get("rate", "+5%")
    allc = [c for s in board["scenes"] for c in s["_chunks"]]
    cache = Path(a.cache) if a.cache else board["_dir"] / ".cache" / "tts"
    tts = tts_chunks(allc, voice, rate, board.get("pitch", "+0Hz"), cache)
    pcm = bytearray()
    words = []
    scenes_t = []
    t = 0.0
    k = 0
    for i, s in enumerate(board["scenes"]):
        lead = float(s.get("lead", 0.55 if i == 0 else a.lead))
        start = t
        cur = t + lead
        chunk_t = []
        for j, _c in enumerate(s["_chunks"]):
            if j:
                cur += a.gap
            ch = tts[k]
            k += 1
            chunk_t.append(cur - start)
            words += [{**w, "start": w["start"] + cur, "end": w["end"] + cur, "chunk_end": j == len(s["_chunks"]) - 1}
                      for w in ch["words"]]
            off = int(round(cur * SR)) * 2
            if len(pcm) < off:
                pcm.extend(b"\0" * (off - len(pcm)))
            pcm[off:off + len(ch["pcm"])] = ch["pcm"]
            cur += ch["dur"]
        end = max(cur + a.tail + float(s.get("hold", 0)), start + float(s.get("min", 2.5)))
        scenes_t.append({"start": start, "dur": end - start, "chunks": chunk_t})
        t = end
    total = t + 0.3
    pcm.extend(b"\0" * (int(total * SR) * 2 - len(pcm)))
    return scenes_t, words, bytes(pcm), total


def assign_reveals(s: dict, els: list[El], chunk_t: list[float], dur: float, first: bool) -> None:
    slots = sorted({e.slot for e in els if e.slot > 0})
    n = len(slots)
    nc = len(chunk_t)
    if n == 0:
        times = {}
    elif nc == n + 1:
        times = {sl: chunk_t[i + 1] for i, sl in enumerate(slots)}
    elif nc == n:
        times = {sl: max(chunk_t[i], 0.35 + 0.15 * i) for i, sl in enumerate(slots)}
    else:  # không khớp: rải đều trong phần lời đọc
        span0 = chunk_t[0] + 0.6
        span1 = dur - 0.9
        times = {sl: span0 + (span1 - span0) * i / max(n, 1) for i, sl in enumerate(slots)}
    base = 0.15 if first else 0.25
    order = 0
    for e in els:
        if e.slot == 0:
            e.t = base + 0.12 * order
            order += 1
        else:
            e.t = max(0.0, times[e.slot] - 0.12)
        if hasattr(e, "dur_ref"):
            e.dur_ref[0] = dur  # type: ignore


# --------------------------------------------------------------------------- captions
def ass_time(t: float) -> str:
    cs = int(round(max(0.0, t) * 100))
    h, cs = divmod(cs, 360000)
    m, cs = divmod(cs, 6000)
    s, cs = divmod(cs, 100)
    return f"{h}:{m:02d}:{s:02d}.{cs:02d}"


def ass_color(c: tuple) -> str:
    return f"&H00{c[2]:02X}{c[1]:02X}{c[0]:02X}"


def caption_groups(words: list[dict], max_words: int, max_chars: int) -> list[list[dict]]:
    groups, cur = [], []
    for i, w in enumerate(words):
        cur.append(w)
        nxt = words[i + 1] if i + 1 < len(words) else None
        chars = sum(len(x["text"]) + 1 for x in cur)
        if (nxt is None or w.get("chunk_end") and END_PUNCT.search(w["text"]) or len(cur) >= max_words
                or chars + len(nxt["text"]) > max_chars or END_PUNCT.search(w["text"])
                or (COMMA.search(w["text"]) and len(cur) >= 3) or nxt["start"] - w["end"] > 0.45):
            groups.append(cur)
            cur = []
    return groups


def write_ass(words: list[dict], path: Path, ctx: Ctx, a) -> None:
    size = a.caption_size or (66 if ctx.vertical else 52)
    mv = a.caption_y if a.caption_y is not None else (ctx.H - 1505 if ctx.vertical else 40)
    base, hl = ass_color((255, 255, 255)), ass_color(ctx.c("accent"))
    head = (
        "[Script Info]\nScriptType: v4.00+\nWrapStyle: 0\nScaledBorderAndShadow: yes\n"
        f"PlayResX: {ctx.W}\nPlayResY: {ctx.H}\n\n[V4+ Styles]\n"
        "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, "
        "Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, "
        "Alignment, MarginL, MarginR, MarginV, Encoding\n"
        f"Style: Cap,Be Vietnam Pro,{size},{base},{base},&H00101010,&H70000000,-1,0,0,0,100,100,0,0,1,"
        f"{max(3, size // 12)},2,2,{ctx.box[0]},{ctx.box[0]},{mv},1\n\n"
        "[Events]\nFormat: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n"
    )
    groups = caption_groups(words, a.max_words or (5 if ctx.vertical else 8), 30 if ctx.vertical else 52)
    lines = []
    for gi, g in enumerate(groups):
        g_end = g[-1]["end"]
        nxt = groups[gi + 1][0]["start"] if gi + 1 < len(groups) else g_end + 0.5
        g_end = nxt if nxt - g_end < 0.5 else g_end + 0.3
        texts = [w["text"].replace("{", "(").replace("}", ")") for w in g]
        for wi, w in enumerate(g):
            t0 = g[0]["start"] if wi == 0 else w["start"]
            t1 = g[wi + 1]["start"] if wi + 1 < len(g) else g_end
            if t1 <= t0:
                continue
            parts = [f"{{\\c{hl}}}{t}{{\\c{base}}}" if k == wi and not a.no_highlight else t
                     for k, t in enumerate(texts)]
            fade = r"{\fad(80,0)}" if wi == 0 else ""
            lines.append(f"Dialogue: 0,{ass_time(t0)},{ass_time(t1)},Cap,,0,0,0,,{fade}{' '.join(parts)}")
    path.write_text(head + "\n".join(lines) + "\n", encoding="utf-8")


def write_srt(words: list[dict], path: Path) -> None:
    groups = caption_groups(words, 10, 60)
    out = []
    for i, g in enumerate(groups, 1):
        def ts(t):
            ms = int(round(t * 1000))
            h, ms = divmod(ms, 3600000)
            m, ms = divmod(ms, 60000)
            s, ms = divmod(ms, 1000)
            return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"
        out.append(f"{i}\n{ts(g[0]['start'])} --> {ts(g[-1]['end'] + 0.2)}\n{' '.join(w['text'] for w in g)}\n")
    path.write_text("\n".join(out), encoding="utf-8")


# --------------------------------------------------------------------------- render frames
def paste_anim(frame, e: El, ts: float, W: int) -> None:
    from PIL import Image
    p = 1.0 if e.anim == "none" else min(1.0, max(0.0, (ts - e.t) / e.dur))
    img = e.render(p, ts) if e.render else e.img
    q = ease(p)
    x, y = e.x, e.y
    if e.anim == "rise":
        y += int((1 - q) * 46)
    elif e.anim == "pop" and q < 1:
        sc = 0.82 + 0.18 * q
        nw, nh = max(1, int(img.width * sc)), max(1, int(img.height * sc))
        x += (img.width - nw) // 2
        y += (img.height - nh) // 2
        img = img.resize((nw, nh), Image.BILINEAR)
    if q < 1 and e.anim != "none":
        a = img.getchannel("A").point(lambda v, q=q: int(v * q))
        img = img.copy()
        img.putalpha(a)
    frame.alpha_composite(img, (x, max(0, y)))


def scene_frames(bg, els: list[El], dur: float):
    """Sinh ảnh RGBA từng khung hình của một cảnh (cache phần đã đứng yên)."""
    n = max(1, int(round(dur * FPS)))
    cache_key, static = None, None
    for f in range(n):
        ts = f / FPS
        settled = [i for i, e in enumerate(els) if not e.live and ts >= e.t + e.dur]
        key = tuple(settled)
        if key != cache_key:
            static = bg.copy()
            for i in settled:
                e = els[i]
                static.alpha_composite(e.render(1.0, ts) if e.render else e.img, (e.x, e.y))
            cache_key = key
        frame = static.copy()
        for i, e in enumerate(els):
            if i in settled or ts < e.t:
                continue
            paste_anim(frame, e, ts, bg.width)
        yield frame


def render_video(board: dict, scenes_t: list[dict], total: float, sink, a) -> None:
    from PIL import Image, ImageDraw
    n = len(board["scenes"])
    prev_last = None
    t_done = 0
    acc = None
    for i, (s, tl) in enumerate(zip(board["scenes"], scenes_t)):
        ctx, els = layout_scene(board, s)
        acc = ctx.c("accent")
        assign_reveals(s, els, tl["chunks"], tl["dur"], i == 0)
        bg = background(ctx, board, i, n)
        log(f"cảnh {i + 1}/{n}: {s['type']}, {tl['dur']:.1f}s")
        last = None
        target = int(round((tl["start"] + tl["dur"]) * FPS))
        frames_here = target - t_done
        for f, fr in enumerate(scene_frames(bg, els, frames_here / FPS)):
            if prev_last is not None and f < a.trans * FPS:
                fr = Image.blend(prev_last, fr, ease(f / (a.trans * FPS)))
            last = fr
            out = fr.convert("RGB")
            if not a.no_progress:
                gt = (t_done + f) / FPS
                ImageDraw.Draw(out).rectangle([0, 0, int(ctx.W * min(1, gt / total)), 7], fill=acc)
            sink(out.tobytes())
        t_done = target
        prev_last = last
    # giữ khung cuối tới hết âm thanh
    end_frames = int(round(total * FPS)) - t_done
    if prev_last is not None:
        out = prev_last.convert("RGB")
        if not a.no_progress:
            ImageDraw.Draw(out).rectangle([0, 0, out.width, 7], fill=acc)
        for _ in range(max(0, end_frames)):
            sink(out.tobytes())


# --------------------------------------------------------------------------- commands
def cmd_slides(args) -> None:
    from PIL import Image
    board = load_board(Path(args.storyboard), args)
    out = Path(args.out) if args.out else board["_dir"] / "output" / "slides.jpg"
    out.parent.mkdir(parents=True, exist_ok=True)
    n = len(board["scenes"])
    thumbs = []
    for i, s in enumerate(board["scenes"]):
        ctx, els = layout_scene(board, s)
        img = background(ctx, board, i, n)
        for e in els:
            img.alpha_composite(e.render(1.0, 0) if e.render else e.img, (e.x, e.y))
        if args.each:
            img.convert("RGB").save(out.parent / f"slide_{i + 1:02d}.jpg", quality=90)
        thumbs.append(img.convert("RGB"))
    tw = 360 if board["format"] == "9:16" else 480
    th = int(tw * thumbs[0].height / thumbs[0].width)
    cols = min(n, 5 if board["format"] == "9:16" else 4)
    rows = math.ceil(n / cols)
    sheet = Image.new("RGB", (cols * tw + (cols + 1) * 12, rows * th + (rows + 1) * 12), (40, 40, 40))
    for i, t in enumerate(thumbs):
        sheet.paste(t.resize((tw, th), Image.LANCZOS), (12 + (i % cols) * (tw + 12), 12 + (i // cols) * (th + 12)))
    sheet.save(out, quality=88)
    log(f"đã vẽ {n} cảnh -> {out}")


def cmd_build(args) -> None:
    board = load_board(Path(args.storyboard), args)
    d = board["_dir"]
    out = Path(args.out) if args.out else d / "output" / "video.mp4"
    out.parent.mkdir(parents=True, exist_ok=True)
    work = Path(tempfile.mkdtemp(prefix="explain_"))
    try:
        scenes_t, words, pcm, total = plan_timeline(board, args)
        log(f"tổng thời lượng {total:.1f}s, {len(board['scenes'])} cảnh")
        wav = work / "voice.wav"
        with wave.open(str(wav), "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(SR)
            w.writeframes(pcm)
        (out.with_suffix(".script.txt")).write_text(
            "\n\n".join(" ".join(s["_chunks"]) for s in board["scenes"]) + "\n", encoding="utf-8")
        write_srt(words, out.with_suffix(".srt"))
        ctx0 = make_ctx(board)
        W, H = ctx0.W, ctx0.H
        inputs = ["-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-",
                  "-i", str(wav)]
        fc = [f"[1:a]aresample={SR},aformat=channel_layouts=stereo,apad=whole_dur={total:.3f}[vo]"]
        mix = ["[vo]"]
        if args.music:
            inputs += ["-stream_loop", "-1", "-i", str(args.music)]
            fc[-1] = fc[-1].replace("[vo]", "[vo0]")
            fc.append("[vo0]asplit=2[vo][sc]")
            fc.append(f"[2:a]aresample={SR},aformat=channel_layouts=stereo,atrim=0:{total:.3f},"
                      f"volume={args.music_volume},afade=t=in:d=0.8,afade=t=out:st={max(0, total - 2):.3f}:d=2[mu]")
            fc.append("[mu][sc]sidechaincompress=threshold=0.02:ratio=6:attack=15:release=400:makeup=1[duck]")
            mix.append("[duck]")
        fc.append(f"{''.join(mix)}amix=inputs={len(mix)}:normalize=0:duration=first,"
                  f"loudnorm=I={args.lufs}:TP=-1.5:LRA=11,aresample={SR}[aout]")
        vf = f"[0:v]fade=t=out:st={max(0, total - 0.4):.3f}:d=0.4"
        if not args.no_captions:
            ass = work / "captions.ass"
            write_ass(words, ass, ctx0, args)
            vf += f",ass='{ass.as_posix()}':fontsdir='{FONTS.as_posix()}'"
        fc.append(vf + ",format=yuv420p[vout]")
        cmd = ["ffmpeg", "-v", "error", "-y", *inputs, "-filter_complex", ";".join(fc),
               "-map", "[vout]", "-map", "[aout]", "-t", f"{total:.3f}",
               "-c:v", "libx264", "-preset", args.preset, "-crf", str(args.crf), "-profile:v", "high",
               "-pix_fmt", "yuv420p", "-r", str(FPS), "-c:a", "aac", "-b:a", "192k",
               "-movflags", "+faststart", str(out)]
        errf = open(work / "ffmpeg.log", "wb")
        proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stderr=errf)

        def sink(b):
            try:
                proc.stdin.write(b)
            except BrokenPipeError:
                errf.flush()
                die("ffmpeg dừng giữa chừng:\n" + (work / "ffmpeg.log").read_text(errors="replace")[-2000:])

        render_video(board, scenes_t, total, sink, args)
        proc.stdin.close()
        if proc.wait() != 0:
            errf.flush()
            die("ffmpeg lỗi:\n" + (work / "ffmpeg.log").read_text(errors="replace")[-2500:])
    finally:
        if args.keep_temp:
            log(f"giữ file tạm ở {work}")
        else:
            shutil.rmtree(work, ignore_errors=True)
    log(f"XONG: {out} ({total:.1f}s, {W}x{H}). Kèm: {out.with_suffix('.srt').name}, {out.with_suffix('.script.txt').name}")
    if args.preview:
        prev = out.with_suffix(".preview.jpg")
        k = 8
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(out), "-vf",
                        f"fps=1/{total / k:.3f},scale={270 if H > W else 480}:-2,tile={k // 2}x2", "-frames:v", "1",
                        str(prev)])
        log(f"ảnh xem trước: {prev}")


def cmd_split(args) -> None:
    """Chia một storyboard dài thành nhiều clip ngắn (mặc định ~60 giây), cắt đúng ranh giới cảnh."""
    src = Path(args.storyboard)
    board = load_board(src, args)
    scenes_t, _w, _p, _t = plan_timeline(board, args)
    durs = [x["dur"] for x in scenes_t]
    n = len(durs)
    extra = 3.5  # cảnh "xem tiếp" ở cuối mỗi clip (trừ clip cuối)
    INF = float("inf")
    best = [INF] * (n + 1)
    prev = [0] * (n + 1)
    best[0] = 0.0
    for j in range(1, n + 1):
        for i in range(j - 1, -1, -1):
            d = sum(durs[i:j]) + (extra if j < n else 0)
            if d > args.max and j - i > 1:
                break
            cost = best[i] + (d - args.target) ** 2 + (400 if d < args.min else 0)
            if cost < best[j]:
                best[j], prev[j] = cost, i
    cuts = []
    j = n
    while j > 0:
        cuts.append((prev[j], j))
        j = prev[j]
    cuts.reverse()
    out = Path(args.outdir) if args.outdir else src.parent / "clips"
    out.mkdir(parents=True, exist_ok=True)
    raw = json.loads(src.read_text(encoding="utf-8"))
    if args.format:
        raw["format"] = args.format
    N = len(cuts)
    brand0 = raw.get("brand", "")
    tmpl = args.brand or "{brand}"
    for k, (i, j) in enumerate(cuts, 1):
        b = {kk: v for kk, v in raw.items() if kk != "scenes"}
        b["brand"] = tmpl.format(brand=brand0, k=k, n=N, label=args.label or "")
        b["corner"] = args.corner.format(k=k, n=N)
        sc = [dict(x) for x in raw["scenes"][i:j]]
        if k < N:
            sc.append({"type": "point", "label": args.label or "Còn tiếp",
                       "heading": f"Xem tiếp **phần {k + 1}**", "body": raw.get("title", ""),
                       "say": args.next_say.format(k=k + 1), "min": 3.0})
        b["scenes"] = sc
        f = out / f"part{k:02d}.json"
        f.write_text(json.dumps(b, ensure_ascii=False, indent=1), encoding="utf-8")
        d = sum(durs[i:j]) + (extra if k < N else 0)
        log(f"{f.name}: cảnh {i + 1}–{j}, khoảng {d:.0f}s")
    log(f"đã chia thành {N} clip -> {out}. Dựng từng clip bằng lệnh build (dùng chung cache giọng đọc với --cache).")


# --------------------------------------------------------------------------- CLI
def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("fetch", help="URL/PDF/DOCX/TXT -> source.md")
    p.add_argument("source", help="đường link bài báo hoặc file")
    p.add_argument("-o", "--out", default="source.md")
    p.set_defaults(fn=cmd_fetch)

    def common(p):
        p.add_argument("storyboard", help="file storyboard.json")
        p.add_argument("--format", choices=list(FORMATS), help="ghi đè khung hình trong storyboard")
        p.add_argument("--theme", choices=list(THEMES))
        p.add_argument("--accent", help="màu nhấn #RRGGBB")

    p = sub.add_parser("check", help="kiểm tra storyboard, ước lượng thời lượng")
    common(p)
    p.add_argument("--voice")
    p.add_argument("--rate")
    p.set_defaults(fn=cmd_check)

    p = sub.add_parser("slides", help="vẽ thử các cảnh (không cần giọng)")
    common(p)
    p.add_argument("-o", "--out", help="ảnh tổng hợp (mặc định output/slides.jpg)")
    p.add_argument("--each", action="store_true", help="lưu thêm từng cảnh cỡ thật")
    p.set_defaults(fn=cmd_slides)

    p = sub.add_parser("build", help="dựng video")
    common(p)
    p.add_argument("-o", "--out", help="file mp4 (mặc định output/video.mp4 cạnh storyboard)")
    p.add_argument("--voice", help="nu | nam | tên giọng edge-tts")
    p.add_argument("--rate", help="tốc độ đọc, vd +0%%, +10%% (mặc định +5%%)")
    p.add_argument("--music", help="nhạc nền, tự lặp, tự nhỏ đi khi có giọng")
    p.add_argument("--music-volume", type=float, default=0.18)
    p.add_argument("--lead", type=float, default=0.35, help="nghỉ đầu mỗi cảnh trước khi đọc (giây)")
    p.add_argument("--gap", type=float, default=0.3, help="nghỉ giữa các đoạn lời trong cảnh")
    p.add_argument("--tail", type=float, default=0.5, help="giữ hình sau khi đọc xong mỗi cảnh")
    p.add_argument("--trans", type=float, default=0.35, help="độ dài chuyển cảnh (giây)")
    p.add_argument("--no-captions", action="store_true")
    p.add_argument("--no-highlight", action="store_true")
    p.add_argument("--no-progress", action="store_true", help="tắt thanh tiến độ trên cùng")
    p.add_argument("--caption-size", type=int)
    p.add_argument("--caption-y", type=int, help="khoảng cách phụ đề tới đáy khung (px)")
    p.add_argument("--max-words", type=int)
    p.add_argument("--lufs", type=float, default=-14.0)
    p.add_argument("--crf", type=int, default=20)
    p.add_argument("--preset", default="medium")
    p.add_argument("--cache", help="thư mục cache giọng đọc (mặc định .cache/tts cạnh storyboard)")
    p.add_argument("--preview", action="store_true", help="xuất thêm ảnh xem trước 8 khung")
    p.add_argument("--keep-temp", action="store_true")
    p.set_defaults(fn=cmd_build)

    p = sub.add_parser("split", help="chia storyboard dài thành các clip ngắn ~1 phút")
    common(p)
    p.add_argument("--outdir", help="thư mục ghi các partNN.json (mặc định clips/ cạnh storyboard)")
    p.add_argument("--target", type=float, default=60.0, help="độ dài mong muốn mỗi clip (giây)")
    p.add_argument("--min", type=float, default=40.0, help="tránh clip ngắn hơn mức này")
    p.add_argument("--max", type=float, default=80.0, help="clip không dài quá mức này (trừ khi 1 cảnh đã dài hơn)")
    p.add_argument("--brand", help="nhãn góc trên cho từng clip, có thể dùng {brand} {k} {n} {label}")
    p.add_argument("--corner", default="PHẦN {k}/{n}", help="chữ góc phải trên (thay số cảnh), dùng {k} {n}")
    p.add_argument("--label", help="nhãn ngắn của cảnh 'xem tiếp', vd \"Tập 01\"")
    p.add_argument("--next-say", default="Mời bạn xem tiếp phần {k}.", help="lời đọc cảnh 'xem tiếp'")
    p.add_argument("--voice")
    p.add_argument("--rate")
    p.add_argument("--lead", type=float, default=0.35)
    p.add_argument("--gap", type=float, default=0.3)
    p.add_argument("--tail", type=float, default=0.5)
    p.add_argument("--cache", help="thư mục cache giọng đọc (mặc định .cache/tts cạnh storyboard)")
    p.set_defaults(fn=cmd_split)

    args = ap.parse_args()
    args.fn(args)


if __name__ == "__main__":
    main()
