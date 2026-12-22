"""Teksty interfejsu po polsku i angielsku.

Język programu: ustawienie "ui_lang" – "auto" (jak w systemie), "pl" albo "en".
Komunikaty silnika tłumaczenia (dziennik) są po polsku.
"""
import locale
import os
import sys

_lang = "pl"

T = {
    # okno główne
    "subtitle": ("Tłumaczy PDF-y z zachowaniem układu strony",
                 "Translates PDFs and keeps the page layout"),
    "settings": ("Ustawienia", "Settings"),
    "drop_title": ("Przeciągnij tu pliki PDF", "Drop PDF files here"),
    "drop_sub": ("albo foldery – program znajdzie w nich wszystkie PDF-y",
                 "or folders – every PDF inside will be added"),
    "choose_files": ("Wybierz pliki…", "Choose Files…"),
    "choose_folder": ("Wybierz folder…", "Choose Folder…"),
    "add_files": ("Dodaj pliki", "Add Files"),
    "add_folder": ("Dodaj folder", "Add Folder"),
    "remove": ("Usuń", "Remove"),
    "clear": ("Wyczyść", "Clear"),
    "col_file": ("Plik", "File"),
    "col_folder": ("Folder", "Folder"),
    "col_status": ("Status", "Status"),
    "languages": ("Języki", "Languages"),
    "result": ("Wynik", "Result"),
    "res_translated": ("Przekład", "Translation"),
    "res_bilingual": ("Dwujęzyczny", "Bilingual"),
    "res_both": ("Oba pliki", "Both"),
    "res_hint_translated": ("Plik po przetłumaczeniu, z zachowanym układem, linkami i polami formularzy.",
                            "The translated file, with layout, links and form fields kept."),
    "res_hint_bilingual": ("Oryginał i przekład obok siebie na każdej stronie – wygodne do nauki i sprawdzania.",
                           "Original and translation side by side on every page – handy for study and review."),
    "res_hint_both": ("Dwa pliki: sam przekład oraz wersja dwujęzyczna.",
                      "Two files: the translation and the side-by-side version."),
    "engine": ("Tłumacz", "Engine"),
    "save_to": ("Zapis", "Save to"),
    "save_same": ("obok oryginału", "next to the original"),
    "save_folder": ("do folderu {0}", "to folder {0}"),
    "change": ("Zmień…", "Change…"),
    "open_output": ("Otwórz folder wyników", "Show Output Folder"),
    "translate": ("Przetłumacz", "Translate"),
    "stop": ("Zatrzymaj", "Stop"),
    "ready": ("Gotowy", "Ready"),
    "n_files": (("{0} plik", "{0} pliki", "{0} plików"), ("{0} file", "{0} files", "{0} files")),
    "file_of": ("Plik {0} z {1}: {2}", "File {0} of {1}: {2}"),
    "page_of": ("strona {0} z {1}", "page {0} of {1}"),
    "st_waiting": ("czeka", "waiting"),
    "st_working": ("tłumaczenie…", "translating…"),
    "st_page": ("strona {0}/{1}", "page {0}/{1}"),
    "st_done": ("gotowe · {0} str. · {1} s", "done · {0} pp. · {1} s"),
    "st_skipped": ("pominięto (już jest)", "skipped (exists)"),
    "st_stopped": ("przerwano", "stopped"),
    "st_err_engine": ("błąd tłumacza", "engine error"),
    "st_err_net": ("błąd sieci", "network error"),
    "st_err": ("błąd: {0}", "error: {0}"),
    "finished": ("Zakończono", "Finished"),
    "stopped": ("Zatrzymano", "Stopped"),
    "stopping": ("Zatrzymywanie… (kończę bieżącą stronę)", "Stopping… (finishing the current page)"),
    "summary": ("Przetłumaczono: {0} · błędy: {1} · pominięte: {2} · czas: {3} min {4} s",
                "Translated: {0} · errors: {1} · skipped: {2} · time: {3} min {4} s"),
    "add_first": ("Najpierw dodaj pliki PDF.", "Add some PDF files first."),
    "need_folder": ("Wybierz folder docelowy w Ustawieniach albo zapisuj obok oryginału.",
                    "Choose an output folder in Settings, or save next to the original."),
    "need_suffix": ("Dopisek w nazwie nie może być pusty przy zapisie obok oryginału – nadpisałby oryginał.",
                    "The file name suffix can't be empty when saving next to the original – it would overwrite it."),
    "need_key": ("Ten tłumacz potrzebuje klucza API. Wpisz go w Ustawieniach.",
                 "This engine needs an API key. Enter it in Settings."),
    "busy_close": ("Tłumaczenie trwa. Przerwać i zamknąć?", "A translation is running. Stop and quit?"),
    "engine_ok": ("Tłumacz działa", "The engine works"),
    "engine_bad": ("Tłumacz nie działa", "The engine doesn't work"),
    "engine_err": ("Błąd tłumacza", "Engine error"),
    "config_err": ("Błąd ustawień", "Settings error"),
    "stopped_after": ("Tłumaczenie zatrzymane.", "Translation stopped."),
    "pick_pdfs": ("Wybierz pliki PDF", "Choose PDF files"),
    "pick_folder": ("Wybierz folder z plikami PDF (także podfoldery)",
                    "Choose a folder with PDF files (subfolders included)"),
    "pdf_files": ("Pliki PDF", "PDF files"),
    "all_files": ("Wszystkie pliki", "All files"),
    "added_from": ("Dodano {0} z folderu {1}", "Added {0} from {1}"),
    "no_pdfs_in": ("W folderze {0} nie ma plików PDF", "There are no PDF files in {0}"),
    "skipped_nonpdf": (("Pominięto {0} plik, który nie jest PDF-em",
                        "Pominięto {0} pliki, które nie są PDF-ami",
                        "Pominięto {0} plików, które nie są PDF-ami"),
                       ("Skipped {0} file that isn't a PDF", "Skipped {0} files that aren't PDFs",
                        "Skipped {0} files that aren't PDFs")),
    "st_err_open": ("błąd: nie da się otworzyć pliku", "error: can't open the file"),
    "st_err_perm": ("błąd: brak dostępu do pliku", "error: access denied"),
    "err_in": ("Nie udało się przetłumaczyć pliku „{0}”.", "Couldn't translate “{0}”."),
    "err_tip": ("Kliknij dwukrotnie, aby zobaczyć szczegóły.", "Double-click for details."),
    "overwrite_title": ("Oryginał zostałby nadpisany", "The original would be overwritten"),
    "overwrite_detail": ("Wynik dla pliku „{0}” dostałby tę samą nazwę i folder co oryginał. "
                         "Ustaw dopisek w nazwie albo inny folder (Ustawienia → Zapis).",
                         "The result for “{0}” would get the same name and folder as the original. "
                         "Set a name suffix or another folder (Settings → Output)."),
    "and_more": (("I jeszcze {0} plik.", "I jeszcze {0} pliki.", "I jeszcze {0} plików."),
                 ("And {0} more file.", "And {0} more files.", "And {0} more files.")),
    # ustawienia
    "set_general": ("Ogólne", "General"),
    "pane_general": ("Ogólne", "General"),
    "pane_engine": ("Tłumacz", "Engine"),
    "pane_output": ("Zapis", "Output"),
    "memory": ("Pamięć tłumaczeń", "Translation memory"),
    "use_cache_on": ("Zapamiętuj przetłumaczone zdania (szybciej, taniej, wznawianie)",
                     "Remember translated sentences (faster, cheaper, resumable)"),
    "appearance": ("Wygląd", "Appearance"),
    "th_auto": ("Jak system", "Auto"),
    "th_light": ("Jasny", "Light"),
    "th_dark": ("Ciemny", "Dark"),
    "ui_language": ("Język programu", "Language"),
    "ui_auto": ("Jak system", "System default"),
    "set_engine": ("Tłumacz", "Translation engine"),
    "api_key": ("Klucz API", "API key"),
    "show": ("pokaż", "show"),
    "model": ("Model", "Model"),
    "api_url": ("Adres API", "API URL"),
    "key_safe": ("Klucz trafia do sejfu systemu (Menedżer poświadczeń / Pęk kluczy), nie do pliku.",
                 "The key is stored in the system keychain (Credential Manager / Keychain), not in a file."),
    "test_engine": ("Sprawdź tłumacza", "Test Engine"),
    "clear_cache": ("Wyczyść pamięć tłumaczeń", "Clear Translation Memory"),
    "cache_q": ("Usunąć zapamiętane tłumaczenia?", "Delete remembered translations?"),
    "cache_done": ("Pamięć tłumaczeń wyczyszczona.", "Translation memory cleared."),
    "set_output": ("Zapis", "Output"),
    "out_same": ("Obok oryginału", "Next to the original"),
    "out_where": ("Miejsce", "Location"),
    "out_folder": ("W wybranym folderze:", "In this folder:"),
    "choose": ("Wybierz…", "Choose…"),
    "pick_out": ("Folder na przetłumaczone pliki", "Folder for translated files"),
    "suffix": ("Dopisek w nazwie", "Name suffix"),
    "suffix_ex": ("np. raport.pdf → {0}", "e.g. report.pdf → {0}"),
    "skip_existing": ("Pomijaj pliki, które są już przetłumaczone", "Skip files that are already translated"),
    "use_cache": ("Pamięć tłumaczeń (szybciej, taniej, wznawianie)",
                  "Translation memory (faster, cheaper, resumable)"),
    "log": ("Dziennik", "Log"),
    "done": ("Gotowe", "Done"),
    "about": ("{0} {1} · licencja AGPL-3.0", "{0} {1} · AGPL-3.0 licence"),
    "bi_suffix": ("_dwujezyczny", "_bilingual"),
    # podgląd obok siebie
    "preview": ("Podgląd", "Preview"),
    "preview_title": ("Podgląd – {0}", "Preview – {0}"),
    "preview_tip": ("Porównaj oryginał i przekład obok siebie ({0})",
                    "Compare original and translation side by side ({0})"),
    "pv_side": ("Obok siebie", "Side by side"),
    "pv_orig": ("Oryginał", "Original"),
    "pv_trans": ("Przekład", "Translation"),
    "pv_orig_hdr": ("Oryginał", "Original"),
    "pv_trans_hdr": ("Przekład", "Translation"),
    "pv_trans_bi": ("Przekład · z pliku dwujęzycznego", "Translation · from bilingual file"),
    "pv_trans_live": ("Podgląd na żywo · niezapisany", "Live preview · unsaved"),
    "pv_sync": ("Synchronizuj", "Sync scroll"),
    "pv_sync_tip": ("Przewijaj oba pliki razem", "Scroll both files together"),
    "pv_fit": ("Dopasuj", "Fit"),
    "pv_fit_tip": ("Dopasuj całą stronę do okna ({0})", "Fit whole page to window ({0})"),
    "pv_zoom_out": ("Pomniejsz ({0})", "Zoom out ({0})"),
    "pv_zoom_in": ("Powiększ ({0})", "Zoom in ({0})"),
    "pv_prev_page": ("Poprzednia strona (←)", "Previous page (←)"),
    "pv_next_page": ("Następna strona (→)", "Next page (→)"),
    "pv_reload": ("Odśwież podgląd z dysku", "Reload preview from disk"),
    "pv_open_ext": ("Otwórz PDF", "Open PDF"),
    "pv_open_ext_tip": ("Otwórz w systemowej przeglądarce PDF", "Open in the system PDF viewer"),
    "pv_no_trans_title": ("Ten plik nie jest jeszcze przetłumaczony", "Not translated yet"),
    "pv_no_trans_desc": ("Możesz przetłumaczyć tylko tę stronę, żeby sprawdzić układ i jakość "
                         "przed uruchomieniem całego pliku. Użyje bieżącego tłumacza i pamięci tłumaczeń.",
                         "Translate just this page to check the layout and quality before running "
                         "the whole file. Uses the current engine and translation memory."),
    "pv_tr_page": ("Przetłumacz stronę {0}", "Translate page {0}"),
    "pv_tr_again": ("Ponów podgląd strony", "Re-translate page"),
    "pv_translating": ("Tłumaczenie strony {0}…", "Translating page {0}…"),
    "pv_busy": ("Trwa tłumaczenie listy – podgląd pojedynczej strony ruszy po jego zakończeniu.",
                "Batch translation is running – live page preview is available once it finishes."),
    "pv_no_page": ("Ta wersja nie ma strony {0}.", "This version doesn't have page {0}."),
    "pv_open_err": ("Nie udało się otworzyć pliku PDF.", "Couldn't open the PDF file."),
    "pv_live_err": ("Nie udało się przetłumaczyć strony", "Couldn't translate this page"),
    "pv_file_open_orig": ("Otwórz oryginał", "Open original"),
    "pv_file_open_trans": ("Otwórz przekład", "Open translation"),
    "pv_file_show_folder": ("Pokaż w folderze", "Show in folder"),
    "pv_preview_menu": ("Podgląd obok siebie", "Side-by-side preview"),
    "pv_need_key": ("Ten tłumacz wymaga klucza API – wpisz go w Ustawieniach.",
                    "This engine needs an API key – enter it in Settings."),
    "pv_render_err": ("Nie udało się wyświetlić strony.", "Couldn't render this page."),
    "pv_warn_pages": ("Uwaga: oryginał ma {0} str., przekład {1} str.",
                      "Note: original has {0} pp., translation {1} pp."),
    "pv_file_tip": ("Zmień plik do podglądu", "Switch file to preview"),
    "pv_close_tip": ("Zamknij (Esc)", "Close (Esc)"),
    "pv_bi_full": ("Pełny dwujęzyczny PDF", "Full bilingual PDF"),
    "pv_page_of": ("Str. {0}", "Page {0}"),
    "pv_open_settings": ("Otwórz Ustawienia…", "Open Settings…"),
}

