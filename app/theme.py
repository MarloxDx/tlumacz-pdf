"""
Wygląd Tłumacza PDF (wspólny z Edytorem PDF): kolory (motyw jasny i ciemny), style przycisków i zaokrąglone tła.

Lekko inspirowane wytycznymi Apple (Human Interface Guidelines): spokojne tła,
jeden kolor akcentu (niebieski) tylko dla zaznaczenia i fokusu, płaskie przyciski
z podświetleniem po najechaniu, przełącznik trybów w formie „segmentów”, cienkie
linie oddzielające zamiast wypukłych ramek.

Zaokrąglone kształty są rysowane jako małe obrazki z wygładzonymi brzegami
(bez dodatkowych bibliotek) i rozciągane przez ttk (tzw. 9-slice).

Motyw: ustawienie "theme" w ustawieniach programu - "auto" (jak w systemie), "light"
albo "dark". Zmienna środowiskowa TLUMACZPDF_THEME (light / dark) ma pierwszeństwo.
Kolory to zmienne tego modułu (W.LABEL...) - zmieniają się razem z motywem, więc trzeba
je czytać w chwili rysowania, a nie zapamiętywać. Zwykłym elementom tk kolory nadaje
paint() - wtedy apply_theme() umie je przemalować w działającym programie.
"""

import math
import os
import struct
import subprocess
import sys
import tkinter as tk
import zlib
from tkinter import ttk

# --- kolory: motyw jasny -----------------------------------------------------
ACCENT = "#007aff"        # fokus, ramka bieżącej strony, podświetlenia
ACCENT_FILL = "#0071ec"   # tło głównego przycisku (biały tekst ma kontrast 4.5:1)
ACCENT_TEXT = "#0062ce"   # niebieski tekst (kontrast 4.5:1 na tle pasków i kart)
LABEL = "#1d1d1f"         # zwykły tekst
LABEL2 = "#6e6e73"        # tekst drugorzędny (pasek stanu, numery stron)
LABEL3 = "#86868b"        # wyłączone (kontrast ok. 3:1 – czytelne, ale wyraźnie wygaszone)
BAR_BG = "#f6f6f8"        # pasek narzędzi, pasek stanu, okna dialogowe
SIDEBAR_BG = "#eeeef2"    # panel miniatur
DOC_BG = "#dedee3"        # tło pod stronami dokumentu
CARD_BG = "#ffffff"       # karta startowa, menu, pasek pola tekstowego
FIELD_BG = "#ffffff"      # pola do pisania
BUTTON_BG = "#e6e6eb"     # drugi przycisk na karcie startowej
SEPARATOR = "#d2d2d7"     # cienkie linie
HOVER = "#e5e5ea"         # przycisk pod myszą
ROW_HOVER = "#f2f2f7"     # wiersz listy pod myszą
PRESSED = "#d6d6dc"       # przycisk wciśnięty
SELECTED = "#dcebff"      # włączony przełącznik (odcień akcentu)
SELECTED_HOVER = "#cfe3ff"
TRACK = "#e6e6eb"         # tło przełącznika segmentowego
TRACK_HOVER = "#d9d9df"
SEGMENT = "#ffffff"       # wybrany segment
PAGE_EDGE = "#c2c2c8"     # obrys strony
SHADOW_1 = "#c9c9cf"      # cień pod stroną (bliżej)
SHADOW_2 = "#d3d3d8"      # cień pod stroną (dalej)
THUMB_SEL = "#d3e3fa"     # zaznaczone miniatury
GREEN = "#248a3d"         # ikonka „gotowe”
RED = "#d70015"           # ikonka „błąd”
RED_TEXT = "#c4001a"      # tekst błędu (kontrast ponad 5:1 także na zaznaczeniu)

# --- kolory: motyw ciemny (strony dokumentu zostają białe - tak wyjdą z drukarki) ---
DARK = dict(
    ACCENT="#0a84ff", ACCENT_FILL="#0071ec", ACCENT_TEXT="#6cb2ff",
    LABEL="#f2f2f4", LABEL2="#a8a8ae", LABEL3="#808086",
    BAR_BG="#2a2a2c", SIDEBAR_BG="#232325", DOC_BG="#19191b", CARD_BG="#323235",
    FIELD_BG="#1d1d1f", BUTTON_BG="#48484c",
    SEPARATOR="#434347", HOVER="#3e3e42", ROW_HOVER="#3b3b3f", PRESSED="#4a4a4f",
    SELECTED="#17395f", SELECTED_HOVER="#1d4674",
    TRACK="#1c1c1e", TRACK_HOVER="#303034", SEGMENT="#3f3f44",
    PAGE_EDGE="#4a4a4f", SHADOW_1="#0e0e10", SHADOW_2="#141416", THUMB_SEL="#1f3d61",
    GREEN="#30d158", RED="#ff453a", RED_TEXT="#ff8178",
)
LIGHT = {k: globals()[k] for k in DARK}

SETTINGS = ("auto", "light", "dark")
DARK_THEME = "tlumacz-ciemny"      # nazwa motywu ttk
IS_WIN = sys.platform == "win32"
IS_MAC = sys.platform == "darwin"

_setting = "auto"
_dark = False


