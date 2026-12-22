"""Okno programu (tkinter).

Wygląd lekko inspirowany wytycznymi Apple (Human Interface Guidelines) i wspólny
z Edytorem PDF: spokojne tło, jedna karta z listą plików (albo dużym polem
„Przeciągnij tu PDF-y”), proste ustawienia na wierzchu, reszta pod
„Ustawieniami”. Jasny i ciemny motyw (domyślnie jak w systemie), polski
i angielski interfejs.

Tłumaczenie działa w osobnym wątku; okno odbiera postęp przez kolejkę,
więc nic się nie zawiesza.
"""
import datetime
import os
import queue
import subprocess
import sys
import threading
import time
import tkinter as tk
import tkinter.font as tkfont
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from . import APP_NAME, APP_VERSION, files, i18n, settings
from . import theme as W
from .cache import TranslationCache
from .i18n import t, tr
from .pdf_engine import PdfTranslator, source_of
from .preview import PreviewWindow
from .translators import (ENGINES, LANGS, ServiceDown, TranslationFailed, TranslatorError,
                          cache_engine_id, make_translator)

try:                                   # przeciąganie plików (opcjonalne)
    from tkinterdnd2 import DND_FILES, TkinterDnD
    _BaseTk = TkinterDnD.Tk
except Exception:                      # pragma: no cover
    DND_FILES = None
    _BaseTk = tk.Tk

IS_MAC = sys.platform == "darwin"
MOD = "Command" if IS_MAC else "Control"
ENGINE_KEYS = list(ENGINES)
SRC_CODES = list(LANGS)
TGT_CODES = [c for c in LANGS if c != "auto"]
RESULTS = ("translated", "bilingual", "both")
KEYED = ("deepl", "claude", "openai")


def resource_path(rel):
    base = getattr(sys, "_MEIPASS", Path(__file__).resolve().parent.parent)
    return Path(base) / rel


def keep_awake(on):
    """Nie usypiaj komputera w trakcie długiego tłumaczenia."""
    if os.name == "nt":
        try:
            import ctypes
            ES_CONTINUOUS, ES_SYSTEM_REQUIRED = 0x80000000, 0x00000001
            ctypes.windll.kernel32.SetThreadExecutionState(
                ES_CONTINUOUS | (ES_SYSTEM_REQUIRED if on else 0))
        except Exception:
            pass
    elif IS_MAC:
        global _caffeinate
        try:
            if on and _caffeinate is None:
                _caffeinate = subprocess.Popen(["caffeinate", "-i", "-w", str(os.getpid())])
            elif not on and _caffeinate is not None:
                _caffeinate.terminate()
                _caffeinate = None
        except Exception:
            _caffeinate = None


_caffeinate = None


def open_path(p):
    p = Path(p)
    if not p.exists():
        return
    if os.name == "nt":
        os.startfile(str(p))
    elif IS_MAC:
        subprocess.Popen(["open", str(p)])
    else:
        subprocess.Popen(["xdg-open", str(p)])


def output_suffix(cfg):
    return files.expand_suffix(cfg.get("suffix"), cfg.get("target_lang"))


def short_dir(path):
    """Folder do pokazania na liście: katalog domowy jako ~ (resztę skraca sama lista,
    wielokropkiem w środku - zależnie od szerokości kolumny)."""
    s = str(path)
    home = str(Path.home())
    if s.lower().startswith(home.lower()) and s[len(home):len(home) + 1] in ("", "\\", "/"):
        s = "~" + s[len(home):]
    return s


def shortcut(key, shift=False):
    """Opis skrótu do podpowiedzi: Ctrl+Shift+O na Windows, ⇧⌘O na Macu."""
    if IS_MAC:
        return ("⇧" if shift else "") + "⌘" + {"Enter": "↩"}.get(key, key)
    return "Ctrl+" + ("Shift+" if shift else "") + key


def elide(widget, font, text, width, where="middle"):
    """Skraca napis wielokropkiem tak, by miał najwyżej `width` pikseli.

    where="middle" zostawia początek i koniec (nazwy plików, ścieżki), "end" - początek.
    """
    text = str(text)

    def fits(s):
        return int(widget.tk.call("font", "measure", font, s)) <= width
    if width <= 0 or fits(text):
        return text

    def cut(n):
        if where == "end":
            return text[:n].rstrip() + "…"
        head = (n + 1) // 2
        return text[:head].rstrip() + "…" + text[len(text) - (n - head):].lstrip()
    lo, hi = 0, len(text) - 1
    while lo < hi:
        mid = (lo + hi + 1) // 2
        if fits(cut(mid)):
            lo = mid
        else:
            hi = mid - 1
    return cut(lo)


def work_area(win, x=None, y=None):
    """Obszar roboczy monitora (bez paska zadań) w punkcie x, y - domyślnie tam, gdzie
    jest mysz: (lewo, góra, prawo, dół)."""
    if x is None:
        x, y = win.winfo_pointerxy()
    if os.name == "nt":
        try:
            import ctypes
            from ctypes import wintypes

            class MONITORINFO(ctypes.Structure):
                _fields_ = [("cbSize", wintypes.DWORD), ("rcMonitor", wintypes.RECT),
                            ("rcWork", wintypes.RECT), ("dwFlags", wintypes.DWORD)]
            user32 = ctypes.WinDLL("user32")          # własna kopia - własne argtypes
            user32.MonitorFromPoint.restype = ctypes.c_void_p
            user32.MonitorFromPoint.argtypes = (wintypes.POINT, wintypes.DWORD)
            user32.GetMonitorInfoW.argtypes = (ctypes.c_void_p, ctypes.POINTER(MONITORINFO))
            info = MONITORINFO()
            info.cbSize = ctypes.sizeof(info)
            mon = user32.MonitorFromPoint(wintypes.POINT(int(x), int(y)), 2)   # najbliższy
            if mon and user32.GetMonitorInfoW(mon, ctypes.byref(info)):
                r = info.rcWork
                return r.left, r.top, r.right, r.bottom
        except Exception:
            pass
    return 0, 0, win.winfo_screenwidth(), win.winfo_screenheight()


class Tooltip:
    """Podpowiedź po chwili bezruchu myszy nad elementem: skrót klawiszowy, pełna
    nazwa pliku itp. text to napis albo funkcja (x, y) -> napis | None."""

    def __init__(self, widget, text, delay=500):
        self.widget, self.text, self.delay = widget, text, delay
        self.tip = self.job = self.shown = None
        self.xy = (0, 0)
        for seq, fn in (("<Enter>", self._motion), ("<Motion>", self._motion),
                        ("<Leave>", self.hide), ("<ButtonPress>", self.hide),
                        ("<MouseWheel>", self.hide), ("<KeyPress>", self.hide),
                        ("<Destroy>", self.hide)):
            widget.bind(seq, fn, add="+")

    def _text(self):
        text = self.text(*self.xy) if callable(self.text) else self.text
        return text or None

    def _motion(self, e):
        self.xy = (e.x, e.y)
        if self.tip is not None:
            if self._text() == self.shown:
                return
            self.hide()
        if self.job:
            self.widget.after_cancel(self.job)
        self.job = self.widget.after(self.delay, self.show)

    def show(self):
        self.job = None
        w = self.widget
        text = self._text()
        if not text or not w.winfo_viewable():
            return
        f = W.ui_scale(w)
        tip = tk.Toplevel(w)
        tip.wm_overrideredirect(True)
        W.paint(tip, bg="SEPARATOR")
        W.paint(tk.Label(tip, text=text, justify="left", bd=0, font="TkDefaultFont",
                         padx=round(8 * f), pady=round(4 * f), wraplength=round(380 * f)),
                bg="CARD_BG", fg="LABEL").pack(padx=1, pady=1)
        tip.update_idletasks()
        x, y = w.winfo_pointerxy()
        left, top, right, bottom = work_area(w, x, y)
        tw, th = tip.winfo_reqwidth(), tip.winfo_reqheight()
        px = max(left, min(x - round(8 * f), right - tw))
        py = y + round(20 * f)
        if py + th > bottom:
            py = y - round(8 * f) - th
        tip.wm_geometry(f"+{px}+{max(top, py)}")
        self.tip, self.shown = tip, text

    def hide(self, _e=None):
        if self.job:
            try:
                self.widget.after_cancel(self.job)
            except tk.TclError:
                pass
            self.job = None
        if self.tip is not None:
            try:
                self.tip.destroy()
            except tk.TclError:
                pass
            self.tip = self.shown = None


