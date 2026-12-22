"""Tłumaczenie PDF z zachowaniem układu.

Zasada działania (strona po stronie, więc liczba stron nie ma znaczenia):
 1. odczyt bloków tekstu z pozycją, rozmiarem, kolorem i krojem czcionki,
 2. tłumaczenie wsadowe (z pamięcią podręczną),
 3. usunięcie WYŁĄCZNIE oryginalnego tekstu (obrazy, grafika wektorowa,
    tła, tabele, linki zostają nietknięte),
 4. wstawienie tłumaczenia w to samo miejsce, z tym samym stylem;
    dłuższy tekst jest automatycznie zmniejszany, żeby zmieścił się w ramce.
"""
import os
import re
import statistics
import sys
import tempfile
from pathlib import Path

import pymupdf as fitz

from .i18n import tr
from .translators import TranslationFailed, TranslatorError

LETTER = re.compile(r"[^\W\d_]", re.UNICODE)
SKIP_ONLY = re.compile(r"^[\s\d\W_]*$", re.UNICODE)

FLAG_ITALIC, FLAG_SERIF, FLAG_MONO, FLAG_BOLD = 2, 4, 8, 16
SANS_NAMES = ("sans", "arial", "helvet", "calibri", "heros", "gothic", "verdana", "tahoma",
              "segoe", "roboto", "lato", "frutiger", "futura", "myriad", "univers", "gill",
              "franklin", "trebuchet", "inter", "montserrat", "avenir", "candara", "corbel",
              "nimbussan", "liberationsans", "opensans", "sourcesans", "ptsans", "aptos")
# fragmenty, których nie tłumaczymy: adresy, kody, numery
NO_TRANSLATE = re.compile(
    r"^(?:\S+@\S+\.\S+|(?:https?://|www\.)\S+|#[0-9a-fA-F]{3,8}|[\w./\\:-]*\d[\w./\\:-]*)$")


# ------------------------------------------------------------------ czcionki
class FontKit:
    """Czcionki z polskimi znakami. Arial / Times New Roman / Courier New
    z folderu czcionek systemu (na Linuksie Liberation); gdy ich brak – wbudowane czcionki
    PyMuPDF (Helvetica/Times/Courier z pełnym zestawem polskich liter).
    Każda czcionka jest osadzana w PDF tylko raz (i przycinana do
    użytych znaków), więc pliki nie puchną."""

    WIN = {
        "sans": ("arial.ttf", "arialbd.ttf", "ariali.ttf", "arialbi.ttf"),
        "serif": ("times.ttf", "timesbd.ttf", "timesi.ttf", "timesbi.ttf"),
        "mono": ("cour.ttf", "courbd.ttf", "couri.ttf", "courbi.ttf"),
    }
    BUILTIN = {
        "sans": ("helv", "hebo", "heit", "hebi"),
        "serif": ("tiro", "tibo", "tiit", "tibi"),
        "mono": ("cour", "cobo", "coit", "cobi"),
    }

    # macOS: te same kroje co na Windows, inne nazwy plików
    MAC_DIR = Path("/System/Library/Fonts/Supplemental")
    MAC = {
        "sans": ("Arial.ttf", "Arial Bold.ttf", "Arial Italic.ttf", "Arial Bold Italic.ttf"),
        "serif": ("Times New Roman.ttf", "Times New Roman Bold.ttf",
                  "Times New Roman Italic.ttf", "Times New Roman Bold Italic.ttf"),
        "mono": ("Courier New.ttf", "Courier New Bold.ttf",
                 "Courier New Italic.ttf", "Courier New Bold Italic.ttf"),
    }
    # Linux: Liberation (metrycznie zgodne z Arial / Times / Courier)
    LINUX_DIRS = (Path("/usr/share/fonts/truetype/liberation"),
                  Path("/usr/share/fonts/truetype/liberation2"),
                  Path("/usr/share/fonts/liberation-sans"), Path("/usr/share/fonts/liberation-serif"),
                  Path("/usr/share/fonts/liberation-mono"), Path("/usr/share/fonts/liberation"),
                  Path("/usr/share/fonts/TTF"))
    LINUX = {
        k: tuple(f"Liberation{n}-{s}.ttf" for s in ("Regular", "Bold", "Italic", "BoldItalic"))
        for k, n in (("sans", "Sans"), ("serif", "Serif"), ("mono", "Mono"))
    }

    def __init__(self):
        self._cache = {}
        windir = os.environ.get("WINDIR") or os.environ.get("SystemRoot")
        self.win_dir = Path(windir) / "Fonts" if windir else None

    def _candidates(self, family, idx):
        if self.win_dir is not None:
            yield self.win_dir / self.WIN[family][idx]
        if sys.platform == "darwin":
            yield self.MAC_DIR / self.MAC[family][idx]
        elif sys.platform.startswith("linux"):
            for d in self.LINUX_DIRS:
                yield d / self.LINUX[family][idx]

    def get(self, family, bold, italic):
        key = (family, bool(bold), bool(italic))
        if key not in self._cache:
            idx = (1 if bold else 0) + (2 if italic else 0)
            font = None
            for f in self._candidates(family, idx):
                if f.exists():
                    try:
                        font = fitz.Font(fontfile=str(f))
                        break
                    except Exception:
                        font = None
            if font is None:
                font = fitz.Font(self.BUILTIN[family][idx])
            self._cache[key] = font
        return self._cache[key]


def _family_of(span):
    name = span.get("font", "").lower()
    flags = span.get("flags", 0)
    if flags & FLAG_MONO or any(k in name for k in ("courier", "mono", "consol", "typewriter")):
        return "mono"
    if any(k in name for k in SANS_NAMES):
        return "sans"
    if flags & FLAG_SERIF or any(k in name for k in (
            "times", "serif", "roman", "georgia", "garamond", "cambria", "minion",
            "palatino", "book", "baskerville", "caslon", "cmr", "nimbusrom")):
        return "serif"
    return "sans"


def _is_bold(span):
    n = span.get("font", "").lower()
    return bool(span.get("flags", 0) & FLAG_BOLD) or any(k in n for k in ("bold", "black", "heavy", "semibold", "demi"))


def _is_italic(span):
    n = span.get("font", "").lower()
    return bool(span.get("flags", 0) & FLAG_ITALIC) or "italic" in n or "oblique" in n


