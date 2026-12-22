"""Wbudowany tłumacz offline: otwarte modele OPUS-MT (pakiety Argos Translate)
uruchamiane lokalnie przez CTranslate2. Bez internetu, bez kluczy, bez opłat
i bez limitów znaków. Model angielski→polski jest dołączony do instalatora.
Inne pary języków program pobiera raz (z indeksu Argos) i trzyma w
%APPDATA%\\TlumaczPDF\\modele. Gdy nie ma modelu bezpośredniego, tłumaczy
przez angielski (np. niemiecki→angielski→polski)."""
import codecs
import json
import os
import re
import shutil
import sys
import tempfile
import threading
import time
import zipfile
import zlib
from pathlib import Path

import requests

from .i18n import tr
from .translators import CONNECT, TranslationFailed, TranslatorError, _why, stopped

INDEX_URL = "https://raw.githubusercontent.com/argosopentech/argospm-index/main/index.json"

# granica zdania: znak końca + spacja + początek nowego zdania
_SENT = re.compile(r"(?<=[.!?…])\s+(?=[\"'“‘(\[]?[A-ZĄĆĘŁŃÓŚŹŻА-ЯÄÖÜÀ-Þ0-9])")
_CLAUSE = re.compile(r"(?<=[,;:])\s+")
_PROTECT = [r"\S+@\S+\.\w+", r"(?:https?://|www\.)\S+"]
# adresy e-mail i www model by przekręcił, więc na czas tłumaczenia
# zamieniamy je na znaczniki XQ1, XQ2… (model zostawia je bez zmian). Prawdziwe
# „XQ1” w tekście też chowamy, żeby nie zamieniło się w cudzy adres.
_KEEP = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+|(?:https?://|www\.)[^\s<>\"]+[^\s<>\".,;:!?)]"
                   r"|XQ\s?\d+")
_MARK = re.compile(r"XQ\s?(\d+)")
# pismo i symbole, których model nie zna (wzory, strzałki, greka, chiński…):
# model by je zgubił albo zmyślił, więc przenosimy je bez zmian – chyba że
# to właśnie język źródłowy (greka przy el, chiński przy zh itd.)
_SYMBOLS = ("\u2070-\u209f\u2100-\u214f\u2190-\u23ff\u25a0-\u25ff\u27c0-\u27ff"
            "\u2900-\u2aff\U0001d400-\U0001d7ff")
_GREEK = "\u0370-\u03ff\u1f00-\u1fff"
_CJK = ("\u2e80-\u2fdf\u3000-\u30ff\u3100-\u31ff\u3400-\u4dbf\u4e00-\u9fff"
        "\uac00-\ud7af\uf900-\ufaff\uff00-\uffef")


def _keep_pattern(source):
    chars = _SYMBOLS
    if source != "el":
        chars += _GREEK
    if source not in ("zh", "zt", "ja", "ko"):
        chars += _CJK
    run = f"[{chars}]+(?:\\s*[{chars}]+)*"
    return re.compile(f"{_KEEP.pattern}|{run}")


# Modele OPUS-MT nie znają pauzy i półpauzy: gubią je albo wstawiają w ich
# miejsce zmyślone słowa („Treasury—Internal” → „Incorporation”). Na czas
# tłumaczenia zamieniamy je na zwykły dywiz, a w wyniku przywracamy półpauzę.
_EM = re.compile(r"\s*[\u2014\u2015]\s*")
_EN_SPACED = re.compile(r"\s+\u2013\s*|\s*\u2013\s+")
_SPACED_HYPHEN = re.compile(r"(?<=\S) - (?=\S)")
_SUP = "\u00b9\u00b2\u00b3\u2070-\u209f"


def _dashes_in(s):
    s = _EN_SPACED.sub(" - ", _EM.sub(" - ", s))
    return s.replace("\u2013", "-").strip()           # zakresy: 10–20, 1–31


def _dashes_out(src, s):
    if re.search("[\u2014\u2015]|\\s\u2013|\u2013\\s", src):
        s = _SPACED_HYPHEN.sub(" \u2013 ", s)
    if re.search(r"\d\u2013\d", src):
        s = re.sub(r"(?<=\d)-(?=\d)", "\u2013", s)
    # „m²”, „r²”: model dokleja spację przed indeksem górnym
    if re.search(f"\\S[{_SUP}]", src) and not re.search(f"\\s[{_SUP}]", src):
        s = re.sub(f"(?<=\\S) +(?=[{_SUP}])", "", s)
    return s


MAX_PIECE = 400          # znaków na jedno wywołanie modelu (model ma limit ~512 tokenów)
BATCH = 48

_lock = threading.Lock()
_loaded = {}             # ścieżka modelu -> _Model (ładowany raz na uruchomienie programu)


