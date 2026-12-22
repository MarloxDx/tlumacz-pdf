# -*- mode: python ; coding: utf-8 -*-
# Budowanie:  pyinstaller TlumaczPDF.spec --noconfirm
import os

from PyInstaller.utils.hooks import collect_all

datas = [("assets/icon.ico", "assets")]
if os.path.isdir("models"):            # wbudowany model offline (tools/pobierz_model.py)
    datas.append(("models", "models"))
binaries = []
hiddenimports = []
for pkg in ("tkinterdnd2", "ctranslate2", "sacremoses", "subword_nmt", "sentencepiece"):
    d, b, h = collect_all(pkg)
    datas += d; binaries += b; hiddenimports += h

a = Analysis(
    ["main.py"],
    pathex=[],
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
    icon="assets/icon.ico",
    version="version_info.txt",
    console=False,          # aplikacja okienkowa, bez czarnego okna konsoli
    upx=False,              # bez UPX = mniej fałszywych alarmów antywirusów
)
coll = COLLECT(exe, a.binaries, a.datas, name="TlumaczPDF", upx=False)