# ------------------------------------------------------------------ segmenty
class Segment:
    __slots__ = ("text", "rect", "line_rects", "size", "color", "bold", "italic",
                 "family", "align", "line_height", "rotate", "tight", "lines",
                 "indent", "runin", "is_runin", "first_rect")

    def __init__(self):
        self.indent = 0.0        # wcięcie pierwszej linii (pkt)
        self.runin = None        # pogrubiony nagłówek w pierwszej linii („Koder:”)
        self.is_runin = False
        self.first_rect = None


# znaki odsyłaczy (gwiazdki, krzyżyki) – tłumacze je gubią, więc zdejmujemy
# je przed tłumaczeniem i doklejamy z powrotem
MARK_HEAD = re.compile(r"^([∗*†‡§¶⋆]+\s*)")    # odstęp po znaku zostaje przy znaku
MARK_TAIL = re.compile(r"(\s*[∗*†‡§¶⋆]+)$")
LEADER = re.compile(r"(?:[.·…_]\s*){4,}$")         # kropki prowadzące na końcu linii
# początek punktu listy: „1.”, „12)”, „a)”, „(b)”, „iv.”, „– ”
LIST_START = re.compile(r"^(?:\(?(?:\d{1,3}|[a-zA-Z]|[ivxIVX]{1,4})[.)]|[-–—]) \S")
# znaki spoza zwykłych czcionek -> najbliższy odpowiednik
GLYPH_FALLBACK = {"∗": "*", "⋆": "*", "−": "-", "‐": "-", "‑": "-", " ": " ", " ": " ",
                  "ﬁ": "fi", "ﬂ": "fl", "ﬀ": "ff", "ﬃ": "ffi", "ﬄ": "ffl"}


def split_marks(text):
    """'∗Equal contribution' -> ('∗', 'Equal contribution', '')."""
    head = tail = ""
    m = MARK_HEAD.match(text)
    if m and len(text) > m.end():
        head, text = m.group(1), text[m.end():]
    m = MARK_TAIL.search(text)
    if m and m.start() > 0:
        tail, text = m.group(1), text[:m.start()]
    return head, text, tail


def _safe_text(text, font):
    out = []
    for ch in text:
        if ch in GLYPH_FALLBACK and not font.has_glyph(ord(ch)):
            out.append(GLYPH_FALLBACK[ch])
        else:
            out.append(ch)
    return "".join(out)


# kierunek linii -> (kąt, macierz do układu "czytania")
def _frame(dx, dy):
    if abs(dy) < 0.01:
        key = 0 if dx > 0 else 180
    elif abs(dx) < 0.01:
        key = 90 if dy < 0 else 270
    else:
        return None            # tekst pod dowolnym kątem – zostaje oryginał
    dx, dy = {0: (1, 0), 90: (0, -1), 180: (-1, 0), 270: (0, 1)}[key]
    return key, fitz.Matrix(dx, -dy, dy, dx, 0, 0)


def _fragments(line, mat):
    """Linia -> fragmenty. Spany oddzielone dużą przerwą (np. komórki tabeli,
    kolumny) stają się osobnymi fragmentami."""
    spans = [sp for sp in line["spans"] if sp["text"] and sp.get("alpha", 255) > 0]
    frags, cur, last_x1 = [], [], None
    for sp in spans:
        r = fitz.Rect(sp["bbox"]) * mat
        if cur and last_x1 is not None and r.x0 - last_x1 > max(sp["size"] * 1.2, 6):
            frags.append(cur)
            cur = []
        cur.append((sp, r))
        last_x1 = r.x1 if sp["text"].strip() else last_x1
    if cur:
        frags.append(cur)
    out = []
    for fr in frags:
        text = "".join(sp["text"] for sp, _ in fr).strip()
        vis = [(sp, r) for sp, r in fr if sp["text"].strip()]
        if not text or not vis:
            continue
        main = max(vis, key=lambda x: len(x[0]["text"].strip()))[0]
        rr = fitz.Rect(vis[0][1])
        pr = fitz.Rect(vis[0][0]["bbox"])
        for sp, r in vis[1:]:
            rr |= r
            pr |= fitz.Rect(sp["bbox"])
        out.append({
            "text": text, "r": rr, "page_rect": pr, "size": main["size"],
            "color": main["color"], "bold": _is_bold(main), "italic": _is_italic(main),
            "family": _family_of(main),
        })
    return out


def _join_lines(lines):
    out = ""
    for ln in lines:
        t = ln["text"]
        if not out:
            out = t
        elif out.endswith("\u00ad"):
            out = out[:-1] + t          # miękki dywiz = przeniesienie wyrazu
        elif out[-1] in "-\u2010" and len(out) > 1 and out[-2].isalpha() and t[:1].islower():
            out = out[:-1] + t          # przeniesienie wyrazu
        elif out[-1] in "-\u2010" and len(out) > 1 and out[-2].isalnum() and t[:1].isalnum():
            out = out + t               # „COVID-” + „19” -> „COVID-19”
        else:
            out = out + " " + t
    out = out.replace("\u00ad", "")
    return re.sub(r"\s+", " ", out).strip()


def _own_text_rects(page):
    """Pola formularzy i adnotacje z własnym tekstem (FreeText, Stamp).
    Ich treść nie należy do strony: redakcja jej nie usunie, a przekład
    wpisany pod spodem tylko by ją dublował – więc ją pomijamy."""
    rects = []
    try:
        rects += [fitz.Rect(w.rect) for w in page.widgets()]
    except Exception:
        pass
    try:
        for a in page.annots(types=(fitz.PDF_ANNOT_FREE_TEXT, fitz.PDF_ANNOT_STAMP)):
            rects.append(fitz.Rect(a.rect))
    except Exception:
        pass
    return [r for r in rects if not r.is_empty]


def _covered(rect, rects):
    c = (rect.tl + rect.br) / 2
    return any(r.contains(c) for r in rects)