def seg_keys(buttons, select=True):
    """Strzałki ←/→ przechodzą między segmentami przełącznika (select: i od razu wybierają)."""
    def move(e, step):
        live = [b for b in buttons if not b.instate(["disabled"])]
        if e.widget in live:
            b = live[(live.index(e.widget) + step) % len(live)]
            b.focus_set()
            if select:
                b.invoke()
        return "break"
    for b in buttons:
        b.bind("<Left>", lambda e: move(e, -1))
        b.bind("<Right>", lambda e: move(e, 1))


# ------------------------------------------------------------------ elementy
class RoundCard(tk.Canvas):
    """Karta z zaokrąglonymi rogami i cienką obwódką; treść w `self.inner`."""

    def __init__(self, master, radius=12, fill="CARD_BG", pad=None, **kw):
        super().__init__(master, highlightthickness=0, bd=0, **kw)
        self.r, self.fill_name = radius, fill
        self.pad = pad if pad is not None else max(2, radius // 2)
        W.paint(self, bg="BAR_BG")
        self.inner = W.paint(tk.Frame(self, bd=0, highlightthickness=0), bg=fill)
        self._win = self.create_window(0, 0, window=self.inner, anchor="nw")
        self.bind("<Configure>", self.redraw)

    def redraw(self, _e=None):
        w, h = self.winfo_width(), self.winfo_height()
        if w < 4 or h < 4:
            return
        self.delete("bg")
        fill = getattr(W, self.fill_name)
        W.canvas_round_rect(self, 0, 0, w, h, self.r, fill, W.BAR_BG, tags=("bg",),
                            edge=W.SEPARATOR)
        self.tag_lower("bg")
        self.coords(self._win, self.pad, self.pad)
        self.itemconfigure(self._win, width=max(1, w - 2 * self.pad), height=max(1, h - 2 * self.pad))


class ProgressLine(tk.Canvas):
    """Cienki pasek postępu w kolorze akcentu (systemowy na Windows jest zielony)."""

    def __init__(self, master, f, **kw):
        self.h = max(4, round(5 * f))
        super().__init__(master, height=self.h, highlightthickness=0, bd=0, **kw)
        W.paint(self, bg="BAR_BG")
        self.frac = 0.0
        self.bind("<Configure>", lambda e: self.redraw())

    def set(self, frac):
        self.frac = max(0.0, min(1.0, frac))
        self.redraw()

    def redraw(self):
        self.delete("all")
        w, h, r = self.winfo_width(), self.h, self.h // 2
        if w < 4:
            return
        W.canvas_round_rect(self, 0, 0, w, h, r, W.TRACK, W.BAR_BG)
        fw = round(w * self.frac)
        if fw >= h:
            W.canvas_round_rect(self, 0, 0, fw, h, r, W.ACCENT, W.TRACK if fw < w else W.BAR_BG)


def drop_icon(master, f):
    """Ikona pola upuszczania: zaokrąglony kwadrat w odcieniu akcentu ze strzałką."""
    s = round(56 * f)
    cv = W.paint(tk.Canvas(master, width=s, height=s, highlightthickness=0, bd=0), bg="CARD_BG")
    W.canvas_round_rect(cv, 0, 0, s, s, round(14 * f), W.SELECTED, W.CARD_BG)
    m, lw = s / 2, max(2, round(2.4 * f))
    cv.create_line(m, s * 0.27, m, s * 0.66, fill=W.ACCENT, width=lw, capstyle="round")
    cv.create_line(m - s * 0.15, s * 0.52, m, s * 0.67, m + s * 0.15, s * 0.52,
                   fill=W.ACCENT, width=lw, capstyle="round", joinstyle="round")
    cv.create_line(s * 0.3, s * 0.78, s * 0.7, s * 0.78, fill=W.ACCENT, width=lw, capstyle="round")
    return cv


# ------------------------------------------------------------------ okno
class App(_BaseTk):
    def __init__(self):
        super().__init__()
        self.cfg = settings.load()
        i18n.set_lang(self.cfg.get("ui_lang", "auto"))
        W.init(self.cfg.get("theme", "auto"))
        self.withdraw()
        self.title(APP_NAME)
        try:
            self.iconbitmap(str(resource_path("assets/icon.ico")))
        except Exception:
            pass
        self.q = queue.Queue()
        self.stop_event = threading.Event()
        self.worker = None
        self.items = {}                # iid -> {"path", "root", "status", "tag", "id"}
        self.order = []                # kolejność iid
        self._next_id = 0
        self.log_file = settings.data_dir() / "log.txt"
        self.running = False
        self.settings_win = None
        self.preview_win = None

        self._build()
        f = self.f
        self.geometry(f"{round(780 * f)}x{round(700 * f)}")
        self.minsize(round(640 * f), round(600 * f))
        self.deiconify()
        self.protocol("WM_DELETE_WINDOW", self._on_close)
        self.bind_all(f"<{MOD}-o>", lambda e: self.add_files())
        self.bind_all(f"<{MOD}-comma>", lambda e: self.open_settings())
        self.after(100, self._poll)

    # ------------------------------------------------------------ czcionki i style
    def _fonts(self):
        fams = set(tkfont.families(self))
        default = tkfont.nametofont("TkDefaultFont")
        if os.name == "nt":
            base = "Segoe UI Variable Text" if "Segoe UI Variable Text" in fams else "Segoe UI"
            for name in ("TkDefaultFont", "TkTextFont", "TkMenuFont", "TkHeadingFont"):
                try:
                    tkfont.nametofont(name).configure(family=base, size=10)
                except tk.TclError:
                    pass
            semi = "Segoe UI Semibold" if "Segoe UI Semibold" in fams else base
            self.f_title = tkfont.Font(self, family=semi, size=17)
            self.f_head = tkfont.Font(self, family=semi, size=12)
            self.f_bold = tkfont.Font(self, family=semi, size=10)
        else:
            fam = default.actual("family")
            size = default.actual("size") or 13
            self.f_title = tkfont.Font(self, family=fam, size=round(size * 1.6), weight="bold")
            self.f_head = tkfont.Font(self, family=fam, size=round(size * 1.15), weight="bold")
            self.f_bold = tkfont.Font(self, family=fam, size=size, weight="bold")
        self.f_small = tkfont.Font(self, font=default)
        self.f_small.configure(size=max(8, int(default.actual("size")) - 1))

    def _styles(self):
        f, st = self.f, ttk.Style(self)
        st.configure("Title.TLabel", font=self.f_title, background=W.BAR_BG, foreground=W.LABEL)
        st.configure("Head.TLabel", font=self.f_head, background=W.BAR_BG, foreground=W.LABEL)
        st.configure("Sub.TLabel", background=W.BAR_BG, foreground=W.LABEL2)
        st.configure("Small.TLabel", font=self.f_small, background=W.BAR_BG, foreground=W.LABEL2)
        st.configure("Form.TLabel", background=W.BAR_BG, foreground=W.LABEL2)
        st.configure("Card.TFrame", background=W.CARD_BG)
        st.configure("Card.TLabel", background=W.CARD_BG, foreground=W.LABEL)
        st.configure("CardHead.TLabel", background=W.CARD_BG, foreground=W.LABEL, font=self.f_head)
        st.configure("CardSub.TLabel", background=W.CARD_BG, foreground=W.LABEL2)
        st.configure("Accent.TButton", font=self.f_bold)
        # lista plików bez ramek, w kolorach karty
        st.layout("Card.Treeview", [("Treeview.treearea", {"sticky": "nswe"})])
        st.configure("Card.Treeview", background=W.CARD_BG, fieldbackground=W.CARD_BG,
                     foreground=W.LABEL, borderwidth=0, relief="flat",
                     rowheight=round(28 * f))
        st.map("Card.Treeview", background=[("selected", W.SELECTED)],
               foreground=[("selected", W.LABEL)])
        # nagłówki kolumn: płaskie, z cienką linią pod spodem (systemowe mają ramki)
        el = "CardHead.bg"            # elementy są osobne dla każdego motywu
        if el not in st.element_names():
            im = tk.PhotoImage(master=self, width=6, height=6)
            im.put(W.CARD_BG, to=(0, 0, 6, 5))
            im.put(W.SEPARATOR, to=(0, 5, 6, 6))
            self.__dict__.setdefault("_keep_imgs", []).append(im)
            st.element_create(el, "image", im, border=(2, 2, 2, 2), sticky="nswe")
        st.layout("Card.Treeview.Heading", [(el, {"sticky": "nswe", "children": [
            ("Treeheading.padding", {"sticky": "nswe", "children": [
                ("Treeheading.label", {"sticky": "nswe"})]})]})])
        st.configure("Card.Treeview.Heading", background=W.CARD_BG, foreground=W.LABEL2,
                     relief="flat", borderwidth=0, font=self.f_small, padding=(round(6 * f), round(4 * f)))
        st.map("Card.Treeview.Heading", background=[("active", W.CARD_BG)],
               foreground=[("active", W.LABEL)])

    # ------------------------------------------------------------ budowa
    def _build(self):
        self.f = f = W.apply_theme(self)
        self._fonts()
        self._styles()
        p = round(22 * f)
        s = lambda v: round(v * f)        # noqa: E731

        body = ttk.Frame(self, padding=(p, s(18), p, s(14)))
        body.pack(fill="both", expand=True)
        self.body = body

        # --- nagłówek
        head = ttk.Frame(body)
        head.pack(fill="x")
        ttk.Label(head, text=APP_NAME, style="Title.TLabel").pack(side="left", anchor="w")
        set_btn = ttk.Button(head, text="⚙  " + t("settings"), style="Tool.TButton",
                             command=self.open_settings)
        set_btn.pack(side="right")
        Tooltip(set_btn, f"{t('settings')} ({shortcut(',')})")
        ttk.Label(body, text=t("subtitle"), style="Sub.TLabel").pack(anchor="w", pady=(0, s(12)))

        # --- karta z listą plików / polem upuszczania
        self.card = RoundCard(body, radius=s(12), pad=s(6))
        inner = self.card.inner

        self.empty = W.paint(tk.Frame(inner, bd=0, highlightthickness=0), bg="CARD_BG")
        box = W.paint(tk.Frame(self.empty, bd=0, highlightthickness=0), bg="CARD_BG")
        box.place(relx=0.5, rely=0.47, anchor="center")
        drop_icon(box, f).pack(pady=(0, s(12)))
        ttk.Label(box, text=t("drop_title"), style="CardHead.TLabel").pack()
        ttk.Label(box, text=t("drop_sub"), style="CardSub.TLabel").pack(pady=(s(2), s(14)))
        btns = ttk.Frame(box, style="Card.TFrame")
        btns.pack()
        cf_btn = ttk.Button(btns, text=t("choose_files"), command=self.add_files)
        cf_btn.pack(side="left", padx=s(4))
        Tooltip(cf_btn, shortcut("O"))
        ttk.Button(btns, text=t("choose_folder"), command=self.add_folder).pack(side="left", padx=s(4))

        self.listf = W.paint(tk.Frame(inner, bd=0, highlightthickness=0), bg="CARD_BG")
        self.tv = ttk.Treeview(self.listf, columns=("name", "folder", "status"), show="headings",
                               selectmode="extended", style="Card.Treeview")
        for col, w_, key in (("name", 250, "col_file"), ("folder", 250, "col_folder"),
                             ("status", 170, "col_status")):
            self.tv.heading(col, text=t(key), anchor="w")
            self.tv.column(col, width=s(w_), anchor="w", stretch=col != "status")
        sb = ttk.Scrollbar(self.listf, orient="vertical", command=self.tv.yview)

        def scroll_set(lo, hi, sb=sb):
            # suwak tylko wtedy, gdy jest co przewijać
            if float(lo) <= 0.0 and float(hi) >= 1.0:
                sb.pack_forget()
            elif not sb.winfo_ismapped():
                sb.pack(side="right", fill="y", before=self.tv)
            sb.set(lo, hi)
        self.tv.configure(yscrollcommand=scroll_set)
        self.tv.pack(side="left", fill="both", expand=True)
        self.tv.tag_configure("ok", foreground="#1f8a3b" if not W.is_dark() else "#4cd964")
        self.tv.tag_configure("err", foreground="#d70015" if not W.is_dark() else "#ff6961")
        self.tv.tag_configure("skip", foreground=W.LABEL2)
        self.tv.bind("<Delete>", lambda e: self.remove_selected())
        self.tv.bind("<BackSpace>", lambda e: self.remove_selected())
        self.tv.bind("<Double-1>", self._open_row)
        self.tv.bind("<space>", lambda e: self.open_preview())
        self.tv.bind("<Button-3>", self._row_menu)
        if IS_MAC:
            self.tv.bind("<Button-2>", self._row_menu)

        if DND_FILES:
            for wdg in (self.card, inner, self.empty, box, self.tv):
                try:
                    wdg.drop_target_register(DND_FILES)
                    wdg.dnd_bind("<<Drop>>", self._on_drop)
                except Exception:
                    pass

        # --- pasek pod listą
        self.listbar = ttk.Frame(body)
        ttk.Button(self.listbar, text="＋ " + t("add_files"), style="Tool.TButton",
                   command=self.add_files).pack(side="left")
        ttk.Button(self.listbar, text="＋ " + t("add_folder"), style="Tool.TButton",
                   command=self.add_folder).pack(side="left", padx=s(2))
        ttk.Button(self.listbar, text=t("remove"), style="Tool.TButton",
                   command=self.remove_selected).pack(side="left", padx=s(2))
        ttk.Button(self.listbar, text=t("clear"), style="Tool.TButton",
                   command=self.clear_list).pack(side="left")
        self.count_lbl = ttk.Label(self.listbar, style="Small.TLabel")
        self.count_lbl.pack(side="right")
        self.preview_btn = ttk.Button(self.listbar, text=t("preview"), style="Link.TButton",
                                      command=self.open_preview)
        self.preview_btn.pack(side="right", padx=(0, s(8)))
        Tooltip(self.preview_btn, t("preview_tip", tr("Spacja", "Space")))

        # --- formularz (etykiety po lewej, jak w ustawieniach macOS)
        form = ttk.Frame(body)
        self.form = form
        form.columnconfigure(1, weight=1)
        gy = s(5)

        ttk.Label(form, text=t("languages"), style="Form.TLabel").grid(row=0, column=0, sticky="e",
                                                                       padx=(0, s(12)), pady=gy)
        lang = ttk.Frame(form)
        lang.grid(row=0, column=1, sticky="w", pady=gy)
        self.src_cb = ttk.Combobox(lang, state="readonly", width=22,
                                   values=[i18n.lang_name(c) for c in SRC_CODES])
        self.src_cb.pack(side="left")
        ttk.Label(lang, text="→", style="Sub.TLabel").pack(side="left", padx=s(8))
        self.tgt_cb = ttk.Combobox(lang, state="readonly", width=18,
                                   values=[i18n.lang_name(c) for c in TGT_CODES])
        self.tgt_cb.pack(side="left")
        self.src_cb.bind("<<ComboboxSelected>>", lambda e: self._changed())
        self.tgt_cb.bind("<<ComboboxSelected>>", lambda e: self._changed())

        ttk.Label(form, text=t("result"), style="Form.TLabel").grid(row=1, column=0, sticky="e",
                                                                    padx=(0, s(12)), pady=gy)
        res = ttk.Frame(form)
        res.grid(row=1, column=1, sticky="w", pady=gy)
        seg = ttk.Frame(res, style="Seg.TFrame", padding=s(2))
        seg.pack(side="left")
        self.result_var = tk.StringVar(value=self.cfg.get("result", "translated"))
        res_btns = []
        for key, label in zip(RESULTS, ("res_translated", "res_bilingual", "res_both")):
            rb = ttk.Radiobutton(seg, text=t(label), value=key, variable=self.result_var,
                                 style="Seg.Toolbutton", command=self._changed)
            rb.pack(side="left")
            res_btns.append(rb)
        seg_keys(res_btns)
        self.result_hint = ttk.Label(form, style="Small.TLabel", wraplength=s(460), justify="left")
        self.result_hint.grid(row=2, column=1, sticky="w", pady=(0, gy))

        ttk.Label(form, text=t("engine"), style="Form.TLabel").grid(row=3, column=0, sticky="e",
                                                                    padx=(0, s(12)), pady=gy)
        self.engine_cb = ttk.Combobox(form, state="readonly", width=34,
                                      values=[i18n.engine_name(k) for k in ENGINE_KEYS])
        self.engine_cb.grid(row=3, column=1, sticky="w", pady=gy)
        self.engine_cb.bind("<<ComboboxSelected>>", lambda e: self._changed())
        self.engine_hint = ttk.Label(form, style="Small.TLabel", wraplength=s(460), justify="left")
        self.engine_hint.grid(row=4, column=1, sticky="w", pady=(0, gy))

        ttk.Label(form, text=t("save_to"), style="Form.TLabel").grid(row=5, column=0, sticky="e",
                                                                     padx=(0, s(12)), pady=gy)
        out = ttk.Frame(form)
        out.grid(row=5, column=1, sticky="w", pady=gy)
        self.out_lbl = ttk.Label(out, style="Sub.TLabel")
        self.out_lbl.pack(side="left")
        ttk.Button(out, text=t("change"), style="Tool.TButton",
                   command=lambda: self.open_settings(focus="output")).pack(side="left", padx=s(6))

        # --- postęp i przyciski
        bottom = ttk.Frame(body)
        self.status_lbl = ttk.Label(bottom, text=t("ready"), style="Sub.TLabel")
        self.status_lbl.pack(fill="x", anchor="w")
        self.progress = ProgressLine(bottom, f)
        self.progress.pack(fill="x", pady=(s(6), s(12)))
        bar = ttk.Frame(bottom)
        bar.pack(fill="x")
        ttk.Button(bar, text=t("open_output"), style="Tool.TButton",
                   command=self.open_outdir).pack(side="left")
        self.start_btn = ttk.Button(bar, text=t("translate"), style="Accent.TButton", command=self.start)
        self.start_btn.pack(side="right")
        self.stop_btn = ttk.Button(bar, text=t("stop"), command=self.stop)
        self.stop_btn.pack(side="right", padx=s(8))
        # kolejność pakowania: najpierw dół (zawsze widoczny), karta na końcu
        # zajmuje resztę miejsca
        bottom.pack(side="bottom", fill="x", pady=(s(12), 0))
        form.pack(side="bottom", fill="x", pady=(s(14), 0))
        self.card.pack(fill="both", expand=True)

        self._load_cfg_into_ui()
        self._refill_list()
        self._set_running(self.running)

    def _rebuild(self):
        """Po zmianie języka albo motywu – przebudowa okna (lista plików zostaje)."""
        geo = self.geometry()
        for wdg in self.winfo_children():
            if isinstance(wdg, tk.Toplevel):
                continue
            wdg.destroy()
        self._build()
        self.geometry(geo)
        if self.preview_win is not None and self.preview_win.winfo_exists():
            self.preview_win.rebuild()

    # ------------------------------------------------------------ ustawienia ↔ UI
    def _load_cfg_into_ui(self):
        c = self.cfg
        src = c.get("source_lang", "en")
        tgt = c.get("target_lang", "pl")
        self.src_cb.current(SRC_CODES.index(src) if src in SRC_CODES else 1)
        self.tgt_cb.current(TGT_CODES.index(tgt) if tgt in TGT_CODES else 1)
        eng = c.get("engine", "offline")
        self.engine_cb.current(ENGINE_KEYS.index(eng) if eng in ENGINE_KEYS else 0)
        self.result_var.set(c.get("result", "translated") if c.get("result") in RESULTS else "translated")
        self._refresh_labels()

    def _ui_into_cfg(self):
        c = self.cfg
        c["source_lang"] = SRC_CODES[max(0, self.src_cb.current())]
        c["target_lang"] = TGT_CODES[max(0, self.tgt_cb.current())]
        c["engine"] = ENGINE_KEYS[max(0, self.engine_cb.current())]
        c["result"] = self.result_var.get()

    def _changed(self):
        self._ui_into_cfg()
        self._refresh_labels()
        self._save()

    def _save(self):
        try:
            settings.save(self.cfg)
        except Exception as e:
            self._log(f"! nie zapisano ustawień: {e}")

    def _refresh_labels(self):
        c = self.cfg
        self.result_hint.configure(text=t("res_hint_" + c.get("result", "translated")))
        self.engine_hint.configure(text=i18n.engine_hint(c.get("engine", "offline")))
        suffix = output_suffix(c)
        ex = f"{'raport' if i18n.lang() == 'pl' else 'report'}{suffix}.pdf"
        if c.get("output_mode") == "folder" and c.get("output_dir"):
            where = t("save_folder", Path(c["output_dir"]).name or c["output_dir"])
        else:
            where = t("save_same")
        self.out_lbl.configure(text=f"{where} · {ex}")

    # ------------------------------------------------------------ lista plików
    def _refill_list(self):
        old = [self.items[i] for i in self.order if i in self.items]
        self.items, self.order = {}, []
        for it in old:
            self._insert(it)
        self._update_list_view()

    def _new_id(self):
        self._next_id += 1
        return f"f{self._next_id}"

    def _insert(self, it):
        iid = it.setdefault("id", self._new_id())
        self.tv.insert("", "end", iid=iid, values=(it["path"].name, short_dir(it["path"].parent),
                                                   it.get("status") or t("st_waiting")),
                       tags=(it["tag"],) if it.get("tag") else ())
        self.items[iid] = it
        self.order.append(iid)
        return iid

    def _update_list_view(self):
        n = len(self.items)
        if n:
            self.empty.pack_forget()
            self.listf.pack(fill="both", expand=True)
            if not self.listbar.winfo_ismapped():
                self.listbar.pack(side="bottom", fill="x", pady=(round(6 * self.f), 0),
                                  before=self.card)
        else:
            self.listf.pack_forget()
            self.listbar.pack_forget()
            self.empty.pack(fill="both", expand=True)
        self.count_lbl.configure(text=i18n.plural("n_files", n))
        if hasattr(self, "preview_btn"):
            self.preview_btn.configure(state="normal" if n else "disabled")
        if self.preview_win is not None and self.preview_win.winfo_exists():
            self.preview_win._refresh_file_switcher()

    def _is_output(self, p):
        return files.is_output(p, self.cfg, scan=True)

    def _add_paths(self, paths, root=None):
        known = {files.file_key(v["path"]) for v in self.items.values()}
        new, skipped = files.collect(paths, self.cfg, known=known)
        for p, r in new:
            self._insert({"path": p, "root": root if root is not None else r, "status": "", "tag": ""})
        if skipped["other"]:
            self._log(i18n.plural("skipped_nonpdf", skipped["other"]))
        self._update_list_view()
        return len(new)

    def add_files(self):
        if self.running:
            return
        paths = filedialog.askopenfilenames(
            title=t("pick_pdfs"), initialdir=self.cfg.get("last_dir") or None,
            filetypes=[(t("pdf_files"), "*.pdf"), (t("all_files"), "*.*")])
        if paths:
            self.cfg["last_dir"] = str(Path(paths[0]).parent)
            self._add_paths(paths)

    def add_folder(self):
        if self.running:
            return
        d = filedialog.askdirectory(title=t("pick_folder"), initialdir=self.cfg.get("last_dir") or None)
        if d:
            self.cfg["last_dir"] = d
            self._add_folder(Path(d))

    def _add_folder(self, d):
        self.config(cursor="watch")
        self.update_idletasks()
        try:
            d = Path(d)
            n = self._add_paths([d], root=d)
            if n:
                self._log(t("added_from", n, d))
            else:
                self._log(t("no_pdfs_in", d))
        finally:
            self.config(cursor="")

    def _split_drop(self, data):
        try:
            return list(self.tk.splitlist(data))
        except tk.TclError:
            pass
        # Fallback for Windows paths with quotes followed by commas/spaces
        out, i, n = [], 0, len(data)
        while i < n:
            while i < n and data[i] in " \t\r\n,":
                i += 1
            if i >= n:
                break
            if data[i] in "{":
                j = data.find("}", i + 1)
                if j == -1:
                    out.append(data[i + 1:].strip())
                    break
                out.append(data[i + 1:j])
                i = j + 1
            elif data[i] == '"':
                j = data.find('"', i + 1)
                if j == -1:
                    out.append(data[i + 1:].strip())
                    break
                out.append(data[i + 1:j])
                i = j + 1
            else:
                j = i
                while j < n and data[j] not in " \t\r\n":
                    j += 1
                out.append(data[i:j])
                i = j
        return [x for x in out if x]

    def _on_drop(self, event):
        if self.running:
            return
        data = event.data
        raw = [str(x) for x in data] if isinstance(data, (tuple, list)) else self._split_drop(str(data or ""))
        picked = []
        for item in raw:
            p = Path(item)
            if p.suffix.lower() == ".lnk":
                self._log(tr(f"Pominięto skrót: {p.name}", f"Skipped shortcut: {p.name}"))
                continue
            picked.append(p)
        if picked:
            self._add_paths(picked)

    def remove_selected(self):
        if self.running:
            return
        for iid in self.tv.selection():
            self.tv.delete(iid)
            self.items.pop(iid, None)
            if iid in self.order:
                self.order.remove(iid)
        self._update_list_view()

    def clear_list(self):
        if self.running:
            return
        self.tv.delete(*self.tv.get_children())
        self.items.clear()
        self.order.clear()
        self._update_list_view()

    def _open_row(self, event):
        iid = self.tv.identify_row(event.y)
        it = self.items.get(iid)
        if not it:
            return
        for p in self._targets(it, self.cfg):
            if p.exists():
                open_path(p)
                return
        open_path(it["path"])

    # ------------------------------------------------------------ ścieżki wyników
    def _out_path(self, it, cfg):
        return files.out_path(it["path"], it.get("root"), cfg)

    def _bi_path(self, dst):
        return files.bi_path(dst)

    def _targets(self, it, cfg):
        return files.targets(self._out_path(it, cfg), cfg)

    # ------------------------------------------------------------ akcje
    def _set_running(self, on):
        self.running = on
        self.start_btn.configure(state="disabled" if on else "normal")
        self.stop_btn.configure(state="normal" if on else "disabled")
        for cb in (self.src_cb, self.tgt_cb, self.engine_cb):
            cb.configure(state="disabled" if on else "readonly")

    def start(self):
        if self.running:
            return
        if not self.items:
            messagebox.showinfo(APP_NAME, t("add_first"), parent=self)
            return
        self._ui_into_cfg()
        cfg = dict(self.cfg)
        suffix, err = files.clean_suffix(cfg.get("suffix", ""))
        if err:
            messagebox.showwarning(APP_NAME, err, parent=self)
            return
        cfg["suffix"] = suffix
        if cfg.get("output_mode") == "folder":
            outdir, err = files.clean_folder(cfg.get("output_dir", ""))
            if err:
                messagebox.showwarning(APP_NAME, err, parent=self)
                return
            if not outdir:
                messagebox.showwarning(APP_NAME, t("need_folder"), parent=self)
                return
            cfg["output_dir"] = outdir
        elif not files.expand_suffix(cfg["suffix"], cfg.get("target_lang")).strip():
            messagebox.showwarning(APP_NAME, t("need_suffix"), parent=self)
            return
        eng = cfg["engine"]
        if eng in ("deepl", "claude") and not cfg.get(f"{eng}_key"):
            messagebox.showinfo(APP_NAME, t("need_key"), parent=self)
            self.open_settings(focus="engine")
            return
        jobs = []
        taken = set()
        collisions = []
        for iid in self.order:
            it = self.items[iid]
            src_key = files.file_key(it["path"])
            dst, targets = files.plan(it["path"], it.get("root"), cfg, taken, source_of=source_of)
            if any(files.file_key(p) == src_key for p in targets):
                collisions.append(it["path"].name)
            jobs.append({"iid": iid, "path": it["path"], "dst": dst,
                         "bi": files.bi_path(dst), "targets": targets})
        if collisions:
            msg = t("overwrite_detail", collisions[0])
            if len(collisions) > 1:
                msg += "\n\n" + i18n.plural("and_more", len(collisions) - 1)
            messagebox.showwarning(t("overwrite_title"), msg, parent=self)
            return
        self._save()
        if self.preview_win is not None and self.preview_win.winfo_exists():
            self.preview_win.release_outputs()
            self.preview_win.on_batch_state(True)
        for job in jobs:
            iid = job["iid"]
            it = self.items[iid]
            it["status"], it["tag"] = t("st_waiting"), ""
            self.tv.set(iid, "status", it["status"])
            self.tv.item(iid, tags=())
        self.stop_event.clear()
        self._set_running(True)
        self.progress.set(0)
        keep_awake(True)
        self.worker = threading.Thread(target=self._work, args=(jobs, cfg), daemon=True)
        self.worker.start()

    def stop(self):
        if self.running:
            self.stop_event.set()
            self.status_lbl.configure(text=t("stopping"))
            self._log(t("stopping"))

    # ------------------------------------------------------------ wątek roboczy
    def _work(self, jobs, cfg):
        q = self.q
        t0 = time.time()
        ok = err = skip = 0
        cache = None
        log = lambda m: q.put(("log", m))        # noqa: E731
        try:
            tr_eng = make_translator(cfg, self.stop_event, log=log)
            if files.to_folder(cfg):
                try:
                    files.ensure_folder(cfg["output_dir"])
                except OSError as e:
                    raise RuntimeError(tr(
                        f"Nie można zapisywać w folderze wyników: {e.strerror or e}",
                        f"Can't save to the output folder: {e.strerror or e}")) from e
            if cfg.get("use_cache", True):
                try:
                    cache = TranslationCache(settings.data_dir() / "cache.db")
                    if cache.recovered:
                        log(tr("! Pamięć tłumaczeń była uszkodzona i została odbudowana.",
                               "! Translation memory was corrupted and has been rebuilt."))
                except Exception as e:
                    cache = None
                    log(tr(f"! Pamięć tłumaczeń wyłączona dla tego przebiegu: {e}",
                           f"! Translation memory disabled for this run: {e}"))
            eng = PdfTranslator(tr_eng, cache, cache_engine_id(cfg), log=log, stop_event=self.stop_event)
        except Exception as e:
            q.put(("error", t("config_err"), str(e)))
            q.put(("done", 0, 0, 0, 0))
            return
        mode = cfg.get("result", "translated")
        log(tr(f"Start: {len(jobs)} plików, silnik: {cfg['engine']}, wynik: {mode}",
               f"Start: {len(jobs)} files, engine: {cfg['engine']}, output: {mode}"))
        n = len(jobs)
        for idx, job in enumerate(jobs, 1):
            if self.stop_event.is_set():
                break
            src, iid = job["path"], job["iid"]
            q.put(("current", idx, n, src.name))
            src_key = files.file_key(src)
            if (cfg.get("skip_existing", True)
                    and all(p.exists() and files.file_key(p) != src_key for p in job["targets"])):
                q.put(("status", iid, t("st_skipped"), "skip"))
                skip += 1
                q.put(("overall", idx, n))
                continue
            q.put(("status", iid, t("st_working"), ""))
            ft = time.time()
            try:
                pages, _ = eng.translate_file(
                    src, job["dst"], mode=mode, bilingual_dst=job["bi"],
                    on_page=lambda i, k, idx=idx, iid=iid: q.put(("page", iid, idx, n, i, k)))
                ok += 1
                q.put(("saved", iid,
                       str(job["dst"]) if mode in ("translated", "both") else "",
                       str(job["bi"]) if mode in ("bilingual", "both") else ""))
                q.put(("status", iid, t("st_done", pages, int(time.time() - ft)), "ok"))
                log(f"✔ {src.name} → {', '.join(p.name for p in job['targets'])}")
            except InterruptedError:
                q.put(("status", iid, t("st_stopped"), "skip"))
                break
            except (TranslatorError, ServiceDown) as e:
                err += 1
                q.put(("status", iid, t("st_err_engine") if isinstance(e, TranslatorError) else t("st_err_net"), "err"))
                log(f"✖ {src.name}: {e}")
                q.put(("error", t("engine_err"), f"{e}\n\n{t('stopped_after')}"))
                break
            except TranslationFailed as e:
                err += 1
                q.put(("status", iid, t("st_err_net"), "err"))
                log(f"✖ {src.name}: {e}")
            except Exception as e:
                err += 1
                q.put(("status", iid, t("st_err", e)[:90], "err"))
                log(f"✖ {src.name}: {e}")
            q.put(("overall", idx, n))
        if cache:
            cache.close()
        q.put(("done", ok, err, skip, time.time() - t0))

    # ------------------------------------------------------------ obsługa kolejki
    def _poll(self):
        try:
            while True:
                msg = self.q.get_nowait()
                kind = msg[0]
                if kind == "log":
                    self._log(msg[1])
                elif kind == "saved":
                    _, iid, dst_s, bi_s = msg
                    if iid in self.items:
                        self.items[iid]["last_dst"] = dst_s
                        self.items[iid]["last_bi"] = bi_s
                        if self.preview_win is not None and self.preview_win.winfo_exists():
                            self.preview_win.on_file_updated(iid)
                elif kind == "status":
                    _, iid, text, tag = msg
                    if iid in self.items:
                        self.items[iid]["status"], self.items[iid]["tag"] = text, tag
                    if self.tv.exists(iid):
                        self.tv.set(iid, "status", text)
                        self.tv.item(iid, tags=(tag,) if tag else ())
                        if tag == "":
                            self.tv.see(iid)
                elif kind == "current":
                    _, i, n, name = msg
                    self._cur = (i, n, name)
                    short_name = elide(self.status_lbl, "TkDefaultFont", name, max(120, self.status_lbl.winfo_width() - round(160 * self.f)))
                    self.status_lbl.configure(text=t("file_of", i, n, short_name))
                    self.progress.set((i - 1) / max(n, 1))
                elif kind == "page":
                    _, iid, i, n, pg, pages = msg
                    txt = t("st_page", pg, pages)
                    if iid in self.items:
                        self.items[iid]["status"] = txt
                    if self.tv.exists(iid):
                        self.tv.set(iid, "status", txt)
                    name = self.items.get(iid, {}).get("path", Path("")).name
                    short_name = elide(self.status_lbl, "TkDefaultFont", name, max(120, self.status_lbl.winfo_width() - round(240 * self.f)))
                    self.status_lbl.configure(text=f"{t('file_of', i, n, short_name)} · {t('page_of', pg, pages)}")
                    self.progress.set((i - 1 + pg / max(pages, 1)) / max(n, 1))
                elif kind == "overall":
                    self.progress.set(msg[1] / max(msg[2], 1))
                elif kind == "info":
                    messagebox.showinfo(msg[1], msg[2], parent=self.settings_win or self)
                elif kind == "error":
                    messagebox.showerror(msg[1], msg[2], parent=self.settings_win or self)
                elif kind == "done":
                    _, ok, err, skip, secs = msg
                    keep_awake(False)
                    self._set_running(False)
                    summary = t("summary", ok, err, skip, int(secs // 60), int(secs % 60))
                    head = t("stopped") if self.stop_event.is_set() else t("finished")
                    self.status_lbl.configure(text=f"{head} · {summary}")
                    self._log(summary)
                    if self.preview_win is not None and self.preview_win.winfo_exists():
                        self.preview_win.on_batch_state(False)
                    self.bell()
        except queue.Empty:
            pass
        self.after(100, self._poll)

    def _log(self, text):
        stamp = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        try:
            with open(self.log_file, "a", encoding="utf-8") as fh:
                fh.write(f"[{stamp}] {text}\n")
        except Exception:
            pass

    # ------------------------------------------------------------ różne
    def open_outdir(self):
        c = self.cfg
        if c.get("output_mode") == "folder" and c.get("output_dir"):
            open_path(c["output_dir"])
        elif self.order:
            open_path(self.items[self.order[0]]["path"].parent)

    def _icon_path(self):
        return resource_path("assets/icon.ico")

    def open_preview(self, iid=None):
        if iid is None:
            sel = self.tv.selection()
            iid = sel[0] if sel else (self.order[0] if self.order else None)
        if not iid or iid not in self.items:
            return
        if self.preview_win is not None and self.preview_win.winfo_exists():
            self.preview_win.lift()
            if self.preview_win.iid != iid:
                self.preview_win.set_file(iid)
            return
        self.preview_win = PreviewWindow(self, iid)

    def _row_menu(self, event):
        iid = self.tv.identify_row(event.y)
        if not iid or iid not in self.items:
            return
        if iid not in self.tv.selection():
            self.tv.selection_set(iid)
            self.tv.focus(iid)
        it = self.items[iid]
        menu = tk.Menu(self, tearoff=0, bg=W.CARD_BG, fg=W.LABEL,
                       activebackground=W.ACCENT_FILL, activeforeground="#ffffff",
                       bd=0, relief="flat")
        menu.add_command(label=t("pv_preview_menu"), command=lambda: self.open_preview(iid))
        menu.add_separator()
        cand = []
        if it.get("last_dst"):
            cand.append(Path(it["last_dst"]))
        if it.get("last_bi"):
            cand.append(Path(it["last_bi"]))
        cand += self._targets(it, self.cfg)
        out_p = next((p for p in cand if p.exists()), None)
        if out_p is not None:
            menu.add_command(label=t("pv_file_open_trans"), command=lambda p=out_p: open_path(p))
        menu.add_command(label=t("pv_file_open_orig"), command=lambda: open_path(it["path"]))
        menu.add_command(label=t("pv_file_show_folder"),
                         command=lambda: open_path(out_p.parent if out_p else it["path"].parent))
        if not self.running:
            menu.add_separator()
            menu.add_command(label=t("remove"), command=self.remove_selected)
        try:
            menu.tk_popup(event.x_root, event.y_root)
        finally:
            menu.grab_release()

    def open_settings(self, focus=None):
        if self.settings_win is not None and self.settings_win.winfo_exists():
            self.settings_win.lift()
            return
        self.settings_win = SettingsWindow(self, focus)

    def _on_close(self):
        if self.running:
            if not messagebox.askyesno(APP_NAME, t("busy_close"), parent=self):
                return
            self.stop_event.set()
            if self.worker is not None and self.worker.is_alive():
                self.worker.join(timeout=3.0)
        if self.preview_win is not None and self.preview_win.winfo_exists():
            self.preview_win.close()
        try:
            self._ui_into_cfg()
            self._save()
        except Exception:
            pass
        keep_awake(False)
        self.destroy()


# ------------------------------------------------------------------ ustawienia
class SettingsWindow(tk.Toplevel):
    def __init__(self, app, focus=None):
        super().__init__(app)
        self.app, self.cfg, f = app, app.cfg, app.f
        s = lambda v: round(v * f)        # noqa: E731
        W.paint(self, bg="BAR_BG")
        self.title(t("settings"))
        self.transient(app)
        self.resizable(False, False)
        try:
            self.iconbitmap(str(resource_path("assets/icon.ico")))
        except Exception:
            pass

        body = ttk.Frame(self, padding=(s(22), s(18), s(22), s(16)))
        body.pack(fill="both", expand=True)
        body.columnconfigure(1, weight=1)
        r = 0

        def section(title):
            nonlocal r
            if r:
                W.hairline(body).grid(row=r, column=0, columnspan=3, sticky="we", pady=(s(12), s(10)))
                r += 1
            ttk.Label(body, text=title, style="Head.TLabel").grid(row=r, column=0, columnspan=3,
                                                                  sticky="w", pady=(0, s(6)))
            r += 1

        def label(text):
            ttk.Label(body, text=text, style="Form.TLabel").grid(row=r, column=0, sticky="e",
                                                                 padx=(0, s(12)), pady=s(4))

        # --- ogólne
        section(t("set_general"))
        label(t("appearance"))
        seg = ttk.Frame(body, style="Seg.TFrame", padding=s(2))
        seg.grid(row=r, column=1, sticky="w", pady=s(4))
        self.theme_var = tk.StringVar(value=self.cfg.get("theme", "auto"))
        th_btns = []
        for key, lbl in (("auto", "th_auto"), ("light", "th_light"), ("dark", "th_dark")):
            rb = ttk.Radiobutton(seg, text=t(lbl), value=key, variable=self.theme_var,
                                 style="Seg.Toolbutton", command=self._theme_changed)
            rb.pack(side="left")
            th_btns.append(rb)
        seg_keys(th_btns)
        r += 1
        label(t("ui_language"))
        self.ui_codes = ["auto", "pl", "en"]
        self.ui_cb = ttk.Combobox(body, state="readonly", width=20,
                                  values=[t("ui_auto"), "Polski", "English"])
        self.ui_cb.current(self.ui_codes.index(self.cfg.get("ui_lang", "auto"))
                           if self.cfg.get("ui_lang", "auto") in self.ui_codes else 0)
        self.ui_cb.grid(row=r, column=1, sticky="w", pady=s(4))
        self.ui_cb.bind("<<ComboboxSelected>>", lambda e: self._lang_changed())
        r += 1

        # --- tłumacz
        section(t("set_engine"))
        label(t("engine"))
        self.engine_cb = ttk.Combobox(body, state="readonly", width=34,
                                      values=[i18n.engine_name(k) for k in ENGINE_KEYS])
        eng = self.cfg.get("engine", "offline")
        self.engine_cb.current(ENGINE_KEYS.index(eng) if eng in ENGINE_KEYS else 0)
        self.engine_cb.grid(row=r, column=1, columnspan=2, sticky="w", pady=s(4))
        self.engine_cb.bind("<<ComboboxSelected>>", lambda e: self._engine_changed())
        r += 1
        self.key_var, self.model_var, self.url_var = tk.StringVar(), tk.StringVar(), tk.StringVar()
        self.show_key = tk.BooleanVar(value=False)
        self.key_lbl = ttk.Label(body, text=t("api_key"), style="Form.TLabel")
        self.key_entry = ttk.Entry(body, textvariable=self.key_var, show="•", width=40)
        self.key_show = ttk.Checkbutton(body, text=t("show"), variable=self.show_key,
                                        command=lambda: self.key_entry.configure(
                                            show="" if self.show_key.get() else "•"))
        self.key_row = r
        r += 1
        self.model_lbl = ttk.Label(body, text=t("model"), style="Form.TLabel")
        self.model_entry = ttk.Entry(body, textvariable=self.model_var, width=40)
        self.model_row = r
        r += 1
        self.url_lbl = ttk.Label(body, text=t("api_url"), style="Form.TLabel")
        self.url_entry = ttk.Entry(body, textvariable=self.url_var, width=40)
        self.url_row = r
        r += 1
        self.hint = ttk.Label(body, style="Small.TLabel", wraplength=s(430), justify="left")
        self.hint.grid(row=r, column=1, columnspan=2, sticky="w", pady=(s(2), s(4)))
        r += 1
        tb = ttk.Frame(body)
        tb.grid(row=r, column=1, columnspan=2, sticky="w", pady=(s(4), 0))
        ttk.Button(tb, text=t("test_engine"), command=self.test_engine).pack(side="left")
        ttk.Button(tb, text=t("clear_cache"), command=self.clear_cache).pack(side="left", padx=s(8))
        r += 1

        # --- zapis
        section(t("set_output"))
        self.mode_var = tk.StringVar(value=self.cfg.get("output_mode", "same"))
        self.outdir_var = tk.StringVar(value=self.cfg.get("output_dir", ""))
        self.suffix_var = tk.StringVar(value=self.cfg.get("suffix", "_{lang}"))
        self.skip_var = tk.BooleanVar(value=self.cfg.get("skip_existing", True))
        self.cache_var = tk.BooleanVar(value=self.cfg.get("use_cache", True))
        ttk.Radiobutton(body, text=t("out_same"), value="same", variable=self.mode_var,
                        command=self._mode_changed).grid(row=r, column=1, columnspan=2, sticky="w", pady=s(2))
        r += 1
        ttk.Radiobutton(body, text=t("out_folder"), value="folder", variable=self.mode_var,
                        command=self._mode_changed).grid(row=r, column=1, sticky="w", pady=s(2))
        r += 1
        of = ttk.Frame(body)
        of.grid(row=r, column=1, columnspan=2, sticky="we", pady=s(2))
        self.outdir_entry = ttk.Entry(of, textvariable=self.outdir_var, width=36)
        self.outdir_entry.pack(side="left", fill="x", expand=True)
        self.outdir_btn = ttk.Button(of, text="…", width=3, command=self.choose_outdir)
        self.outdir_btn.pack(side="left", padx=(s(6), 0))
        r += 1
        label(t("suffix"))
        ttk.Entry(body, textvariable=self.suffix_var, width=18).grid(row=r, column=1, sticky="w", pady=s(4))
        r += 1
        self.example = ttk.Label(body, style="Small.TLabel")
        self.example.grid(row=r, column=1, columnspan=2, sticky="w")
        self.suffix_var.trace_add("write", lambda *a: self._update_example())
        r += 1
        ttk.Checkbutton(body, text=t("skip_existing"), variable=self.skip_var).grid(
            row=r, column=1, columnspan=2, sticky="w", pady=(s(8), s(2)))
        r += 1
        ttk.Checkbutton(body, text=t("use_cache"), variable=self.cache_var).grid(
            row=r, column=1, columnspan=2, sticky="w", pady=s(2))
        r += 1

        # --- stopka
        W.hairline(body).grid(row=r, column=0, columnspan=3, sticky="we", pady=(s(14), s(12)))
        r += 1
        foot = ttk.Frame(body)
        foot.grid(row=r, column=0, columnspan=3, sticky="we")
        ttk.Button(foot, text=t("log"), style="Tool.TButton",
                   command=lambda: open_path(app.log_file)).pack(side="left")
        ttk.Label(foot, text=t("about", APP_NAME, APP_VERSION), style="Small.TLabel").pack(
            side="left", padx=s(10))
        ttk.Button(foot, text=t("done"), style="Accent.TButton", command=self.close).pack(side="right")

        self._current_engine = None
        self._engine_changed()
        self._mode_changed()
        self._update_example()
        self.protocol("WM_DELETE_WINDOW", self.close)
        self.bind("<Escape>", lambda e: self.close())
        self.update_idletasks()
        x = app.winfo_rootx() + (app.winfo_width() - self.winfo_reqwidth()) // 2
        y = app.winfo_rooty() + s(40)
        self.geometry(f"+{max(0, x)}+{max(0, y)}")
        if focus == "engine" and self.key_entry.winfo_ismapped():
            self.key_entry.focus_set()
        elif focus == "output":
            self.outdir_entry.focus_set() if self.mode_var.get() == "folder" else None
        self.grab_set()

    # ---------------------------------------------------------------- pola
    def _engine_key(self):
        return ENGINE_KEYS[max(0, self.engine_cb.current())]

    def _store_engine_fields(self, eng):
        if eng in KEYED:
            self.cfg[f"{eng}_key"] = self.key_var.get().strip()
        if eng in ("claude", "openai"):
            self.cfg[f"{eng}_model"] = self.model_var.get().strip()
        if eng == "openai":
            self.cfg["openai_url"] = self.url_var.get().strip()

    def _engine_changed(self):
        if self._current_engine:
            self._store_engine_fields(self._current_engine)
        eng = self._current_engine = self._engine_key()
        for wdg in (self.key_lbl, self.key_entry, self.key_show, self.model_lbl,
                    self.model_entry, self.url_lbl, self.url_entry):
            wdg.grid_remove()
        s = lambda v: round(v * self.app.f)        # noqa: E731
        lp = {"sticky": "e", "padx": (0, s(12)), "pady": s(4)}
        if eng in KEYED:
            self.key_lbl.grid(row=self.key_row, column=0, **lp)
            self.key_entry.grid(row=self.key_row, column=1, sticky="we", pady=s(4))
            self.key_show.grid(row=self.key_row, column=2, sticky="w", padx=(s(8), 0))
            self.key_var.set(self.cfg.get(f"{eng}_key", ""))
        if eng in ("claude", "openai"):
            self.model_lbl.grid(row=self.model_row, column=0, **lp)
            self.model_entry.grid(row=self.model_row, column=1, sticky="we", pady=s(4))
            self.model_var.set(self.cfg.get(f"{eng}_model", ""))
        if eng == "openai":
            self.url_lbl.grid(row=self.url_row, column=0, **lp)
            self.url_entry.grid(row=self.url_row, column=1, sticky="we", pady=s(4))
            self.url_var.set(self.cfg.get("openai_url", ""))
        hint = i18n.engine_hint(eng)
        if eng in KEYED:
            hint += "\n" + t("key_safe")
        self.hint.configure(text=hint)

    def _mode_changed(self):
        st = "normal" if self.mode_var.get() == "folder" else "disabled"
        self.outdir_entry.configure(state=st)
        self.outdir_btn.configure(state=st)

    def _update_example(self):
        suffix = files.expand_suffix(self.suffix_var.get(), self.cfg.get("target_lang", "pl"))
        name = "raport" if i18n.lang() == "pl" else "report"
        self.example.configure(text=t("suffix_ex", f"{name}{suffix}.pdf"))

    def choose_outdir(self):
        d = filedialog.askdirectory(title=t("pick_out"), parent=self)
        if d:
            self.outdir_var.set(d)

    def _collect(self):
        c = self.cfg
        c["engine"] = self._engine_key()
        self._store_engine_fields(c["engine"])
        c["output_mode"] = self.mode_var.get()
        c["output_dir"] = self.outdir_var.get().strip()
        c["suffix"] = self.suffix_var.get()
        c["skip_existing"] = bool(self.skip_var.get())
        c["use_cache"] = bool(self.cache_var.get())
        c["theme"] = self.theme_var.get()
        c["ui_lang"] = self.ui_codes[max(0, self.ui_cb.current())]

    # ---------------------------------------------------------------- akcje
    def _theme_changed(self):
        self._collect()
        self.app._save()
        W.init(self.cfg["theme"])
        self._reopen()

    def _lang_changed(self):
        self._collect()
        self.app._save()
        i18n.set_lang(self.cfg["ui_lang"])
        self._reopen()

    def _reopen(self):
        """Motyw albo język zmienia wszystko – przebudowa obu okien."""
        app = self.app
        self.grab_release()
        self.destroy()
        app.settings_win = None
        app._rebuild()
        app.after(50, app.open_settings)

    def test_engine(self):
        self._collect()
        self.app._save()
        cfg = dict(self.cfg)
        q = self.app.q

        def run():
            try:
                tr_eng = make_translator(cfg, log=lambda m: q.put(("log", m))).quick()
                res = tr_eng.translate_batch(["The quick brown fox jumps over the lazy dog."])
                q.put(("info", t("engine_ok") + " ✔", res[0]))
            except Exception as e:
                q.put(("error", t("engine_bad"), str(e)))
        threading.Thread(target=run, daemon=True).start()

    def clear_cache(self):
        if self.app.running:
            return
        if messagebox.askyesno(APP_NAME, t("cache_q"), parent=self):
            try:
                c = TranslationCache(settings.data_dir() / "cache.db")
                c.clear()
                c.close()
                self.app._log(t("cache_done"))
            except Exception as e:
                messagebox.showerror(t("config_err"), str(e), parent=self)

    def close(self):
        self._collect()
        self.app._save()
        self.app._load_cfg_into_ui()
        self.grab_release()
        self.app.settings_win = None
        self.destroy()


def main():
    if os.name == "nt":
        try:
            import ctypes
            ctypes.windll.shcore.SetProcessDpiAwareness(1)
        except Exception:
            pass
    App().mainloop()
