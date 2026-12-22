# Third-party notices

Tłumacz PDF is licensed under the [GNU Affero General Public License v3.0](LICENSE).
It is built on the open-source projects and models listed below. Their licences apply to their parts of the program. The Windows and macOS downloads also contain `THIRD_PARTY_LICENSES.txt`, generated during the build by `tools/zbierz_licencje.py`. It lists every bundled Python package with its version and licence, includes the licence texts the packages ship with, and ends with the Python licence (which also covers Tcl/Tk, OpenSSL, SQLite and the other libraries that come with Python). For the few packages that ship without a licence text, the file links to the project page.

## Translation models

### OPUS-MT (Helsinki-NLP)

The offline engine uses machine translation models from the OPUS-MT project by the Language Technology Research Group at the University of Helsinki (Helsinki-NLP).

- Authors: Jörg Tiedemann and Santhosh Thottingal
- Paper: "OPUS-MT – Building open translation services for the World", *Proceedings of the 22nd Annual Conference of the European Association for Machine Translation (EAMT)*, Lisbon, Portugal, 2020
- Project: https://github.com/Helsinki-NLP/Opus-MT
- Licence: [Creative Commons Attribution 4.0 International (CC BY 4.0)](https://creativecommons.org/licenses/by/4.0/)

The models are used in the packaged form described below. They were converted to the CTranslate2 format by the Argos Translate project. Tłumacz PDF does not change the model files.

### Argos Translate packages

- The models are distributed as Argos Translate packages (`.argosmodel`), listed in the [argospm-index](https://github.com/argosopentech/argospm-index).
- The Windows and macOS builds include the package `translate-en_pl-1_9` (English → Polish, version 1.9). Other packages are downloaded on first use into the user data folder.
- Argos Translate: https://github.com/argosopentech/argos-translate, © Argos Open Technologies, LLC, [MIT License](https://github.com/argosopentech/argos-translate/blob/master/LICENSE).
- The package also contains a sentence-splitting model from [Stanza](https://github.com/stanfordnlp/stanza) (Stanford NLP Group), licensed under the [Apache License 2.0](https://www.apache.org/licenses/LICENSE-2.0).

## Libraries

| Component | Used for | Licence |
|---|---|---|
| [PyMuPDF](https://github.com/pymupdf/PyMuPDF) and [MuPDF](https://mupdf.com/), © Artifex Software, Inc. | Reading and writing PDF files | AGPL-3.0 (commercial licences available from Artifex) |
| [CTranslate2](https://github.com/OpenNMT/CTranslate2), © OpenNMT | Running the offline models on the CPU | MIT |
| [SentencePiece](https://github.com/google/sentencepiece), © Google | Tokenisation for some offline models | Apache-2.0 |
| [sacremoses](https://github.com/hplt-project/sacremoses) | Tokenisation for some offline models | MIT |
| [subword-nmt](https://github.com/rsennrich/subword-nmt), © Rico Sennrich | BPE segmentation for some offline models | MIT |
| [NumPy](https://numpy.org/) with the bundled [OpenBLAS](https://www.openblas.net/) | Needed by CTranslate2 | BSD-3-Clause and others (texts included in `THIRD_PARTY_LICENSES.txt`) |
| Intel OpenMP runtime (`libiomp5md.dll`, Windows only), shipped inside the CTranslate2 package | Parallel computing for the offline engine | Intel's redistributable runtime licence |
| [Requests](https://github.com/psf/requests), urllib3, idna, charset-normalizer, certifi | Online engines and model downloads | Apache-2.0, MIT, BSD-3-Clause, MIT, MPL-2.0 |
| regex, click, joblib, tqdm, PyYAML (dependencies of sacremoses and subword-nmt) | Tokenisation helpers | Apache-2.0, BSD-3-Clause, BSD-3-Clause, MPL-2.0 and MIT, MIT |
| [tkinterdnd2](https://github.com/Eliav2/tkinterdnd2) with [tkdnd](https://github.com/petasis/tkdnd) | Drag and drop of files | MIT (tkinterdnd2), BSD-style (tkdnd) |
| [Python](https://www.python.org/) with Tcl/Tk, OpenSSL, SQLite, zlib and other bundled libraries | Runtime and user interface | PSF License; Tcl/Tk License (BSD-style); Apache-2.0 (OpenSSL); public domain (SQLite); zlib |
| [PyInstaller](https://pyinstaller.org/) bootloader | Packaging the app | GPL-2.0 with a bootloader exception that allows any licence for the packaged program |

The Windows installer is created with [Inno Setup](https://jrsoftware.org/isinfo.php) by Jordan Russell and Martijn Laan.

## Online services

The Google, DeepL, Claude (Anthropic) and OpenAI engines send text to the respective service only when you choose them. Their own terms of use and privacy policies apply. Tłumacz PDF is not affiliated with or endorsed by any of these companies, and all trademarks belong to their owners.