def _alignment(lines, rect, page_w, page_x0, indented=False):
    if indented:
        # wcięta pierwsza linia nie decyduje o wyrównaniu akapitu
        if len(lines) > 2:
            rest = _alignment(lines[1:], rect, page_w, page_x0)
            return rest if rest in ("left", "justify") else "left"
        return "left"
    if len(lines) == 1:
        b = lines[0]["r"]
        page_c = page_x0 + page_w / 2
        if b.width < page_w * 0.8 and abs((b.x0 + b.x1) / 2 - page_c) < page_w * 0.02 \
                and b.x0 - page_x0 > page_w * 0.15:
            return "center"
        return "left"
    x0s = [ln["r"].x0 for ln in lines]
    x1s = [ln["r"].x1 for ln in lines[:-1]]
    cs = [(ln["r"].x0 + ln["r"].x1) / 2 for ln in lines]
    tol = 2.0
    left = max(x0s) - min(x0s) < tol
    if left and len(x1s) >= 2 and max(x1s) - min(x1s) < tol:
        return "justify"
    if left:
        return "left"
    if max(cs) - min(cs) < tol:
        return "center"
    if max(ln["r"].x1 for ln in lines) - min(ln["r"].x1 for ln in lines) < tol:
        return "right"
    return "left"


def _continues(prev, ln):
    """Czy fragment `ln` jest kolejną linią tego samego akapitu co `prev`."""
    a, b = prev["r"], ln["r"]
    if ln["text"][:1] in "∗†‡§¶⋆•▪◦●":           # nowy przypis / punkt listy
        return False
    if LIST_START.match(ln["text"]) and b.x0 <= a.x0 + 1:
        return False                                # „2.”, „b)”, „– ” na początku linii
    if prev.get("leader"):                          # etykieta pola z kropkami prowadzącymi
        return False
    if not (abs(ln["size"] - prev["size"]) <= max(0.6, prev["size"] * 0.12) and ln["bold"] == prev["bold"]):
        return False
    gap = b.y0 - a.y1
    if gap < -prev["size"] * 0.3 or gap > prev["size"] * 1.0:
        return False
    overlap = min(a.x1, b.x1) - max(a.x0, b.x0)
    return overlap > 0.5 * min(a.width, b.width)


def extract_segments(page):
    # bez PRESERVE_LIGATURES: „ﬁ” rozbijane na „fi”, więc tłumacz widzi zwykłe słowa
    flags = fitz.TEXT_PRESERVE_WHITESPACE | fitz.TEXT_MEDIABOX_CLIP
    data = page.get_text("dict", flags=flags)
    own = _own_text_rects(page)
    segs = []
    for block in data["blocks"]:
        if block.get("type") != 0:
            continue
        # fragmenty pogrupowane wg kierunku tekstu
        by_dir = {}
        for line in block["lines"]:
            if line.get("wmode", 0) != 0:
                continue
            fr = _frame(*line.get("dir", (1, 0)))
            if fr is None:
                continue
            rot, mat = fr
            frs = _fragments(line, mat)
            if own:
                frs = [f for f in frs if not _covered(f["page_rect"], own)]
            by_dir.setdefault(rot, (mat, []))[1].extend(frs)

        for rot, (mat, frags) in by_dir.items():
            # fragmenty bez liter (kropki prowadzące, same liczby) nie są
            # tłumaczone i nie mogą „sklejać” sąsiednich linii w akapit
            dots = [f for f in frags if not LETTER.search(f["text"]) and LEADER.search(f["text"])]
            frags = [f for f in frags if LETTER.search(f["text"])]
            for f in frags:
                # etykieta, po której w tej samej linii stoją kropki prowadzące,
                # kończy swój akapit (np. „Enter code . . . . .” w formularzu)
                if LEADER.search(f["text"]) or any(
                        abs(d["r"].y0 - f["r"].y0) < f["size"] * 0.5
                        and d["r"].x0 >= f["r"].x1 - 1 for d in dots):
                    f["leader"] = True
            frags.sort(key=lambda f: (round(f["r"].y0, 1), f["r"].x0))
            groups = []
            for f in frags:
                for g in reversed(groups):
                    if _continues(g[-1], f):
                        g.append(f)
                        break
                else:
                    groups.append([f])
            pr = page.rect * mat
            for g in groups:
                text = _join_lines(g)
                if not LETTER.search(text) or SKIP_ONLY.match(text) or NO_TRANSLATE.match(text):
                    continue
                s = Segment()
                s.text = text
                s.rotate = rot
                s.line_rects = [ln["page_rect"] for ln in g]
                r = fitz.Rect(g[0]["r"])
                for ln in g[1:]:
                    r |= ln["r"]
                sizes = [ln["size"] for ln in g]
                s.size = statistics.median(sizes)
                s.color = g[0]["color"]
                s.bold = g[0]["bold"]
                s.italic = sum(ln["italic"] for ln in g) > len(g) / 2
                s.family = g[0]["family"]
                if len(g) > 1 and rot == 0:
                    rest_x0 = min(ln["r"].x0 for ln in g[1:])
                    if g[0]["r"].x0 - rest_x0 > s.size * 0.5:
                        s.indent = g[0]["r"].x0 - r.x0
                s.first_rect = fitz.Rect(g[0]["r"])
                s.align = _alignment(g, r, pr.width, pr.x0, indented=s.indent > 0)
                if len(g) > 1:
                    gaps = [g[i + 1]["r"].y0 - g[i]["r"].y0 for i in range(len(g) - 1)]
                    lh = statistics.median(gaps) / max(s.size, 1)
                    s.line_height = min(max(lh, 1.0), 2.0)
                else:
                    s.line_height = 1.15
                # ramka docelowa w układzie czytania: nieco luzu w prawo i w dół
                r.x1 = min(r.x1 + max(2.0, s.size * 0.15), pr.x1)
                r.y1 = min(r.y1 + s.size * 0.35, pr.y1)
                s.rect = r * ~mat          # z powrotem do współrzędnych strony
                s.tight = fitz.Rect(g[0]["page_rect"])
                for ln in g[1:]:
                    s.tight |= ln["page_rect"]
                s.lines = len(g)
                segs.append(s)
    _expand_boxes(page, segs)
    _link_runin(segs)
    return segs


def _link_runin(segs):
    """Pogrubiony nagłówek na początku akapitu („Encoder: The encoder…”)
    to osobny segment w tej samej linii. Łączymy go z akapitem, żeby
    tłumaczenie akapitu zaczęło się za nagłówkiem, a nie pod nim."""
    paras = [s for s in segs if s.rotate == 0 and s.indent > 0 and s.first_rect is not None]
    for p in paras:
        f = p.first_rect
        best = None
        for h in segs:
            if h is p or h.rotate != 0 or h.lines != 1 or h.is_runin:
                continue
            t = h.tight
            same_line = abs((t.y0 + t.y1) / 2 - (f.y0 + f.y1) / 2) < p.size * 0.5
            if same_line and t.x1 <= f.x0 + 1 and f.x0 - t.x1 < p.size * 1.5 \
                    and t.x0 >= p.rect.x0 - 2:
                if best is None or t.x0 > best.tight.x0:
                    best = h
        if best is not None:
            best.is_runin = True
            p.runin = best
            best.rect = fitz.Rect(best.tight.x0, best.rect.y0, f.x0 - 1, best.rect.y1)


