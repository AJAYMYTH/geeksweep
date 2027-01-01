#!/usr/bin/env bash
set -euo pipefail

VERSION="${1:-0.1.0}"
OUT_DIR="${2:-dist}"
ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
STAGE_ROOT="$(mktemp -d)"
trap 'rm -rf "$STAGE_ROOT"' EXIT

PKG_DIR="$STAGE_ROOT/geeksweep-${VERSION}"
mkdir -p "$PKG_DIR/bin" "$PKG_DIR/assets" "$OUT_DIR"

cp -r "$ROOT_DIR/geeksweep" "$PKG_DIR/"
find "$PKG_DIR/geeksweep" -type d -name "__pycache__" -exec rm -rf {} +
find "$PKG_DIR/geeksweep" -type f -name "*.py[co]" -delete

cp "$ROOT_DIR/assets/geeksweep.svg" "$PKG_DIR/assets/"
cp "$ROOT_DIR/pyproject.toml" "$ROOT_DIR/README.md" "$ROOT_DIR/LICENSE" "$ROOT_DIR/install-desktop.sh" "$PKG_DIR/"
chmod 0755 "$PKG_DIR/install-desktop.sh"

cat > "$PKG_DIR/bin/geeksweep" <<'EOF'
#!/usr/bin/env bash
set -euo pipefail
APP_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
export PYTHONPATH="${APP_DIR}${PYTHONPATH:+:$PYTHONPATH}"
exec python3 -m geeksweep "$@"
EOF
chmod 0755 "$PKG_DIR/bin/geeksweep"

OUT_FILE="$(realpath -m "$OUT_DIR")/geeksweep-${VERSION}-linux-portable.tar.gz"
tar -C "$STAGE_ROOT" -czf "$OUT_FILE" "geeksweep-${VERSION}"
echo "Built portable tarball: $OUT_FILE"
