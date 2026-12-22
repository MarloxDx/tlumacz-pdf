"""Zbiera licencje bibliotek dołączanych do programu w jeden plik tekstowy.
Collects the licences of the bundled libraries into one text file.

Użycie / usage:  python tools/zbierz_licencje.py <plik_wyjściowy>
Uruchamiane przez build.ps1, zbuduj_mac.sh i GitHub Actions po instalacji zależności."""
import importlib.metadata as md
import re
import sys
import sysconfig
from pathlib import Path

# narzędzia potrzebne tylko do budowania; nie trafiają do programu
BUILD_ONLY = {"pip", "pyinstaller", "pyinstaller-hooks-contrib", "altgraph", "pefile",
              "pywin32-ctypes", "macholib", "wheel"}
LICENSE_FILE = re.compile(r"(^|/)(LICEN[CS]E|COPYING|NOTICE)[^/]*$", re.I)
RULE = "=" * 78


def _licence_name(meta):
    if meta.get("License-Expression"):
        return meta["License-Expression"]
    lic = (meta.get("License") or "").strip()
    if lic and len(lic) < 120 and "\n" not in lic:
        return lic
    cls = [c.split("::")[-1].strip() for c in meta.get_all("Classifier") or [] if c.startswith("License")]
    return "; ".join(cls) or "see the project page"


def _url(meta):
    for v in meta.get_all("Project-URL") or []:
        name, _, link = v.partition(",")
        if name.strip().lower() in ("source", "source code", "repository", "homepage", "home", "code"):
            return link.strip()
    return meta.get("Home-page") or ""


def _python_licence():
    for base in (Path(sys.base_prefix), Path(sysconfig.get_paths()["stdlib"])):
        for name in ("LICENSE.txt", "LICENSE"):
            p = base / name
            if p.is_file():
                return p.read_text(encoding="utf-8", errors="replace")
    return None


def main(out):
    parts = [
        "Tłumacz PDF: third-party licences",
        "This file lists the open-source components bundled with this build and their licence texts.",
        "It is generated automatically during the build (tools/zbierz_licencje.py).",
        "See also THIRD_PARTY_NOTICES.md and LICENSE (GNU AGPL-3.0) next to this file.",
        "",
    ]
    dists = {}
    for d in md.distributions():
        name = d.metadata["Name"]
        if name and name.lower() not in BUILD_ONLY:
            dists[name.lower()] = d
    for key in sorted(dists):
        d = dists[key]
        meta = d.metadata
        parts += [RULE, f"{meta['Name']} {d.version}", f"Licence: {_licence_name(meta)}"]
        if _url(meta):
            parts.append(f"Project: {_url(meta)}")
        texts = []
        for f in d.files or []:
            s = str(f).replace("\\", "/")
            if ".dist-info/" in s and LICENSE_FILE.search(s):
                try:
                    texts.append((s.split(".dist-info/", 1)[1], f.read_text(encoding="utf-8")))
                except (OSError, UnicodeDecodeError):
                    continue
        if not texts:
            parts.append("(The package does not include its licence text. "
                         "The full text is on the project page above.)")
        for fname, text in texts:
            parts += ["", f"--- {fname} ---", text.strip()]
        parts.append("")
    py = _python_licence()
    parts += [RULE, f"Python {sys.version.split()[0]} (including Tcl/Tk, OpenSSL, SQLite and other "
              "libraries that come with it)", "Licence: PSF License Agreement and the licences below", ""]
    parts.append(py.strip() if py else "See https://docs.python.org/3/license.html")
    parts.append("")
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(parts), encoding="utf-8")
    print(f"{out}: {len(dists)} packages")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "THIRD_PARTY_LICENSES.txt")