# --- wybór motywu ------------------------------------------------------------
def system_dark():
    """Czy system ma włączony ciemny wygląd aplikacji."""
    try:
        if IS_WIN:
            import winreg
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows"
                                r"\CurrentVersion\Themes\Personalize") as key:
                return winreg.QueryValueEx(key, "AppsUseLightTheme")[0] == 0
        if IS_MAC:
            return subprocess.run(["defaults", "read", "-g", "AppleInterfaceStyle"],
                                  capture_output=True, text=True,
                                  timeout=3).stdout.strip() == "Dark"
    except Exception:
        pass
    return False


def init(setting="auto"):
    """Wybiera kolory. Zwraca True, gdy motyw się zmienił (wtedy trzeba apply_theme)."""
    global _setting, _dark
    _setting = setting if setting in SETTINGS else "auto"
    env = (os.environ.get("TLUMACZPDF_THEME") or "").strip().lower()
    choice = env if env in ("light", "dark") else _setting
    dark = system_dark() if choice == "auto" else choice == "dark"
    changed, _dark = dark != _dark, dark
    globals().update(DARK if dark else LIGHT)
    return changed


def setting():
    return _setting


def is_dark():
    return _dark


def paint(widget, **names):
    """Koloruje zwykły element tk: paint(w, bg="CARD_BG"). Pamięta to na zmianę motywu."""
    widget._edytor_paint = names
    widget.configure(**{opt: globals()[name] for opt, name in names.items()})
    return widget


def text_field(text):
    """Kolory dużego pola do pisania (tk.Text) w oknie dialogowym."""
    text.configure(relief="flat", bd=0, highlightthickness=1, padx=6, pady=4,
                   selectforeground="#ffffff")
    return paint(text, bg="FIELD_BG", fg="LABEL", insertbackground="LABEL",
                 highlightbackground="SEPARATOR", highlightcolor="ACCENT",
                 selectbackground="ACCENT_FILL")


def _repaint(widget):
    names = getattr(widget, "_edytor_paint", None)
    if names:
        paint(widget, **names)
    for child in widget.winfo_children():
        _repaint(child)


# --- rysowanie kształtów -----------------------------------------------------
def _rgb(c):
    c = c.lstrip("#")
    return tuple(int(c[i:i + 2], 16) for i in (0, 2, 4))


def _hex(rgb):
    return "#%02x%02x%02x" % tuple(max(0, min(255, round(v))) for v in rgb)


def mix(a, b, t):
    """Kolor pośredni: t=0 -> a, t=1 -> b."""
    ra, rb = _rgb(a), _rgb(b)
    return _hex(tuple(x + (y - x) * t for x, y in zip(ra, rb)))


def _sd_round_rect(px, py, x0, y0, x1, y1, r):
    """Odległość ze znakiem od zaokrąglonego prostokąta (ujemna = w środku)."""
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    hx, hy = (x1 - x0) / 2 - r, (y1 - y0) / 2 - r
    qx, qy = abs(px - cx) - hx, abs(py - cy) - hy
    out = math.hypot(max(qx, 0.0), max(qy, 0.0))
    return out + min(max(qx, qy), 0.0) - r


def round_rect_ppm(w, h, r, fill, backdrop, inset=(0, 0, 0, 0), shadow=0.0, edge=None, edge_w=1.0):
    """Obrazek PPM (bajty): zaokrąglony prostokąt `fill` na tle `backdrop`.

    inset = marginesy (lewy, górny, prawy, dolny) - miejsce na cień.
    shadow = siła miękkiego cienia pod spodem (0 - brak).
    edge = kolor obwódki (None - bez obwódki), edge_w = jej grubość w pikselach
    (grubsza obwódka w kolorze akcentu to obwódka fokusu).
    """
    f, b = _rgb(fill), _rgb(backdrop)
    e = _rgb(edge) if edge else None
    x0, y0, x1, y1 = inset[0], inset[1], w - inset[2], h - inset[3]
    out = bytearray(b"P6 %d %d 255\n" % (w, h))
    for y in range(h):
        for x in range(w):
            px, py = x + 0.5, y + 0.5
            col = list(b)
            if shadow:
                sd = _sd_round_rect(px, py - 1.0, x0, y0, x1, y1, r)
                a = shadow * max(0.0, min(1.0, 1.0 - sd / 2.0))
                col = [c * (1 - a) for c in col]
            sd = _sd_round_rect(px, py, x0, y0, x1, y1, r)
            cov = max(0.0, min(1.0, 0.5 - sd))
            inner = f
            if e:
                k = max(0.0, min(1.0, 0.5 - edge_w - sd))
                inner = [ec + (fc - ec) * k for ec, fc in zip(e, f)]
            col = [c + (fc - c) * cov for c, fc in zip(col, inner)]
            out += bytes(max(0, min(255, round(c))) for c in col)
    return bytes(out)


GROW = 48       # o tyle pikseli powiększamy środek obrazków, które ttk rozciąga


