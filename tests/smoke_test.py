"""Szybki test silnika (bez internetu): tworzy PDF z tekstem, obrazem,
tabelą i linkiem, tłumaczy "na niby" i sprawdza, że nic nie zginęło."""
import re
import shutil
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import pymupdf as fitz  # noqa: E402

from app.pdf_engine import PdfTranslator  # noqa: E402
from app.translators import Translator  # noqa: E402


class FakeTranslator(Translator):
    name = "fake"

    def translate_batch(self, texts):
        return ["Zażółć gęślą jaźń " + t for t in texts]


def build(path):
    doc = fitz.open()
    for n in range(3):
        p = doc.new_page()
        p.draw_rect(fitz.Rect(0, 0, p.rect.width, 60), color=None, fill=(0.1, 0.2, 0.4))
        p.insert_textbox(fitz.Rect(40, 14, 560, 58), f"Technical Report {n + 1}", fontsize=20,
                         fontname="hebo", color=(1, 1, 1))
        p.insert_textbox(fitz.Rect(40, 80, 290, 400), "The quick brown fox jumps over the lazy dog. " * 8,
                         fontsize=10, fontname="tiro", align=3)
        pix = fitz.Pixmap(fitz.csRGB, fitz.IRect(0, 0, 60, 40), 0)
        pix.set_rect(pix.irect, (30, 120, 200))
        p.insert_image(fitz.Rect(305, 80, 555, 240), pixmap=pix)
        for i, txt in enumerate(("Item", "Quantity", "Price")):
            r = fitz.Rect(40 + i * 170, 430, 210 + i * 170, 452)
            p.draw_rect(r, color=(0, 0, 0), width=0.6)
            p.insert_textbox(r + (4, 5, -4, 0), txt, fontsize=10, fontname="helv")
        p.insert_text((40, 700), "Contact support for more information.", fontsize=11)
        p.insert_link({"kind": fitz.LINK_URI, "from": fitz.Rect(40, 690, 400, 704),
                       "uri": "https://example.com"})
    doc[2].set_rotation(90)
    doc.save(path)


def main():
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    with tempfile.TemporaryDirectory() as d:
        src, dst = Path(d) / "test.pdf", Path(d) / "test - przetłumaczony.pdf"
        build(str(src))
        pages, segs = PdfTranslator(FakeTranslator()).translate_file(src, dst)
        out = fitz.open(str(dst))
        assert pages == 3 and segs > 10, (pages, segs)
        for i, p in enumerate(out):
            assert len(p.get_images()) == 1, f"strona {i + 1}: zgubiony obraz"
            assert len(p.get_links()) == 1, f"strona {i + 1}: zgubiony link"
            txt = p.get_text()
            assert "Zażółć gęślą jaźń" in txt, f"strona {i + 1}: brak polskich znaków"
        out.close()                      # Windows nie pozwoli usunąć otwartego pliku
        print(f"OK: {pages} stron, {segs} fragmentów, {dst.stat().st_size} B")
    test_long_text()
    test_split_text_edges()
    test_marks()
    test_runin_heading()
    test_leader_dots()
    test_footnote_marks()
    test_modes_and_bilingual()
    test_never_overwrite_source()
    test_rotation_forms_textlayer()
    test_clear_errors()
    test_lists_and_symbols()
    test_keystore()
    test_settings_secrets()
    test_offline()
    test_single_page_preview()


def test_long_text():
    """Długość tekstu nie może być przeszkodą: nic nie ginie przy dzieleniu."""
    from app.translators import split_text
    from app.offline import split_units
    word = "słowo"
    long_sentence = " ".join([word] * 3000)                  # 18 tys. znaków bez kropki
    for parts in (split_text(long_sentence, 4500), split_units(long_sentence)):
        assert all(len(p) <= 4500 for p in parts)
        assert " ".join(parts).split() == long_sentence.split()
    print("OK: długie teksty dzielone bez strat")


def test_split_text_edges():
    """split_text: brak spacji, bardzo długie słowa, limit mniejszy niż słowo."""
    from app.translators import split_text

    def nows(s):
        return re.sub(r"\s+", "", s)

    cases = [
        ("a" * 10000, 4500),                                   # brak spacji
        ("x" * 7000 + " krótkie słowa. " + "y" * 5000 + " koniec.", 4500),  # długie słowa
        ("Ala ma kota. " * 400, 4500),                         # wiele zdań
        ("hello world foo", 3),                                # limit < słowo
        ("ab cd", 1),
        ("supercalifragilistic expialidocious!", 5),
        ("wiodące spacje i\nnowa linia.\tTab. ", 7),          # segmenty silnika są bez wiodących spacji
        ("Koniec.", 7),                                         # dokładnie limit
        ("", 10),
    ]
    for text, limit in cases:
        parts = split_text(text, limit)
        assert all(len(p) <= limit for p in parts), (text[:40], limit, [len(p) for p in parts])
        assert nows("".join(parts)) == nows(text), (text[:40], limit, "zgubiono znaki")
        if text.strip():
            assert all(p.strip() for p in parts), (text[:40], limit, "pusta część")
        if all(len(w) <= limit for w in text.split()):        # słowa mieszczą się w limicie
            assert " ".join(parts).split() == text.split(), (text[:40], limit, "pocięte słowo")
    assert split_text("a" * 10000, 4500) == ["a" * 4500, "a" * 4500, "a" * 1000]
    print("OK: split_text – brak spacji, długie słowa, limit mniejszy niż słowo")