def _expand_boxes(page, segs):
    """Polski tekst bywa dłuższy niż angielski. Zamiast od razu zmniejszać
    czcionkę, poszerzamy ramkę (pojedyncze linie) lub wydłużamy ją w dół
    (akapity) – ale tylko do najbliższej przeszkody: innego tekstu,
    linii/krawędzi tabeli, obrazu albo marginesu."""
    horiz = [s for s in segs if s.rotate == 0]
    if not horiz:
        return
    pr = page.rect
    try:
        paths = page.get_cdrawings() if hasattr(page, "get_cdrawings") else page.get_drawings()
        draw = [fitz.Rect(p["rect"]) for p in paths[:20000]]
    except Exception:
        draw = []
    try:
        imgs = [fitz.Rect(i["bbox"]) for i in page.get_image_info()]
    except Exception:
        imgs = []
    imgs += _own_text_rects(page)            # pola formularzy też są przeszkodą
    text_right = max(s.tight.x1 for s in segs)
    text_bottom = max(s.tight.y1 for s in segs)
    right_lim = max(text_right, pr.x1 - 36)
    bottom_lim = max(text_bottom, pr.y1 - 36)

    for s in horiz:
        t = s.tight
        x_max, y_max = right_lim, bottom_lim
        x_min = min(min(o.tight.x0 for o in segs), pr.x0 + 36)
        # kontener (komórka tabeli, ramka, pasek tła) obejmujący tekst
        for d in draw:
            if d.x0 <= t.x0 + 1 and d.y0 <= t.y0 + 1 and d.x1 >= t.x1 - 1 and d.y1 >= t.y1 - 1:
                if d.width < pr.width * 0.98 or d.height < pr.height * 0.98:
                    x_max = min(x_max, d.x1 - 2)
                    x_min = max(x_min, d.x0 + 2)
                    y_max = min(y_max, d.y1 - 1)
            else:
                ov_y = min(d.y1, t.y1) - max(d.y0, t.y0) > 0.5
                ov_x = min(d.x1, t.x1) - max(d.x0, t.x0) > 0.5
                if ov_y and d.x0 >= t.x1 - 0.5:
                    x_max = min(x_max, d.x0 - 2)
                if ov_y and d.x1 <= t.x0 + 0.5:
                    x_min = max(x_min, d.x1 + 2)
                if ov_x and d.y0 >= t.y1 - 0.5:
                    y_max = min(y_max, d.y0 - 1)
        for o in imgs + [o.tight for o in segs if o is not s]:
            ov_y = min(o.y1, t.y1) - max(o.y0, t.y0) > 0.5
            ov_x = min(o.x1, t.x1) - max(o.x0, t.x0) > 0.5
            if ov_y and o.x0 >= t.x1 - 0.5:
                x_max = min(x_max, o.x0 - 3)
            if ov_y and o.x1 <= t.x0 + 0.5:
                x_min = max(x_min, o.x1 + 3)
            if ov_x and o.y0 >= t.y1 - 0.5:
                y_max = min(y_max, o.y0 - 1)

        r = fitz.Rect(s.rect)
        if s.lines == 1 and s.align == "left":
            r.x1 = max(r.x1, min(x_max, t.x1 + max(t.width, 40) * 1.5))
        elif s.lines == 1 and s.align == "center":
            grow = min(x_max - t.x1, t.x0 - x_min, max(t.width, 40) * 0.75)
            if grow > 0:
                r.x0, r.x1 = t.x0 - grow, t.x1 + grow
        if s.lines > 1 or s.align != "left":
            r.y1 = max(r.y1, min(y_max, t.y1 + t.height * 0.6))
        s.rect = r


def _rgb(color):
    c = color & 0xFFFFFF
    return ((c >> 16) / 255.0, ((c >> 8) & 0xFF) / 255.0, (c & 0xFF) / 255.0)


ALIGN = {"left": fitz.TEXT_ALIGN_LEFT, "center": fitz.TEXT_ALIGN_CENTER,
         "right": fitz.TEXT_ALIGN_RIGHT, "justify": fitz.TEXT_ALIGN_JUSTIFY}


def _wrap(ww, sp, sz, width, indent):
    """Łamie słowa (szerokości przy rozmiarze 1) na linie. Pierwsza linia
    jest krótsza o `indent`. Zwraca listę list indeksów albo None."""
    lines, cur, limit = [[]], 0.0, width - indent
    for i, wl in enumerate(ww):
        wpx = wl * sz
        if lines[-1] and cur + sp * sz + wpx <= limit:
            lines[-1].append(i)
            cur += sp * sz + wpx
            continue
        if lines[-1]:
            lines.append([])
            limit = width
        elif wpx > limit and len(lines) == 1 and indent > 0:
            lines.append([])                     # pusta pierwsza linia za nagłówkiem
            limit = width
        if wpx > limit:
            return None
        lines[-1].append(i)
        cur = wpx
    return lines


