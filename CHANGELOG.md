# Changelog

All notable changes to Tłumacz PDF are listed here.
The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the project uses [Semantic Versioning](https://semver.org/).

## [1.1.0] – 2026-12-22

### Added
- **Side-by-side preview window.** Click **Preview** under the file list, press `Space` (or right-click a file) to inspect the original and the translated PDF side by side at the same scale, with **Side by side / Original / Translation** modes, synchronized scrolling, zoom (`−` / `+` / `Fit` or `Ctrl` + scroll wheel), page navigation (`←` / `→`, jump to page), and a quick file switcher.
- **Live single-page preview before translating the whole file.** When a file has not been translated yet, the preview lets you translate just the current page in memory (using the configured engine and translation memory, without leaving files in your folder) so you can verify layout and quality first.
- **Bilingual fallback in preview.** If only the bilingual output exists, the preview extracts and shows the translation half next to the original.
- **Zero Windows file locks for normal files.** PDFs up to 64 MB are loaded into memory so an open preview never blocks re-translating or overwriting the result on Windows.
- **Polish and English language picker in the Windows installer.** The setup wizard now always lets you choose **English** or **Polski** (defaulting to your system language) and applies that choice on first launch without touching existing settings on upgrade.

### Fixed
- Documentation and release notes now state **macOS 14+ (Sonoma)** as the required macOS version, matching the bundled libraries.

## [1.0.0] – 2026-12-22

First public release.

### Added
- **Layout-preserving translation.** Only the text is replaced. Images, vector graphics, backgrounds, tables, links and form fields stay where they were. The result is saved as a new PDF next to the original or in a folder you choose.
- **Offline engine (default).** Built in, runs on your CPU, needs no internet connection, no account and no key, and has no character limit. It uses OPUS-MT models in the Argos Translate format, run with CTranslate2. The English → Polish model is included in the Windows and macOS builds. Other language pairs are downloaded once, on first use. Pairs without a direct model are translated through English.
- **Online engines:** Google Translate (free, no key), DeepL (API key), Claude by Anthropic (API key) and any OpenAI-compatible server: OpenAI itself or a local Ollama / LM Studio.
- **Bilingual output.** The original and the translation side by side on every page, or both files at once: the translation and the bilingual version. Rotated pages, annotations, filled-in forms and links show up correctly in the bilingual file.
- **Safe by default.** The original PDF is never overwritten, including in folder mode. Duplicate names from different folders are saved as `name (2)_pl.pdf`. Folder scanning skips junction loops, unreadable subfolders and existing outputs. Clear messages explain missing, empty, damaged, password-protected and scanned files, folders dropped instead of PDFs, files that are open in another program, and online services that limit requests.
- **Batch translation.** Add files or whole folders (with subfolders), or drag and drop them onto the window. Odd filenames, Unicode paths and Windows `.lnk` shortcuts are handled cleanly. With a separate output folder, the folder structure is recreated.
- **Resilient translation memory.** Translated fragments are cached in a local SQLite database, so a stopped or interrupted run resumes quickly and nothing is sent to an online service twice. Damaged caches are moved aside as `.broken` and rebuilt automatically; locked caches are left untouched and never stop a translation.
- **Safe settings and API keys.** API keys are stored in the system keychain (Windows Credential Manager, macOS Keychain or Secret Service via `secret-tool` on Linux), not in a plain settings file, and redacted from error messages and logs. Damaged or outdated `config.json` files fall back cleanly to defaults, with UTF-8 BOM support.
- **Light and dark theme** that follows the system, with a calm look inspired by Apple's Human Interface Guidelines and shared with Edytor PDF.
- **English and Polish interface**, picked automatically from the system language, with keyboard shortcuts (`Ctrl+O`, `Ctrl+,` / `⌘O`, `⌘,`, arrow keys in segmented controls) and smart truncation for long filenames.
- **No sleep during long jobs** (Windows and macOS): the computer stays awake while a batch is being translated.
- Windows installer in English and Polish (no administrator rights needed), a portable ZIP, and DMGs for macOS on Apple Silicon and Intel, all built automatically with GitHub Actions.

[1.1.0]: https://github.com/MarloxDx/tlumacz-pdf/releases/tag/v1.1.0
[1.0.0]: https://github.com/MarloxDx/tlumacz-pdf/releases/tag/v1.0.0
