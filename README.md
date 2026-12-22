<div align="center">

<img src="assets/icon.png" width="112" alt="Tłumacz PDF icon">

# Tłumacz PDF

**Translate PDF files and keep the page layout. Offline by default, free, no limits.**

[![Latest release](https://img.shields.io/github/v/release/MarloxDx/tlumacz-pdf?label=download&color=007aff)](https://github.com/MarloxDx/tlumacz-pdf/releases/latest)
[![License: AGPL-3.0](https://img.shields.io/badge/license-AGPL--3.0-blue)](LICENSE)
![Platforms](https://img.shields.io/badge/platform-Windows%2010%2F11%20%7C%20macOS%2014%2B%20%7C%20Linux%20(source)-lightgrey)
[![Build](https://github.com/MarloxDx/tlumacz-pdf/actions/workflows/build.yml/badge.svg)](https://github.com/MarloxDx/tlumacz-pdf/actions/workflows/build.yml)

English · [Polski](README.pl.md)

<img src="docs/screenshots/main-dark.png" width="820" alt="Tłumacz PDF main window with a list of files, engine and language settings">

</div>

*Tłumacz* is Polish for *translator*. The app was written with English → Polish in mind, but it handles other language pairs too.

## Features

- **Keeps the layout.** Only the text is replaced. Images, vector graphics, backgrounds, tables, links and form fields stay where they were. If the translation is longer, the text box first grows into free space and only then the font gets smaller.
- **Never touches the original.** The result is always a new file. If the chosen name or folder would overwrite the source PDF, the app refuses and tells you why.
- **Works offline.** The default engine runs on your CPU: no internet, no account, no key and no character limit. Your files never leave your computer.
- **Bilingual output.** Get the original and the translation side by side on each page, or both files at once.
- **Side-by-side preview.** Compare the original and translated PDFs together (synchronized scrolling, zoom, page jump), or preview a single page live in memory before translating the whole file. Press `Space` or click **Preview**.
- **Batch translation.** Add files or whole folders (with subfolders), or drag and drop them onto the window. Results go next to the originals or into a folder of your choice, with the folder structure kept.
- **Resumable.** A translation memory (SQLite) remembers what was already translated. Stop a long job and start it again later: finished files are skipped and nothing is translated twice.
- **More engines when you want them:** Google Translate, DeepL, Claude (Anthropic) and OpenAI-compatible servers, including local Ollama and LM Studio.
- **Safe API keys.** Keys are stored in the system keychain, not in a text file.
- **Light and dark theme** that follows your system, with the same calm look as [Edytor PDF](https://github.com/MarloxDx/edytor-pdf).
- **English and Polish interface**, picked from your system language (both can be changed in Settings).
- **Stays awake.** On Windows and macOS the computer does not go to sleep in the middle of a long batch.

<div align="center">
<img src="docs/screenshots/main-light.png" width="820" alt="Tłumacz PDF in the light theme with the Polish interface">
<br><br>
<img src="docs/screenshots/bilingual.png" width="820" alt="A bilingual PDF page: the original on the left, the translation on the right">
<br><br>
<img src="docs/screenshots/preview-dark.png" width="820" alt="Side-by-side preview window in the dark theme comparing original and translation">
</div>

## Download

Get the latest version from the **[Releases page](https://github.com/MarloxDx/tlumacz-pdf/releases/latest)** ([what's new](CHANGELOG.md)):

| System | File |
|---|---|
| Windows 10 / 11 (64-bit), installer | `TlumaczPDF-Setup-<version>.exe` |
| Windows 10 / 11 (64-bit), portable | `TlumaczPDF-Portable-<version>.zip` |
| macOS 14+ on Apple Silicon (M1 and newer) | `TlumaczPDF-macOS-AppleSilicon-<version>.dmg` |
| macOS 14+ on Intel | `TlumaczPDF-macOS-Intel-<version>.dmg` |

`SHA256SUMS.txt` on the same page lists the checksums of all files.

- **Installer:** run it, pick **English** or **Polski** (your system language is pre-selected) and follow the steps. The chosen language is also applied on first launch without touching existing settings on upgrades. It needs no administrator rights, adds a Start menu entry (and a desktop icon if you want one) and can be removed in *Settings → Apps*.
- **Portable ZIP:** unzip it anywhere and run `TlumaczPDF.exe`. Nothing is installed, but settings are still saved in your user profile (see below).
- **macOS:** open the `.dmg` and drag **Tłumacz PDF** into **Applications**.

The English → Polish offline model is already included. Other language pairs are downloaded once (about 80–100 MB each) the first time you use them.

### First launch

The files are not code-signed (signing certificates cost money every year), so your system asks you to confirm once:

- **Windows:** SmartScreen shows *"Windows protected your PC"*. Click **More info → Run anyway**.
- **macOS:** Gatekeeper blocks the first start. In **Applications**, right-click (or Control-click) **Tłumacz PDF**, choose **Open**, then click **Open** again. On newer macOS versions you may instead need **System Settings → Privacy & Security → Open Anyway**.

## How to use it

1. Drag PDF files or folders onto the window, or use **Choose Files…** / **Choose Folder…**.
2. Pick the languages, the engine and the output: **Translation**, **Bilingual** or **Both**.
3. Click **Translate**. **Stop** finishes the current page and stops. Start again later to continue.

API keys, **Test Engine**, the output folder, the file name suffix, the theme and the interface language are in **Settings**.

Settings, the translation memory, downloaded models and the log are stored in:

| System | Folder |
|---|---|
| Windows | `%APPDATA%\TlumaczPDF` |
| macOS | `~/Library/Application Support/TlumaczPDF` |
| Linux | `~/.config/TlumaczPDF` |

Uninstalling the app keeps this folder and your API keys, so a reinstall picks up where you left off. To remove everything, delete the folder and the `TlumaczPDF:…` entries in Windows Credential Manager (or the `TlumaczPDF` items in the macOS Keychain).

## Translation engines

| Engine | Quality | Cost | Key | Internet | Notes |
|---|---|---|---|---|---|
| **Offline** (default) | Good | Free, no limit | No | Only to download a new language pair once | Runs on your CPU, about 1–3 seconds per page on a typical laptop. Pairs without a direct model go through English. |
| Google Translate | Good | Free | No | Yes | Uses Google's free web endpoint. With very large jobs Google may slow you down; the app waits and retries. |
| DeepL | Very good | 500,000 characters a month free, then paid | Yes ([deepl.com/pro-api](https://www.deepl.com/pro-api)) | Yes | |
| Claude (Anthropic) | Best | Paid per use | Yes ([console.anthropic.com](https://console.anthropic.com/)) | Yes | Translates with the context of the whole page and keeps terminology consistent. The model name can be changed. |
| OpenAI-compatible | Depends on the model | OpenAI: paid; local: free | OpenAI: yes; local: no | OpenAI: yes; local: no | Works with OpenAI, [Ollama](https://ollama.com/) (`http://localhost:11434/v1`) and [LM Studio](https://lmstudio.ai/) (`http://localhost:1234/v1`). |

A page of text is roughly 3,000 characters, so DeepL's free plan covers about 160 pages a month. The app itself has no length limit: long paragraphs are split and joined back together.

## Privacy

- With the **Offline** engine, or a local Ollama / LM Studio server, your documents never leave your computer. The only network access is the one-time download of a missing language model.
- With **Google, DeepL, Claude or OpenAI**, the text of your PDF is sent to that service. Their terms and privacy policies apply.
- **API keys** are saved in the system keychain: Windows Credential Manager, macOS Keychain, or Secret Service via `secret-tool` on Linux. If no keychain is available (for example on Linux without `secret-tool`), the key falls back to the settings file.
- The app has no telemetry and no ads.

## Run from source

You need Python 3.12 or newer with Tkinter (tested with 3.13).

**Windows** (PowerShell). Install Python from [python.org](https://www.python.org/downloads/windows/); the `py` launcher comes with it. The `python` command from the Microsoft Store alias is not enough.

```powershell
py -3.13 -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
.venv\Scripts\python.exe tools\pobierz_model.py en pl models   # optional: prefetch the English → Polish model
.venv\Scripts\python.exe main.py
```

The commands call the virtual environment's Python directly, so you don't need to activate it (activation scripts are blocked by PowerShell's default execution policy).

**macOS and Linux:**

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python tools/pobierz_model.py en pl models   # optional: prefetch the English → Polish model
python main.py
```

- On **macOS**, use Python from [python.org](https://www.python.org/downloads/macos/). The Python that comes with macOS has an outdated Tkinter.
- On **Linux**, install Tkinter first, for example `sudo apt install python3-tk` (Debian/Ubuntu) or `sudo dnf install python3-tkinter` (Fedora). For keychain support install `secret-tool` (`libsecret-tools` on Debian/Ubuntu).
- Drag and drop comes from [tkinterdnd2](https://github.com/Eliav2/tkinterdnd2), which `requirements.txt` installs. Without it the app still works; use the buttons instead.
- If you skip the model download, the offline engine fetches the model the first time you translate.
- `python tests/smoke_test.py` runs a quick test that needs no internet connection. It briefly saves and deletes a test entry (`TlumaczPDF-selftest`) in the system keychain; your own keys are not touched.

## Build it yourself

**Windows:** install [Inno Setup 6](https://jrsoftware.org/isdl.php) (`winget install JRSoftware.InnoSetup`) and double-click `zbuduj_windows.bat` (or run `powershell -ExecutionPolicy Bypass -File build.ps1`). It creates a virtual environment, downloads the model, runs the test and builds everything into `installer_output\`: the installer, the portable ZIP and `SHA256SUMS.txt`.

**macOS:** with Python from python.org, run `bash zbuduj_mac.sh`. It builds `Tłumacz PDF.app` with `TlumaczPDF_mac.spec` and packs it into `dist/TlumaczPDF-macOS-<arch>-<version>.dmg`. Optional code signing and notarization are described at the top of the script.

**GitHub Actions:** [`.github/workflows/build.yml`](.github/workflows/build.yml) builds and tests on Windows and on both kinds of Mac for every push to `main` and every pull request, and can be started by hand. A tag such as `v1.0.0` also creates a release, with notes taken from [CHANGELOG.md](CHANGELOG.md).

To release a new version, change `APP_VERSION` in `app/__init__.py` and the numbers in `version_info.txt`, add a section to `CHANGELOG.md`, then push a matching tag.

## FAQ

**My PDF is a scan and nothing gets translated.**
Scans are pictures of pages and contain no text. The app skips them with a "needs OCR" message. OCR is not supported yet. Run the file through OCR first (for example [OCRmyPDF](https://ocrmypdf.readthedocs.io/) or Adobe Acrobat), then translate the result.

**How good is the offline engine compared with DeepL or Claude?**
It is good enough to understand a document and for most everyday texts. DeepL reads more naturally, and Claude is the best at long sentences, context and consistent terminology. A good approach is to start offline and switch to DeepL or Claude for documents that matter.

**Is text inside images translated?**
No. Labels in photos or charts pasted as pictures stay as they are.

**Why does the translated text use a different font?**
Fonts in PDFs often lack characters such as Polish letters. The app uses the closest standard font (sans-serif, serif or monospace). Bold or italic words inside a paragraph take the paragraph's main style.

**Can it open password-protected files?**
No, they are skipped.

## Contributing

Bug reports and ideas are welcome. Please open an [issue](https://github.com/MarloxDx/tlumacz-pdf/issues) and mention your system, the app version and the engine you used. If you can, attach a small PDF that shows the problem (without personal data). Pull requests are welcome too; please run `python tests/smoke_test.py` before you send one.

## Licence and attributions

Tłumacz PDF is free software released under the [GNU Affero General Public License v3.0](LICENSE).

- [PyMuPDF](https://github.com/pymupdf/PyMuPDF) / MuPDF by Artifex Software: AGPL-3.0.
- [OPUS-MT](https://github.com/Helsinki-NLP/Opus-MT) models by Helsinki-NLP (J. Tiedemann and S. Thottingal, *OPUS-MT – Building open translation services for the World*, EAMT 2020): CC BY 4.0.
- [Argos Translate](https://github.com/argosopentech/argos-translate) model packages: MIT.
- [CTranslate2](https://github.com/OpenNMT/CTranslate2) by OpenNMT: MIT.

See [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md) for the full list. The downloads also include `LICENSE`, `THIRD_PARTY_NOTICES.md` and `THIRD_PARTY_LICENSES.txt` with the licence texts of every bundled library.