def _layout_indented(page, seg, text, font, writers, indent, extra=None):
    """Akapit z wciętą pierwszą linią, składany ręcznie (fill_textbox nie
    obsługuje wcięć). `extra` = (tekst, czcionka) nagłówka wpisywanego
    przed pierwszą linią."""
    rect = fitz.Rect(seg.rect)
    lh = seg.line_height
    min_size = max(3.0, seg.size * 0.35)
    words = text.split()
    ww = [font.text_length(w, fontsize=1.0) for w in words]
    sp = font.text_length(" ", fontsize=1.0)
    asc_desc = max(font.ascender - font.descender, 1.0)

    def need(sz):
        lines = _wrap(ww, sp, sz, rect.width, indent)
        if lines is None:
            return None, 1e9
        return lines, (len(lines) - 1) * sz * lh + sz * asc_desc

    size = seg.size
    lines, h = need(size)
    if lines is None or h > rect.height:
        lo, hi = min_size, seg.size
        for _ in range(12):
            mid = (lo + hi) / 2
            ln, hh = need(mid)
            if ln is not None and hh <= rect.height:
                lo = mid
            else:
                hi = mid
        size = lo
        lines, h = need(size)
        if lines is None:                        # awaryjnie: bez wcięcia
            indent = 0
            lines, h = need(size)
            if lines is None:
                return False

    key = (seg.color & 0xFFFFFF, 0, 0, 0)
    tw = writers.get(key)
    if tw is None:
        tw = writers[key] = fitz.TextWriter(page.rect)
    y = rect.y0 + size * font.ascender
    if extra:
        htext, hfont, hx = extra
        tw.append(fitz.Point(hx, y), htext, font=hfont, fontsize=size)
    for k, idx in enumerate(lines):
        x0 = rect.x0 + (indent if k == 0 else 0)
        avail = rect.width - (indent if k == 0 else 0)
        widths = [ww[i] * size for i in idx]
        if not idx:
            y += size * lh
            continue
        gap = sp * size
        last = k == len(lines) - 1
        if seg.align == "justify" and not last and len(idx) > 1:
            gap = (avail - sum(widths)) / (len(idx) - 1)
            gap = min(gap, sp * size * 3)
            x = x0
            for i, wpx in zip(idx, widths):
                tw.append(fitz.Point(x, y), words[i], font=font, fontsize=size)
                x += wpx + gap
        else:
            tw.append(fitz.Point(x0, y), " ".join(words[i] for i in idx), font=font, fontsize=size)
        y += size * lh
    return True


def layout_segment(page, seg, text, font, writers, indent=0.0, extra=None):
    """Wpisuje tekst w ramkę; jeśli się nie mieści – zmniejsza czcionkę.
    Tekst trafia do wspólnego TextWritera (jeden na kolor i obrót),
    zapisywanego na stronie jednorazowo – to znacznie szybsze."""
    if seg.rotate == 0 and (indent > 0 or extra):
        if _layout_indented(page, seg, text, font, writers, indent, extra):
            return
    pr = fitz.Rect(seg.rect)
    c = (pr.tl + pr.br) / 2
    if seg.rotate in (90, 270):                  # ramka w układzie czytania
        w, h = pr.height, pr.width
    else:
        w, h = pr.width, pr.height
    rect = fitz.Rect(c.x - w / 2, c.y - h / 2, c.x + w / 2, c.y + h / 2)
    lh = seg.line_height
    align = ALIGN[seg.align]
    min_size = max(3.0, seg.size * 0.35)

    # szybka symulacja łamania wierszy -> wyszukiwanie binarne rozmiaru
    words = text.split()
    ww = [font.text_length(wd, fontsize=1.0) for wd in words]
    sp = font.text_length(" ", fontsize=1.0)
    asc_desc = max(font.ascender - font.descender, 1.0)

    def fits(sz):
        width = rect.width
        lines, cur = 1, 0.0
        for wl in ww:
            wpx = wl * sz
            if wpx > width:
                return False
            if cur == 0.0:
                cur = wpx
            elif cur + sp * sz + wpx <= width:
                cur += sp * sz + wpx
            else:
                lines += 1
                cur = wpx
        need = (lines - 1) * sz * lh + sz * asc_desc
        return need <= rect.height

    if fits(seg.size):
        size = seg.size
    else:
        lo, hi = min_size, seg.size
        for _ in range(12):
            mid = (lo + hi) / 2
            if fits(mid):
                lo = mid
            else:
                hi = mid
        size = lo
    # kontrola właściwym algorytmem (rzadko potrzebna korekta)
    for _ in range(8):
        trial = fitz.TextWriter(page.rect)
        try:
            rest = trial.fill_textbox(rect, text, font=font, fontsize=size,
                                      lineheight=lh, align=align, warn=False)
        except Exception:
            rest = True
        if not rest:
            break
        if size <= min_size:
            rect.y1 += rect.height * 2           # awaryjnie: więcej miejsca w dół
            break
        size = max(min_size, size * 0.95)

    deg = {0: 0, 90: 90, 180: 180, 270: -90}[seg.rotate]
    key = (seg.color & 0xFFFFFF, deg, round(c.x, 1) if deg else 0, round(c.y, 1) if deg else 0)
    tw = writers.get(key)
    if tw is None:
        tw = writers[key] = fitz.TextWriter(page.rect)
    tw.fill_textbox(rect, text, font=font, fontsize=size, lineheight=lh, align=align, warn=False)


def flush_writers(page, writers):
    for (color, deg, cx, cy), tw in writers.items():
        r, g, b = _rgb(color)
        morph = None if deg == 0 else (fitz.Point(cx, cy), fitz.Matrix(deg))
        tw.write_text(page, color=(r, g, b), morph=morph)