def _grow(data, w, h, n, across=True, down=True):
    """Powtarza środkową kolumnę i środkowy wiersz obrazka (n bajtów na piksel).

    ttk wypełnia tło przycisku kafelkami ze środka obrazka. Przy środku 2x2 piksele jeden
    pasek narzędzi to tysiące kafelków i widać, jak się rysuje.
    """
    rows = [data[y * w * n:(y + 1) * w * n] for y in range(h)]
    if across:
        m = w // 2 * n
        rows = [row[:m] + row[m:m + n] * GROW + row[m:] for row in rows]
    if down:
        rows = rows[:h // 2] + [rows[h // 2]] * GROW + rows[h // 2:]
    return b"".join(rows), w + GROW * across, h + GROW * down


def round_rect_image(master, w, h, r, fill, backdrop, **kw):
    """Obrazek tła przycisku: rogi jak w w x h, środek powiększony (patrz _grow)."""
    data = round_rect_ppm(w, h, r, fill, backdrop, **kw)
    data, w, h = _grow(data[-w * h * 3:], w, h, 3)
    return tk.PhotoImage(master=master, data=b"P6 %d %d 255\n" % (w, h) + data, format="ppm")


def _png(w, h, pixel, across=False, down=False):
    """Dane PNG z przezroczystością; pixel(x, y) -> (kolor, krycie 0..1)."""
    pixels = bytearray()
    for y in range(h):
        for x in range(w):
            color, alpha = pixel(x + 0.5, y + 0.5)
            pixels += bytes(_rgb(color)) + bytes((round(255 * max(0.0, min(1.0, alpha))),))
    pixels, w, h = _grow(bytes(pixels), w, h, 4, across, down)
    raw = b"".join(b"\0" + pixels[y * w * 4:(y + 1) * w * 4] for y in range(h))

    def chunk(kind, data):
        return (struct.pack(">I", len(data)) + kind + data
                + struct.pack(">I", zlib.crc32(kind + data)))
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 6, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b""))


def _box(x0, y0, x1, y1, r, fill, edge, strokes=(), ink="#ffffff", pen=1.0,
         ring=None, ring_w=0.0, ring_in=0.0):
    """Funkcja pixel: zaokrąglone pole z obwódką 1 px i ewentualnym rysunkiem (odcinki).

    ring = kolor obwódki fokusu o grubości ring_w, ring_in pikseli od brzegu do środka
    (0 - zamiast zwykłej obwódki; więcej - jasna linia wewnątrz kolorowego przycisku).
    """
    def pixel(x, y):
        sd = _sd_round_rect(x, y, x0, y0, x1, y1, r)
        color = mix(edge, fill, max(0.0, min(1.0, -0.5 - sd)))
        if ring:
            depth = -sd - ring_in            # 0 na zewnętrznym brzegu pierścienia
            cov = min(max(0.0, min(1.0, depth + 0.5)), max(0.0, min(1.0, ring_w + 0.5 - depth)))
            color = mix(color, ring, cov)
        near = min((_sd_segment(x, y, *s) for s in strokes), default=99.0)
        return mix(color, ink, max(0.0, min(1.0, 0.5 + pen - near))), 0.5 - sd
    return pixel


def ring_width(f):
    """Grubość obwódki fokusu (piksele) przy danym powiększeniu ekranu."""
    return max(2.0, round(1.6 * f * 2) / 2)


def _sd_segment(x, y, ax, ay, bx, by):
    """Odległość punktu od odcinka."""
    dx, dy = bx - ax, by - ay
    n = dx * dx + dy * dy
    t = max(0.0, min(1.0, ((x - ax) * dx + (y - ay) * dy) / n)) if n else 0.0
    return math.hypot(x - ax - t * dx, y - ay - t * dy)


# --- zaokrąglone prostokąty na płótnie (Canvas) ------------------------------
def _corners(canvas, r, fill, backdrop, edge=None, edge_w=1):
    root = canvas._root()
    cache = root.__dict__.setdefault("_edytor_corners", {})     # wspólne dla całego programu
    key = (r, fill, backdrop, edge, edge_w)
    imgs = cache.get(key)
    if imgs is None:
        size = 2 * r
        full = round_rect_ppm(size, size, r, fill, backdrop, edge=edge, edge_w=edge_w)
        whole = tk.PhotoImage(master=root, data=full, format="ppm")
        imgs = []
        for cx, cy in ((0, 0), (r, 0), (0, r), (r, r)):
            part = tk.PhotoImage(master=root, width=r, height=r)
            part.tk.call(part, "copy", whole, "-from", cx, cy, cx + r, cy + r, "-to", 0, 0)
            imgs.append(part)
        cache[key] = imgs
    return imgs


