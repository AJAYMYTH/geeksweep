#!/usr/bin/env bash
set -euo pipefail

VERSION="${1:-0.1.0}"
OUT_DIR="${2:-dist}"
ARCH="${ARCH:-x86_64}"
ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
WORK_DIR="$(mktemp -d)"
trap 'rm -rf "$WORK_DIR"' EXIT

mkdir -p "$OUT_DIR"
OUT_ABS="$(realpath -m "$OUT_DIR")"

echo "Building standalone binary with PyInstaller..."
cat > "$WORK_DIR/entry.py" <<'PYEOF'
from geeksweep.__main__ import main

if __name__ == "__main__":
    raise SystemExit(main())
PYEOF

pyinstaller \
  --noconfirm \
  --clean \
  --onedir \
  --name geeksweep \
  --paths "$ROOT_DIR" \
  --add-data "$ROOT_DIR/assets/geeksweep.svg:assets" \
  --collect-submodules geeksweep \
  --distpath "$WORK_DIR/dist" \
  --workpath "$WORK_DIR/build" \
  --specpath "$WORK_DIR" \
  "$WORK_DIR/entry.py"

APPDIR="$WORK_DIR/AppDir"
mkdir -p "$APPDIR/usr/bin" "$APPDIR/usr/share/applications" "$APPDIR/usr/share/icons/hicolor/scalable/apps"
cp -r "$WORK_DIR/dist/geeksweep" "$APPDIR/usr/bin/geeksweep-bin"
cp "$ROOT_DIR/packaging/geeksweep.desktop" "$APPDIR/geeksweep.desktop"
cp "$ROOT_DIR/packaging/geeksweep.desktop" "$APPDIR/usr/share/applications/geeksweep.desktop"
cp "$ROOT_DIR/assets/geeksweep.svg" "$APPDIR/geeksweep.svg"
cp "$ROOT_DIR/assets/geeksweep.svg" "$APPDIR/.DirIcon"
cp "$ROOT_DIR/assets/geeksweep.svg" "$APPDIR/usr/share/icons/hicolor/scalable/apps/geeksweep.svg"

cat > "$APPDIR/AppRun" <<'EOF'
#!/usr/bin/env bash
set -euo pipefail
HERE="$(dirname "$(readlink -f "${0}")")"
exec "${HERE}/usr/bin/geeksweep-bin/geeksweep" "$@"
EOF
chmod 0755 "$APPDIR/AppRun"

APPIMAGETOOL="${APPIMAGETOOL:-appimagetool}"
if ! command -v "$APPIMAGETOOL" >/dev/null 2>&1; then
  APPIMAGETOOL="$WORK_DIR/appimagetool"
  curl -fsSL "https://github.com/AppImage/appimagetool/releases/download/continuous/appimagetool-${ARCH}.AppImage" -o "$APPIMAGETOOL"
  chmod +x "$APPIMAGETOOL"
fi

OUT_FILE="${OUT_ABS}/GeekSweep-${VERSION}-${ARCH}.AppImage"
ARCH="$ARCH" "$APPIMAGETOOL" --appimage-extract-and-run "$APPDIR" "$OUT_FILE"
echo "Built AppImage: $OUT_FILE"