# ------------------------------------------------------------------ silnik
class PdfTranslator:
    def __init__(self, translator, cache=None, engine_id="", log=None, stop_event=None):
        self.tr = translator
        self.cache = cache
        self.engine_id = engine_id or translator.name
        self.log = log or (lambda msg: None)
        self.stop_event = stop_event
        self.fonts = FontKit()
        self.found = 0               # ile fragmentów tekstu znaleziono w pliku
    def _translate(self, texts):
        unique = list(dict.fromkeys(texts))
        result = {}
        if self.cache:
            result.update(self.cache.get_many(self.engine_id, self.tr.source, self.tr.target, unique))
        todo = [t for t in unique if t not in result]
        if todo:
            done = self.tr.translate_batch(todo)
            pairs = list(zip(todo, done))
            result.update(pairs)
            if self.cache:
                self.cache.put_many(self.engine_id, self.tr.source, self.tr.target, pairs)
        return [result[t] for t in texts]

    def translate_page(self, page):
        rot = page.rotation
        if not rot:
            return self._translate_page(page)
        # Strona z /Rotate: pracujemy w układzie nieobróconym (w nim zapisana
        # jest treść, linki i adnotacje), a na końcu przywracamy obrót. Dzięki
        # temu odnośniki i zaznaczenia zostają dokładnie na swoich miejscach.
        doc, xref = page.parent, page.xref
        page.set_rotation(0)
        page = doc.reload_page(page)             # inaczej linki liczone są jeszcze ze starym obrotem
        try:
            return self._translate_page(page)
        finally:
            try:
                doc.xref_set_key(xref, "Rotate", str(rot))
            except Exception:
                pass

    def _translate_page(self, page):
        segs = extract_segments(page)
        self.found += len(segs)
        if not segs:
            return 0
        parts = [split_marks(s.text) for s in segs]
        translated = self._translate([core for _, core, _ in parts])
        work = []
        for s, (head, core, tail), t in zip(segs, parts, translated):
            if t and t.strip() and t.strip() != core:
                # znaki spoza czcionki (chiński, ✓) TextWriter rysuje czcionką zapasową
                work.append((s, head + t.strip() + tail))
        if not work:
            return 0

        links = page.get_links()
        for s, _ in work:
            for lr in s.line_rects:
                if s.rotate in (0, 180):
                    h = lr.height * 0.18
                    r = fitz.Rect(lr.x0, lr.y0 + h, lr.x1, lr.y1 - h)
                else:
                    w = lr.width * 0.18
                    r = fitz.Rect(lr.x0 + w, lr.y0, lr.x1 - w, lr.y1)
                if not r.is_empty:
                    page.add_redact_annot(r)
        page.apply_redactions(images=fitz.PDF_REDACT_IMAGE_NONE,
                              graphics=fitz.PDF_REDACT_LINE_ART_NONE,
                              text=fitz.PDF_REDACT_TEXT_REMOVE)

        writers = {}
        tr_of = {id(s): t for s, t in work}
        drawn_with_para = {id(s.runin) for s, _ in work
                           if s.runin is not None and id(s.runin) in tr_of}
        for s, t in work:
            if id(s) in drawn_with_para:
                continue                         # nagłówek wpisze akapit
            font = self.fonts.get(s.family, s.bold, s.italic)
            text = _safe_text(t, font)
            indent, extra = s.indent, None
            h = s.runin
            if h is not None and id(h) in tr_of:
                hfont = self.fonts.get(h.family, h.bold, h.italic)
                htext = _safe_text(tr_of[id(h)], hfont)
                hw = hfont.text_length(htext, fontsize=s.size)
                indent = h.tight.x0 + hw + font.text_length(" ", fontsize=s.size) - s.rect.x0
                indent = min(max(indent, 0.0), s.rect.width * 0.6)
                extra = (htext, hfont, h.tight.x0)
            layout_segment(page, s, text, font, writers, indent=indent, extra=extra)
        flush_writers(page, writers)

        # przywrócenie odnośników, jeśli redakcja je usunęła. Po redakcji
        # PyMuPDF bywa rozsynchronizowany z listą linków, więc stronę
        # wczytujemy na nowo (zmiany są w pamięci, nic nie ginie).
        try:
            page = page.parent.reload_page(page)
        except Exception:
            pass
        try:
            current = page.get_links()
        except Exception:
            current = []
        have = {(l.get("uri"), l.get("page"), tuple(round(v, 1) for v in l["from"]))
                for l in current if l.get("xref", 1)}
        for l in links:
            key = (l.get("uri"), l.get("page"), tuple(round(v, 1) for v in l["from"]))
            if key not in have:
                try:
                    l = {k: v for k, v in l.items() if k not in ("xref", "id")}
                    page.insert_link(l)
                except Exception:
                    pass
        return len(work)

    def translate_file(self, src, dst, on_page=None, mode="translated", bilingual_dst=None):
        """mode: "translated" – sam przekład w `dst`,
                 "bilingual"  – tylko wersja dwujęzyczna: w `bilingual_dst`
                                (a gdy nie podano – w `dst`),
                 "both"       – przekład w `dst` + dwujęzyczny w `bilingual_dst`
                                (domyślnie bilingual_path(dst)).
        Zwraca (liczba_stron, liczba_przetłumaczonych_fragmentów)."""
        src, dst = Path(src), Path(dst)
        if mode not in ("translated", "bilingual", "both"):
            raise ValueError(mode)
        bi_dst = None
        if mode == "both":
            bi_dst = Path(bilingual_dst) if bilingual_dst else bilingual_path(dst)
            outs = [dst, bi_dst]
        elif mode == "bilingual":
            bi_dst = Path(bilingual_dst) if bilingual_dst else dst
            outs = [bi_dst]
        else:
            outs = [dst]
        # nigdy nie nadpisujemy oryginału (np. pusty dopisek do nazwy
        # i ten sam folder, „Raport.PDF” vs „Raport.pdf” w Windows)
        if any(same_file(src, o) for o in outs):
            raise RuntimeError(tr(
                "Plik wynikowy nadpisałby oryginał – ustaw inny folder albo dopisek do nazwy",
                "The output would overwrite the original – choose another folder or a name suffix"))
        if mode == "both" and same_file(dst, bi_dst):
            raise RuntimeError(tr("Przekład i wersja dwujęzyczna mają tę samą nazwę pliku",
                                  "The translation and the bilingual file have the same file name"))
        if mode == "translated":
            return self._translate_to(src, dst, on_page)
        if mode == "both":
            n, total = self._translate_to(src, dst, on_page)
            make_bilingual(src, dst, bi_dst)
            return n, total
        # sam dwujęzyczny: przekład roboczy w folderze tymczasowym systemu
        with tempfile.TemporaryDirectory(prefix="tlumaczpdf-", ignore_cleanup_errors=True) as td:
            trans_dst = Path(td) / "przeklad.pdf"
            n, total = self._translate_to(src, trans_dst, on_page)
            make_bilingual(src, trans_dst, bi_dst)
        return n, total

    def _translate_to(self, src, dst, on_page=None):
        tmp = dst.with_name(dst.name + ".part")
        doc = open_pdf(src)
        first_new_xref = doc.xref_length()       # wszystko od tego numeru dodajemy my
        self.found = 0
        errors = []
        try:
            if doc.needs_pass:
                raise RuntimeError(tr("Plik jest zabezpieczony hasłem", "The file is password protected"))
            if not doc.is_pdf:
                raise RuntimeError(tr("To nie jest plik PDF", "This is not a PDF file"))
            n = doc.page_count
            if n == 0:
                raise RuntimeError(tr("Plik nie ma żadnych stron", "The file has no pages"))
            if (doc.metadata or {}).get("encryption"):
                self.log(tr("   i plik miał ograniczenia (np. drukowania lub kopiowania) – wynik zapisuję bez nich",
                            "   i the file had restrictions (e.g. printing or copying) – the result is saved without them"))
            total = 0
            for i in range(n):
                if self.stop_event is not None and self.stop_event.is_set():
                    raise InterruptedError("Przerwano")
                page = doc[i]
                try:
                    total += self.translate_page(page)
                except (InterruptedError, KeyboardInterrupt, TranslatorError, TranslationFailed):
                    raise
                except Exception as e:
                    errors.append(e)
                    self.log(tr(f"   ! strona {i + 1}: {e} – zostawiono oryginał",
                                f"   ! page {i + 1}: {e} – original kept"))
                if on_page:
                    on_page(i + 1, n)
            if total == 0:
                raise RuntimeError(self._nothing_done(doc, errors))
            try:
                doc.subset_fonts()
            except Exception:
                pass
            fix_tounicode(doc, first_new_xref)
            _set_source_fp(doc, _file_fp(src))
            try:
                dst.parent.mkdir(parents=True, exist_ok=True)
                doc.save(str(tmp), garbage=3, deflate=True, deflate_fonts=True)
            except Exception as e:
                raise RuntimeError(cant_write(dst, e)) from e
        except BaseException:
            doc.close()
            _unlink(tmp)
            raise
        doc.close()
        replace_file(tmp, dst)
        return n, total

    def translate_single_page(self, src, page_index):
        """Tłumaczy jedną stronę do pamięci (bajty PDF) – na potrzeby szybkiego
        podglądu obok oryginału, bez zapisu na dysku."""
        src = Path(src)
        src_doc = open_pdf(src)
        single = None
        try:
            if src_doc.needs_pass:
                raise RuntimeError(tr("Plik jest zabezpieczony hasłem", "The file is password protected"))
            if not src_doc.is_pdf:
                raise RuntimeError(tr("To nie jest plik PDF", "This is not a PDF file"))
            if src_doc.page_count == 0:
                raise RuntimeError(tr("Plik nie ma żadnych stron", "The file has no pages"))
            if not 0 <= page_index < src_doc.page_count:
                raise RuntimeError(tr(f"Brak strony {page_index + 1}", f"Page {page_index + 1} doesn't exist"))
            single = fitz.open()
            single.insert_pdf(src_doc, from_page=page_index, to_page=page_index)
        finally:
            src_doc.close()
        first_new_xref = single.xref_length()
        self.found = 0
        errors = []
        try:
            if self.stop_event is not None and self.stop_event.is_set():
                raise InterruptedError("Przerwano")
            total = 0
            try:
                total = self.translate_page(single[0])
            except (InterruptedError, KeyboardInterrupt, TranslatorError, TranslationFailed):
                raise
            except Exception as e:
                errors.append(e)
            if total == 0:
                raise RuntimeError(self._nothing_done(single, errors))
            try:
                single.subset_fonts()
            except Exception:
                pass
            fix_tounicode(single, first_new_xref)
            return single.tobytes(garbage=3, deflate=True, deflate_fonts=True), total
        finally:
            if single is not None:
                single.close()

    def _nothing_done(self, doc, errors):
        """Czytelny powód, dla którego nic nie zostało przetłumaczone."""
        if errors:
            return tr(f"Nie udało się przetłumaczyć żadnej strony: {errors[0]}",
                      f"No page could be translated: {errors[0]}")
        if self.found:
            return tr("Tłumacz zwrócił ten sam tekst – plik jest chyba już w języku docelowym",
                      "The translator returned the same text – the file is probably already in the target language")
        try:
            has_text = any(p.get_text("text").strip() for p in doc)
        except Exception:
            has_text = False
        if has_text:
            return tr("Nie ma tu tekstu do przetłumaczenia (tylko liczby, symbole lub niewidoczna warstwa OCR)",
                      "There is no text to translate (only numbers, symbols or an invisible OCR layer)")
        return tr("Brak tekstu do tłumaczenia (prawdopodobnie skan – wymaga OCR)",
                  "No text to translate (probably a scan, needs OCR)")


