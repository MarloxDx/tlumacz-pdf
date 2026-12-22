"""Sprawdza, od której wersji macOS działają biblioteki w gotowej aplikacji .app.
Checks the minimum macOS version of every binary inside a built .app bundle.

Użycie / usage:  python tools/sprawdz_macos.py "dist/Tłumacz PDF.app" 11.0
Kod wyjścia 1, gdy któryś plik wymaga nowszego systemu niż podany."""
import subprocess
import sys
from pathlib import Path


def _ver(s):
    return tuple(int(x) for x in s.split("."))


def min_versions(path):
    """Zwraca listę wersji minimalnych z nagłówków Mach-O (po jednej na architekturę)."""
    try:
        out = subprocess.run(["otool", "-l", str(path)], capture_output=True, text=True, timeout=60).stdout
    except (OSError, subprocess.TimeoutExpired):
        return []
    found, lines = [], out.splitlines()
    for i, line in enumerate(lines):
        s = line.strip()
        if s in ("cmd LC_BUILD_VERSION", "cmd LC_VERSION_MIN_MACOSX"):
            key = "minos" if "BUILD" in s else "version"
            for nxt in lines[i + 1:i + 6]:
                parts = nxt.split()
                if len(parts) == 2 and parts[0] == key:
                    found.append(parts[1])
                    break
    return found


def main(app, limit):
    worst = []
    for p in Path(app).rglob("*"):
        if not p.is_file() or p.is_symlink():
            continue
        with open(p, "rb") as f:
            magic = f.read(4)
        if magic not in (b"\xcf\xfa\xed\xfe", b"\xca\xfe\xba\xbe", b"\xce\xfa\xed\xfe"):
            continue
        for v in min_versions(p):
            worst.append((_ver(v), v, p))
    worst.sort(reverse=True)
    top = worst[0][1] if worst else "?"
    print(f"Highest minimum macOS version: {top} ({len(worst)} binaries checked)")
    bad = [w for w in worst if w[0] > _ver(limit)]
    for _, v, p in bad[:30]:
        print(f"  needs macOS {v}: {p}")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else "11.0"))
