"""Okno podglądu obok siebie: oryginał po lewej, przekład po prawej.

Spójne z wyglądem Tłumacza PDF (jasny i ciemny motyw, PL/EN). Działa na
wbudowanym PyMuPDF (bez dodatkowych bibliotek):
- dla gotowego przekładu pokazuje wszystkie strony z synchronizowanym
  przewijaniem, powiększeniem i nawigacją,
- jeśli plik nie ma jeszcze przekładu, pozwala przetłumaczyć w pamięci
  wyłącznie bieżącą stronę (z użyciem pamięci tłumaczeń), żeby sprawdzić
  układ i jakość przed uruchomieniem całego pliku,
- pliki do 64 MB wczytuje do pamięci, więc na Windows nie blokuje zapisu
  przy ponownym tłumaczeniu.
"""
import os
import queue
import threading
import tkinter as tk
from pathlib import Path
from tkinter import ttk

import pymupdf as fitz

from . import files, i18n, settings
from . import theme as W
from .cache import TranslationCache
from .i18n import t
from .pdf_engine import PdfTranslator, same_file
from .translators import cache_engine_id, make_translator

_MEM_LIMIT = 64 * 1024 * 1024
_ZOOM_STEPS = (0.5, 0.75, 1.0, 1.25, 1.5, 2.0, 2.5, 3.0)
_MAX_PIX = 3000
_BI_GAP = 18.0
_MOD = "Command" if W.IS_MAC else "Control"


def _load_doc(path):
    """Otwiera PDF bez blokowania pliku na dysku (dla plików <= 64 MB)."""
    path = Path(path)
    if not path.is_file():
        return None, None
    try:
        size = path.stat().st_size
        if size <= _MEM_LIMIT:
            doc = fitz.open(stream=path.read_bytes(), filetype="pdf")
            return doc, None
        return fitz.open(str(path)), path
    except Exception:
        return None, None


class _DocCard(tk.Canvas):
    """Zaokrąglona karta na tle dokumentu (DOC_BG) – np. dla pustego podglądu strony."""

    def __init__(self, master, radius=12, pad=18, **kw):
        super().__init__(master, highlightthickness=0, bd=0, **kw)
        self.r, self.pad = radius, pad
        W.paint(self, bg="DOC_BG")
        self.inner = W.paint(tk.Frame(self, bd=0, highlightthickness=0), bg="CARD_BG")
        self._win = self.create_window(0, 0, window=self.inner, anchor="nw")
        self.inner.bind("<Configure>", self._fit)
        self.bind("<Configure>", self._redraw)

    def _fit(self, _e=None):
        w = self.inner.winfo_reqwidth() + 2 * self.pad
        h = self.inner.winfo_reqheight() + 2 * self.pad
        if self.winfo_reqwidth() != w or self.winfo_reqheight() != h:
            self.configure(width=w, height=h)
        self._redraw()

    def _redraw(self, _e=None):
        w, h = self.winfo_width(), self.winfo_height()
        if w < 8 or h < 8:
            return
        self.delete("bg")
        W.canvas_round_rect(self, 0, 0, w, h, self.r, W.CARD_BG, W.DOC_BG,
                            tags=("bg",), edge=W.SEPARATOR)
        self.tag_lower("bg")
        self.coords(self._win, self.pad, self.pad)
        self.itemconfigure(self._win, width=max(1, w - 2 * self.pad),
                           height=max(1, h - 2 * self.pad))