def bundled_dir():
    base = getattr(sys, "_MEIPASS", Path(__file__).resolve().parent.parent)
    return Path(base) / "models"


def user_dir():
    from .settings import data_dir
    d = data_dir() / "modele"
    d.mkdir(parents=True, exist_ok=True)
    return d


def _installed():
    """(z, na) -> folder modelu, dla modeli dołączonych i pobranych."""
    found = {}
    for base in (user_dir(), bundled_dir()):
        if not base.is_dir():
            continue
        for meta in base.glob("*/metadata.json"):
            try:
                m = json.loads(meta.read_text(encoding="utf-8"))
                found[(m["from_code"], m["to_code"])] = meta.parent
            except Exception:
                continue
    return found


def _index():
    """Spis modeli z sieci: (z, na) → opis pakietu."""
    r = requests.get(INDEX_URL, timeout=(CONNECT, 30))
    r.raise_for_status()
    found = {(p["from_code"], p["to_code"]): p for p in r.json()
             if isinstance(p, dict) and p.get("from_code") and p.get("to_code")}
    if not found:
        raise ValueError("empty index")
    return found


def _get_index():
    try:
        return _index()
    except (requests.RequestException, ValueError, TypeError) as e:
        raise TranslatorError(tr(
            f"Nie udało się pobrać listy modeli offline: {_why(e)}.",
            f"Couldn't download the list of offline models: {_why(e)}.")) from e


def _check(stop_event):
    if stop_event is not None and stop_event.is_set():
        raise stopped()


def _clean_leftovers(dest):
    """Usuwa resztki pobierania przerwanego np. wyłączeniem komputera."""
    for d in dest.glob("pobieranie-*"):
        try:
            newest = max(p.stat().st_mtime for p in (d, *d.glob("*")))
            if time.time() - newest > 3600:         # świeże może należeć do drugiego okna
                shutil.rmtree(d, ignore_errors=True)
        except OSError:
            continue


def _fetch(url, zpath, log, stop_event):
    with requests.get(url, stream=True, timeout=(CONNECT, 60)) as r:
        r.raise_for_status()
        total = int(r.headers.get("content-length") or 0)
        done = step = 0
        with open(zpath, "wb") as f:
            for chunk in r.iter_content(1 << 16):
                _check(stop_event)
                f.write(chunk)
                done += len(chunk)
                if total and done * 20 // total > step:
                    step = done * 20 // total
                    log(tr("   pobrano {}%", "   downloaded {}%").format(min(100, step * 5)))
    if not zipfile.is_zipfile(zpath):               # np. strona z komunikatem albo ucięty plik
        raise ValueError("not a zip")


def _unpack(zpath, out, dest):
    out.mkdir()
    damaged = tr("Uszkodzony pakiet modelu.", "Damaged model package.")
    try:
        with zipfile.ZipFile(zpath) as z:
            for name in z.namelist():               # ochrona przed ścieżkami typu ../
                if not (out / name).resolve().is_relative_to(out.resolve()):
                    raise TranslatorError(damaged)
            z.extractall(out)
    except (zipfile.BadZipFile, zlib.error, EOFError, RuntimeError, ValueError) as e:
        raise TranslatorError(damaged) from e
    metas = list(out.glob("*/metadata.json"))
    if not metas:
        raise TranslatorError(tr("Pakiet modelu nie ma pliku metadata.json.", "Model package has no metadata.json file."))
    final = dest / metas[0].parent.name
    if final.exists():
        shutil.rmtree(final)
    shutil.move(str(metas[0].parent), str(final))
    return final