# ------------------------------------------------------------------ układ strony
MARK_CHARS = "∗*†‡"


class MarkDroppingTranslator(Translator):
    """Udaje prawdziwy silnik: zmienia tekst i (jak wiele silników) gubi
    gwiazdki i krzyżyki odsyłaczy."""
    name = "fake"

    def translate_batch(self, texts):
        out = []
        for t in texts:
            for m in MARK_CHARS:
                t = t.replace(m, "")
            out.append("PL " + t.strip())
        return out


def _translate_doc(doc, d, name, mode="translated"):
    src, dst = Path(d) / f"{name}.pdf", Path(d) / f"{name}_pl.pdf"
    doc.save(str(src))
    doc.close()
    PdfTranslator(MarkDroppingTranslator()).translate_file(src, dst, mode=mode)
    return src, dst


def _spans(page):
    for b in page.get_text("dict")["blocks"]:
        for ln in b.get("lines", []):
            for sp in ln["spans"]:
                yield ln, sp


def _is_bold_span(sp):
    return bool(sp["flags"] & 16) or "bold" in sp["font"].lower()


def test_marks():
    """split_marks / _safe_text i zachowanie gwiazdki po nazwisku."""
    from app.pdf_engine import split_marks, _safe_text
    assert split_marks("∗Equal contribution") == ("∗", "Equal contribution", "")
    assert split_marks("Ashish Vaswani∗") == ("", "Ashish Vaswani", "∗")
    assert split_marks("†Work performed while at Google Brain.") == ("†", "Work performed while at Google Brain.", "")
    assert split_marks("Plain text") == ("", "Plain text", "")
    assert split_marks("∗") == ("", "∗", "")                     # sam znak – nie zdejmujemy

    class NoStarFont:
        def has_glyph(self, cp):
            return 0 if cp == 0x2217 else 1

    class FullFont:
        def has_glyph(self, cp):
            return 1

    assert _safe_text("Vaswani∗", NoStarFont()) == "Vaswani*"
    assert _safe_text("Vaswani∗", FullFont()) == "Vaswani∗"
    assert _safe_text("Zażółć", NoStarFont()) == "Zażółć"
    helv = fitz.Font("helv")
    if not helv.has_glyph(0x2217):
        assert _safe_text("a∗b", helv) == "a*b"

    # gwiazdka po nazwisku przetrwa tłumaczenie, choć tłumacz ją gubi
    doc = fitz.open()
    p = doc.new_page()
    tw = fitz.TextWriter(p.rect)
    tiro = fitz.Font("tiro")
    tw.append((72, 100), "Ashish Vaswani∗", font=tiro, fontsize=11)
    tw.append((300, 100), "Noam Shazeer∗", font=tiro, fontsize=11)
    tw.append((72, 700), "∗Equal contribution. Listing order is random.", font=tiro, fontsize=9)
    tw.write_text(p)
    with tempfile.TemporaryDirectory() as d:
        _, dst = _translate_doc(doc, d, "marks")
        out = fitz.open(str(dst))
        txt = out[0].get_text()
        out.close()
    for want in ("PL Ashish Vaswani", "PL Noam Shazeer", "PL Equal contribution"):
        assert want in txt.replace("\xa0", " "), (want, txt)
    t = txt.replace("\xa0", " ")
    assert re.search(r"Vaswani[∗*]", t) and re.search(r"Shazeer[∗*]", t), t
    assert re.search(r"[∗*]\s*PL Equal contribution", t), t
    print("OK: znaki odsyłaczy (∗) zachowane po tłumaczeniu")