class _PdfPane(ttk.Frame):
    """Pojedynczy panel z nagłówkiem, płótnem i chowanymi paskami przewijania."""

    def __init__(self, master, f, on_scroll_x, on_scroll_y, on_wheel, on_zoom_wheel,
                 on_shift_wheel, on_resize):
        super().__init__(master, style="Doc.TFrame")
        self.f = f
        self._on_scroll_x = on_scroll_x
        self._on_scroll_y = on_scroll_y
        self._img = None
        s = lambda v: round(v * f)          # noqa: E731

        # cienki pasek etykiety nad stroną (stała wysokość, żeby linie pod spodem zawsze się zbiegały)
        self.hdr = W.paint(tk.Frame(self, bd=0, highlightthickness=0, height=s(32)), bg="SIDEBAR_BG")
        self.hdr.pack(side="top", fill="x")
        self.hdr.pack_propagate(False)
        hdr_font = master.winfo_toplevel().f_small if hasattr(master.winfo_toplevel(), "f_small") else "TkDefaultFont"
        self.hdr_lbl = W.paint(tk.Label(self.hdr, text="", bd=0, anchor="w",
                                        font=hdr_font, padx=s(12)),
                               bg="SIDEBAR_BG", fg="LABEL2")
        self.hdr_lbl.pack(side="left", fill="both", expand=True)
        self.hdr_action = W.paint(tk.Frame(self.hdr, bd=0, highlightthickness=0), bg="SIDEBAR_BG")
        self.hdr_action.pack(side="right", fill="y", padx=(0, s(8)))
        W.hairline(self).pack(side="top", fill="x")

        area = W.paint(tk.Frame(self, bd=0, highlightthickness=0), bg="DOC_BG")
        area.pack(fill="both", expand=True)
        area.rowconfigure(0, weight=1)
        area.columnconfigure(0, weight=1)

        self.cv = W.paint(tk.Canvas(area, highlightthickness=0, bd=0,
                                    xscrollincrement=s(20), yscrollincrement=s(20)),
                          bg="DOC_BG")
        self.cv.grid(row=0, column=0, sticky="nsew")

        self.vsb = ttk.Scrollbar(area, orient="vertical", command=self._vsb_cmd,
                                 style="Vertical.TScrollbar")
        self.hsb = ttk.Scrollbar(area, orient="horizontal", command=self._hsb_cmd,
                                 style="Horizontal.TScrollbar")
        self.cv.configure(yscrollcommand=self._set_vsb, xscrollcommand=self._set_hsb)

        self.cv.bind("<Configure>", on_resize)
        self.cv.bind("<MouseWheel>", on_wheel)
        self.cv.bind("<Shift-MouseWheel>", on_shift_wheel)
        self.cv.bind(f"<{_MOD}-MouseWheel>", on_zoom_wheel)
        self.cv.bind("<Button-4>", lambda e: on_wheel(_FakeEvent(120)))
        self.cv.bind("<Button-5>", lambda e: on_wheel(_FakeEvent(-120)))
        self._overlay = None

    def _vsb_cmd(self, *args):
        self.cv.yview(*args)
        self._on_scroll_y()

    def _hsb_cmd(self, *args):
        self.cv.xview(*args)
        self._on_scroll_x()

    def _set_vsb(self, lo, hi):
        lo_f, hi_f = float(lo), float(hi)
        if lo_f <= 0.0 and hi_f >= 1.0:
            self.vsb.grid_remove()
        elif not self.vsb.winfo_ismapped():
            self.vsb.grid(row=0, column=1, sticky="ns")
        self.vsb.set(lo, hi)

    def _set_hsb(self, lo, hi):
        lo_f, hi_f = float(lo), float(hi)
        if lo_f <= 0.0 and hi_f >= 1.0:
            self.hsb.grid_remove()
        elif not self.hsb.winfo_ismapped():
            self.hsb.grid(row=1, column=0, sticky="ew")
        self.hsb.set(lo, hi)

    def clear(self):
        self.cv.delete("all")
        self._img = None
        if self._overlay is not None:
            try:
                self._overlay.destroy()
            except tk.TclError:
                pass
            self._overlay = None

    def show_image(self, photo, pad):
        self.clear()
        self._img = photo
        iw, ih = photo.width(), photo.height()
        cw = max(1, self.cv.winfo_width())
        ch = max(1, self.cv.winfo_height())
        sw = max(cw, iw + 2 * pad)
        sh = max(ch, ih + 2 * pad)
        x = (sw - iw) // 2
        y = (sh - ih) // 2
        # delikatny cień i obrys strony (kolory z theme.py)
        self.cv.create_rectangle(x - 2, y - 1, x + iw + 3, y + ih + 4,
                                 fill=W.SHADOW_2, outline="")
        self.cv.create_rectangle(x - 1, y, x + iw + 2, y + ih + 3,
                                 fill=W.SHADOW_1, outline="")
        self.cv.create_rectangle(x - 1, y - 1, x + iw + 1, y + ih + 1,
                                 fill="#ffffff", outline=W.PAGE_EDGE)
        self.cv.create_image(x, y, image=photo, anchor="nw")
        self.cv.configure(scrollregion=(0, 0, sw, sh))

    def show_overlay(self, widget):
        self.clear()
        self._overlay = widget
        cw = max(1, self.cv.winfo_width())
        ch = max(1, self.cv.winfo_height())
        self.cv.create_window(cw // 2, ch // 2, window=widget, anchor="center", tags=("overlay",))
        self.cv.configure(scrollregion=(0, 0, cw, ch))
        self.cv.xview_moveto(0)
        self.cv.yview_moveto(0)

    def recenter_overlay(self):
        if self._overlay is not None:
            cw = max(1, self.cv.winfo_width())
            ch = max(1, self.cv.winfo_height())
            self.cv.coords("overlay", cw // 2, ch // 2)
            self.cv.configure(scrollregion=(0, 0, cw, ch))

    def set_header(self, text, action_widgets=()):
        self.hdr_lbl.configure(text=text)
        for w in self.hdr_action.winfo_children():
            w.destroy()
        for w_fn in action_widgets:
            w = w_fn(self.hdr_action)
            w.pack(side="left", padx=(round(4 * self.f), 0), pady=round(4 * self.f))


class _FakeEvent:
    def __init__(self, delta):
        self.delta = delta


class PreviewWindow(tk.Toplevel):
    """Podgląd PDF: oryginał i przekład obok siebie, synchronizowane przewijanie
    oraz opcjonalny podgląd na żywo jednej strony przed tłumaczeniem całości."""

    def __init__(self, app, iid=None):
        super().__init__(app)
        self.app = app
        self.f = app.f
        self.f_small = app.f_small
        self.f_bold = app.f_bold
        self.f_head = app.f_head
        W.paint(self, bg="BAR_BG")
        self.transient(app)
        try:
            self.iconbitmap(str(app._icon_path()) if hasattr(app, "_icon_path") else "")
        except Exception:
            pass

        self.iid = iid
        self.src_path = None
        self.orig_doc = None
        self.orig_disk_path = None
        self.trans_doc = None
        self.trans_disk_path = None
        self.trans_path = None
        self.trans_is_bi = False
        self.trans_source = "none"          # "file" / "bi" / "none"
        self.orig_err = None

        self.page_idx = 0
        self.page_count = 0
        self.view_mode = tk.StringVar(value="side")
        self.sync_var = tk.BooleanVar(value=True)
        self.fit_var = tk.BooleanVar(value=True)
        self.zoom_mode = "fit"              # "fit" / "width" / "manual"
        self.zoom = 1.0
        self._last_scale = 1.0
        self._syncing = False
        self._resize_job = None
        self._poll_job = None
        self._pulse_job = None
        self._pulse_frac = 0.0
        self._pulse_dir = 1
        self._file_iids = []

        # podgląd na żywo pojedynczej strony (w pamięci)
        self._live_pages = {}               # page_idx -> bytes (PDF jednej strony)
        self._live_errors = {}              # page_idx -> str
        self._live_busy_page = None
        self._live_token = 0
        self._live_stop = threading.Event()
        self._live_q = queue.Queue()
        self._live_bar = None
        self._destroyed = False

        self._build()
        self._size_window()
        self._bind_keys()
        self.protocol("WM_DELETE_WINDOW", self.close)
        self.bind("<Destroy>", self._on_destroy)
        self.set_file(iid)
        self._poll_job = self.after(80, self._poll_live)

    def _on_destroy(self, event):
        if event.widget is self and not self._destroyed:
            self._destroyed = True
            self._cancel_live()
            for job_attr in ("_resize_job", "_poll_job", "_pulse_job"):
                job = getattr(self, job_attr, None)
                if job is not None:
                    try:
                        self.after_cancel(job)
                    except tk.TclError:
                        pass
                    setattr(self, job_attr, None)
            self._close_docs()
            self.app.preview_win = None

    # ------------------------------------------------------------ układ okna
    def _size_window(self):
        from .gui import work_area
        f = self.f
        left, top, right, bottom = work_area(self.app)
        aw, ah = max(800, right - left), max(560, bottom - top)
        w = min(round(1220 * f), round(aw * 0.92))
        h = min(round(820 * f), round(ah * 0.9))
        x = left + (aw - w) // 2
        y = top + (ah - h) // 2
        self.geometry(f"{w}x{h}+{max(left, x)}+{max(top, y)}")
        self.minsize(min(round(780 * f), aw - 40), min(round(520 * f), ah - 40))

    def _build(self):
        from .gui import Tooltip, seg_keys, shortcut
        self.f = f = W.ui_scale(self)
        s = lambda v: round(v * f)          # noqa: E731
        st = ttk.Style(self)
        st.configure("PrevName.TLabel", background=W.BAR_BG, foreground=W.LABEL,
                     font=self.f_bold)
        st.configure("PrevWarn.TLabel", background=W.BAR_BG, foreground=W.RED_TEXT,
                     font=self.f_small)
        st.configure("PrevDim.TLabel", background=W.BAR_BG, foreground=W.LABEL2,
                     font=self.f_small)
        st.configure("CardErr.TLabel", background=W.CARD_BG, foreground=W.RED_TEXT,
                     font=self.f_small)

        # --- górny pasek narzędzi (wyśrodkowany przełącznik trybu)
        top = ttk.Frame(self, style="Bar.TFrame", padding=(s(14), s(9), s(14), s(9)))
        top.pack(side="top", fill="x")
        top.columnconfigure(0, weight=1, uniform="top")
        top.columnconfigure(1, weight=0)
        top.columnconfigure(2, weight=1, uniform="top")

        left_box = ttk.Frame(top, style="Bar.TFrame")
        left_box.grid(row=0, column=0, sticky="w")
        self.file_cb = ttk.Combobox(left_box, state="readonly", width=24)
        self.file_cb.bind("<<ComboboxSelected>>", self._on_file_combo)
        self.file_lbl = ttk.Label(left_box, text="", style="PrevName.TLabel")
        self._file_tip = Tooltip(self.file_lbl, lambda x, y: str(self.src_path or ""))
        self._file_cb_tip = Tooltip(self.file_cb, lambda x, y: t("pv_file_tip") + (f"\n{self.src_path}" if self.src_path else ""))

        seg_wrap = ttk.Frame(top, style="Bar.TFrame")
        seg_wrap.grid(row=0, column=1)
        seg = ttk.Frame(seg_wrap, style="Seg.TFrame", padding=s(2))
        seg.pack()
        seg_btns = []
        for val, key in (("side", "pv_side"), ("orig", "pv_orig"), ("trans", "pv_trans")):
            rb = ttk.Radiobutton(seg, text=t(key), value=val, variable=self.view_mode,
                                 style="Seg.Toolbutton", command=self._apply_mode)
            rb.pack(side="left")
            seg_btns.append(rb)
        seg_keys(seg_btns)

        right_box = ttk.Frame(top, style="Bar.TFrame")
        right_box.grid(row=0, column=2, sticky="e")
        reload_btn = ttk.Button(right_box, text="↻", style="Tool.TButton", command=self.reload)
        reload_btn.pack(side="left", padx=(0, s(4)))
        Tooltip(reload_btn, f"{t('pv_reload')} ({shortcut('R')})")
        self.open_ext_btn = ttk.Button(right_box, text=t("pv_open_ext"), style="Tool.TButton",
                                       command=self.open_external)
        self.open_ext_btn.pack(side="left")
        Tooltip(self.open_ext_btn, t("pv_open_ext_tip"))

        W.hairline(self).pack(side="top", fill="x")

        # --- dolny pasek (nawigacja, synchronizacja, powiększenie)
        bot_wrap = ttk.Frame(self, style="Bar.TFrame")
        bot_wrap.pack(side="bottom", fill="x")
        W.hairline(bot_wrap).pack(side="top", fill="x")
        bot = ttk.Frame(bot_wrap, style="Bar.TFrame", padding=(s(14), s(8), s(14), s(8)))
        bot.pack(fill="x")
        bot.columnconfigure(0, weight=1, uniform="bot")
        bot.columnconfigure(1, weight=0)
        bot.columnconfigure(2, weight=1, uniform="bot")

        nav = ttk.Frame(bot, style="Bar.TFrame")
        nav.grid(row=0, column=0, sticky="w")
        self.prev_btn = ttk.Button(nav, text="‹", style="Tool.TButton", command=self.prev_page)
        self.prev_btn.pack(side="left")
        Tooltip(self.prev_btn, t("pv_prev_page"))
        self.page_var = tk.StringVar(value="1")
        self.page_entry = ttk.Entry(nav, textvariable=self.page_var, width=4, justify="center")
        self.page_entry.pack(side="left", padx=(s(6), s(4)))
        self.page_entry.bind("<Return>", self._jump_page)
        self.page_entry.bind("<KP_Enter>", self._jump_page)
        self.page_entry.bind("<Escape>", lambda e: self.cv_focus())
        self.page_total_lbl = ttk.Label(nav, text="/ 0", style="PrevDim.TLabel")
        self.page_total_lbl.pack(side="left")
        self.next_btn = ttk.Button(nav, text="›", style="Tool.TButton", command=self.next_page)
        self.next_btn.pack(side="left", padx=(s(6), 0))
        Tooltip(self.next_btn, t("pv_next_page"))

        mid = ttk.Frame(bot, style="Bar.TFrame")
        mid.grid(row=0, column=1)
        self.sync_btn = ttk.Checkbutton(mid, text=t("pv_sync"), variable=self.sync_var,
                                        style="Toggle.Toolbutton")
        self.sync_btn.pack(side="left")
        Tooltip(self.sync_btn, t("pv_sync_tip"))
        self.warn_lbl = ttk.Label(mid, text="", style="PrevWarn.TLabel")
        self.warn_lbl.pack(side="left", padx=(s(10), 0))

        zm = ttk.Frame(bot, style="Bar.TFrame")
        zm.grid(row=0, column=2, sticky="e")
        zout = ttk.Button(zm, text="−", style="Tool.TButton", command=self.zoom_out)
        zout.pack(side="left")
        Tooltip(zout, t("pv_zoom_out", shortcut("-")))
        self.zoom_lbl = ttk.Label(zm, text="", style="PrevDim.TLabel", width=6, anchor="center")
        self.zoom_lbl.pack(side="left", padx=s(2))
        zin = ttk.Button(zm, text="+", style="Tool.TButton", command=self.zoom_in)
        zin.pack(side="left")
        Tooltip(zin, t("pv_zoom_in", shortcut("+")))
        self.fit_btn = ttk.Checkbutton(zm, text=t("pv_fit"), variable=self.fit_var,
                                       style="Toggle.Toolbutton", command=self.zoom_fit)
        self.fit_btn.pack(side="left", padx=(s(6), 0))
        Tooltip(self.fit_btn, t("pv_fit_tip", shortcut("0")))

        # --- obszar dokumentów
        self.panes = W.paint(tk.Frame(self, bd=0, highlightthickness=0), bg="DOC_BG")
        self.panes.pack(fill="both", expand=True)
        self.panes.rowconfigure(0, weight=1)

        self.orig_pane = _PdfPane(
            self.panes, f,
            on_scroll_x=lambda: self._mirror_scroll("orig", "x"),
            on_scroll_y=lambda: self._mirror_scroll("orig", "y"),
            on_wheel=lambda e: self._on_wheel("orig", e, horiz=False),
            on_shift_wheel=lambda e: self._on_wheel("orig", e, horiz=True),
            on_zoom_wheel=self._on_zoom_wheel,
            on_resize=self._schedule_render,
        )
        self.divider = W.hairline(self.panes, vertical=True)
        self.trans_pane = _PdfPane(
            self.panes, f,
            on_scroll_x=lambda: self._mirror_scroll("trans", "x"),
            on_scroll_y=lambda: self._mirror_scroll("trans", "y"),
            on_wheel=lambda e: self._on_wheel("trans", e, horiz=False),
            on_shift_wheel=lambda e: self._on_wheel("trans", e, horiz=True),
            on_zoom_wheel=self._on_zoom_wheel,
            on_resize=self._schedule_render,
        )

        self._refresh_file_switcher()
        self._apply_mode(render=False)

    def _bind_keys(self):
        def guard(fn):
            def handler(e):
                if e.widget is self.page_entry:
                    return
                fn()
                return "break"
            return handler

        self.bind("<Escape>", lambda e: self.close() if e.widget is not self.page_entry else self.cv_focus())
        self.bind("<Left>", guard(self.prev_page))
        self.bind("<Right>", guard(self.next_page))
        self.bind("<Prior>", guard(self.prev_page))
        self.bind("<Next>", guard(self.next_page))
        self.bind("<Home>", guard(lambda: self.go_page(0)))
        self.bind("<End>", guard(lambda: self.go_page(self.page_count - 1)))
        self.bind(f"<{_MOD}-0>", lambda e: self.zoom_fit())
        self.bind(f"<{_MOD}-equal>", lambda e: self.zoom_in())
        self.bind(f"<{_MOD}-plus>", lambda e: self.zoom_in())
        self.bind(f"<{_MOD}-minus>", lambda e: self.zoom_out())
        self.bind(f"<{_MOD}-r>", lambda e: self.reload())
        self.bind("<F5>", lambda e: self.reload())

    def cv_focus(self):
        self.focus_set()

    # ------------------------------------------------------------ zmiana motywu/języka
    def rebuild(self):
        """Przebudowa okna po zmianie motywu lub języka, z zachowaniem stanu."""
        if self._destroyed or not self.winfo_exists():
            return
        geo = self.geometry()
        self.f = self.app.f
        self.f_small = self.app.f_small
        self.f_bold = self.app.f_bold
        self.f_head = self.app.f_head
        self._live_bar = None
        for w in self.winfo_children():
            w.destroy()
        W.paint(self, bg="BAR_BG")
        self._build()
        self.geometry(geo)
        self._update_title()
        self._render()

    # ------------------------------------------------------------ wybór pliku
    def _refresh_file_switcher(self):
        from .gui import elide
        app = self.app
        self._file_iids = list(app.order)
        if len(self._file_iids) > 1:
            self.file_lbl.pack_forget()
            names = [app.items[i]["path"].name for i in self._file_iids]
            self.file_cb.configure(values=names)
            if self.iid in self._file_iids:
                self.file_cb.current(self._file_iids.index(self.iid))
            self.file_cb.pack(side="left")
        else:
            self.file_cb.pack_forget()
            name = elide(self.file_lbl, self.f_bold,
                         self.src_path.name if self.src_path else "", round(260 * self.f))
            self.file_lbl.configure(text=name)
            self.file_lbl.pack(side="left")

    def _on_file_combo(self, _e=None):
        idx = self.file_cb.current()
        if 0 <= idx < len(self._file_iids):
            self.set_file(self._file_iids[idx])

    def _resolve_output(self, it):
        """Zwraca (ścieżka, czy_z_dwujęzycznego) dla istniejącego wyniku albo (None, False)."""
        cfg = self.app.cfg
        src = it["path"]
        # jeśli plik był przed chwilą tłumaczony w tym oknie, pokazujemy dokładnie tamten wynik
        if "last_dst" in it or "last_bi" in it:
            ld = Path(it["last_dst"]) if it.get("last_dst") else None
            lb = Path(it["last_bi"]) if it.get("last_bi") else None
            if ld and ld.is_file() and not same_file(src, ld):
                return ld, False
            if lb and lb.is_file() and not same_file(src, lb):
                return lb, True

        dst = files.out_path(src, it.get("root"), cfg)
        bi = files.bi_path(dst)
        if cfg.get("result") == "bilingual":
            if bi.is_file() and not same_file(src, bi):
                return bi, True
            if dst.is_file() and not same_file(src, dst):
                return dst, False
        else:
            if dst.is_file() and not same_file(src, dst):
                return dst, False
            if bi.is_file() and not same_file(src, bi):
                return bi, True
        return None, False

    def _close_docs(self):
        for attr in ("orig_doc", "trans_doc"):
            doc = getattr(self, attr, None)
            if doc is not None:
                try:
                    doc.close()
                except Exception:
                    pass
                setattr(self, attr, None)
        self.orig_disk_path = None
        self.trans_disk_path = None

    def release_outputs(self):
        """Zwalnia otwarte uchwyty do plików wynikowych na dysku (gdy > 64 MB)."""
        if self.trans_disk_path is not None and self.trans_doc is not None:
            try:
                self.trans_doc.close()
            except Exception:
                pass
            self.trans_doc = None
            self.trans_disk_path = None

    def set_file(self, iid, keep_page=False):
        if not iid or iid not in self.app.items:
            self._close_docs()
            self.iid = None
            self.src_path = None
            self.page_count = 0
            self.page_idx = 0
            self._update_title()
            self._refresh_file_switcher()
            self._render()
            return

        if not keep_page:
            self._cancel_live()
            self._live_pages.clear()
            self._live_errors.clear()

        self._close_docs()
        self.iid = iid
        it = self.app.items[iid]
        self.src_path = Path(it["path"])
        self.orig_err = None
        self.trans_path = None
        self.trans_is_bi = False
        self.trans_source = "none"

        self.orig_doc, self.orig_disk_path = _load_doc(self.src_path)
        if self.orig_doc is None:
            self.orig_err = t("pv_open_err")
        elif self.orig_doc.needs_pass:
            self.orig_err = i18n.tr("Plik jest zabezpieczony hasłem.", "The file is password protected.")
            self.orig_doc.close()
            self.orig_doc = None

        out_p, is_bi = self._resolve_output(it)
        if out_p is not None:
            tdoc, tdisk = _load_doc(out_p)
            if tdoc is not None and not tdoc.needs_pass:
                self.trans_doc = tdoc
                self.trans_disk_path = tdisk
                self.trans_path = out_p
                self.trans_is_bi = is_bi
                self.trans_source = "bi" if is_bi else "file"
            elif tdoc is not None:
                tdoc.close()

        oc = self.orig_doc.page_count if self.orig_doc is not None else 0
        tc = self.trans_doc.page_count if self.trans_doc is not None else 0
        self.page_count = max(oc, tc)
        if keep_page and self.page_count:
            self.page_idx = min(self.page_idx, self.page_count - 1)
        else:
            self.page_idx = 0

        self._update_title()
        self._refresh_file_switcher()
        self._update_controls()
        self._render()

    def reload(self):
        if self.iid and self.iid in self.app.items:
            self._cancel_live()
            self._live_pages.clear()
            self._live_errors.clear()
            self.set_file(self.iid, keep_page=True)

    def on_file_updated(self, iid):
        """Wołane przez App, gdy dany plik właśnie skończył się tłumaczyć."""
        if self._destroyed or not self.winfo_exists():
            return
        if iid == self.iid:
            self._live_pages.clear()
            self._live_errors.clear()
            self.set_file(iid, keep_page=True)
        else:
            self._refresh_file_switcher()

    def on_batch_state(self, running):
        if self._destroyed or not self.winfo_exists():
            return
        if not running and self.iid and self.trans_doc is None:
            self._render()
        elif running and self.trans_doc is None and self.page_idx not in self._live_pages:
            self._render()

    def _update_title(self):
        name = self.src_path.name if self.src_path else t("preview")
        self.title(t("preview_title", name))

    # ------------------------------------------------------------ tryb i kontrolki
    def _apply_mode(self, render=True):
        mode = self.view_mode.get()
        self.orig_pane.grid_forget()
        self.divider.grid_forget()
        self.trans_pane.grid_forget()
        self.panes.columnconfigure(0, weight=0, uniform="")
        self.panes.columnconfigure(1, weight=0, uniform="")
        self.panes.columnconfigure(2, weight=0, uniform="")

        if mode == "orig":
            self.panes.columnconfigure(0, weight=1)
            self.orig_pane.grid(row=0, column=0, sticky="nsew")
            self.sync_btn.configure(state="disabled")
        elif mode == "trans":
            self.panes.columnconfigure(0, weight=1)
            self.trans_pane.grid(row=0, column=0, sticky="nsew")
            self.sync_btn.configure(state="disabled")
        else:
            self.panes.columnconfigure(0, weight=1, uniform="pv")
            self.panes.columnconfigure(1, weight=0)
            self.panes.columnconfigure(2, weight=1, uniform="pv")
            self.orig_pane.grid(row=0, column=0, sticky="nsew")
            self.divider.grid(row=0, column=1, sticky="ns")
            self.trans_pane.grid(row=0, column=2, sticky="nsew")
            self.sync_btn.configure(state="normal")
        if render:
            self._schedule_render()

    def _update_controls(self):
        n = self.page_count
        self.page_total_lbl.configure(text=f"/ {n}")
        self.page_var.set(str(self.page_idx + 1) if n else "0")
        self.prev_btn.configure(state="normal" if self.page_idx > 0 else "disabled")
        self.next_btn.configure(state="normal" if self.page_idx + 1 < n else "disabled")
        self.open_ext_btn.configure(
            state="normal" if (self.trans_path or (self.src_path and self.src_path.is_file())) else "disabled")
        oc = self.orig_doc.page_count if self.orig_doc is not None else 0
        tc = self.trans_doc.page_count if self.trans_doc is not None else 0
        if oc and tc and oc != tc:
            self.warn_lbl.configure(text=t("pv_warn_pages", oc, tc))
        else:
            self.warn_lbl.configure(text="")
        self.zoom_lbl.configure(text=f"{round(self._last_scale * 100)}%")
        self.fit_var.set(self.zoom_mode == "fit")

    # ------------------------------------------------------------ nawigacja i zoom
    def go_page(self, idx):
        if not self.page_count:
            return
        idx = max(0, min(self.page_count - 1, idx))
        if idx != self.page_idx:
            self.page_idx = idx
            self._reset_scroll()
            self._update_controls()
            self._render()
        else:
            self.page_var.set(str(self.page_idx + 1))

    def prev_page(self):
        self.go_page(self.page_idx - 1)

    def next_page(self):
        self.go_page(self.page_idx + 1)

    def _jump_page(self, _e=None):
        try:
            n = int(self.page_var.get().strip())
        except ValueError:
            self.page_var.set(str(self.page_idx + 1) if self.page_count else "0")
            return
        self.go_page(n - 1)
        self.cv_focus()

    def zoom_fit(self):
        self.zoom_mode = "fit"
        self._render()

    def zoom_in(self):
        cur = self._last_scale
        nxt = next((z for z in _ZOOM_STEPS if z > cur + 0.03), _ZOOM_STEPS[-1])
        self.zoom_mode = "manual"
        self.zoom = nxt
        self._render()

    def zoom_out(self):
        cur = self._last_scale
        prv = next((z for z in reversed(_ZOOM_STEPS) if z < cur - 0.03), _ZOOM_STEPS[0])
        self.zoom_mode = "manual"
        self.zoom = prv
        self._render()

    def _on_zoom_wheel(self, event):
        if event.delta > 0:
            self.zoom_in()
        elif event.delta < 0:
            self.zoom_out()
        return "break"

    def _reset_scroll(self):
        for p in (self.orig_pane, self.trans_pane):
            p.cv.xview_moveto(0)
            p.cv.yview_moveto(0)

    def _mirror_scroll(self, src, axis):
        if not self.sync_var.get() or self._syncing or self.view_mode.get() != "side":
            return
        a = self.orig_pane.cv if src == "orig" else self.trans_pane.cv
        b = self.trans_pane.cv if src == "orig" else self.orig_pane.cv
        self._syncing = True
        try:
            if axis == "y":
                b.yview_moveto(a.yview()[0])
            else:
                b.xview_moveto(a.xview()[0])
        finally:
            self._syncing = False

    def _on_wheel(self, src, event, horiz=False):
        delta = event.delta
        if not delta:
            return "break"
        units = -int(delta / 120) if abs(delta) >= 120 else (-1 if delta > 0 else 1)
        if not W.IS_MAC:
            units *= 3
        pane = self.orig_pane if src == "orig" else self.trans_pane
        if horiz:
            pane.cv.xview_scroll(units, "units")
            self._mirror_scroll(src, "x")
        else:
            pane.cv.yview_scroll(units, "units")
            self._mirror_scroll(src, "y")
        return "break"

    def open_external(self):
        from .gui import open_path
        if self.trans_path and self.trans_path.exists():
            open_path(self.trans_path)
        elif self.src_path and self.src_path.exists():
            open_path(self.src_path)

    # ------------------------------------------------------------ renderowanie
    def _schedule_render(self, _e=None):
        if self._destroyed:
            return
        if self._resize_job is not None:
            self.after_cancel(self._resize_job)
        self._resize_job = self.after(60, self._render)

    def _trans_clip(self, orig_page, trans_page):
        """Gdy prawa strona pochodzi z pliku dwujęzycznego, wycinamy prawą połowę."""
        if not self.trans_is_bi:
            return None
        bp = trans_page.rect
        if orig_page is not None:
            x0 = min(orig_page.rect.width + _BI_GAP, bp.width * 0.9)
        else:
            x0 = bp.width / 2 + _BI_GAP / 2
        return fitz.Rect(x0, 0, bp.width, bp.height)

    def _render_page_image(self, page, scale, clip=None):
        rect = clip if clip is not None else page.rect
        w, h = max(1.0, rect.width), max(1.0, rect.height)
        s = min(scale, _MAX_PIX / max(w, h))
        pix = page.get_pixmap(matrix=fitz.Matrix(s, s), clip=clip,
                              colorspace=fitz.csRGB, alpha=False)
        data = pix.tobytes("ppm")
        return tk.PhotoImage(master=self, data=data, format="ppm")

    def _compute_scale(self, orig_page, trans_rect):
        mode = self.view_mode.get()
        pad = round(24 * self.f)
        if self.zoom_mode != "fit":
            return self.zoom
        self.update_idletasks()
        if mode == "orig":
            cw, ch = self.orig_pane.cv.winfo_width(), self.orig_pane.cv.winfo_height()
        elif mode == "trans":
            cw, ch = self.trans_pane.cv.winfo_width(), self.trans_pane.cv.winfo_height()
        else:
            cw = min(self.orig_pane.cv.winfo_width(), self.trans_pane.cv.winfo_width())
            ch = min(self.orig_pane.cv.winfo_height(), self.trans_pane.cv.winfo_height())
        if cw < 40 or ch < 40:
            return 1.0
        avail_w = max(80, cw - 2 * pad)
        avail_h = max(80, ch - 2 * pad)
        sizes = []
        if orig_page is not None and mode in ("side", "orig"):
            sizes.append((orig_page.rect.width, orig_page.rect.height))
        if trans_rect is not None and mode in ("side", "trans"):
            sizes.append((trans_rect.width, trans_rect.height))
        if not sizes:
            return 1.0
        rw = max(s[0] for s in sizes)
        rh = max(s[1] for s in sizes)
        return max(0.2, min(3.0, min(avail_w / max(rw, 1.0), avail_h / max(rh, 1.0))))

    def _render(self):
        self._resize_job = None
        if self._destroyed or not self.winfo_exists():
            return
        pad = round(20 * self.f)

        # bieżąca strona oryginału
        orig_page = None
        if self.orig_doc is not None and 0 <= self.page_idx < self.orig_doc.page_count:
            orig_page = self.orig_doc[self.page_idx]

        # bieżąca strona przekładu (z pliku albo z podglądu na żywo)
        trans_page = None
        trans_clip = None
        live_doc = None
        right_kind = "none"         # "file" / "bi" / "live" / "none"
        if self.trans_doc is not None:
            if 0 <= self.page_idx < self.trans_doc.page_count:
                trans_page = self.trans_doc[self.page_idx]
                trans_clip = self._trans_clip(orig_page, trans_page)
                right_kind = "bi" if self.trans_is_bi else "file"
            else:
                right_kind = "missing_page"
        elif self.page_idx in self._live_pages:
            try:
                live_doc = fitz.open(stream=self._live_pages[self.page_idx], filetype="pdf")
                trans_page = live_doc[0]
                right_kind = "live"
            except Exception:
                live_doc = None

        try:
            trans_rect = (trans_clip if trans_clip is not None else trans_page.rect) if trans_page is not None else None
            scale = self._compute_scale(orig_page, trans_rect)
            self._last_scale = scale

            # lewa strona (oryginał)
            orig_hdr = t("pv_orig_hdr")
            if orig_page is not None:
                orig_hdr = f"{t('pv_orig_hdr')} · {t('pv_page_of', self.page_idx + 1)}"
                try:
                    img = self._render_page_image(orig_page, scale)
                    self.orig_pane.show_image(img, pad)
                except Exception:
                    self._show_msg_card(self.orig_pane, t("pv_render_err"), "")
            elif self.orig_err:
                self._show_msg_card(self.orig_pane, self.orig_err, "")
            elif self.trans_doc is not None:
                self._show_msg_card(self.orig_pane, t("pv_no_page", self.page_idx + 1), "")
            else:
                self.orig_pane.clear()
            self.orig_pane.set_header(orig_hdr)

            # prawa strona (przekład / karta podglądu na żywo)
            actions = []
            if right_kind in ("file", "bi", "live"):
                if right_kind == "file":
                    hdr = f"{t('pv_trans_hdr')} · {self.trans_path.name}" if self.trans_path else t("pv_trans_hdr")
                elif right_kind == "bi":
                    hdr = t("pv_trans_bi")
                else:
                    hdr = t("pv_trans_live")
                    actions.append(lambda p: W.paint(tk.Button(
                        p, text=t("pv_tr_again"), relief="flat", bd=0, highlightthickness=0,
                        font=self.f_small, padx=round(8 * self.f), pady=round(2 * self.f),
                        cursor="hand2", activebackground=W.HOVER, activeforeground=W.ACCENT_TEXT,
                        command=self._start_live_page),
                        bg="SIDEBAR_BG", fg="ACCENT_TEXT"))
                try:
                    img = self._render_page_image(trans_page, scale, clip=trans_clip)
                    self.trans_pane.show_image(img, pad)
                except Exception:
                    self._show_msg_card(self.trans_pane, t("pv_render_err"), "")
                self.trans_pane.set_header(hdr, actions)
            elif right_kind == "missing_page":
                self.trans_pane.set_header(t("pv_trans_hdr"))
                self._show_msg_card(self.trans_pane, t("pv_no_page", self.page_idx + 1), "")
            else:
                self.trans_pane.set_header(t("pv_trans_hdr"))
                self._show_live_card()
        finally:
            if live_doc is not None:
                live_doc.close()

        self._update_controls()

    def _show_msg_card(self, pane, title, desc):
        s = lambda v: round(v * self.f)          # noqa: E731
        card = _DocCard(pane.cv, radius=s(12), pad=s(20))
        ttk.Label(card.inner, text=title, style="CardHead.TLabel",
                  wraplength=s(340), justify="center").pack()
        if desc:
            ttk.Label(card.inner, text=desc, style="CardSub.TLabel",
                      wraplength=s(340), justify="center").pack(pady=(s(6), 0))
        pane.show_overlay(card)

    def _show_live_card(self):
        from .gui import ProgressLine
        s = lambda v: round(v * self.f)          # noqa: E731
        self._stop_pulse()
        self._live_bar = None
        card = _DocCard(self.trans_pane.cv, radius=s(12), pad=s(24))
        inner = card.inner
        n = self.page_idx + 1

        if self._live_busy_page == self.page_idx:
            ttk.Label(inner, text=t("pv_translating", n), style="CardHead.TLabel").pack()
            bar = ProgressLine(inner, self.f, width=s(260))
            W.paint(bar, bg="CARD_BG")
            bar.pack(fill="x", pady=(s(14), s(4)))
            self._live_bar = bar
            self._pulse()
        elif self.app.running:
            ttk.Label(inner, text=t("pv_no_trans_title"), style="CardHead.TLabel",
                      wraplength=s(340), justify="center").pack()
            ttk.Label(inner, text=t("pv_busy"), style="CardSub.TLabel",
                      wraplength=s(340), justify="center").pack(pady=(s(8), 0))
        elif self.orig_doc is not None and 0 <= self.page_idx < self.orig_doc.page_count:
            ttk.Label(inner, text=t("pv_no_trans_title"), style="CardHead.TLabel",
                      wraplength=s(340), justify="center").pack()
            ttk.Label(inner, text=t("pv_no_trans_desc"), style="CardSub.TLabel",
                      wraplength=s(340), justify="center").pack(pady=(s(8), s(14)))
            err = self._live_errors.get(self.page_idx)
            if err:
                ttk.Label(inner, text=err, style="CardErr.TLabel",
                          wraplength=s(340), justify="center").pack(pady=(0, s(12)))
            btn_row = ttk.Frame(inner, style="Card.TFrame")
            btn_row.pack()
            ttk.Button(btn_row, text=t("pv_tr_page", n), style="Accent.TButton",
                       command=self._start_live_page).pack(side="left")
            if err and err == t("pv_need_key"):
                ttk.Button(btn_row, text=t("pv_open_settings"),
                           command=lambda: self.app.open_settings(focus="engine")).pack(
                               side="left", padx=(s(8), 0))
        else:
            ttk.Label(inner, text=t("pv_open_err"), style="CardHead.TLabel").pack()

        self.trans_pane.show_overlay(card)

    def _pulse(self):
        if self._destroyed or self._live_bar is None or not self._live_bar.winfo_exists():
            return
        bar = self._live_bar
        w = bar.winfo_width()
        h = bar.h
        if w >= 8:
            bar.delete("all")
            r = h // 2
            W.canvas_round_rect(bar, 0, 0, w, h, r, W.TRACK, W.CARD_BG)
            seg_w = max(h * 3, round(w * 0.28))
            x0 = round((w - seg_w) * self._pulse_frac)
            W.canvas_round_rect(bar, x0, 0, x0 + seg_w, h, r, W.ACCENT, W.TRACK)
        self._pulse_frac += 0.045 * self._pulse_dir
        if self._pulse_frac >= 1.0:
            self._pulse_frac, self._pulse_dir = 1.0, -1
        elif self._pulse_frac <= 0.0:
            self._pulse_frac, self._pulse_dir = 0.0, 1
        self._pulse_job = self.after(40, self._pulse)

    def _stop_pulse(self):
        if self._pulse_job is not None:
            try:
                self.after_cancel(self._pulse_job)
            except tk.TclError:
                pass
            self._pulse_job = None

    # ------------------------------------------------------------ podgląd strony na żywo
    def _cancel_live(self):
        self._live_stop.set()
        self._live_token += 1
        self._live_busy_page = None
        self._stop_pulse()

    def _start_live_page(self):
        if self.app.running or self.src_path is None or self.orig_doc is None:
            return
        self.app._ui_into_cfg()
        cfg = dict(self.app.cfg)
        eng_name = cfg.get("engine", "offline")
        if eng_name in ("deepl", "claude") and not cfg.get(f"{eng_name}_key"):
            self._live_errors[self.page_idx] = t("pv_need_key")
            self._render()
            return

        self._live_stop.set()
        self._live_stop = threading.Event()
        self._live_token += 1
        token = self._live_token
        page_idx = self.page_idx
        src = self.src_path
        stop = self._live_stop
        self._live_busy_page = page_idx
        self._live_errors.pop(page_idx, None)
        self._live_pages.pop(page_idx, None)
        self._render()

        def worker():
            cache = None
            try:
                log = lambda m: self.app.q.put(("log", m))      # noqa: E731
                tr_eng = make_translator(cfg, stop, log=log)
                if cfg.get("use_cache", True):
                    try:
                        cache = TranslationCache(settings.data_dir() / "cache.db")
                    except Exception:
                        cache = None
                engine = PdfTranslator(tr_eng, cache, cache_engine_id(cfg),
                                       log=log, stop_event=stop)
                pdf_bytes, _ = engine.translate_single_page(src, page_idx)
                self._live_q.put(("ok", token, page_idx, pdf_bytes))
            except InterruptedError:
                self._live_q.put(("cancel", token, page_idx, None))
            except Exception as e:
                self._live_q.put(("err", token, page_idx, str(e)))
            finally:
                if cache is not None:
                    try:
                        cache.close()
                    except Exception:
                        pass

        threading.Thread(target=worker, daemon=True).start()

    def _poll_live(self):
        if self._destroyed or not self.winfo_exists():
            return
        try:
            while True:
                kind, token, page_idx, payload = self._live_q.get_nowait()
                if token != self._live_token:
                    continue
                self._live_busy_page = None
                self._stop_pulse()
                if kind == "ok":
                    self._live_pages[page_idx] = payload
                    self._live_errors.pop(page_idx, None)
                elif kind == "err":
                    self._live_errors[page_idx] = payload or t("pv_live_err")
                if page_idx == self.page_idx:
                    self._render()
        except queue.Empty:
            pass
        self._poll_job = self.after(80, self._poll_live)

    # ------------------------------------------------------------ zamknięcie
    def close(self):
        if self._destroyed:
            return
        self._destroyed = True
        self._cancel_live()
        for job_attr in ("_resize_job", "_poll_job", "_pulse_job"):
            job = getattr(self, job_attr, None)
            if job is not None:
                try:
                    self.after_cancel(job)
                except tk.TclError:
                    pass
                setattr(self, job_attr, None)
        self._close_docs()
        self.app.preview_win = None
        try:
            self.destroy()
        except tk.TclError:
            pass