def download(src, tgt, dest=None, log=None, index=None, stop_event=None):
    """Pobiera model src→tgt do folderu dest i zwraca ścieżkę modelu."""
    log = log or (lambda m: None)
    dest = Path(dest) if dest else user_dir()
    index = index or _get_index()
    links = [u for u in (index.get((src, tgt)) or {}).get("links") or []
             if isinstance(u, str) and u.lower().startswith(("https://", "http://"))]
    if not links:
        raise TranslatorError(tr(f"Brak modelu offline {src}→{tgt}.", f"No offline model for {src}→{tgt}."))
    log(tr(f"Pobieranie modelu offline {src}→{tgt} (jednorazowo, ok. 80–100 MB)…",
           f"Downloading offline model {src}→{tgt} (one time, about 80–100 MB)…"))
    tmp = None
    try:
        dest.mkdir(parents=True, exist_ok=True)
        _clean_leftovers(dest)
        tmp = Path(tempfile.mkdtemp(prefix=f"pobieranie-{os.getpid()}-", dir=dest))
        for attempt in range(1, 4):                 # kolejne próby: kolejne serwery z listy
            try:
                _fetch(links[(attempt - 1) % len(links)], tmp / "model.zip", log, stop_event)
                break
            except (requests.RequestException, ValueError) as e:
                if attempt == 3:
                    raise TranslatorError(tr(
                        f"Nie udało się pobrać modelu offline {src}→{tgt}: {_why(e)}.",
                        f"Couldn't download the offline model {src}→{tgt}: {_why(e)}.")) from e
                log(tr("   … pobieranie przerwane, próbuję jeszcze raz",
                       "   … the download broke off, trying again"))
                for _ in range(10):
                    _check(stop_event)
                    time.sleep(0.2)
        final = _unpack(tmp / "model.zip", tmp / "x", dest)
    except InterruptedError:
        raise
    except OSError as e:
        raise TranslatorError(tr(
            f"Nie udało się zapisać modelu offline w {dest}: {e.strerror or e}",
            f"Couldn't save the offline model in {dest}: {e.strerror or e}")) from e
    finally:
        if tmp is not None:
            shutil.rmtree(tmp, ignore_errors=True)
    log(tr(f"Model {src}→{tgt} gotowy.", f"Model {src}→{tgt} ready."))
    return final


def missing(src, tgt):
    """Czy ta para języków wymaga najpierw pobrania modelu?"""
    have = _installed()
    return (src, tgt) not in have and not ((src, "en") in have and ("en", tgt) in have)


def _route(src, tgt, log, stop_event=None):
    """Lista folderów modeli tworzących łańcuch src→tgt (najwyżej przez angielski)."""
    if src == tgt:
        raise TranslatorError(tr("Język źródłowy i docelowy są takie same.", "Source and target languages are the same."))
    have = _installed()
    if (src, tgt) in have:
        return [have[(src, tgt)]]
    if src != "en" and tgt != "en" and (src, "en") in have and ("en", tgt) in have:
        return [have[(src, "en")], have[("en", tgt)]]
    try:
        index = _index()
    except (requests.RequestException, ValueError, TypeError) as e:
        raise TranslatorError(tr(
            f"Modelu offline {src}→{tgt} nie ma jeszcze na komputerze, a do jego jednorazowego "
            f"pobrania potrzebny jest internet. ({_why(e)})",
            f"The offline model {src}→{tgt} is not on this computer yet, and the one-time "
            f"download needs an internet connection. ({_why(e)})")) from e
    kw = {"log": log, "index": index, "stop_event": stop_event}
    if (src, tgt) in index:
        return [download(src, tgt, **kw)]
    if (src, "en") in index and ("en", tgt) in index:
        return [have.get((src, "en")) or download(src, "en", **kw),
                have.get(("en", tgt)) or download("en", tgt, **kw)]
    raise TranslatorError(tr(f"Tłumacz offline nie obsługuje pary {src}→{tgt}. Wybierz inny silnik.",
                             f"The offline translator does not support {src}→{tgt}. Choose another engine."))


def _no_memory(e):
    return isinstance(e, MemoryError) or "alloc" in str(e).lower()