def canvas_round_rect(cv, x0, y0, x1, y1, r, fill, backdrop, tags=(), edge=None, edge_w=1):
    """Rysuje na płótnie zaokrąglony prostokąt z wygładzonymi rogami (i obwódką edge
    o grubości edge_w pikseli - grubsza w kolorze akcentu oznacza fokus)."""
    x0, y0, x1, y1, r = int(x0), int(y0), int(x1), int(y1), int(r)
    r = max(1, min(r, (x1 - x0) // 2, (y1 - y0) // 2))
    ew = max(1, int(round(edge_w)))
    tl, tr, bl, br = _corners(cv, r, fill, backdrop, edge, ew)
    ids = [
        cv.create_rectangle(x0 + r, y0, x1 - r, y1, fill=fill, outline="", tags=tags),
        cv.create_rectangle(x0, y0 + r, x1, y1 - r, fill=fill, outline="", tags=tags),
    ]
    if edge:
        ids += [
            cv.create_rectangle(x0 + r, y0, x1 - r, y0 + ew, fill=edge, outline="", tags=tags),
            cv.create_rectangle(x0 + r, y1 - ew, x1 - r, y1, fill=edge, outline="", tags=tags),
            cv.create_rectangle(x0, y0 + r, x0 + ew, y1 - r, fill=edge, outline="", tags=tags),
            cv.create_rectangle(x1 - ew, y0 + r, x1, y1 - r, fill=edge, outline="", tags=tags),
        ]
    ids += [
        cv.create_image(x0, y0, image=tl, anchor="nw", tags=tags),
        cv.create_image(x1 - r, y0, image=tr, anchor="nw", tags=tags),
        cv.create_image(x0, y1 - r, image=bl, anchor="nw", tags=tags),
        cv.create_image(x1 - r, y1 - r, image=br, anchor="nw", tags=tags),
    ]
    return ids


# --- style ttk ---------------------------------------------------------------

def ui_scale(root):
    """Powiększenie ekranu (1.0 = 100%, 1.25 = 125% ...)."""
    try:
        return max(1.0, float(root.tk.call("tk", "scaling")) / (96 / 72))
    except (tk.TclError, ValueError):
        return 1.0


def apply_theme(root):
    """Ustawia kolory i style wybranego motywu. Zwraca powiększenie ekranu.

    Można wołać ponownie po zmianie motywu (init) - przemalowuje wtedy działające okno.
    Motyw jasny używa systemowych pól i przycisków, ciemny ma własne, bo systemowych
    nie da się przekolorować.
    """
    f = ui_scale(root)
    style = ttk.Style(root)
    state = getattr(root, "_edytor_theme", None)
    if state is None:
        state = root._edytor_theme = {"base": style.theme_use(), "done": set(), "imgs": []}
        for cls in ("Tk", "Toplevel"):
            root.bind_class(cls, "<Map>", lambda e: _window_frame(e.widget), add="+")
    name = DARK_THEME if _dark else state["base"]
    if name == DARK_THEME and name not in style.theme_names():
        style.theme_create(name, parent="clam")
    if style.theme_use() != name:
        style.theme_use(name)
    if name not in state["done"]:
        state["done"].add(name)
        _base_styles(root, style, f, state["imgs"])
        if _dark:
            _dark_styles(root, style, f, state["imgs"])
        else:
            _light_accent(root, style, f, state["imgs"])
    # rozwijane listy to zwykłe tk.Listbox - kolory biorą z bazy opcji (w obu motywach,
    # inaczej jasny motyw pokazuje systemową, wklęsłą listę niepasującą do reszty)
    root.option_clear()
    for opt, value in (("background", FIELD_BG), ("foreground", LABEL),
                       ("selectBackground", ACCENT_FILL), ("selectForeground", "#ffffff"),
                       ("highlightThickness", 0), ("borderWidth", 0), ("relief", "flat"),
                       ("activeStyle", "none")):
        root.option_add(f"*TCombobox*Listbox.{opt}", value)
    paint(root, bg="BAR_BG")
    _repaint(root)
    _system_look(root)
    return f


def _system_look(root):
    """Ciemny pasek tytułu okien, menu systemowe i okna wyboru plików."""
    if IS_WIN:
        try:
            import ctypes
            if sys.getwindowsversion().build >= 18362:
                ux = ctypes.WinDLL("uxtheme")
                ux[135](2 if _dark else 3)      # SetPreferredAppMode: ciemny / jasny
                ux[136]()                       # FlushMenuThemes
        except Exception:
            pass
        for w in [root] + [c for c in root.winfo_children() if isinstance(c, tk.Toplevel)]:
            if w.winfo_ismapped():
                _window_frame(w)
    elif IS_MAC:
        try:
            root.tk.call("::tk::unsupported::MacWindowStyle", "appearance", root,
                         "darkaqua" if _dark else "aqua")
        except tk.TclError:
            pass


def _window_frame(win):
    """Systemowa ramka okna (pasek tytułu okienek) w kolorze motywu."""
    try:
        if IS_WIN:
            if win.wm_overrideredirect():
                return
            import ctypes
            value = ctypes.c_int(int(_dark))
            ctypes.WinDLL("dwmapi").DwmSetWindowAttribute(      # DWMWA_USE_IMMERSIVE_DARK_MODE
                ctypes.c_void_p(int(win.wm_frame(), 16)), 20, ctypes.byref(value), 4)
        elif IS_MAC:
            win.tk.call("::tk::unsupported::MacWindowStyle", "appearance", win,
                        "darkaqua" if _dark else "aqua")
    except Exception:
        pass


def _base_styles(root, style, f, imgs):
    """Style wspólne dla obu motywów: paski, płaskie przyciski, segmenty."""
    def img(w, h, r, fill, backdrop, **kw):
        im = round_rect_image(root, w, h, r, fill, backdrop, **kw)
        imgs.append(im)
        return im

    style.configure(".", background=BAR_BG)
    style.configure("TFrame", background=BAR_BG)
    style.configure("TLabel", background=BAR_BG, foreground=LABEL)
    style.configure("TCheckbutton", background=BAR_BG)
    style.configure("Card.TCheckbutton", background=CARD_BG)
    style.configure("TRadiobutton", background=BAR_BG)
    style.configure("TLabelframe", background=BAR_BG)
    style.configure("TLabelframe.Label", background=BAR_BG)
    style.configure("Bar.TFrame", background=BAR_BG)
    style.configure("Doc.TFrame", background=DOC_BG if _dark else BAR_BG)
    style.configure("Bar.TLabel", background=BAR_BG, foreground=LABEL)
    style.configure("Dim.TLabel", background=BAR_BG, foreground=LABEL2)
    style.configure("Status.TLabel", background=BAR_BG, foreground=LABEL2,
                    padding=(round(10 * f), round(3 * f)))

    r = round(6 * f)                 # promień przycisków
    n = 2 * r + 4                    # rozmiar obrazka (rogi + środek do rozciągania)
    sh = max(1, round(1.5 * f))      # miejsce na cień zaznaczonego segmentu
    rw = ring_width(f)               # obwódka fokusu (nawigacja klawiaturą)
    ring = {"edge": ACCENT, "edge_w": rw}
    try:
        # zwykły płaski przycisk paska narzędzi
        style.element_create(
            "Tool.bg", "image", img(n, n, r, BAR_BG, BAR_BG),
            ("disabled", img(n, n, r, BAR_BG, BAR_BG)),
            ("pressed", img(n, n, r, PRESSED, BAR_BG)),
            ("active", "focus", img(n, n, r, HOVER, BAR_BG, **ring)),
            ("active", img(n, n, r, HOVER, BAR_BG)),
            ("focus", img(n, n, r, BAR_BG, BAR_BG, **ring)),
            border=r + 1, padding=0, sticky="nsew", width=n, height=n)
        # przełącznik (np. panel miniatur) - włączony ma odcień akcentu
        style.element_create(
            "Toggle.bg", "image", img(n, n, r, BAR_BG, BAR_BG),
            ("selected", "focus", img(n, n, r, SELECTED, BAR_BG, **ring)),
            ("selected", "active", img(n, n, r, SELECTED_HOVER, BAR_BG)),
            ("selected", img(n, n, r, SELECTED, BAR_BG)),
            ("pressed", img(n, n, r, PRESSED, BAR_BG)),
            ("focus", img(n, n, r, BAR_BG, BAR_BG, **ring)),
            ("active", img(n, n, r, HOVER, BAR_BG)),
            border=r + 1, padding=0, sticky="nsew", width=n, height=n)
        # tor przełącznika segmentowego (tryby pracy)
        rt = round(8 * f)
        nt = 2 * rt + 4
        style.element_create(
            "Seg.track", "image", img(nt, nt, rt, TRACK, BAR_BG),
            border=rt + 1, padding=0, sticky="nsew", width=nt, height=nt)
        # pojedynczy segment: wybrany = jaśniejszy z delikatnym cieniem
        rs = round(6 * f)
        ns = 2 * (rs + sh) + 4
        ins = (0, 0, 0, sh)
        style.element_create(
            "Seg.bg", "image", img(ns, ns, rs, TRACK, TRACK, inset=ins),
            ("selected", "focus", img(ns, ns, rs, SEGMENT, TRACK, inset=ins, shadow=0.16, **ring)),
            ("selected", img(ns, ns, rs, SEGMENT, TRACK, inset=ins, shadow=0.16)),
            ("pressed", img(ns, ns, rs, PRESSED, TRACK, inset=ins)),
            ("focus", img(ns, ns, rs, TRACK, TRACK, inset=ins, **ring)),
            ("active", img(ns, ns, rs, TRACK_HOVER, TRACK, inset=ins)),
            border=rs + sh + 1, padding=0, sticky="nsew", width=ns, height=ns)
    except tk.TclError:
        pass                      # elementy już są (np. drugi raz w tym samym Tk)

    def layout(name, bg):
        style.layout(name, [(bg, {"sticky": "nsew", "children": [
            ("Tool.padding", {"sticky": "nsew", "children": [
                ("Tool.label", {"sticky": "nsew"})]})]})])

    pad = (round(8 * f), round(4 * f))
    layout("Tool.TButton", "Tool.bg")
    style.configure("Tool.TButton", padding=pad, anchor="center", width=0,
                    background=BAR_BG, foreground=LABEL)
    style.map("Tool.TButton", foreground=[("disabled", LABEL3)])
    # przycisk-odnośnik: płaski jak Tool, ale z niebieskim napisem – widać, że to akcja
    layout("Link.TButton", "Tool.bg")
    style.configure("Link.TButton", padding=pad, anchor="center", width=0,
                    background=BAR_BG, foreground=ACCENT_TEXT)
    style.map("Link.TButton", foreground=[("disabled", LABEL3)])

    layout("Toggle.Toolbutton", "Toggle.bg")
    style.configure("Toggle.Toolbutton", padding=pad, anchor="center",
                    background=BAR_BG, foreground=LABEL)
    style.map("Toggle.Toolbutton", foreground=[("disabled", LABEL3),
                                               ("selected", ACCENT_TEXT)])

    style.layout("Seg.TFrame", [("Seg.track", {"sticky": "nsew"})])
    style.configure("Seg.TFrame", background=TRACK)
    seg_pad = (round(9 * f), round(3 * f), round(9 * f), round(3 * f) + sh)
    layout("Seg.Toolbutton", "Seg.bg")
    style.configure("Seg.Toolbutton", padding=seg_pad, anchor="center",
                    background=TRACK, foreground=LABEL)
    style.map("Seg.Toolbutton", foreground=[("disabled", LABEL3),
                                            ("selected", ACCENT_TEXT)])
    layout("Seg.TButton", "Seg.bg")
    style.configure("Seg.TButton", padding=(round(5 * f),) + seg_pad[1:], anchor="center", width=0,
                    background=TRACK, foreground=LABEL)

    # nazwy menu we własnym pasku tytułu
    layout("Menu.TButton", "Tool.bg")
    style.configure("Menu.TButton", padding=(round(9 * f), round(4 * f)), anchor="center",
                    width=0, background=BAR_BG, foreground=LABEL)
    style.map("Menu.TButton", foreground=[("background", LABEL2)])


def _dark_styles(root, style, f, imgs):
    """Pola, przyciski, kratki i suwaki ciemnego motywu."""
    style.configure(".", foreground=LABEL, font="TkDefaultFont", troughcolor=FIELD_BG,
                    selectbackground=ACCENT_FILL, selectforeground="#ffffff",
                    insertcolor=LABEL, focuscolor=ACCENT, bordercolor=SEPARATOR,
                    lightcolor=BAR_BG, darkcolor=BAR_BG)
    style.map(".", foreground=[("disabled", LABEL3)], background=[])
    _controls(root, style, f, imgs)
    button = _button_maker(root, style, f, imgs)
    button("Accent.TButton", ACCENT_FILL, ACCENT_FILL, mix(ACCENT_FILL, "#000000", 0.1),
           mix(ACCENT_FILL, "#000000", 0.22), "#ffffff", accent=True)
    style.configure("Accent.TButton", padding=(round(16 * f), round(5 * f)))
    _dark_marks(root, style, f, imgs)


def _controls(root, style, f, imgs):
    """Zaokrąglone pola, listy rozwijane i zwykłe przyciski (oba motywy)."""
    def png(w, h, pixel, **grow):
        im = tk.PhotoImage(master=root, data=_png(w, h, pixel, **grow), format="png")
        imgs.append(im)
        return im

    s = lambda v: max(1, round(v * f))      # noqa: E731

    # --- pola: tło z obwódką, niebieską gdy pole jest aktywne
    r, n = s(5), 2 * s(5) + 6

    def field(fill, edge, **kw):
        return png(n, n, _box(0, 0, n, n, r, fill, edge, **kw), across=True, down=True)
    edge = mix(SEPARATOR, LABEL, 0.18)
    style.element_create("Dark.field", "image", field(FIELD_BG, edge),
                         ("disabled", field(mix(FIELD_BG, BAR_BG, 0.6), SEPARATOR)),
                         ("focus", field(FIELD_BG, ACCENT, ring=ACCENT, ring_w=ring_width(f))),
                         border=r + 2, padding=s(3), sticky="nsew", width=n, height=n)

    def arrow(w, h, *pts):
        strokes = [pts[i] + pts[i + 1] for i in range(len(pts) - 1)]
        return png(w, h, lambda x, y: (LABEL2, 0.5 + 0.6 * f - min(
            _sd_segment(x, y, *q) for q in strokes)))
    w, h, d = s(18), s(16), 3.2 * f
    cx, cy = w / 2, h / 2
    style.element_create("Dark.Combobox.downarrow", "image", arrow(
        w, h, (cx - d, cy - d / 2), (cx, cy + d / 2), (cx + d, cy - d / 2)), sticky="")
    h, d = s(9), 2.6 * f
    cy = h / 2
    style.element_create("Dark.Spinbox.uparrow", "image", arrow(
        w, h, (cx - d, cy + d / 2), (cx, cy - d / 2), (cx + d, cy + d / 2)), sticky="")
    style.element_create("Dark.Spinbox.downarrow", "image", arrow(
        w, h, (cx - d, cy - d / 2), (cx, cy + d / 2), (cx + d, cy - d / 2)), sticky="")
    text = ("Entry.padding", {"expand": "1", "sticky": "nswe", "children": [
        ("Entry.textarea", {"sticky": "nswe"})]})
    style.layout("TEntry", [("Dark.field", {"sticky": "nswe", "children": [text]})])
    style.layout("TCombobox", [("Dark.field", {"sticky": "nswe", "children": [
        ("Dark.Combobox.downarrow", {"side": "right", "sticky": "ns"}), text]})])
    style.layout("TSpinbox", [("Dark.field", {"sticky": "nswe", "children": [
        ("null", {"side": "right", "sticky": "", "children": [
            ("Dark.Spinbox.uparrow", {"side": "top", "sticky": "e"}),
            ("Dark.Spinbox.downarrow", {"side": "bottom", "sticky": "e"})]}), text]})])
    for name in ("TEntry", "TCombobox", "TSpinbox"):
        style.configure(name, foreground=LABEL, insertcolor=LABEL, background=BAR_BG,
                        padding=(s(2), 0), selectbackground=ACCENT_FILL,
                        selectforeground="#ffffff")
        style.map(name, foreground=[("disabled", LABEL3)], background=[])
    style.map("TCombobox", selectbackground=[("readonly", FIELD_BG)],
              selectforeground=[("readonly", LABEL)], foreground=[("disabled", LABEL3)])
    style.configure("ComboboxPopdownFrame", background=SEPARATOR, borderwidth=1, relief="flat")

    # --- zwykłe przyciski: w ciemnym szare, w jasnym białe z cienką obwódką
    button = _button_maker(root, style, f, imgs)
    if _dark:
        button("TButton", PRESSED, mix(PRESSED, LABEL, 0.12), mix(PRESSED, LABEL, 0.09),
               HOVER, LABEL)
    else:
        button("TButton", "#ffffff", mix(SEPARATOR, LABEL, 0.12), "#f5f5f7", PRESSED, LABEL)


def _button_maker(root, style, f, imgs):
    s = lambda v: max(1, round(v * f))      # noqa: E731
    rw = ring_width(f)

    def button(name, fill, edge, hover, pressed, text_color, accent=False):
        """accent=True: wypełniony kolorem przycisk główny – fokus to jasna linia w środku."""
        r, n = s(6), 2 * s(6) + 6

        def face(fill, edge, focus=False):
            if not focus:
                ring = {}
            elif accent:
                ring = {"ring": mix(fill, "#ffffff", 0.85), "ring_w": max(1.0, rw - 0.5),
                        "ring_in": max(1.5, rw - 0.5)}
            else:
                ring = {"ring": ACCENT, "ring_w": rw}
            im = tk.PhotoImage(master=root, format="png", data=_png(
                n, n, _box(0, 0, n, n, r, fill, edge, **ring), across=True, down=True))
            imgs.append(im)
            return im
        style.element_create(
            f"{name}.bg", "image", face(fill, edge),
            ("disabled", face(BAR_BG, SEPARATOR)), ("pressed", face(pressed, edge)),
            ("active", "focus", face(hover, edge, True)), ("active", face(hover, edge)),
            ("focus", face(fill, edge, True)),
            border=r + 2, padding=0, sticky="nsew", width=n, height=n)
        style.layout(name, [(f"{name}.bg", {"sticky": "nswe", "children": [
            ("Button.padding", {"sticky": "nswe", "children": [
                ("Button.label", {"sticky": "nswe"})]})]})])
        style.configure(name, padding=(s(12), s(5)), anchor="center", width=-9,
                        background=BAR_BG, foreground=text_color)
        style.map(name, foreground=[("disabled", LABEL3)], background=[])
    return button


def _dark_marks(root, style, f, imgs):
    """Kratki, kółka wyboru i suwaki ciemnego motywu."""
    def png(w, h, pixel, **grow):
        im = tk.PhotoImage(master=root, data=_png(w, h, pixel, **grow), format="png")
        imgs.append(im)
        return im

    s = lambda v: max(1, round(v * f))      # noqa: E731

    # --- kratki i kółka wyboru (z odstępem od napisu)
    q, gap = s(16), s(6)
    tick = [(q * .27, q * .52, q * .44, q * .69), (q * .44, q * .69, q * .75, q * .33)]
    dot = [(q / 2, q / 2, q / 2, q / 2)]
    for cls, radius, strokes, pen in (("Checkbutton", s(4), tick, 0.55 * f),
                                      ("Radiobutton", q / 2, dot, 2.6 * f)):
        def mark(fill, edge, on=False, ink="#ffffff", radius=radius, strokes=strokes, pen=pen):
            return png(q + gap, q, _box(0, 0, q, q, radius, fill, edge,
                                        strokes if on else (), ink, pen))
        off = mix(SEPARATOR, LABEL, 0.35)
        style.element_create(
            f"Dark.{cls}.indicator", "image", mark(FIELD_BG, off),
            ("disabled", "selected", mark(LABEL3, LABEL3, True, BAR_BG)),
            ("disabled", mark(BAR_BG, SEPARATOR)),
            ("selected", "focus", mark(ACCENT_FILL, LABEL, True)),
            ("selected", mark(ACCENT_FILL, ACCENT_FILL, True)),
            ("focus", mark(FIELD_BG, ACCENT_TEXT)), ("active", mark(HOVER, LABEL2)), sticky="")
        style.layout(f"T{cls}", [(f"{cls}.padding", {"sticky": "nswe", "children": [
            (f"Dark.{cls}.indicator", {"side": "left", "sticky": ""}),
            (f"{cls}.label", {"side": "left", "sticky": "nswe"})]})])
        style.configure(f"T{cls}", foreground=LABEL, padding=(0, s(2)))
        style.map(f"T{cls}", foreground=[("disabled", LABEL3)], background=[])

    # --- suwaki: cienki, zaokrąglony, bez strzałek
    thick, long, r = s(13), s(32), 3.2 * f
    for side, vertical in (("Vertical", True), ("Horizontal", False)):
        w, h = (thick, long) if vertical else (long, thick)
        x0, y0 = (thick / 2 - r, s(2)) if vertical else (s(2), thick / 2 - r)

        def thumb(color, w=w, h=h, x0=x0, y0=y0, vertical=vertical):
            return png(w, h, _box(x0, y0, w - x0, h - y0, r, color, color),
                       across=not vertical, down=vertical)
        empty = png(w, h, lambda x, y: (LABEL, 0))      # nie ma czego przewijać
        end = s(2) + math.ceil(r) + 1
        style.element_create(
            f"Dark.{side}.Scrollbar.thumb", "image", thumb(mix(SEPARATOR, LABEL, 0.22)),
            ("disabled", empty), ("pressed", thumb(LABEL2)), ("active", thumb(mix(SEPARATOR, LABEL, 0.42))),
            border=(0, end) if vertical else (end, 0), sticky="nswe", width=w, height=h)
        for name, color in (("", DOC_BG), ("Side.", SIDEBAR_BG), ("Card.", CARD_BG)):
            size = thick + GROW
            trough = tk.PhotoImage(master=root, width=size, height=size)
            trough.put(color, to=(0, 0, size, size))
            imgs.append(trough)
            style.element_create(f"{name}{side}.Scrollbar.trough", "image", trough,
                                 border=1, sticky="nswe", width=thick, height=thick)
            style.layout(f"{name}{side}.TScrollbar", [(f"{name}{side}.Scrollbar.trough", {
                "sticky": "nswe", "children": [(f"Dark.{side}.Scrollbar.thumb", {
                    "expand": "1", "sticky": "nswe"})]})])
            style.configure(f"{name}{side}.TScrollbar", background=color)


def _light_accent(root, style, f, imgs):
    """Główny przycisk (niebieski) w motywie jasnym – systemowy jest szary."""
    def png(w, h, pixel, **grow):
        im = tk.PhotoImage(master=root, data=_png(w, h, pixel, **grow), format="png")
        imgs.append(im)
        return im
    s = lambda v: max(1, round(v * f))      # noqa: E731
    r, n = s(6), 2 * s(6) + 6

    rw = ring_width(f)

    def face(fill, edge=None, focus=False):
        ring = ({"ring": mix(fill, "#ffffff", 0.85), "ring_w": max(1.0, rw - 0.5),
                 "ring_in": max(1.5, rw - 0.5)} if focus else {})
        return png(n, n, _box(0, 0, n, n, r, fill, edge or fill, **ring), across=True, down=True)
    hover = mix(ACCENT_FILL, "#000000", 0.08)
    try:
        # wyłączony: szary jak zwykły wyłączony przycisk (biały napis na bladym niebieskim
        # był prawie nieczytelny – kontrast 2:1)
        style.element_create(
            "LAccent.bg", "image", face(ACCENT_FILL),
            ("disabled", face(BAR_BG, SEPARATOR)),
            ("pressed", face(mix(ACCENT_FILL, "#000000", 0.2))),
            ("active", "focus", face(hover, focus=True)),
            ("active", face(hover)),
            ("focus", face(ACCENT_FILL, focus=True)),
            border=r + 2, padding=0, sticky="nsew", width=n, height=n)
    except tk.TclError:
        pass
    style.layout("Accent.TButton", [("LAccent.bg", {"sticky": "nswe", "children": [
        ("Button.padding", {"sticky": "nswe", "children": [
            ("Button.label", {"sticky": "nswe"})]})]})])
    style.configure("Accent.TButton", padding=(s(16), s(5)), anchor="center",
                    background=BAR_BG, foreground="#ffffff")
    style.map("Accent.TButton", foreground=[("disabled", LABEL3)], background=[])
    try:
        _controls(root, style, f, imgs)
    except tk.TclError:
        pass


def hairline(parent, vertical=False, color="SEPARATOR"):
    """Cienka linia oddzielająca (1 px)."""
    return paint(tk.Frame(parent, width=1 if vertical else 0, height=0 if vertical else 1,
                          highlightthickness=0, bd=0), bg=color)


def status_icon(master, kind, d, gap=0):
    """Ikonka stanu pliku na liście: kółko o średnicy d (+ przezroczysty odstęp gap z prawej).

    kind: "wait" (szary pierścień), "work" (niebieski pierścień z kropką), "ok" (zielone
    z ptaszkiem), "err" (czerwone z wykrzyknikiem), "skip" (szare z kreską).
    Kolor niesie znaczenie, ale nie tylko on - każda ikonka ma też inny kształt.
    """
    c, rad = d / 2, d / 2 - 0.5

    def disc(x, y, radius):
        return max(0.0, min(1.0, radius - math.hypot(x - c, y - c) + 0.5))

    def ring(color, width):
        return lambda x, y: (color, disc(x, y, rad) - disc(x, y, rad - width))

    pen = max(0.9, d * 0.065)
    glyphs = {
        "ok": (GREEN, [(d * .29, d * .52, d * .44, d * .67), (d * .44, d * .67, d * .72, d * .35)]),
        "err": (RED, [(c, d * .27, c, d * .55), (c, d * .74, c, d * .74)]),
        "skip": (mix(LABEL3, LABEL2, 0.3), [(d * .3, c, d * .7, c)]),
    }
    if kind == "wait":
        inner = ring(mix(SEPARATOR, LABEL, 0.3), max(1.2, d * 0.09))
    elif kind == "work":
        outer = ring(ACCENT, max(1.4, d * 0.11))

        def inner(x, y):
            return ACCENT, max(outer(x, y)[1], disc(x, y, d * 0.2))
    else:
        fill, strokes = glyphs.get(kind, glyphs["skip"])

        def inner(x, y):
            near = min(_sd_segment(x, y, *s) for s in strokes)
            return mix(fill, "#ffffff", max(0.0, min(1.0, 0.5 + pen - near))), disc(x, y, rad)

    def pixel(x, y):
        return inner(x, y) if x < d else ("#000000", 0.0)
    return tk.PhotoImage(master=master, data=_png(d + gap, d, pixel), format="png")
