# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [0.1.0] - 2027-01-01

### Added
- Unified application inventory for **RPM / DNF5**, **Flatpak** (apps & runtimes), **AppImage**, and local **`.desktop`** entries.
- Instant search (`Ctrl+F`), view mode selector (`Applications`, `User-Installed`, `All Packages`), source filter chips, and numeric sorting by size (bytes) and install timestamp.
- 3-step Geek Uninstaller workflow: non-root `dnf5 remove --assumeno` dry-run preview → live uninstall log via `pkexec` → automatic leftover scanner.
- Leftover file scanner across `~/.config`, `~/.local/share`, `~/.cache`, `~/.local/state`, `~/.var/app`, `~/.config/autostart`, `~/.local/share/applications`, and `~/.<app>` dot-entries with confidence levels and recoverable **Move to Trash** (`gio trash`) default.
- **Cleanup Tools** dialog for unused DNF5 dependencies, unused Flatpak runtimes, and orphaned `~/.var/app` directories.
- Export visible list to **HTML**, **CSV**, and **JSON** (`Ctrl+E`).
- Protected core Fedora package guardrails and strict package/path validation.
- Multi-distro packaging recipes and GitHub Actions CI/CD (`.rpm`, `.deb`, `.AppImage`, `.pkg.tar.zst`, portable `.tar.gz`, Python `.whl`/sdist, `SHA256SUMS.txt`).