def test_runin_heading():
    """Pogrubiony nagłówek „Encoder:” w pierwszej linii akapitu: akapit
    dostaje wcięcie i link do nagłówka, a po tłumaczeniu pierwsza linia
    akapitu nie nachodzi na przetłumaczony nagłówek."""
    from app.pdf_engine import extract_segments
    doc = fitz.open()
    p = doc.new_page()
    head = "Encoder:"
    x0, size = 72, 10
    hw = fitz.get_text_length(head, fontname="tibo", fontsize=size)
    p.insert_text((x0, 100), head, fontname="tibo", fontsize=size)
    p.insert_text((x0 + hw + size, 100),                     # odstęp 1 em, jak w LaTeX \paragraph
                  "The encoder is composed of a stack of six identical layers and each",
                  fontname="tiro", fontsize=size)
    p.insert_text((x0, 111), "layer has two sub-layers. The first is a multi-head self-attention mechanism,",
                  fontname="tiro", fontsize=size)
    p.insert_text((x0, 122), "and the second is a simple, position-wise fully connected feed-forward network.",
                  fontname="tiro", fontsize=size)

    segs = extract_segments(p)
    heads = [s for s in segs if s.text == head]
    paras = [s for s in segs if s.text.startswith("The encoder")]
    assert len(heads) == 1 and len(paras) == 1, [s.text for s in segs]
    h, para = heads[0], paras[0]
    assert h.bold and h.lines == 1 and h.is_runin, (h.bold, h.lines, h.is_runin)
    assert para.lines == 3 and para.indent > 0, (para.lines, para.indent)
    assert para.runin is h, "akapit nie wskazuje nagłówka"
    assert abs(para.rect.x0 - x0) < 1, para.rect

    with tempfile.TemporaryDirectory() as d:
        _, dst = _translate_doc(doc, d, "runin")
        out = fitz.open(str(dst))
        spans = list(_spans(out[0]))
        out.close()
    hs = [sp for _, sp in spans if _is_bold_span(sp) and "Encoder:" in sp["text"]]
    assert len(hs) == 1, [(sp["font"], sp["text"]) for _, sp in spans]
    hb = fitz.Rect(hs[0]["bbox"])
    assert "PL" in hs[0]["text"], hs[0]["text"]
    cy = (hb.y0 + hb.y1) / 2
    first = [fitz.Rect(sp["bbox"]) for _, sp in spans
             if not _is_bold_span(sp) and sp["text"].strip()
             and abs((sp["bbox"][1] + sp["bbox"][3]) / 2 - cy) < size * 0.4]
    assert first, "brak pierwszej linii akapitu obok nagłówka"
    for r in first:
        overlap = min(hb.x1, r.x1) - max(hb.x0, r.x0)
        assert overlap <= 0.5, f"akapit nachodzi na nagłówek: {hb} vs {r}"
    # kolejne linie zaczynają się na wysokości nagłówka (po lewej)
    below = [fitz.Rect(sp["bbox"]) for _, sp in spans
             if sp["text"].strip() and sp["bbox"][1] > hb.y1 - 1 and sp["bbox"][1] < hb.y1 + 3 * size]
    assert below and min(r.x0 for r in below) < hb.x0 + 3, below
    print("OK: nagłówek w linii akapitu („Encoder:”) – bez nachodzenia")


def test_leader_dots():
    """Kropki prowadzące na końcu linii nie mogą dołączać do akapitu poniżej."""
    from app.pdf_engine import extract_segments
    doc = fitz.open()
    p = doc.new_page()
    p.insert_text((72, 200), "Exempt payee code", fontname="hebo", fontsize=8)
    dots = ". " * 40
    p.insert_text((160, 200), dots.strip(), fontname="helv", fontsize=8)
    para1 = "The requester must provide the identification number on this line and must sign"
    para2 = "the form before sending it back to the office that requested the information."
    p.insert_text((72, 210), para1, fontname="helv", fontsize=8)
    p.insert_text((72, 220), para2, fontname="helv", fontsize=8)
    # bez poprawki kropki (helv 8, nachodzą w poziomie na akapit) trafiłyby do akapitu
    dots_r = p.search_for(". . . . .")[0]
    para_w = fitz.get_text_length(para1, fontname="helv", fontsize=8)
    assert min(dots_r.x1, 72 + para_w) - dots_r.x0 > 0.5 * dots_r.width, "zły układ testu"

    segs = extract_segments(p)
    assert not any(". . ." in s.text for s in segs), [s.text for s in segs]
    paras = [s for s in segs if "requester" in s.text]
    assert len(paras) == 1 and paras[0].text.startswith("The requester"), [s.text for s in segs]
    assert paras[0].lines == 2 and paras[0].tight.y0 > 200, (paras[0].lines, paras[0].tight)
    assert any(s.text == "Exempt payee code" for s in segs), [s.text for s in segs]

    with tempfile.TemporaryDirectory() as d:
        _, dst = _translate_doc(doc, d, "dots")
        out = fitz.open(str(dst))
        txt = out[0].get_text().replace("\xa0", " ")
        hits = out[0].search_for("PL The requester")
        out.close()
    assert ". . . . . . . ." in txt, "kropki prowadzące zniknęły"
    assert hits and hits[0].y0 > 200 - 0.5, hits

    # etykieta tą samą czcionką co akapit też nie może się z nim skleić
    doc2 = fitz.open()
    p2 = doc2.new_page()
    p2.insert_text((72, 200), "Enter code", fontname="helv", fontsize=10)
    p2.insert_text((200, 200), ". . . . . . . . . . . . . . . . . . . .", fontname="helv", fontsize=10)
    p2.insert_text((72, 212), "The requester must provide the identification number on this line",
                   fontname="helv", fontsize=10)
    p2.insert_text((72, 224), "and must sign the form before sending it back to the office.",
                   fontname="helv", fontsize=10)
    texts = [s.text for s in extract_segments(p2)]
    assert "Enter code" in texts and any(x.startswith("The requester") for x in texts), texts
    print("OK: kropki prowadzące nie łączą się z akapitem poniżej")