ENGINE_NAMES = {
    "offline": (("Offline – na tym komputerze", "Offline – on this computer"),
                ("Bez internetu, bez klucza i bez limitu znaków. Pliki nie wychodzą z komputera. "
                 "Angielski → polski jest wbudowany, inne pary program pobierze raz przy pierwszym użyciu.",
                 "No internet, no key, no character limit. Files never leave your computer. "
                 "English → Polish is built in; other pairs are downloaded once on first use.")),
    "google": (("Google Tłumacz (darmowy)", "Google Translate (free)"),
               ("Bez klucza i bez opłat, dobra jakość. Przy tysiącach stron Google może chwilowo "
                "ograniczać zapytania – program sam odczeka i ponowi.",
                "No key and free, good quality. With thousands of pages Google may throttle "
                "requests for a while – the app waits and retries.")),
    "deepl": (("DeepL (klucz API)", "DeepL (API key)"),
              ("Świetna jakość. Darmowy klucz (500 tys. znaków miesięcznie) na deepl.com/pro-api.",
               "Excellent quality. Free key (500k characters a month) at deepl.com/pro-api.")),
    "claude": (("Claude – Anthropic (klucz API)", "Claude – Anthropic (API key)"),
               ("Najdokładniejszy i najbardziej spójny w terminologii. Klucz z console.anthropic.com, "
                "płatne za zużycie.",
                "The most accurate and consistent terminology. Key from console.anthropic.com, "
                "pay as you go.")),
    "openai": (("OpenAI / Ollama / LM Studio", "OpenAI / Ollama / LM Studio"),
               ("OpenAI (klucz z platform.openai.com) albo model lokalny za darmo: "
                "Ollama → http://localhost:11434/v1, LM Studio → http://localhost:1234/v1.",
                "OpenAI (key from platform.openai.com) or a free local model: "
                "Ollama → http://localhost:11434/v1, LM Studio → http://localhost:1234/v1.")),
}