# ------------------------------------------------------------------ pliki
def same_file(a, b):
    """Czy dwie ścieżki wskazują ten sam plik (także „A.PDF” vs „a.pdf”
    w Windows i macOS)."""
    a, b = Path(a), Path(b)
    try:
        if a.exists() and b.exists():
            return os.path.samefile(a, b)
    except OSError:
        pass
    return os.path.normcase(os.path.abspath(a)) == os.path.normcase(os.path.abspath(b))


def open_pdf(path):
    """fitz.open z czytelnymi komunikatami zamiast wyjątków biblioteki."""
    path = Path(path)
    if not path.exists():
        raise RuntimeError(tr(f"Nie ma takiego pliku (mógł zostać przeniesiony albo usunięty): {path.name}",
                              f"File not found (it may have been moved or deleted): {path.name}"))
    if path.is_dir():
        raise RuntimeError(tr(f"To jest folder, a nie plik PDF: {path.name}",
                              f"This is a folder, not a PDF file: {path.name}"))
    try:
        return fitz.open(str(path))
    except FileNotFoundError:
        raise RuntimeError(tr(f"Nie ma takiego pliku: {path.name}", f"File not found: {path.name}")) from None
    except PermissionError:
        raise RuntimeError(tr(f"Brak dostępu do pliku: {path.name}", f"No access to the file: {path.name}")) from None
    except Exception as e:
        if path.is_file() and path.stat().st_size == 0:
            msg = tr("Plik jest pusty (0 bajtów)", "The file is empty (0 bytes)")
        else:
            msg = tr("Nie da się otworzyć pliku – jest uszkodzony albo to nie PDF",
                     "The file can't be opened – it's damaged or not a PDF")
        raise RuntimeError(msg) from e


def cant_write(dst, err=None):
    if isinstance(err, PermissionError) or "ermission" in str(err or ""):
        return tr(f"Nie można zapisać „{dst.name}” – plik jest otwarty w innym programie "
                  f"albo folder jest tylko do odczytu",
                  f"Can't save “{dst.name}” – the file is open in another program "
                  f"or the folder is read-only")
    return tr(f"Nie można zapisać „{dst.name}”: {err}", f"Can't save “{dst.name}”: {err}")


_TU_FIX = ((re.compile(rb"(?m)^(\s*<[0-9a-fA-F]+>\s*)<00[aA][dD]>(\s*)$"), rb"\1<002d>\2"),
           (re.compile(rb"(?m)^(\s*<[0-9a-fA-F]+>\s*)<00[aA]0>(\s*)$"), rb"\1<0020>\2"))