def test_footnote_marks():
    """Linie przypisów zaczynające się od † / ‡ to nowe segmenty."""
    from app.pdf_engine import extract_segments
    doc = fitz.open()
    p = doc.new_page()
    p.insert_text((72, 300), "This paragraph is the last body paragraph before the footnotes start",
                  fontname="tiro", fontsize=9)
    p.insert_text((72, 311), "and it continues on a second line without any special marks.",
                  fontname="tiro", fontsize=9)
    tw = fitz.TextWriter(p.rect)
    tiro = fitz.Font("tiro")
    tw.append((72, 322), "†Work performed while at Google Brain.", font=tiro, fontsize=9)
    tw.append((72, 333), "‡Work performed while at Google Research.", font=tiro, fontsize=9)
    tw.write_text(p)

    segs = extract_segments(p)
    texts = [s.text for s in segs]
    body = [s for s in segs if s.text.startswith("This paragraph")]
    assert len(body) == 1 and body[0].lines == 2, texts
    assert "†" not in body[0].text and "‡" not in body[0].text, texts
    assert any(t.startswith("†Work performed") for t in texts), texts
    assert any(t.startswith("‡Work performed") for t in texts), texts
    assert not any("Brain" in t and "Research" in t for t in texts), texts

    with tempfile.TemporaryDirectory() as d:
        _, dst = _translate_doc(doc, d, "foot")
        out = fitz.open(str(dst))
        txt = out[0].get_text().replace("\xa0", " ")
        out.close()
    assert re.search(r"†\s*PL Work performed while at Google Brain", txt), txt
    assert re.search(r"‡\s*PL Work performed while at Google Research", txt), txt
    print("OK: przypisy † / ‡ jako osobne segmenty")


def test_modes_and_bilingual():
    """translate_file w trybach translated / bilingual / both + make_bilingual."""
    from app.pdf_engine import bilingual_path, make_bilingual
    gap = 18.0
    with tempfile.TemporaryDirectory() as d:
        d = Path(d)
        src = d / "doc.pdf"
        build(str(src))                                       # 3 strony, ostatnia obrócona
        a = fitz.open(str(src))
        src_sizes = [(pg.rect.width, pg.rect.height) for pg in a]
        a.close()

        def run(sub, mode, dst_name, bi_name=None):
            w = d / sub
            w.mkdir()
            dst = w / dst_name
            bi = w / bi_name if bi_name else None
            n, frags = PdfTranslator(FakeTranslator()).translate_file(src, dst, mode=mode, bilingual_dst=bi)
            assert n == 3 and frags > 10, (mode, n, frags)
            return w, dst, bi

        def check_bilingual(path):
            doc = fitz.open(str(path))
            try:
                assert doc.page_count == len(src_sizes), (path.name, doc.page_count)
                for i, (pg, (w, h)) in enumerate(zip(doc, src_sizes)):
                    assert abs(pg.rect.width - (2 * w + gap)) < 0.01, (i, pg.rect, w)
                    left = pg.get_text(clip=fitz.Rect(0, 0, w, pg.rect.height))
                    right = pg.get_text(clip=fitz.Rect(w + gap, 0, pg.rect.width, pg.rect.height))
                    assert "Technical Report" in left and "Zażółć" not in left, (i, left[:200])
                    assert "Zażółć gęślą jaźń" in right, (i, right[:200])
                    assert "Technical Report" in pg.get_text() and "Zażółć" in pg.get_text()
            finally:
                doc.close()

        def names(w):
            return sorted(p.name for p in w.iterdir())

        # translated
        w, dst, _ = run("t", "translated", "out.pdf")
        assert names(w) == ["out.pdf"], names(w)

        # bilingual bez bilingual_dst -> plik dwujęzyczny w dst, bez plików tymczasowych
        w, dst, _ = run("b1", "bilingual", "out.pdf")
        assert names(w) == ["out.pdf"], names(w)
        check_bilingual(dst)

        # bilingual z bilingual_dst -> tylko bilingual_dst
        w, dst, bi = run("b2", "bilingual", "out.pdf", "side.pdf")
        assert names(w) == ["side.pdf"], names(w)
        check_bilingual(bi)

        # both, domyślna nazwa <stem>_dwujezyczny.pdf
        w, dst, _ = run("both1", "both", "out.pdf")
        assert bilingual_path(dst).name == "out_dwujezyczny.pdf"
        assert names(w) == ["out.pdf", "out_dwujezyczny.pdf"], names(w)
        check_bilingual(bilingual_path(dst))
        t = fitz.open(str(dst))
        try:
            assert [(pg.rect.width, pg.rect.height) for pg in t] == src_sizes
            assert all(len(pg.get_links()) == 1 for pg in t)
        finally:
            t.close()

        # both z bilingual_dst
        w, dst, bi = run("both2", "both", "out.pdf", "side.pdf")
        assert names(w) == ["out.pdf", "side.pdf"], names(w)
        check_bilingual(bi)

        # przerwanie w połowie (Stop) -> żadnych plików, także tymczasowych
        import threading
        stop = threading.Event()
        w = d / "stop"
        w.mkdir()
        try:
            PdfTranslator(FakeTranslator(), stop_event=stop).translate_file(
                src, w / "out.pdf", mode="bilingual", on_page=lambda i, n: stop.set())
            raise AssertionError("przerwanie zignorowane")
        except InterruptedError:
            pass
        assert names(w) == [], names(w)

        # nieznany tryb
        try:
            PdfTranslator(FakeTranslator()).translate_file(src, d / "x.pdf", mode="nope")
            raise AssertionError("nieznany tryb przyjęty")
        except ValueError:
            pass

        # make_bilingual bezpośrednio: oryginał po lewej, przekład po prawej
        tr = d / "t" / "out.pdf"
        mb = make_bilingual(src, tr, d / "direct" / "bi.pdf")
        check_bilingual(mb)
        assert names(d / "direct") == ["bi.pdf"], names(d / "direct")
    print("OK: tryby translated / bilingual / both i plik dwujęzyczny")


