# -*- mode: python ; coding: utf-8 -*-
# Przepis PyInstallera dla macOS: buduje "dist/Tłumacz PDF.app".
# Budowanie:  bash zbuduj_mac.sh   (albo: pyinstaller TlumaczPDF_mac.spec --noconfirm)
# Wersja: zmienna APP_VERSION albo APP_VERSION z app/__init__.py.
# Podpis (opcjonalnie): zmienna CODESIGN_ID="Developer ID Application: ..."
import os
import re

from PyInstaller.utils.hooks import collect_all

APP_NAME = "Tłumacz PDF"
ROOT = SPECPATH


def _version():
    with open(os.path.join(ROOT, "app", "__init__.py"), encoding="utf-8") as f:
        return re.search(r'APP_VERSION\s*=\s*"([^"]+)"', f.read()).group(1)


VERSION = os.environ.get("APP_VERSION") or _version()
ICON = os.path.join(ROOT, "assets", "icon.icns")
if not os.path.exists(ICON):            # bez .icns PyInstaller przerobi .ico (wymaga Pillow)
    ICON = os.path.join(ROOT, "assets", "icon.ico")

datas = [(os.path.join(ROOT, "assets", "icon.ico"), "assets"),
         (os.path.join(ROOT, "LICENSE"), "."),
         (os.path.join(ROOT, "THIRD_PARTY_NOTICES.md"), ".")]
_LICENCES = os.path.join(ROOT, "build", "THIRD_PARTY_LICENSES.txt")   # tools/zbierz_licencje.py
if os.path.exists(_LICENCES):
    datas.append((_LICENCES, "."))
if os.path.isdir(os.path.join(ROOT, "models")):   # wbudowany model offline (tools/pobierz_model.py)
    datas.append((os.path.join(ROOT, "models"), "models"))
binaries = []
hiddenimports = []
for pkg in ("tkinterdnd2", "ctranslate2", "sacremoses", "subword_nmt", "sentencepiece"):
    d, b, h = collect_all(pkg)
    datas += d; binaries += b; hiddenimports += h


def _not_other_os(entry):
    # tkinterdnd2 może zawierać biblioteki tkdnd dla Windows i Linuksa - na Macu zbędne
    src = entry[0].replace("\\", "/").lower()
    return not ("/tkdnd/" in src and ("/win" in src or "/linux" in src))


datas = [e for e in datas if _not_other_os(e)]
binaries = [e for e in binaries if _not_other_os(e)]

a = Analysis(
    [os.path.join(ROOT, "main.py")],
    pathex=[ROOT],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    excludes=["pandas", "matplotlib", "PIL", "onnxruntime", "IPython", "pytest", "torch"],
    noarchive=False,
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="TlumaczPDF",
    console=False,
    argv_emulation=False,
    upx=False,
    codesign_identity=os.environ.get("CODESIGN_ID") or None,
    entitlements_file=os.path.join(ROOT, "assets", "entitlements.plist"),
)
coll = COLLECT(exe, a.binaries, a.datas, upx=False, name="TlumaczPDF")
app = BUNDLE(
    coll,
    name=APP_NAME + ".app",
    icon=ICON,
    bundle_identifier="io.github.marloxdx.tlumaczpdf",
    version=VERSION,
    info_plist={
        "CFBundleName": APP_NAME,
        "CFBundleDisplayName": APP_NAME,
        "CFBundleShortVersionString": VERSION,
        "CFBundleVersion": VERSION,
        "LSMinimumSystemVersion": "14.0",
        "NSHighResolutionCapable": True,          # ostry tekst na ekranach Retina
        "LSApplicationCategoryType": "public.app-category.productivity",
        "NSHumanReadableCopyright": "Tłumacz PDF, licencja AGPL-3.0",
    },
)
