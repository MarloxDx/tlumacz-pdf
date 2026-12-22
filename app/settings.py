"""Zapis/odczyt ustawień w %APPDATA%\\TlumaczPDF\\config.json"""
import json
import os
import sys
from pathlib import Path

from . import APP_ID, keystore

DEFAULTS = {
    "engine": "offline",
    "source_lang": "en",
    "target_lang": "pl",
    "deepl_key": "",
    "claude_key": "",
    "claude_model": "claude-sonnet-5-5",
    "openai_key": "",
    "openai_model": "gpt-4o-mini",
    "openai_url": "https://api.openai.com/v1",
    "suffix": "_{lang}",           # {lang} = kod języka docelowego, np. raport_pl.pdf
    "result": "translated",       # "translated" / "bilingual" / "both"
    "theme": "auto",              # "auto" / "light" / "dark"
    "ui_lang": "auto",            # "auto" / "pl" / "en"
    "output_mode": "same",        # "same" = obok oryginału, "folder" = wybrany folder
    "output_dir": "",
    "skip_existing": True,
    "use_cache": True,
    "last_dir": "",
}


def data_dir() -> Path:
    if os.environ.get("APPDATA"):
        base = Path(os.environ["APPDATA"])
    elif sys.platform == "darwin":
        base = Path.home() / "Library" / "Application Support"
    else:
        base = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config")
    d = base / APP_ID
    d.mkdir(parents=True, exist_ok=True)
    return d


SECRET_KEYS = ("deepl_key", "claude_key", "openai_key")
_in_store = {}          # klucze, które już leżą w sejfie systemu (unikamy zbędnych zapisów)


_ALLOWED = {
    "engine": ("offline", "google", "deepl", "claude", "openai"),
    "result": ("translated", "bilingual", "both"),
    "theme": ("auto", "light", "dark"),
    "ui_lang": ("auto", "pl", "en"),
    "output_mode": ("same", "folder"),
}


def _clean(raw: dict) -> dict:
    cfg = dict(DEFAULTS)
    if not isinstance(raw, dict):
        return cfg
    for k, default in DEFAULTS.items():
        if k not in raw:
            continue
        v = raw[k]
        if isinstance(default, bool):
            cfg[k] = v if isinstance(v, bool) else default
        elif isinstance(default, str):
            if not isinstance(v, str):
                cfg[k] = default
            elif k in _ALLOWED and v not in _ALLOWED[k]:
                cfg[k] = default
            else:
                cfg[k] = v
    return cfg


def load() -> dict:
    cfg = dict(DEFAULTS)
    p = data_dir() / "config.json"
    if p.exists():
        try:
            raw = json.loads(p.read_text(encoding="utf-8-sig"))
            cfg = _clean(raw)
        except Exception:
            pass
    for k in SECRET_KEYS:
        if not cfg.get(k):
            v = keystore.get_secret(k)
            if v:
                cfg[k] = v
                _in_store[k] = v
    return cfg


def save(cfg: dict) -> None:
    """Klucze API trafiają do sejfu systemu (Menedżer poświadczeń Windows /
    Pęk kluczy macOS), a w pliku zostaje pusty wpis. Gdy sejf jest
    niedostępny, klucz zapisujemy w pliku jak dawniej."""
    data = _clean(cfg)
    for k in SECRET_KEYS:
        v = (data.get(k) or "").strip()
        if _in_store.get(k) == v or (not v and k not in _in_store):
            stored = True
        else:
            stored = keystore.set_secret(k, v)
            if stored:
                _in_store[k] = v
        if stored:
            data[k] = ""
    p = data_dir() / "config.json"
    tmp = p.with_suffix(".tmp")
    try:
        tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        os.replace(tmp, p)
    except OSError:
        try:
            if tmp.exists():
                tmp.unlink()
        except OSError:
            pass
        raise