# ------------------------------------------------------------------ klucze API
def test_never_overwrite_source():
    """Plik wynikowy wskazujący oryginał (także „Raport.PDF” vs „raport.pdf”)
    musi zostać odrzucony, a oryginał nietknięty."""
    with tempfile.TemporaryDirectory() as d:
        d = Path(d)
        src = d / "Raport.PDF"
        build(str(src))
        before = src.read_bytes()
        cases = [("translated", src, None), ("both", src, d / "Raport_bi.pdf"),
                 ("both", d / "inny.pdf", src), ("bilingual", d / "x.pdf", src)]
        if (d / "raport.pdf").exists():            # system plików bez rozróżniania wielkości liter
            cases += [("translated", d / "raport.pdf", None), ("both", d / "raport.pdf", d / "bi.pdf")]
        for mode, dst, bi in cases:
            try:
                PdfTranslator(FakeTranslator()).translate_file(src, dst, mode=mode, bilingual_dst=bi)
            except RuntimeError as e:
                assert "orygina" in str(e) or "original" in str(e), e
            else:
                raise AssertionError(f"{mode} {dst.name}: nie odrzucono nadpisania oryginału")
        assert src.read_bytes() == before, "oryginał został zmieniony"
        # sam dwujęzyczny: przekład roboczy nie ląduje obok (ani nie kasuje plików użytkownika)
        mine = d / "wynik.tmp-przeklad.pdf"
        mine.write_bytes(b"moje")
        PdfTranslator(FakeTranslator()).translate_file(src, d / "wynik.pdf", mode="bilingual")
        assert mine.read_bytes() == b"moje", "skasowano plik użytkownika"
        names = sorted(p.name for p in d.iterdir())
        assert names == ["Raport.PDF", "wynik.pdf", "wynik.tmp-przeklad.pdf"], names
    print("OK: oryginał nigdy nie jest nadpisywany")


class HyphenTranslator(Translator):
    name = "fake-hyphen"

    def translate_batch(self, texts):
        return ["dobrze-znany tekst " + t for t in texts]


def _make_rotated_form(path):
    doc = fitz.open()
    for rot in (0, 90, 180, 270):
        p = doc.new_page(width=400, height=600)
        p.insert_text((50, 100), "Visit our website for details", fontsize=12)
        hit = p.search_for("Visit our website")[0]
        p.insert_link({"kind": fitz.LINK_URI, "from": hit, "uri": "https://example.com"})
        p.add_highlight_annot(hit)
        w = fitz.Widget()
        w.field_type = fitz.PDF_WIDGET_TYPE_TEXT
        w.field_name = f"name{rot}"
        w.field_value = "Filled value"
        w.rect = fitz.Rect(50, 200, 250, 230)
        p.add_widget(w)
        p.set_rotation(rot)
    doc.save(str(path))
    doc.close()


