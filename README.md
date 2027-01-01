# GeekSweep

[![CI](https://github.com/AJAYMYTH/geeksweep/actions/workflows/ci.yml/badge.svg)](https://github.com/AJAYMYTH/geeksweep/actions/workflows/ci.yml)
[![Release](https://github.com/AJAYMYTH/geeksweep/actions/workflows/release.yml/badge.svg)](https://github.com/AJAYMYTH/geeksweep/actions/workflows/release.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)

A fast, safe desktop application manager and leftover cleaner for **Fedora Linux** (and portable Linux apps), inspired by **Geek Uninstaller** on Windows — built with Python 3 and PySide6 (Qt 6).

## Features
- **Unified App Inventory:** Lists installed **RPM / DNF5**, **Flatpak** (apps & runtimes), **AppImage**, and local **`.desktop`** entries with friendly names and system icons.
- **Fast Search, Filtering & Sorting:** Instant search (`Ctrl+F`), view selector (`Applications`, `User-Installed`, `All Packages`), source filter chips, and true numeric sorting by size (bytes) and install date (timestamp).
- **Safe Uninstall Preview:** Runs non-root `dnf5 remove --assumeno` *before* requesting admin authentication via `pkexec`, showing dependent packages, unused dependencies, and estimated freed space. Blocks removal of core protected Fedora system packages.
- **Leftover File Scanner:** Automatically scans `~/.config`, `~/.local/share`, `~/.cache`, `~/.local/state`, `~/.var/app`, `~/.config/autostart`, `~/.local/share/applications`, and `~/.<app>` dot-folders after uninstall (or standalone via *Scan Leftovers…*). Pre-selects only **high-confidence** matches and defaults to recoverable **Move to Trash** (`gio trash`).
- **Cleanup Tools:** Inspects unused DNF5 dependencies (`dnf5 repoquery --unneeded`), unused Flatpak runtimes, and orphaned `~/.var/app` directories. Nothing is pre-selected.
- **Export Reports:** Exports the currently visible list to **HTML** (dark/light styled), **CSV**, or **JSON** (`Ctrl+E`).

## Distro Support

| Backend | Status | Notes |
| --- | --- | --- |
| **Fedora / RPM / DNF5** | Full support | Inventory, dry-run preview, uninstall via `pkexec`, unneeded deps |
| **Flatpak** (all distros) | Full support | Apps, runtimes, unused runtime cleanup, `~/.var/app` leftovers |
| **AppImage** (all distros) | Full support | Discovery, Trash removal, leftover scanning |
| **Local `.desktop` entries** | Full support | Discovery, launch, Trash removal, leftover scanning |
| **Debian/Ubuntu APT & Arch pacman** | Planned | `.deb` / `.pkg.tar.zst` packages currently manage Flatpak, AppImage, and `.desktop` entries |

## Install

Download packages from [GitHub Releases](https://github.com/AJAYMYTH/geeksweep/releases):

### Fedora / RHEL / openSUSE (`.rpm`)
```bash
sudo dnf install ./geeksweep-*-1.noarch.rpm
```

### Debian / Ubuntu / Linux Mint (`.deb`)
```bash
sudo apt install ./geeksweep_*_all.deb
```

### Arch Linux / Manjaro / EndeavourOS (`.pkg.tar.zst`)
```bash
sudo pacman -U ./geeksweep-*-1-any.pkg.tar.zst
```

### AppImage (universal, bundles Python & Qt6)
```bash
chmod +x GeekSweep-*-x86_64.AppImage
./GeekSweep-*-x86_64.AppImage
```

### Portable Archive (`.tar.gz`)
```bash
tar -xzf geeksweep-*-linux-portable.tar.gz
cd geeksweep-*
./install-desktop.sh   # optional: add to application menu
./bin/geeksweep
```

### Python Wheel (`.whl`)
```bash
pip install --user ./geeksweep-*-py3-none-any.whl
geeksweep
```

> Verify downloads with `sha256sum -c SHA256SUMS.txt`.

## Run from Source
```bash
git clone https://github.com/AJAYMYTH/geeksweep.git
cd geeksweep
python3 -m geeksweep
```

Optional desktop menu registration:
```bash
./install-desktop.sh
```

## Keyboard Shortcuts
| Shortcut | Action |
| --- | --- |
| `Ctrl+F` | Focus search |
| `F5` | Refresh inventory |
| `Delete` | Uninstall selected app |
| `Ctrl+E` | Export visible list (HTML/CSV/JSON) |
| `Ctrl+Q` | Quit |

## Tests
```bash
python3 -m unittest discover -s tests -v
```

## Security
See [SECURITY.md](SECURITY.md) for the privilege-escalation model (`pkexec`, no root GUI), path/identifier validation rules, and vulnerability reporting instructions.

## License
[MIT](LICENSE)
