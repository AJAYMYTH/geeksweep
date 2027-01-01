#!/usr/bin/env bash
set -euo pipefail

PROJECT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
APP_DIR="${XDG_DATA_HOME:-$HOME/.local/share}/applications"
ICON_DIR="${XDG_DATA_HOME:-$HOME/.local/share}/icons/hicolor/scalable/apps"

mkdir -p "$APP_DIR" "$ICON_DIR"
cp "$PROJECT_DIR/assets/geeksweep.svg" "$ICON_DIR/geeksweep.svg"

cat > "$APP_DIR/geeksweep.desktop" <<EOF
[Desktop Entry]
Type=Application
Name=GeekSweep
GenericName=Application Uninstaller
Comment=Uninstall Fedora RPM/DNF5, Flatpak, and AppImage apps and clean leftover user files
Exec=env PYTHONPATH=$PROJECT_DIR python3 -m geeksweep
Icon=geeksweep
Terminal=false
Categories=System;Utility;PackageManager;
Keywords=uninstall;remove;clean;leftovers;dnf;flatpak;rpm;appimage;
StartupWMClass=GeekSweep
EOF

echo "Installed desktop launcher: $APP_DIR/geeksweep.desktop"
echo "Installed icon:             $ICON_DIR/geeksweep.svg"
