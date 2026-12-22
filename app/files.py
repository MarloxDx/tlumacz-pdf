"""Pliki: które PDF-y dodać do listy, gdzie zapisać wynik i jak go nazwać.
Same zasady, bez okienek, więc łatwo je sprawdzić w testach."""
import hashlib
import os
import re
import sys
import unicodedata
from itertools import count
from pathlib import Path

from .i18n import LANG_NAMES, t, tr

BI_SUFFIXES = ("_dwujezyczny", "_bilingual")
_LANG = re.compile(r"\{lang\}", re.I)
_BAD_NAME = re.compile(r'[<>:"/\\|?*\x00-\x1f\x7f]')
_BAD_PATH = re.compile(r'[<>"|?*\x00-\x1f\x7f]')
_SKIP_DIRS = {"$recycle.bin", "system volume information", ".trash", ".trashes"}


# ------------------------------------------------------------ pola w ustawieniach
def expand_suffix(suffix, lang):
    """Wstawia kod języka w miejsce {lang} (wielkość liter bez znaczenia)."""
    return _LANG.sub(lambda m: lang or "", suffix or "")


def clean_suffix(text):
    """Dopisek w nazwie pliku → (dopisek, komunikat błędu albo None)."""
    s = _LANG.sub("{lang}", (text or "").strip("\r\n\t"))
    bad = _BAD_NAME.findall(s)
    if bad:
        shown = " ".join(dict.fromkeys(c for c in bad if c.isprintable()))
        return "", tr(f"Nazwa pliku nie może zawierać znaków: {shown or '⇥ ↵'}",
                      f"A file name can't contain: {shown or '⇥ ↵'}")
    return s, None


def clean_folder(text):
    """Folder na wyniki → (pełna ścieżka albo "", komunikat błędu albo None).
    Bez zaglądania na dysk: odłączony dysk sieciowy zatrzymałby okno."""
    s = (text or "").strip().strip('"').strip()
    if not s:
        return "", None
    s = os.path.expanduser(os.path.expandvars(s))
    if not os.path.isabs(s):
        ex = "C:\\Tłumaczenia" if os.name == "nt" else "~/Tłumaczenia"
        ex_en = "C:\\Translations" if os.name == "nt" else "~/Translations"
        return "", tr(f"Podaj pełną ścieżkę folderu, np. {ex}",
                      f"Enter the full folder path, e.g. {ex_en}")
    if os.name == "nt":
        bad = _BAD_PATH.findall(os.path.splitdrive(s)[1]) + re.findall(
            ":", os.path.splitdrive(s)[1])
        if bad:
            shown = " ".join(dict.fromkeys(c for c in bad if c.isprintable()))
            return "", tr(f"Nazwa folderu nie może zawierać znaków: {shown or '⇥ ↵'}",
                          f"A folder name can't contain: {shown or '⇥ ↵'}")
    return os.path.normpath(s), None


def ensure_folder(path):
    """Tworzy folder i sprawdza, czy da się w nim pisać (OSError, gdy nie).
    Tylko w wątku roboczym: przy odłączonym dysku sieciowym trwa to długo."""
    path = Path(path)
    path.mkdir(parents=True, exist_ok=True)
    probe = path / f".tlumaczpdf-{os.getpid()}.tmp"
    try:
        probe.touch()
    finally:
        try:
            probe.unlink()
        except OSError:
            pass


# ------------------------------------------------------------ dodawanie do listy
def file_key(path):
    """Jeden plik = jeden klucz, niezależnie od zapisu ścieżki (wielkość liter,
    krótkie nazwy 8.3, dowiązania)."""
    k = os.path.normcase(os.path.realpath(path))
    if sys.platform == "darwin":
        k = unicodedata.normalize("NFC", k).lower()
    return k


def _is_link(path):
    return os.path.islink(path) or getattr(os.path, "isjunction", lambda p: False)(path)


def find_pdfs(folder, skip=None, stop=None):
    """PDF-y z folderu i podfolderów. Pomija dowiązania (mogą się zapętlić),
    kosz, pliki pomocnicze macOS i podfolder `skip` (folder na wyniki)."""
    folder = os.path.abspath(folder)
    real = os.path.realpath(folder)
    skip = file_key(skip) if skip else None
    found = []
    for base, dirs, names in os.walk(folder):
        if stop is not None and stop.is_set():
            break
        here = os.path.join(real, os.path.relpath(base, folder))
        dirs[:] = sorted((d for d in dirs
                          if d.lower() not in _SKIP_DIRS and not _is_link(os.path.join(base, d))
                          and (skip is None or
                               os.path.normcase(os.path.normpath(os.path.join(here, d))) != skip)),
                         key=str.lower)
        found += [Path(base, n) for n in sorted(names, key=str.lower)
                  if n.lower().endswith(".pdf") and not n.startswith("._")]
    return found


