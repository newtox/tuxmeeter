#!/usr/bin/env bash
set -e

SRC="$(cd "$(dirname "$0")" && pwd)"
APP_DIR="$HOME/.local/share/tuxmeeter"
BIN="$HOME/.local/bin/tuxmeeter"
DESKTOP="$HOME/.local/share/applications/tuxmeeter.desktop"
ICON="$HOME/.local/share/icons/hicolor/256x256/apps/tuxmeeter.png"

if [ "$1" = "--uninstall" ]; then
    pkill -f "python3 -m tuxmeeter" 2>/dev/null || true
    rm -rf "$APP_DIR" "$BIN" "$DESKTOP" "$ICON"
    echo "TuxMeeter removed. Your settings are kept in ~/.config/tuxmeeter"
    exit 0
fi

pkgs=()
command -v pactl   >/dev/null || pkgs+=(pulseaudio-utils)
command -v pw-link >/dev/null && command -v pw-dump >/dev/null || pkgs+=(pipewire-utils)
command -v pw-jack >/dev/null || pkgs+=(pipewire-jack-audio-connection-kit)
python3 -c "import PySide6" 2>/dev/null || pkgs+=(python3-pyside6)
python3 -c "import numpy" 2>/dev/null || pkgs+=(python3-numpy)
python3 -c "import scipy" 2>/dev/null || pkgs+=(python3-scipy)

if [ ${#pkgs[@]} -gt 0 ]; then
    echo "Missing packages: ${pkgs[*]}"
    if command -v dnf >/dev/null; then
        sudo dnf install -y "${pkgs[@]}"
    else
        echo "Please install these packages with your package manager and run this script again."
        exit 1
    fi
    if ! python3 -c "import PySide6" 2>/dev/null; then
        python3 -m pip install --user PySide6-Essentials
    fi
fi
python3 -c "import jack" 2>/dev/null || pw-jack python3 -c "import jack" 2>/dev/null || python3 -m pip install --user JACK-Client
python3 -c "import importlib.util, sys; sys.exit(importlib.util.find_spec('pyrnnoise') is None)" 2>/dev/null \
    || python3 -m pip install --user --no-deps pyrnnoise || echo "RNNoise not installed – the voice denoiser stays unavailable."

rm -rf "$APP_DIR"
mkdir -p "$APP_DIR" "$(dirname "$BIN")" "$(dirname "$DESKTOP")"
cp -r "$SRC/src/tuxmeeter" "$APP_DIR/"
find "$APP_DIR" -name "__pycache__" -type d -prune -exec rm -rf {} +

cat > "$BIN" <<EOS
#!/bin/sh
PYTHONPATH="$APP_DIR\${PYTHONPATH:+:\$PYTHONPATH}" exec python3 -m tuxmeeter "\$@"
EOS
chmod 755 "$BIN"

install -Dm644 "$SRC/data/tuxmeeter.png" "$ICON"
sed "s|^Exec=.*|Exec=$BIN|" "$SRC/data/tuxmeeter.desktop" > "$DESKTOP"
update-desktop-database "$(dirname "$DESKTOP")" 2>/dev/null || true

echo
echo "Done! Start TuxMeeter from your application menu or with: tuxmeeter"
case ":$PATH:" in
    *":$HOME/.local/bin:"*) ;;
    *) echo "Note: ~/.local/bin is not in your PATH – use the full path $BIN." ;;
esac