def fix_tounicode(doc, first_xref=1):
    """Czcionki TTF mają jeden glif dla „-” i miękkiego dywizu (U+00AD)
    oraz dla spacji i twardej spacji (U+00A0). Tablica ToUnicode tworzona
    przy wstawianiu tekstu wskazuje wtedy te „niewidzialne” znaki, przez
    co w gotowym PDF nie działało wyszukiwanie ani kopiowanie („well-known”
    kopiowało się jako „well\\xadknown”). Zamieniamy je na zwykłe znaki."""
    for x in range(max(first_xref, 1), doc.xref_length()):
        try:
            t = doc.xref_get_key(x, "ToUnicode")
            if t[0] != "xref":
                continue
            sx = int(t[1].split()[0])
            data = doc.xref_stream(sx)
            new = data
            for rx, rep in _TU_FIX:
                new = rx.sub(rep, new)
            if new != data:
                doc.update_stream(sx, new)
        except Exception:
            continue


def _file_fp(path):
    try:
        from .files import fingerprint
        return fingerprint(path)
    except Exception:
        return None


def _set_source_fp(doc, fp):
    """Zapisuje odcisk oryginału w niewidocznym polu metadanych PDF."""
    if not fp:
        return
    try:
        info = doc.xref_get_key(-1, "Info")
        if info[0] != "xref":
            doc.set_metadata({**(doc.metadata or {}), "producer": "Tłumacz PDF"})
            info = doc.xref_get_key(-1, "Info")
        if info[0] == "xref":
            xref = int(info[1].split()[0])
            doc.xref_set_key(xref, "TlumaczPDFSource", f"({fp})")
    except Exception:
        pass


def source_of(path):
    """Odcisk oryginału zapisany w gotowym wyniku (albo None)."""
    try:
        doc = fitz.open(str(path))
    except Exception:
        return None
    try:
        info = doc.xref_get_key(-1, "Info")
        if info[0] != "xref":
            return None
        xref = int(info[1].split()[0])
        val = doc.xref_get_key(xref, "TlumaczPDFSource")
        if val[0] == "string" and val[1]:
            return val[1]
    except Exception:
        return None
    finally:
        doc.close()
    return None


def _unlink(p):
    try:
        if p.exists():
            p.unlink()
    except OSError:
        pass


def replace_file(tmp, dst):
    """Gotowy plik .part -> docelowa nazwa; przy błędzie sprzątamy .part."""
    try:
        os.replace(tmp, dst)
    except OSError as e:
        _unlink(tmp)
        raise RuntimeError(cant_write(dst, e)) from e


# ------------------------------------------------------------------ dwujęzyczny
def bilingual_path(dst):
    dst = Path(dst)
    return dst.with_name(dst.stem + "_dwujezyczny" + dst.suffix)


def make_bilingual(original, translated, dst):
    """Każda strona: po lewej oryginał, po prawej przekład. Strony są
    wstawiane jako grafika wektorowa (show_pdf_page), więc tekst pozostaje
    zaznaczalny i ostry przy każdym powiększeniu. Adnotacje i wypełnione
    pola formularzy są wtapiane w obraz strony, obrót stron jest
    uwzględniany, a linki i zakładki przenosimy."""
    original, translated, dst = Path(original), Path(translated), Path(dst)
    tmp = dst.with_name(dst.name + ".part")
    a, links_a = _flat_copy(original)
    try:
        b, links_b = _flat_copy(translated)
    except BaseException:
        a.close()
        raise
    out = fitz.open()
    pending = []                  # linki wstawiamy, gdy istnieją już wszystkie strony
    try:
        gap = 18.0
        for i in range(min(a.page_count, b.page_count)):
            ra, rb = a[i].rect, b[i].rect
            h = max(ra.height, rb.height)
            page = out.new_page(width=ra.width + gap + rb.width, height=h)
            page.show_pdf_page(fitz.Rect(0, 0, ra.width, ra.height), a, i)
            x = ra.width + gap
            page.show_pdf_page(fitz.Rect(x, 0, x + rb.width, rb.height), b, i)
            mid = ra.width + gap / 2
            page.draw_line(fitz.Point(mid, 24), fitz.Point(mid, h - 24),
                           color=(0.78, 0.78, 0.8), width=0.6)
            pending += [(i, l, 0.0) for l in links_a[i]] + [(i, l, x) for l in links_b[i]]
        for i, l, dx in pending:
            _insert_shifted_link(out[i], l, dx, out.page_count)
        try:
            toc = b.get_toc(simple=True) or a.get_toc(simple=True)
            if toc:
                out.set_toc(toc)
        except Exception:
            pass
        out.set_metadata({**(b.metadata or {}), "producer": "Tłumacz PDF"})
        _set_source_fp(out, _file_fp(original))
        try:
            dst.parent.mkdir(parents=True, exist_ok=True)
            out.save(str(tmp), garbage=3, deflate=True)
        except Exception as e:
            raise RuntimeError(cant_write(dst, e)) from e
    except BaseException:
        out.close()
        _unlink(tmp)
        raise
    finally:
        a.close()
        b.close()
    out.close()
    replace_file(tmp, dst)
    return dst


def _flat_copy(path):
    """Dokument w pamięci (plik na dysku zostaje nietknięty): adnotacje
    i pola formularzy wtopione w treść, obrót stron usunięty. show_pdf_page
    pokazuje wtedy stronę dokładnie tak jak przeglądarka PDF. Zwraca też
    linki każdej strony w układzie widocznym (sprzed usunięcia obrotu)."""
    doc = open_pdf(path)
    try:
        links = []
        for p in doc:
            try:
                links.append([l for l in p.get_links()
                              if l.get("kind") in (fitz.LINK_URI, fitz.LINK_GOTO)])
            except Exception:
                links.append([])
        try:
            doc.bake(annots=True, widgets=True)
        except Exception:
            pass
        for p in doc:
            if p.rotation:
                try:
                    p.remove_rotation()
                except Exception:
                    pass
        return doc, links
    except BaseException:
        doc.close()
        raise


def _insert_shifted_link(page, link, dx, page_count):
    try:
        l = {k: v for k, v in link.items() if k not in ("xref", "id", "zoom")}
        l["from"] = fitz.Rect(link["from"]) + (dx, 0, dx, 0)
        if l.get("kind") == fitz.LINK_GOTO:
            if not 0 <= l.get("page", -1) < page_count:
                return
            to = l.get("to")
            l["to"] = fitz.Point(to) + (dx, 0) if to is not None else fitz.Point(dx, 0)
        page.insert_link(l)
    except Exception:
        pass
