<div align="center">

<img src="assets/icon.png" width="112" alt="Ikona programu Tłumacz PDF">

# Tłumacz PDF

**Tłumaczy pliki PDF i zostawia układ strony bez zmian. Działa bez internetu, za darmo i bez limitów.**

[![Najnowsza wersja](https://img.shields.io/github/v/release/MarloxDx/tlumacz-pdf?label=pobierz&color=007aff)](https://github.com/MarloxDx/tlumacz-pdf/releases/latest)
[![Licencja: AGPL-3.0](https://img.shields.io/badge/licencja-AGPL--3.0-blue)](LICENSE)
![Systemy](https://img.shields.io/badge/system-Windows%2010%2F11%20%7C%20macOS%2014%2B%20%7C%20Linux%20(z%20kodu)-lightgrey)
[![Budowanie](https://github.com/MarloxDx/tlumacz-pdf/actions/workflows/build.yml/badge.svg)](https://github.com/MarloxDx/tlumacz-pdf/actions/workflows/build.yml)

[English](README.md) · Polski

<img src="docs/screenshots/main-light.png" width="820" alt="Główne okno programu Tłumacz PDF">

</div>

## Co potrafi

- **Zachowuje wygląd strony.** Zmienia się tylko tekst. Obrazki, grafika, tła, tabele, linki i pola formularzy zostają na swoich miejscach.
- **Nie rusza oryginału.** Wynik zawsze trafia do nowego pliku. Gdyby wybrana nazwa albo folder miały nadpisać oryginał, program odmówi i powie dlaczego.
- **Działa bez internetu.** Domyślny tłumacz pracuje na Twoim komputerze. Nie trzeba konta ani klucza. Nie ma limitu znaków. Pliki nigdzie nie są wysyłane.
- **Wersja dwujęzyczna.** Oryginał i tłumaczenie obok siebie na każdej stronie. Możesz też dostać oba pliki naraz.
- **Podgląd obok siebie.** Porównuj oryginał z przekładem naraz (wspólne przewijanie, powiększenie, zmiana stron) albo przetłumacz jedną stronę na żywo w pamięci przed uruchomieniem całego pliku. Naciśnij `Spację` albo kliknij **Podgląd**.
- **Wiele plików naraz.** Dodaj pliki albo całe foldery (także podfoldery). Możesz je po prostu przeciągnąć na okno.
- **Można przerwać i wrócić.** Program pamięta, co już przetłumaczył. Po ponownym starcie gotowe pliki są pomijane, a nic nie jest tłumaczone drugi raz.
- **Inne tłumacze do wyboru:** Google, DeepL, Claude, OpenAI oraz Ollama i LM Studio na własnym komputerze.
- **Klucze API są bezpieczne.** Trafiają do sejfu systemu, a nie do zwykłego pliku.
- **Motyw jasny i ciemny.** Sam dopasowuje się do systemu. Wygląda tak samo jak [Edytor PDF](https://github.com/MarloxDx/edytor-pdf).
- **Po polsku albo po angielsku.** Język wybiera się sam, według systemu. Można go zmienić w Ustawieniach.
- **Komputer nie zaśnie.** W Windows i macOS program nie pozwala komputerowi usnąć w trakcie długiej pracy.

<div align="center">
<img src="docs/screenshots/main-dark.png" width="820" alt="Tłumacz PDF w motywie ciemnym">
<br><br>
<img src="docs/screenshots/bilingual.png" width="820" alt="Strona dwujęzyczna: oryginał po lewej, tłumaczenie po prawej">
<br><br>
<img src="docs/screenshots/preview-light.png" width="820" alt="Okno podglądu obok siebie z oryginałem po lewej i przekładem po prawej">
</div>

## Pobieranie i instalacja

Najnowszą wersję pobierzesz ze strony **[Releases](https://github.com/MarloxDx/tlumacz-pdf/releases/latest)** ([co nowego](CHANGELOG.md)):

| System | Plik |
|---|---|
| Windows 10 i 11, instalator | `TlumaczPDF-Setup-<wersja>.exe` |
| Windows 10 i 11, bez instalacji | `TlumaczPDF-Portable-<wersja>.zip` |
| Mac z procesorem Apple (macOS 14+, M1 i nowsze) | `TlumaczPDF-macOS-AppleSilicon-<wersja>.dmg` |
| Mac z procesorem Intel (macOS 14+) | `TlumaczPDF-macOS-Intel-<wersja>.dmg` |

Plik `SHA256SUMS.txt` na tej samej stronie zawiera sumy kontrolne wszystkich plików (pozwalają sprawdzić, że plik nie został uszkodzony ani podmieniony).

- **Instalator:** uruchom go, wybierz **Polski** albo **English** (język systemu jest zaznaczony od razu) i klikaj „Dalej”. Wybrany język trafi też do programu przy pierwszym uruchomieniu (przy aktualizacji stare ustawienia zostają bez zmian). Nie potrzeba uprawnień administratora. Program pojawi się w menu Start, a jeśli zechcesz, także na pulpicie. Usuniesz go jak każdy inny program, w Ustawieniach Windows, w części „Aplikacje”.
- **Wersja bez instalacji (ZIP):** rozpakuj plik w dowolnym miejscu i uruchom `TlumaczPDF.exe`.
- **Mac:** otwórz plik `.dmg` i przeciągnij **Tłumacz PDF** do folderu **Aplikacje**.

Model do tłumaczenia z angielskiego na polski jest już w środku. Inne języki program pobierze sam, raz, przy pierwszym użyciu (około 80 do 100 MB na parę języków).

### Pierwsze uruchomienie

Program nie ma płatnego podpisu cyfrowego. Dlatego system za pierwszym razem zapyta, czy na pewno go uruchomić.

- **Windows:** pojawi się niebieskie okno „System Windows ochronił Twój komputer”. Kliknij **Więcej informacji**, a potem **Uruchom mimo to**.
- **Mac:** w folderze **Aplikacje** kliknij **Tłumacz PDF** prawym przyciskiem myszy (albo z wciśniętym klawiszem Control). Wybierz **Otwórz**, a potem jeszcze raz **Otwórz**. Na nowszych wersjach macOS wejdź w **Ustawienia systemowe → Prywatność i ochrona** i kliknij **Otwórz mimo to**.

Potem program uruchamia się już normalnie.

## Jak używać

1. Przeciągnij pliki PDF albo foldery na okno. Możesz też użyć przycisków **Wybierz pliki…** i **Wybierz folder…**.
2. Wybierz języki, tłumacza i rodzaj wyniku: **Przekład**, **Dwujęzyczny** albo **Oba pliki**.
3. Kliknij **Przetłumacz**. Przycisk **Zatrzymaj** kończy pracę po bieżącej stronie. Później możesz po prostu zacząć od nowa.

W **Ustawieniach** wpiszesz klucze API, sprawdzisz tłumacza, wybierzesz folder na wyniki, motyw i język programu.

Ustawienia, pamięć tłumaczeń, pobrane modele i dziennik są tutaj:

| System | Folder |
|---|---|
| Windows | `%APPDATA%\TlumaczPDF` |
| Mac | `~/Library/Application Support/TlumaczPDF` |
| Linux | `~/.config/TlumaczPDF` |

Po odinstalowaniu programu ten folder i klucze API zostają, więc po ponownej instalacji wszystko jest na miejscu. Żeby usunąć wszystko, skasuj folder oraz wpisy `TlumaczPDF:…` w Menedżerze poświadczeń Windows (na Macu: wpisy `TlumaczPDF` w Pęku kluczy).

## Który tłumacz wybrać

| Tłumacz | Jakość | Koszt | Klucz | Internet |
|---|---|---|---|---|
| **Offline** (domyślny) | dobra | za darmo, bez limitu | nie | tylko raz, do pobrania nowego języka |
| Google | dobra | za darmo | nie | tak |
| DeepL | bardzo dobra | 500 tys. znaków na miesiąc za darmo, potem płatnie | tak | tak |
| Claude (Anthropic) | najlepsza | płatnie za użycie | tak | tak |
| OpenAI / Ollama / LM Studio | zależy od modelu | OpenAI płatnie, Ollama i LM Studio za darmo | OpenAI tak, reszta nie | OpenAI tak, reszta nie |

- **Offline** potrzebuje około 1 do 3 sekund na stronę na zwykłym laptopie.
- Strona tekstu to około 3000 znaków. Darmowy DeepL starczy więc na około 160 stron miesięcznie.
- Klucz DeepL zdobędziesz na deepl.com/pro-api, a klucz Claude na console.anthropic.com.
- Ollama: adres `http://localhost:11434/v1`. LM Studio: adres `http://localhost:1234/v1`.

## Prywatność

- Z tłumaczem **Offline** (albo z Ollamą i LM Studio) Twoje pliki nie wychodzą z komputera.
- Gdy wybierzesz **Google, DeepL, Claude albo OpenAI**, tekst z PDF-a trafia do tej firmy.
- **Klucze API** są w sejfie systemu: w Menedżerze poświadczeń Windows albo w Pęku kluczy na Macu. Na Linuksie służy do tego `secret-tool`. Jeśli go nie ma, klucz zostaje w pliku ustawień.
- Program nie zbiera żadnych danych i nie ma reklam.

## Częste pytania

**Mój PDF to skan i nic się nie tłumaczy.**
Skan to zdjęcie strony, więc nie ma w nim tekstu. Program pominie taki plik z komunikatem „wymaga OCR”. Rozpoznawania tekstu (OCR) jeszcze nie ma. Najpierw przepuść plik przez OCR, na przykład w Adobe Acrobat albo w OCRmyPDF. Potem przetłumacz wynik.

**Czy tłumacz Offline jest tak dobry jak DeepL albo Claude?**
Nie do końca. Offline wystarczy, żeby zrozumieć dokument i do większości zwykłych tekstów. DeepL brzmi bardziej naturalnie. Claude najlepiej radzi sobie z długimi zdaniami i fachowymi słowami. Dobry sposób: zacznij od Offline, a ważne dokumenty przetłumacz DeepL albo Claude.

**Czy napisy na obrazkach też są tłumaczone?**
Nie. Tekst na zdjęciach i wykresach wklejonych jako obrazek zostaje bez zmian.

**Dlaczego czcionka jest trochę inna?**
Czcionki w PDF-ach często nie mają polskich liter. Program wybiera wtedy najbardziej podobną zwykłą czcionkę.

**Czy otworzę plik z hasłem?**
Nie. Takie pliki są pomijane.

## Dla zaawansowanych

### Uruchamianie z kodu

Potrzebny jest Python 3.12 lub nowszy z Tkinter (sprawdzony na 3.13).

Windows (PowerShell). Zainstaluj Pythona ze strony [python.org](https://www.python.org/downloads/windows/); razem z nim instaluje się polecenie `py`. Polecenie `python` ze Sklepu Microsoft nie wystarczy.

```powershell
py -3.13 -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
.venv\Scripts\python.exe tools\pobierz_model.py en pl models
.venv\Scripts\python.exe main.py
```

Polecenia wywołują Pythona ze środowiska `.venv` bezpośrednio, więc nie trzeba go „aktywować” (PowerShell domyślnie blokuje skrypty aktywacji).

Mac i Linux:

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python tools/pobierz_model.py en pl models
python main.py
```

- Polecenie `pobierz_model.py` jest opcjonalne. Bez niego model pobierze się przy pierwszym tłumaczeniu.
- Na Macu użyj Pythona ze strony python.org. Python wbudowany w macOS się nie nada.
- Na Linuksie najpierw zainstaluj pakiet `python3-tk` (np. `sudo apt install python3-tk` albo `sudo dnf install python3-tkinter`). Żeby klucze API trafiały do sejfu, zainstaluj też `secret-tool` (pakiet `libsecret-tools` w Debianie i Ubuntu).
- Przeciąganie plików działa dzięki bibliotece tkinterdnd2. Instaluje się ona razem z resztą.
- `python tests/smoke_test.py` to szybki test, który nie potrzebuje internetu. Na chwilę zapisuje i od razu usuwa wpis testowy (`TlumaczPDF-selftest`) w sejfie systemu; Twoje klucze nie są ruszane.

### Budowanie

- **Windows:** zainstaluj [Inno Setup 6](https://jrsoftware.org/isdl.php) i kliknij dwa razy `zbuduj_windows.bat` (albo uruchom `powershell -ExecutionPolicy Bypass -File build.ps1`). Instalator, wersja ZIP i plik `SHA256SUMS.txt` pojawią się w folderze `installer_output`.
- **Mac:** uruchom w Terminalu `bash zbuduj_mac.sh`. Plik `.dmg` pojawi się w folderze `dist`.
- **GitHub:** plik `.github/workflows/build.yml` buduje i testuje wszystko sam po każdej zmianie w gałęzi `main` i przy każdym pull requeście. Po wypchnięciu tagu, np. `v1.0.0`, tworzy też nowe wydanie z opisem z `CHANGELOG.md`.

Nowa wersja: zmień `APP_VERSION` w `app/__init__.py` i numery w `version_info.txt`, dopisz sekcję w `CHANGELOG.md` i wypchnij pasujący tag.

## Zgłaszanie błędów

Błędy i pomysły zgłaszaj w zakładce [Issues](https://github.com/MarloxDx/tlumacz-pdf/issues). Napisz, jaki masz system, jaką wersję programu i którego tłumacza użyłeś. Jeśli możesz, dołącz mały plik PDF, w którym widać problem (bez danych osobowych). Pull requesty też są mile widziane; przed wysłaniem uruchom `python tests/smoke_test.py`.

## Licencja

Tłumacz PDF to wolne oprogramowanie na licencji [GNU AGPL 3.0](LICENSE).

- Biblioteka [PyMuPDF](https://github.com/pymupdf/PyMuPDF) firmy Artifex: licencja AGPL-3.0.
- Modele [OPUS-MT](https://github.com/Helsinki-NLP/Opus-MT) z Uniwersytetu Helsińskiego (J. Tiedemann i S. Thottingal, „OPUS-MT: Building open translation services for the World”, EAMT 2020): licencja CC BY 4.0.
- Paczki modeli [Argos Translate](https://github.com/argosopentech/argos-translate): licencja MIT.
- [CTranslate2](https://github.com/OpenNMT/CTranslate2) od OpenNMT: licencja MIT.

Pełna lista jest w pliku [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md). W pobranych plikach są też `LICENSE`, `THIRD_PARTY_NOTICES.md` i `THIRD_PARTY_LICENSES.txt` z treścią licencji wszystkich dołączonych bibliotek.