def _pix_diff(a, b):
    if (a.width, a.height) != (b.width, b.height):
        return 999.0
    return sum(abs(x - y) for x, y in zip(a.samples, b.samples)) / len(a.samples)


def test_rotation_forms_textlayer():
    """Obrócone strony: linki i zaznaczenia na miejscu; pola formularza nie
    są tłumaczone; dwujęzyczny pokazuje oryginał wiernie (obrót, adnotacje,
    wypełnione pola) i ma linki; warstwa tekstu bez U+00AD / U+00A0."""
    with tempfile.TemporaryDirectory() as d:
        d = Path(d)
        src, dst = d / "rot.pdf", d / "rot_pl.pdf"
        _make_rotated_form(src)
        PdfTranslator(HyphenTranslator()).translate_file(src, dst, mode="both")
        a, b = fitz.open(str(src)), fitz.open(str(dst))
        bi = fitz.open(str(d / "rot_pl_dwujezyczny.pdf"))
        try:
            for i in range(a.page_count):
                pa, pb = a[i], b[i]
                assert pb.rotation == pa.rotation, (i, pb.rotation)
                la, lb = pa.get_links()[0]["from"], pb.get_links()[0]["from"]
                assert abs(la.x0 - lb.x0) < 1 and abs(la.y0 - lb.y0) < 1, (pa.rotation, la, lb)
                ra = [x.rect for x in pa.annots()]
                rb = [x.rect for x in pb.annots()]
                assert len(ra) == len(rb) == 1 and abs(ra[0].x0 - rb[0].x0) < 1, (pa.rotation, ra, rb)
                assert [w.field_value for w in pb.widgets()] == ["Filled value"]
                txt = pb.get_text()
                assert "dobrze-znany tekst Visit" in txt, (pa.rotation, txt)
                assert "tekst Filled" not in txt, "przetłumaczono treść pola formularza"
                assert "\u00ad" not in txt and "\u00a0" not in txt, repr(txt)
                # dwujęzyczny: lewa połowa = oryginał w wyglądzie przeglądarki
                pbi = bi[i]
                ref = pa.get_pixmap(dpi=36)
                left = pbi.get_pixmap(dpi=36, clip=fitz.Rect(0, 0, pa.rect.width, pa.rect.height))
                assert _pix_diff(ref, left) < 1.0, (pa.rotation, _pix_diff(ref, left))
                assert len(pbi.get_links()) == 2, (pa.rotation, pbi.get_links())
                right = pbi.get_text(clip=fitz.Rect(pa.rect.width + 18, 0, pbi.rect.width, pbi.rect.height))
                assert "Filled value" in right and "dobrze-znany" in right, right
        finally:
            a.close()
            b.close()
            bi.close()
    print("OK: obrócone strony, formularze, linki w dwujęzycznym, wyszukiwanie myślników")


def test_clear_errors():
    """Czytelne komunikaty zamiast wyjątków biblioteki; bez plików .part."""
    with tempfile.TemporaryDirectory() as d:
        d = Path(d)
        tr_ = PdfTranslator(FakeTranslator())

        def err(src, dst=None):
            try:
                tr_.translate_file(src, dst or d / "out.pdf")
            except RuntimeError as e:
                return str(e)
            raise AssertionError(f"{Path(src).name}: brak błędu")

        empty = d / "pusty.pdf"
        empty.write_bytes(b"")
        assert "pusty" in err(empty) or "empty" in err(empty)
        junk = d / "smieci.pdf"
        junk.write_bytes(b"to nie jest pdf " * 50)
        m = err(junk)
        assert "PDF" in m and "Error" not in m, m
        nums = d / "liczby.pdf"
        doc = fitz.open()
        doc.new_page().insert_text((50, 100), "2024 - 12 345 / 67", fontsize=12)
        doc.save(str(nums))
        doc.close()
        m = err(nums)
        assert "liczby" in m or "numbers" in m, m
        if sys.platform == "win32":
            # plik wynikowy otwarty w innym programie (Windows blokuje zamianę)
            src, dst = d / "ok.pdf", d / "zajety.pdf"
            build(str(src))
            dst.write_bytes(b"x")
            with open(dst, "rb"):
                m = err(src, dst)
            assert "zapisać" in m or "save" in m, m
        assert not list(d.glob("*.part")), list(d.glob("*.part"))
    # blokada Google (HTTP 429 ze stroną HTML) -> zdanie zamiast kodu HTML
    import requests
    from app.translators import Translator as T, _why
    r = requests.Response()
    r.status_code = 429
    r._content = b"<html><body>Our systems have detected unusual traffic</body></html>"
    r.headers["content-type"] = "text/html"
    try:
        T._check_status(r, {})
    except requests.HTTPError as e:
        assert "<" not in str(e) and "429" in _why(e), (str(e), _why(e))
    else:
        raise AssertionError("brak błędu HTTP 429")
    print("OK: czytelne komunikaty błędów")


