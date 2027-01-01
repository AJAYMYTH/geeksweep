# MEMORY.md — GeekSweep (Fedora Application Uninstaller)

## Project Overview
GeekSweep is a native Fedora desktop application inspired by Geek Uninstaller (Windows) for inspecting, searching, uninstalling, and cleaning leftover user data for installed applications across RPM/DNF5, Flatpak, AppImage, and local `.desktop` entries.

## Technology Stack
- **Language:** Python 3.10+ (tested on Python 3.15.3 locally; CI tests 3.11–3.13)
- **GUI Toolkit:** PySide6 (Qt 6.12) — native look and Wayland support on Fedora 45 KDE Plasma
- **System Integration:** `dnf5`, `rpm`, `flatpak`, `pkexec`, `gio trash`, `xdg-open`
- **Packaging / CI/CD:** GitHub Actions, `rpmbuild`, `dpkg-deb`, `makepkg`, PyInstaller + `appimagetool`, Python `build` (wheel/sdist)

## Project Architecture
- `geeksweep/` — Core application package (`models.py`, `desktop_index.py`, `scanners.py`, `leftovers.py`, `actions.py`, `exporter.py`, `theme.py`, `workers.py`, `ui/`).
- `packaging/` — Cross-distro packaging recipes (`geeksweep.desktop`, `geeksweep.spec`, `build-tarball.sh`, `build-deb.sh`, `build-rpm.sh`, `build-appimage.sh`, `arch/PKGBUILD`).
- `.github/workflows/ci.yml` — Unit tests (Python 3.11–3.13), packaging smoke check (`.whl`, sdist, `.tar.gz`, `.deb`), and headless Qt6 UI smoke test.
- `.github/workflows/release.yml` — Tag/manual multi-distro release pipeline building `.deb`, `.rpm`, `.src.rpm`, `.pkg.tar.zst`, `.AppImage`, portable `.tar.gz`, Python wheel/sdist, and `SHA256SUMS.txt`.
- `.github/` — Issue templates, PR template, Dependabot config.
- Root docs — `README.md`, `LICENSE` (MIT), `CONTRIBUTING.md`, `SECURITY.md`, `CHANGELOG.md`, `.gitignore`, `install-desktop.sh`.

## Implemented Features
- Unified inventory across RPM/DNF5, Flatpak (apps & runtimes), AppImages, and local `.desktop` entries (verified on Fedora 45: 3,068 total items, 117 GUI apps, 191 user-installed, 54 protected).
- Instant search (`Ctrl+F`), view mode selector (`Applications`, `User-Installed`, `All Packages`), source filter chips, numeric sorting by size/date.
- Non-destructive `dnf5 remove --assumeno` preview, `pkexec` scoped privilege escalation, protected Fedora core package blocking.
- Automatic post-uninstall & standalone Leftover Scanner defaulting to recoverable `gio trash`.
- Cleanup Tools dialog for `dnf5 --unneeded`, unused Flatpak runtimes, and orphaned `~/.var/app` folders.
- HTML, CSV, and JSON export (`Ctrl+E`).
- GitHub-ready repo files + multi-distro CI/CD release pipeline.

## Development Progress
- **2027-01-01:** Built GeekSweep core + Qt6 UI; fixed `rpm -qf` multi-owner chunk split (36 → 117 GUI apps) and `QThread` `closeEvent` cleanup.
- **2027-01-01:** Added GitHub community files (`LICENSE`, `CONTRIBUTING.md`, `SECURITY.md`, `CHANGELOG.md`, `.gitignore`, issue/PR templates, Dependabot), packaging recipes (`.rpm`, `.deb`, `.pkg.tar.zst`, `.AppImage`, portable `.tar.gz`, wheel/sdist), and GitHub Actions CI/CD workflows.
- **2027-01-01:** Verified locally: shell syntax, YAML syntax (5 files), 16/16 unit tests, portable tarball (`35K`), Fedora RPM (`42K`) & SRPM (`48K`).

## Technical Decisions
- **PySide6 over GTK4/Electron/Rust:** Native Fedora 45 KDE Plasma bindings, zero extra pip deps, fast table model.
- **Portable `/usr/lib/geeksweep` install path:** Works across Python minor versions in `.deb`, `.rpm`, and `.pkg.tar.zst` without recompilation.
- **PyInstaller `--onedir` + `appimagetool --appimage-extract-and-run`:** Produces a self-contained AppImage with bundled Python/Qt6 and works on CI without FUSE; `_resolve_app_icon()` checks `sys._MEIPASS`.
- **Honest cross-distro scope:** README and Release notes explicitly state native APT/pacman backends are planned; `.deb`/`.pkg.tar.zst` currently manage Flatpak, AppImage, and `.desktop` entries.

## Dependencies & Configuration
- Runtime (Fedora 45): `python3`, `python3-pyside6`, `dnf5`, `rpm`, `flatpak`, `polkit` (`pkexec`), `glib2` (`gio`), `xdg-utils` (`xdg-open`).
- No API keys, tokens, or secrets stored in repo.

## Known Issues & Limitations
- Native APT (Debian/Ubuntu) and pacman (Arch) backends are not implemented yet.
- Flatpak package format for GeekSweep itself is intentionally omitted because sandboxed host `dnf5`/`rpm` access requires `flatpak-spawn --host`.
- `dpkg-deb` and `pyinstaller`/`makepkg` were not installed locally on Fedora; they execute in their dedicated CI runners/containers.

## Pending Tasks
- Push repository to `AJAYMYTH/geeksweep`, set description & topics, push tag `v0.1.0`, and verify CI & Release workflows on GitHub Actions.

## Next Steps
- Monitor initial CI and `v0.1.0` Release workflow runs; fix any runner-specific packaging issues if reported.
