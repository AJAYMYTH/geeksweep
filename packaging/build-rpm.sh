#!/usr/bin/env bash
set -euo pipefail

VERSION="${1:-0.1.0}"
OUT_DIR="${2:-dist}"
ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
TOPDIR="$(mktemp -d)"
trap 'rm -rf "$TOPDIR"' EXIT

mkdir -p "$TOPDIR"/{BUILD,RPMS,SOURCES,SPECS,SRPMS} "$OUT_DIR"

SRC_STAGE="$(mktemp -d)"
trap 'rm -rf "$TOPDIR" "$SRC_STAGE"' EXIT
mkdir -p "$SRC_STAGE/geeksweep-${VERSION}"
cp -r "$ROOT_DIR/geeksweep" "$ROOT_DIR/assets" "$ROOT_DIR/packaging" \
  "$ROOT_DIR/LICENSE" "$ROOT_DIR/README.md" "$ROOT_DIR/CHANGELOG.md" \
  "$SRC_STAGE/geeksweep-${VERSION}/"
find "$SRC_STAGE/geeksweep-${VERSION}" -type d -name "__pycache__" -exec rm -rf {} +
tar -C "$SRC_STAGE" -czf "$TOPDIR/SOURCES/geeksweep-${VERSION}.tar.gz" "geeksweep-${VERSION}"

cp "$ROOT_DIR/packaging/geeksweep.spec" "$TOPDIR/SPECS/geeksweep.spec"

rpmbuild \
  --define "_topdir $TOPDIR" \
  --define "app_version $VERSION" \
  -ba "$TOPDIR/SPECS/geeksweep.spec"

find "$TOPDIR/RPMS" -name "*.rpm" -exec cp {} "$OUT_DIR/" \;
find "$TOPDIR/SRPMS" -name "*.src.rpm" -exec cp {} "$OUT_DIR/" \;
echo "Built RPM packages in $OUT_DIR:"
ls -lh "$OUT_DIR"/*.rpm
