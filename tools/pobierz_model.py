"""Pobiera model offline do folderu `models` (dołączanego do instalatora).
Użycie:  python tools/pobierz_model.py en pl models"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from app import i18n  # noqa: E402
from app.offline import download  # noqa: E402

if __name__ == "__main__":
    # bez tego znak "→" wywraca skrypt, gdy wynik idzie do pliku (strona kodowa cp1250)
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass
    i18n.set_lang("system")
    src, tgt, dest = (sys.argv[1:4] + ["en", "pl", "models"][len(sys.argv[1:4]):])[:3]
    dest = Path(dest)
    if any((p / "metadata.json").exists() and f"{src}_{tgt}" in p.name for p in dest.glob("*")):
        print(i18n.tr(f"Model {src}→{tgt} już jest w {dest}", f"Model {src}→{tgt} is already in {dest}"))
    else:
        print(download(src, tgt, dest, log=print))