def test_lists_and_symbols():
    """Punkty listy to osobne akapity; „COVID-” + „19” i miękki dywiz
    sklejane poprawnie; tłumacz offline nie dostaje wzorów ani chińskiego."""
    from app.offline import _keep_pattern
    from app.pdf_engine import _join_lines, extract_segments
    doc = fitz.open()
    p = doc.new_page()
    for k, line in enumerate(("1. First item of the list", "2. Second item of the list",
                              "a) Another kind of item", "b) And the last one")):
        p.insert_text((50, 100 + k * 14), line, fontsize=11)
    texts = [s.text for s in extract_segments(p)]
    assert len(texts) == 4, texts
    doc.close()
    j = _join_lines([{"text": "COVID-"}, {"text": "19 cases"}])
    assert j == "COVID-19 cases", j
    j = _join_lines([{"text": "inter\u00ad"}, {"text": "national law"}])
    assert j == "international law", j
    kp = _keep_pattern("en")
    found = kp.findall("Area equals π r and ∑ x → y, see 中文 here or www.example.com now")
    assert found == ["π", "∑", "→", "中文", "www.example.com"], found
    assert _keep_pattern("el").findall("γεια σου ∑") == ["∑"]
    from app.offline import _dashes_in, _dashes_out
    assert _dashes_in("Treasury\u2014Internal") == "Treasury - Internal"
    assert _dashes_in("pages 10\u201320, results \u2013 good") == "pages 10-20, results - good"
    assert _dashes_out("Treasury\u2014Internal", "Skarb - Urz\u0105d") == "Skarb \u2013 Urz\u0105d"
    assert _dashes_out("pages 10\u201320", "strony 10-20") == "strony 10\u201320"
    assert _dashes_out("well-known - so", "dobrze-znany - tak") == "dobrze-znany - tak"
    assert _dashes_out("area r\u00b2", "pole r \u00b2") == "pole r\u00b2"
    print("OK: listy, dzielenie wyrazów, ochrona wzorów, pauz i obcego pisma")


def test_keystore():
    """Prawdziwy sejf systemu, pod osobną usługą "TlumaczPDF-selftest" i jednorazową
    nazwą; wpis jest od razu usuwany, a klucze programu nie są ruszane."""
    import uuid
    from app import keystore
    if not keystore.available():
        print("POMINIĘTO: sejf systemowy niedostępny")
        return
    old_service, keystore.SERVICE = keystore.SERVICE, "TlumaczPDF-selftest"
    name = f"selftest-{uuid.uuid4().hex[:12]}"
    v1, v2 = "test-wartość-" + uuid.uuid4().hex, "druga-" + uuid.uuid4().hex
    try:
        assert keystore.get_secret(name) is None, "nazwa testowa już istnieje"
        if not keystore.set_secret(name, v1):
            print("POMINIĘTO: sejf systemowy odrzucił zapis (brak sesji?)")
            return
        assert keystore.get_secret(name) == v1, "odczyt ≠ zapis"
        assert keystore.set_secret(name, v2) is True
        assert keystore.get_secret(name) == v2, "nadpisanie nie zadziałało"
        assert keystore.set_secret(name, "") is True
        assert keystore.get_secret(name) is None, "pusty zapis nie usunął klucza"
    finally:
        try:
            keystore.set_secret(name, "")
        except Exception:
            pass
        keystore.SERVICE = old_service
    print("OK: sejf systemowy – zapis, odczyt, nadpisanie, usunięcie")