LANG_NAMES = {
    "auto": ("wykryj automatycznie", "Detect automatically"),
    "en": ("angielski", "English"), "pl": ("polski", "Polish"), "de": ("niemiecki", "German"),
    "fr": ("francuski", "French"), "es": ("hiszpański", "Spanish"), "it": ("włoski", "Italian"),
    "uk": ("ukraiński", "Ukrainian"), "ru": ("rosyjski", "Russian"), "cs": ("czeski", "Czech"),
    "sk": ("słowacki", "Slovak"), "nl": ("niderlandzki", "Dutch"), "pt": ("portugalski", "Portuguese"),
    "sv": ("szwedzki", "Swedish"), "ja": ("japoński", "Japanese"), "zh": ("chiński", "Chinese"),
}


def system_lang():
    """'pl' dla polskiego systemu, w pozostałych przypadkach 'en'."""
    try:
        if os.name == "nt":
            import ctypes
            lid = ctypes.windll.kernel32.GetUserDefaultUILanguage()
            return "pl" if (lid & 0x3FF) == 0x15 else "en"
        for var in ("LC_ALL", "LC_MESSAGES", "LANG"):
            v = os.environ.get(var)
            if v:
                return "pl" if v.lower().startswith("pl") else "en"
        if sys.platform == "darwin":
            import subprocess
            out = subprocess.run(["defaults", "read", "-g", "AppleLanguages"],
                                 capture_output=True, text=True, timeout=3).stdout
            first = out.replace("(", "").strip().split("\n")[0].strip().strip('",')
            return "pl" if first.lower().startswith("pl") else "en"
        loc = locale.getlocale()[0] or ""
        return "pl" if loc.lower().startswith("pl") else "en"
    except Exception:
        return "en"


def set_lang(setting):
    global _lang
    setting = os.environ.get("TLUMACZPDF_LANG") or setting      # do testów i zrzutów ekranu
    _lang = setting if setting in ("pl", "en") else system_lang()
    return _lang


def lang():
    return _lang


def _pick(pair):
    return pair[0] if _lang == "pl" else pair[1]


def tr(pl, en):
    """Krótki tekst w dwóch wersjach (komunikaty silników i błędów)."""
    return pl if _lang == "pl" else en


def t(key, *args):
    s = _pick(T[key])
    return s.format(*args) if args else s


def plural(key, n):
    forms = _pick(T[key])
    if _lang == "pl":
        if n == 1:
            f = forms[0]
        elif 2 <= n % 10 <= 4 and not 12 <= n % 100 <= 14:
            f = forms[1]
        else:
            f = forms[2]
    else:
        f = forms[0] if n == 1 else forms[1]
    return f.format(n)


def engine_name(key):
    return _pick(ENGINE_NAMES[key][0])


def engine_hint(key):
    return _pick(ENGINE_NAMES[key][1])


def lang_name(code):
    return _pick(LANG_NAMES.get(code, (code, code)))
