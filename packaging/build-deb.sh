#!/usr/bin/env bash
set -euo pipefail

VERSION="${1:-0.1.0}"
OUT_DIR="${2:-dist}"
ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
STAGE_ROOT="$(mktemp -d)"
trap 'rm -rf "$STAGE_ROOT"' EXIT

DEB_ROOT="$STAGE_ROOT/geeksweep_${VERSION}_all"
mkdir -p \
  "$DEB_ROOT/DEBIAN" \
  "$DEB_ROOT/usr/lib/geeksweep" \
  "$DEB_ROOT/usr/bin" \
  "$DEB_ROOT/usr/share/applications" \
  "$DEB_ROOT/usr/share/icons/hicolor/scalable/apps" \
  "$DEB_ROOT/usr/share/doc/geeksweep" \
  "$OUT_DIR"

cp -r "$ROOT_DIR/geeksweep" "$DEB_ROOT/usr/lib/geeksweep/"
find "$DEB_ROOT/usr/lib/geeksweep" -type d -name "__pycache__" -exec rm -rf {} +
find "$DEB_ROOT/usr/lib/geeksweep" -type f -name "*.py[co]" -delete

cp "$ROOT_DIR/assets/geeksweep.svg" "$DEB_ROOT/usr/lib/geeksweep/assets_geeksweep.svg"
mkdir -p "$DEB_ROOT/usr/lib/geeksweep/assets"
mv "$DEB_ROOT/usr/lib/geeksweep/assets_geeksweep.svg" "$DEB_ROOT/usr/lib/geeksweep/assets/geeksweep.svg"

cat > "$DEB_ROOT/usr/bin/geeksweep" <<'EOF'
#!/usr/bin/env bash
set -euo pipefail
export PYTHONPATH="/usr/lib/geeksweep${PYTHONPATH:+:$PYTHONPATH}"
exec python3 -m geeksweep "$@"
EOF
chmod 0755 "$DEB_ROOT/usr/bin/geeksweep"

cp "$ROOT_DIR/packaging/geeksweep.desktop" "$DEB_ROOT/usr/share/applications/geeksweep.desktop"
cp "$ROOT_DIR/assets/geeksweep.svg" "$DEB_ROOT/usr/share/icons/hicolor/scalable/apps/geeksweep.svg"
cp "$ROOT_DIR/LICENSE" "$DEB_ROOT/usr/share/doc/geeksweep/copyright"
cp "$ROOT_DIR/README.md" "$DEB_ROOT/usr/share/doc/geeksweep/README.md"

INSTALLED_SIZE="$(du -sk "$DEB_ROOT/usr" | awk '{print $1}')"

cat > "$DEB_ROOT/DEBIAN/control" <<EOF
Package: geeksweep
Version: ${VERSION}
Section: utils
Priority: optional
Architecture: all
Installed-Size: ${INSTALLED_SIZE}
Depends: python3 (>= 3.10), python3-pyside6.qtwidgets | python3-pyside6, libglib2.0-bin, xdg-utils
Recommends: flatpak, policykit-1
Maintainer: AJAYMYTH <javaliajayakumar8574@gmail.com>
Homepage: https://github.com/AJAYMYTH/geeksweep
Description: Application uninstaller and leftover cleaner for Linux
 GeekSweep is inspired by Geek Uninstaller on Windows. It provides a fast
 searchable table for inspecting, uninstalling, and cleaning leftover user
 data for RPM/DNF5, Flatpak, AppImage, and local .desktop applications.
EOF

chmod 0755 "$DEB_ROOT/DEBIAN"
chmod 0644 "$DEB_ROOT/DEBIAN/control"

OUT_FILE="$(realpath -m "$OUT_DIR")/geeksweep_${VERSION}_all.deb"
dpkg-deb --build --root-owner-group "$DEB_ROOT" "$OUT_FILE"
echo "Built Debian package: $OUT_FILE"