def test_settings_secrets():
    """settings.save nie zapisuje kluczy API do config.json, gdy sejf działa,
    a load je zwraca. Sejf podmieniony na słownik w pamięci – prawdziwe
    wpisy TlumaczPDF:deepl_key itd. nie są w ogóle dotykane."""
    import json
    import os
    from app import keystore, settings

    store = {}
    orig = {k: getattr(keystore, k) for k in ("available", "_set", "_get", "_delete")}
    old_appdata = os.environ.get("APPDATA")
    avail = [True]
    keystore.available = lambda: avail[0]
    keystore._set = lambda n, v: store.__setitem__(n, v) is None
    keystore._get = lambda n: store.get(n)
    keystore._delete = lambda n: store.pop(n, None) is None or True
    settings._in_store.clear()
    tmp = tempfile.mkdtemp()
    try:
        os.environ["APPDATA"] = tmp
        cfg_file = settings.data_dir() / "config.json"
        assert str(cfg_file).startswith(tmp), cfg_file
        secrets = {"deepl_key": "test-deepl-123:fx", "claude_key": "test-claude-456", "openai_key": ""}

        cfg = settings.load()
        cfg.update(secrets, engine="deepl")
        settings.save(cfg)
        raw = cfg_file.read_text(encoding="utf-8")
        data = json.loads(raw)
        assert data["engine"] == "deepl"
        for k in settings.SECRET_KEYS:
            assert data[k] == "", f"{k} trafił do config.json"
        for v in secrets.values():
            if v:
                assert v not in raw, "klucz w config.json"
        assert store == {"deepl_key": secrets["deepl_key"], "claude_key": secrets["claude_key"]}, sorted(store)

        settings._in_store.clear()                            # jak po ponownym uruchomieniu
        cfg2 = settings.load()
        for k, v in secrets.items():
            assert cfg2[k] == v, k

        # wyczyszczenie klucza usuwa go z sejfu
        cfg2["claude_key"] = ""
        settings.save(cfg2)
        assert "claude_key" not in store
        settings._in_store.clear()
        assert settings.load()["claude_key"] == ""

        # stary config.json z jawnym kluczem -> przeniesiony do sejfu przy zapisie
        legacy = json.loads(cfg_file.read_text(encoding="utf-8"))
        legacy["openai_key"] = "test-legacy-789"
        cfg_file.write_text(json.dumps(legacy), encoding="utf-8")
        settings._in_store.clear()
        cfg3 = settings.load()
        assert cfg3["openai_key"] == "test-legacy-789"
        settings.save(cfg3)
        assert "test-legacy-789" not in cfg_file.read_text(encoding="utf-8")
        assert store.get("openai_key") == "test-legacy-789"

        # sejf niedostępny -> klucz zostaje w pliku (program dalej działa)
        avail[0] = False
        settings._in_store.clear()
        store.clear()
        cfg4 = dict(settings.DEFAULTS, deepl_key="test-fallback-000")
        settings.save(cfg4)
        assert json.loads(cfg_file.read_text(encoding="utf-8"))["deepl_key"] == "test-fallback-000"
        assert settings.load()["deepl_key"] == "test-fallback-000"
        assert store == {}
    finally:
        for k, v in orig.items():
            setattr(keystore, k, v)
        settings._in_store.clear()
        if old_appdata is None:
            os.environ.pop("APPDATA", None)
        else:
            os.environ["APPDATA"] = old_appdata
        shutil.rmtree(tmp, ignore_errors=True)
    print("OK: ustawienia – klucze API w sejfie, nie w config.json")


def test_offline():
    """Wbudowany model en→pl (jeśli jest w folderze models)."""
    from app.offline import bundled_dir
    from app.translators import OfflineTranslator
    if not any(bundled_dir().glob("*/metadata.json")):
        print("POMINIĘTO: brak wbudowanego modelu offline (folder models)")
        return
    tr = OfflineTranslator(source="en", target="pl")
    texts = ["The quick brown fox jumps over the lazy dog.",
             "Contact support at help@example.com. " + "This is a very long sentence, " * 60 + "end."]
    res = tr.translate_batch(texts)
    assert len(res) == 2 and all(r.strip() for r in res), res
    assert "lis" in res[0].lower(), res[0]
    assert "help@example.com" in res[1], res[1][:200]
    print("OK: tłumacz offline:", res[0])


def test_single_page_preview():
    """Podgląd pojedynczej strony: w pamięci (bez zapisu obok oryginału), z obrotem, obrazem i linkiem."""
    with tempfile.TemporaryDirectory() as d:
        src = Path(d) / "src.pdf"
        build(str(src))
        before = {p.name for p in Path(d).iterdir()}
        eng = PdfTranslator(FakeTranslator())
        for idx in (0, 2):                        # strona 1 i obrócona strona 3
            pdf_bytes, segs = eng.translate_single_page(src, idx)
            assert segs > 0 and pdf_bytes.startswith(b"%PDF")
            out = fitz.open(stream=pdf_bytes, filetype="pdf")
            try:
                assert out.page_count == 1
                p = out[0]
                assert len(p.get_images()) == 1, f"strona {idx + 1}: zgubiony obraz"
                assert len(p.get_links()) == 1, f"strona {idx + 1}: zgubiony link"
                assert "Zażółć gęślą jaźń" in p.get_text(), f"strona {idx + 1}: brak polskich znaków"
                if idx == 2:
                    assert p.rotation == 90, f"zgubiono obrót strony 3: {p.rotation}"
            finally:
                out.close()
        assert {p.name for p in Path(d).iterdir()} == before, "translate_single_page nie powinien tworzyć plików"
        try:
            eng.translate_single_page(src, 99)
            raise AssertionError("oczekiwano błędu dla nieistniejącej strony")
        except RuntimeError:
            pass
    print("OK: podgląd jednej strony (w pamięci, obrót 90°, obraz i link zachowane)")


if __name__ == "__main__":
    main()