def is_output(path, cfg, scan=False):
    """Czy to nasz wcześniejszy wynik? Przy przeglądaniu całego folderu (scan)
    wystarczy nazwa, przy wskazanych plikach obok musi leżeć oryginał."""
    path = Path(path)
    stem = path.stem
    bi = next((b for b in BI_SUFFIXES if stem.endswith(b)), "")
    base = stem[:-len(bi)] if bi else stem
    suffix = cfg.get("suffix") or ""
    if scan:
        now = expand_suffix(suffix, cfg.get("target_lang")).strip()
        if bi or (now and base.endswith(now)):
            return True
    if suffix.strip():
        codes = "|".join(c for c in LANG_NAMES if c != "auto")
        pattern = f"(?:{codes})".join(re.escape(p) for p in _LANG.split(suffix))
        m = re.search(f"{pattern}$", base)
        if m:
            base = base[:m.start()]
    return bool(base) and base != stem and path.with_name(f"{base}.pdf").is_file()


def collect(paths, cfg, known=(), stop=None):
    """To, co wskazał albo upuścił użytkownik → pliki do dodania.
    Zwraca listę [(plik, folder główny albo None)] i liczniki pominiętych:
    other (nie PDF), outputs (nasze wyniki), double (już na liście)."""
    known = set(known)
    skipped = {"other": 0, "outputs": 0, "double": 0}
    out_dir = cfg.get("output_dir") if cfg.get("output_mode") == "folder" else None
    paths = [Path(p) for p in paths]
    picked = []
    for p in paths:
        if p.is_dir():
            picked += [(f, p, True) for f in find_pdfs(p, skip=out_dir, stop=stop)]
        elif p.suffix.lower() == ".pdf" and p.is_file():
            picked.append((p, None, False))
        else:
            skipped["other"] += 1
    new = []
    for p, root, scan in picked:
        if stop is not None and stop.is_set():
            break
        # jeden wskazany plik dodajemy zawsze, nawet jeśli to nasz wynik
        if (scan or len(paths) > 1) and is_output(p, cfg, scan):
            skipped["outputs"] += 1
            continue
        k = file_key(p)
        if k in known:
            skipped["double"] += 1
            continue
        known.add(k)
        new.append((p, root))
    return new, skipped


# ------------------------------------------------------------ nazwy wyników
def to_folder(cfg):
    return cfg.get("output_mode") == "folder" and bool(cfg.get("output_dir"))


def out_path(path, root, cfg, n=1):
    """Plik z przekładem. `root` to folder dodany w całości: w folderze na
    wyniki odtwarzamy jego podfoldery."""
    path = Path(path)
    number = f" ({n})" if n > 1 else ""
    name = f"{path.stem}{number}{expand_suffix(cfg.get('suffix'), cfg.get('target_lang'))}.pdf"
    if not to_folder(cfg):
        return path.parent / name
    base = Path(cfg["output_dir"])
    if root:
        try:
            return base / path.parent.relative_to(root) / name
        except ValueError:
            pass
    return base / name


def bi_path(dst):
    return dst.with_name(dst.stem + t("bi_suffix") + dst.suffix)


def targets(dst, cfg):
    """Pliki, które powstaną: przekład, wersja dwujęzyczna albo oba."""
    return {"bilingual": [bi_path(dst)], "both": [dst, bi_path(dst)]}.get(
        cfg.get("result"), [dst])


def fingerprint(path):
    """Krótki odcisk treści pliku. Zapisujemy go w wyniku, żeby rozpoznać,
    z którego oryginału powstał."""
    size = os.path.getsize(path)
    h = hashlib.sha256(str(size).encode())
    with open(path, "rb") as f:
        h.update(f.read(1 << 16))
        f.seek(max(0, size - (1 << 16)))
        h.update(f.read())
    return h.hexdigest()[:24]


def plan(path, root, cfg, taken, source_of=lambda p: None):
    """Nazwa wyniku, która niczego nie nadpisze: ani innego pliku z listy
    (`taken`), ani przekładu innego dokumentu o tej samej nazwie. Zajęta?
    Bierzemy „raport (2)_pl.pdf”. Dopisuje wybrane nazwy do `taken`.
    `source_of(plik)` zwraca odcisk oryginału zapisany w istniejącym wyniku."""
    mine = None
    for n in count(1):
        dst = out_path(path, root, cfg, n)
        res = targets(dst, cfg)
        keys = [file_key(p) for p in res]
        if any(k in taken for k in keys):
            continue
        if to_folder(cfg):
            made_from = [source_of(p) for p in res if p.exists()]
            if any(made_from):
                mine = mine or fingerprint(path)
                if any(m and m != mine for m in made_from):
                    continue
        taken.update(keys)
        return dst, res