class _Model:
    def __init__(self, path):
        import ctranslate2
        self.path = Path(path)
        meta = json.loads((self.path / "metadata.json").read_text(encoding="utf-8"))
        self.prefix = meta.get("target_prefix") or None
        self.keep = _keep_pattern(meta.get("from_code", ""))
        self.tr = ctranslate2.Translator(
            str(self.path / "model"), device="cpu", compute_type="int8",
            inter_threads=1, intra_threads=max(1, min(8, os.cpu_count() or 4)))
        self.sp = self.bpe = None
        if (self.path / "sentencepiece.model").exists():
            import sentencepiece
            # treść zamiast ścieżki: działa też w folderach z polskimi i obcymi literami
            self.sp = sentencepiece.SentencePieceProcessor(
                model_proto=(self.path / "sentencepiece.model").read_bytes())
        elif (self.path / "bpe.model").exists():
            from sacremoses import MosesDetokenizer, MosesTokenizer
            from subword_nmt.apply_bpe import BPE
            self.mt = MosesTokenizer(lang=meta.get("from_code", "en"))
            self.md = MosesDetokenizer(lang=meta.get("to_code", "pl"))
            with codecs.open(str(self.path / "bpe.model"), encoding="utf-8") as f:
                self.bpe = BPE(f)
        else:
            raise TranslatorError(tr(f"Nieznany format modelu w {self.path.name}.", f"Unknown model format in {self.path.name}."))

    def _enc(self, s):
        if self.sp is not None:
            return self.sp.encode(s, out_type=str)
        tok = self.mt.tokenize(s, escape=True, aggressive_dash_splits=True,
                               protected_patterns=_PROTECT)
        return self.bpe.process_line(" ".join(tok)).split()

    def _dec(self, toks):
        if self.sp is not None:
            return self.sp.decode(toks)
        text = " ".join(toks).replace("@@ ", "").replace("@@", "")
        text = text.replace(" @-@ ", "-").replace("@-@", "-")
        return self.md.detokenize(text.split(), unescape=True)

    def _hide(self, s):
        kept = []

        def sub(m):
            kept.append(m.group(0))
            return f"XQ{len(kept)}"
        return getattr(self, "keep", _KEEP).sub(sub, s), kept

    @staticmethod
    def _restore(s, kept):
        if not kept:
            return s
        used = set()

        def sub(m):
            n = int(m.group(1))
            if 1 <= n <= len(kept):
                used.add(n)
                return kept[n - 1]
            return m.group(0)
        s = _MARK.sub(sub, s)
        lost = [k for n, k in enumerate(kept, 1) if n not in used]
        return f"{s} {' '.join(lost)}".strip() if lost else s   # nic nie może zginąć

    def _run(self, toks, kw, size=BATCH):
        """Uruchamia model; gdy brakuje pamięci, liczy mniejszymi porcjami."""
        try:
            return self.tr.translate_batch(toks, beam_size=2, max_batch_size=size,
                                           max_decoding_length=512, **kw)
        except (MemoryError, RuntimeError) as e:
            if not _no_memory(e):
                raise
            if size == 1:
                raise TranslationFailed(tr(
                    "Zabrakło pamięci komputera. Zamknij część programów i spróbuj ponownie.",
                    "The computer ran out of memory. Close some programs and try again.")) from e
        return self._run(toks, kw, max(1, size // 8))

    def translate(self, sents, stop_event=None):
        out = []
        for i in range(0, len(sents), BATCH):
            _check(stop_event)
            part = sents[i:i + BATCH]
            hidden = [self._hide(_dashes_in(s)) for s in part]
            toks = [self._enc(h) for h, _ in hidden]
            kw = {}
            if self.prefix:
                kw["target_prefix"] = [[self.prefix]] * len(toks)
            res = self._run(toks, kw)
            for src, r, (_, kept) in zip(part, res, hidden):
                hyp = r.hypotheses[0]
                if self.prefix and hyp[:1] == [self.prefix]:
                    hyp = hyp[1:]
                out.append(_dashes_out(src, self._restore(self._dec(hyp), kept)))
        return out


def _load(path):
    try:
        return _Model(path)
    except TranslatorError:
        raise
    except Exception as e:
        if _no_memory(e):
            raise TranslatorError(tr(
                "Zabrakło pamięci komputera na model offline. Zamknij część programów i spróbuj ponownie.",
                "Not enough memory for the offline model. Close some programs and try again.")) from e
        if Path(path).parent == user_dir():         # pobrany: usuń, a program pobierze go od nowa
            shutil.rmtree(path, ignore_errors=True)
            raise TranslatorError(tr(
                "Pobrany model offline był uszkodzony, więc go usunięto. Uruchom tłumaczenie jeszcze "
                "raz, a program pobierze go ponownie.",
                "The downloaded offline model was damaged, so it was removed. Start the translation "
                "again and the app will download a fresh copy.")) from e
        raise TranslatorError(tr(
            f"Wbudowany model offline jest uszkodzony. Zainstaluj program jeszcze raz. ({e})",
            f"The built-in offline model is damaged. Please reinstall the app. ({e})")) from e


def load_chain(src, tgt, log=None, stop_event=None):
    log = log or (lambda m: None)
    with _lock:
        chain = []
        for path in _route(src, tgt, log, stop_event):
            key = str(path)
            if key not in _loaded:
                _loaded[key] = _load(path)
            chain.append(_loaded[key])
        return chain


def _pieces(sentence):
    """Bardzo długie zdanie dzielimy na krótsze kawałki (po przecinkach,
    a w ostateczności po słowach), żeby model niczego nie uciął."""
    if len(sentence) <= MAX_PIECE:
        return [sentence]
    out, cur = [], ""
    for part in _CLAUSE.split(sentence):
        while len(part) > MAX_PIECE:                 # brak przecinków – po słowach
            cut = part.rfind(" ", 0, MAX_PIECE)
            cut = cut if cut > 0 else MAX_PIECE
            if cur:
                out.append(cur)
                cur = ""
            out.append(part[:cut])
            part = part[cut:].strip()
        if cur and len(cur) + 1 + len(part) > MAX_PIECE:
            out.append(cur)
            cur = ""
        cur = f"{cur} {part}".strip()
    if cur:
        out.append(cur)
    return out


def split_units(text):
    units = []
    for s in _SENT.split(text):
        s = s.strip()
        if s:
            units.extend(_pieces(s))
    return units
