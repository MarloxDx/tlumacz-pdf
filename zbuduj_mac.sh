#!/bin/bash
# =====================================================================
#  Buduje aplikację "Tłumacz PDF.app" oraz obraz DMG
#  (okno z aplikacją i skrótem do folderu Aplikacje).
#
#  Użycie (w Terminalu, w folderze programu):   bash zbuduj_mac.sh
#  Wynik: dist/TlumaczPDF-macOS-<AppleSilicon|Intel>-<wersja>.dmg
#
#  Opcjonalnie - podpis i notaryzacja (konto Apple Developer):
#     CODESIGN_ID="Developer ID Application: Imię Nazwisko (ABCDE12345)" \
#     NOTARY_PROFILE="tlumaczpdf" bash zbuduj_mac.sh
#  (profil tworzy się raz: xcrun notarytool store-credentials tlumaczpdf)
# =====================================================================
set -euo pipefail
cd "$(dirname "$0")"

APP_NAME="Tłumacz PDF"
VERSION="${APP_VERSION:-$(sed -nE 's/^APP_VERSION *= *"([^"]+)".*/\1/p' app/__init__.py)}"
case "$(uname -m)" in
    arm64) ARCH="AppleSilicon" ;;
    *)     ARCH="Intel" ;;
esac
DMG="dist/TlumaczPDF-macOS-${ARCH}-${VERSION}.dmg"

krok() { printf "\n\033[1;34m==>\033[0m \033[1m%s\033[0m\n" "$1"; }

# --- 1. Python 3.12/3.13 z Tk 8.6 (systemowy Python Apple się nie nadaje) ---
PY=""
for c in python3.13 python3.12 python3; do
    if command -v "$c" >/dev/null 2>&1 && \
       "$c" -c 'import sys, tkinter; sys.exit(0 if sys.version_info >= (3, 12) and tkinter.TkVersion >= 8.6 else 1)' 2>/dev/null; then
        PY="$(command -v "$c")"; break
    fi
done
if [ -z "$PY" ]; then
    echo "Nie znaleziono Pythona 3.12 lub 3.13 z Tkinter 8.6."
    echo "Zainstaluj go ze strony: https://www.python.org/downloads/macos/"
    exit 1
fi
krok "Python: $("$PY" --version) - $PY"

# --- 2. Osobne środowisko i zależności ---
krok "Pobieranie zależności"
rm -rf .venv-build build "dist/TlumaczPDF" "dist/$APP_NAME.app"
"$PY" -m venv .venv-build
# shellcheck disable=SC1091
source .venv-build/bin/activate
python -m pip install --upgrade --quiet pip
python -m pip install --quiet -r requirements.txt pyinstaller

# --- 3. Model offline angielski -> polski i test ---
krok "Model offline (angielski -> polski)"
python tools/pobierz_model.py en pl models
krok "Test"
python tests/smoke_test.py

# --- 4. Aplikacja .app ---
krok "Budowanie aplikacji $APP_NAME.app ($ARCH)"
python tools/zbierz_licencje.py build/THIRD_PARTY_LICENSES.txt
APP_VERSION="$VERSION" pyinstaller --noconfirm --clean --log-level WARN TlumaczPDF_mac.spec
APP="dist/$APP_NAME.app"

if [ -n "${CODESIGN_ID:-}" ]; then
    krok "Podpisywanie aplikacji: $CODESIGN_ID"
    codesign --force --deep --options runtime --timestamp \
        --entitlements assets/entitlements.plist --sign "$CODESIGN_ID" "$APP"
    codesign --verify --deep --strict "$APP"
fi

# --- 5. Obraz DMG ze skrótem do Aplikacji ---
krok "Tworzenie DMG"
STAGE="build/dmg"
rm -rf "$STAGE" "$DMG"
mkdir -p "$STAGE"
ditto "$APP" "$STAGE/$APP_NAME.app"
ln -s /Applications "$STAGE/Applications"
for i in 1 2 3; do       # hdiutil bywa chwilowo zajęty ("Resource busy")
    hdiutil create -volname "$APP_NAME" -srcfolder "$STAGE" -ov -format UDZO "$DMG" && break
    [ "$i" = 3 ] && exit 1
    sleep 5
done

if [ -n "${CODESIGN_ID:-}" ]; then
    codesign --force --timestamp --sign "$CODESIGN_ID" "$DMG"
    if [ -n "${NOTARY_PROFILE:-}" ]; then
        krok "Notaryzacja w Apple (zwykle kilka minut)"
        xcrun notarytool submit "$DMG" --keychain-profile "$NOTARY_PROFILE" --wait
        xcrun stapler staple "$DMG"
    fi
fi

deactivate
krok "Gotowe!  $DMG"
open dist >/dev/null 2>&1 || true
