"""Geek Uninstaller-style residual/leftover scanner and safe trash cleanup."""

from __future__ import annotations

import os
from pathlib import Path
import re
import shutil
import subprocess

from .models import AppEntry, LeftoverItem, SourceKind

# Generic tokens that must never trigger leftover matches on their own.
_STOP_TOKENS: frozenset[str] = frozenset(
    {
        "app",
        "apps",
        "application",
        "audio",
        "base",
        "bin",
        "cache",
        "client",
        "com",
        "common",
        "config",
        "console",
        "core",
        "daemon",
        "data",
        "default",
        "demo",
        "desktop",
        "dev",
        "editor",
        "extension",
        "extensions",
        "extra",
        "fedora",
        "file",
        "files",
        "flatpak",
        "font",
        "fonts",
        "gnome",
        "gtk",
        "gui",
        "helper",
        "home",
        "icon",
        "icons",
        "kde",
        "lib",
        "libs",
        "linux",
        "local",
        "manager",
        "media",
        "music",
        "net",
        "org",
        "player",
        "plugin",
        "plugins",
        "portable",
        "python",
        "python3",
        "qt5",
        "qt6",
        "run",
        "runtime",
        "server",
        "service",
        "settings",
        "share",
        "state",
        "system",
        "test",
        "theme",
        "themes",
        "tool",
        "tools",
        "user",
        "util",
        "utils",
        "video",
        "viewer",
        "web",
        "x86",
        "x86_64",
    }
)

# Shared XDG/desktop directories that must NEVER be offered for deletion.
_PROTECTED_SUBPATHS: frozenset[str] = frozenset(
    {
        ".config/autostart",
        ".config/dconf",
        ".config/fontconfig",
        ".config/gtk-3.0",
        ".config/gtk-4.0",
        ".config/kde.org",
        ".config/plasma-workspace",
        ".config/pulse",
        ".config/session",
        ".config/systemd",
        ".local/share/applications",
        ".local/share/flatpak",
        ".local/share/fonts",
        ".local/share/icons",
        ".local/share/keyrings",
        ".local/share/kwalletd",
        ".local/share/mime",
        ".local/share/Trash",
        ".var/app",
    }
)

# Suffixes common on Fedora RPM packages that don't appear in user config directory names.
_PKG_SUFFIXES = ("-bin", "-desktop", "-gui", "-gtk", "-qt", "-qt6", "-stable", "-standalone", "-app")


def _normalize(text: str) -> str:
    return re.sub(r"[^a-z0-9]", "", text.lower())


def _is_safe_target(target: Path, home: Path) -> bool:
    """Ensure target is strictly inside $HOME and not a protected shared directory."""
    try:
        home_real = home.resolve()
        # Use parent resolve + target.name so symlinks are never followed outside HOME.
        if target.is_symlink():
            return False
        resolved = target.resolve()
    except OSError:
        return False

    if resolved == home_real or home_real not in resolved.parents:
        return False

    try:
        rel = resolved.relative_to(home_real).as_posix()
    except ValueError:
        return False

    if rel in _PROTECTED_SUBPATHS:
        return False
    # Never delete top-level XDG folders themselves.
    if rel in (".config", ".local", ".local/share", ".local/state", ".cache", ".var"):
        return False
    # Never touch Plasma/KDE/systemd core config files at root of ~/.config.
    low_rel = rel.lower()
    if low_rel.startswith((".config/plasma", ".config/kwin", ".config/kde", ".config/systemd/")):
        return False
    return True


def _measure_size(path: Path, max_entries: int = 25000) -> int:
    if path.is_symlink():
        return 0
    if path.is_file():
        try:
            return path.stat().st_size
        except OSError:
            return 0
    total = 0
    count = 0
    stack = [path]
    while stack:
        current = stack.pop()
        try:
            with os.scandir(current) as it:
                for entry in it:
                    count += 1
                    if count > max_entries:
                        return total
                    try:
                        if entry.is_symlink():
                            continue
                        if entry.is_dir(follow_symlinks=False):
                            stack.append(Path(entry.path))
                        elif entry.is_file(follow_symlinks=False):
                            total += entry.stat(follow_symlinks=False).st_size
                    except OSError:
                        continue
        except OSError:
            continue
    return total


def _build_match_keys(app: AppEntry) -> tuple[set[str], set[str]]:
    """Build (exact_keys, fuzzy_normalized_keys) for matching leftover paths."""
    exact: set[str] = set()
    fuzzy: set[str] = set()

    candidates = list(app.aliases) + [app.name, app.uninstall_ref]
    for raw in candidates:
        val = (raw or "").strip()
        if not val or "/" in val:
            continue
        low = val.lower()
        if len(low) >= 3 and low not in _STOP_TOKENS:
            exact.add(low)
            slug = re.sub(r"[\s_]+", "-", low).strip("-")
            if len(slug) >= 3 and slug not in _STOP_TOKENS:
                exact.add(slug)
            # Strip RPM suffixes like -bin, -stable, -standalone
            for suffix in _PKG_SUFFIXES:
                if low.endswith(suffix):
                    stripped = low[: -len(suffix)].strip("-_")
                    if len(stripped) >= 3 and stripped not in _STOP_TOKENS:
                        fuzzy.add(_normalize(stripped))
            norm = _normalize(low)
            if len(norm) >= 4 and norm not in _STOP_TOKENS:
                fuzzy.add(norm)
        # If reverse-DNS ID like com.google.Chrome or org.mozilla.firefox, keep full ID exact
        # and last segment fuzzy (if long enough and non-generic).
        if "." in low and len(low) >= 5:
            exact.add(low)
            tail = low.split(".")[-1]
            if len(tail) >= 4 and tail not in _STOP_TOKENS:
                fuzzy.add(_normalize(tail))

    return exact, fuzzy


def scan_leftovers(app: AppEntry, home: Path | None = None) -> list[LeftoverItem]:
    """Scan standard user XDG directories for leftover files/folders belonging to `app`."""
    base_home = home or Path.home()
    exact_keys, fuzzy_keys = _build_match_keys(app)

    found: dict[str, LeftoverItem] = {}

    def add_item(
        path: Path,
        category: str,
        confidence: str,
        reason: str,
    ) -> None:
        if not path.exists() or not _is_safe_target(path, base_home):
            return
        key = str(path.resolve())
        existing = found.get(key)
        # Upgrade confidence if a stronger match also hits this path.
        if existing is not None:
            if existing.confidence == "medium" and confidence == "high":
                existing.confidence = "high"
                existing.selected = True
                existing.reason = reason
            return
        found[key] = LeftoverItem(
            path=key,
            category=category,
            size_bytes=_measure_size(path),
            confidence=confidence,
            reason=reason,
            selected=(confidence == "high"),
        )

    # 1. Flatpak sandbox data directory (~/.var/app/<app-id>)
    if app.source == SourceKind.FLATPAK and app.uninstall_ref:
        app_id = app.uninstall_ref.split("/")[0]
        fp_dir = base_home / ".var" / "app" / app_id
        if fp_dir.is_dir():
            add_item(fp_dir, "Flatpak Data", "high", f"Exact Flatpak ID match ({app_id})")

    # 2. User's own .desktop file (only if inside ~/.local/share/applications)
    if app.desktop_file:
        df_path = Path(app.desktop_file)
        user_apps = base_home / ".local" / "share" / "applications"
        try:
            if df_path.exists() and user_apps.resolve() in df_path.resolve().parents:
                add_item(df_path, "Desktop Entry", "high", "App's local launcher shortcut")
        except OSError:
            pass

    # 3. Scan XDG user directories
    scan_dirs: list[tuple[Path, str]] = [
        (base_home / ".config", "Config"),
        (base_home / ".local" / "share", "Data"),
        (base_home / ".cache", "Cache"),
        (base_home / ".local" / "state", "State"),
        (base_home / ".config" / "autostart", "Autostart"),
        (base_home / ".local" / "share" / "applications", "Desktop Entry"),
        (base_home / ".var" / "app", "Flatpak Data"),
    ]

    for root, category in scan_dirs:
        if not root.is_dir():
            continue
        try:
            children = sorted(root.iterdir())
        except OSError:
            continue
        for child in children:
            if child.is_symlink():
                continue
            cname_low = child.name.lower()
            stem_low = child.stem.lower() if child.is_file() else cname_low

            if category in ("Desktop Entry", "Autostart"):
                if not cname_low.endswith(".desktop"):
                    continue
                if stem_low in exact_keys:
                    add_item(child, category, "high", f"Exact name match ('{child.name}')")
                elif _normalize(stem_low) in fuzzy_keys and len(_normalize(stem_low)) >= 4:
                    add_item(child, category, "medium", f"Name similarity ('{child.name}')")
                continue

            if cname_low in exact_keys:
                add_item(child, category, "high", f"Exact folder match ('{child.name}')")
                continue

            norm_name = _normalize(cname_low)
            if len(norm_name) >= 4 and norm_name in fuzzy_keys:
                add_item(child, category, "medium", f"Similar name ('{child.name}')")

    # 4. Direct dot-directories / dot-files inside $HOME (~/.<app>)
    try:
        home_children = sorted(base_home.iterdir())
    except OSError:
        home_children = []
    for child in home_children:
        if not child.name.startswith(".") or child.is_symlink():
            continue
        stripped = child.name[1:].lower()
        if not stripped or stripped in _STOP_TOKENS:
            continue
        if stripped in exact_keys:
            add_item(child, "Dot Folder", "high", f"Exact home dot-entry ('{child.name}')")

    items = list(found.values())
    items.sort(key=lambda item: (item.confidence != "high", -item.size_bytes, item.path.lower()))
    return items


def remove_leftover_path(
    path_str: str,
    *,
    permanent: bool = False,
    home: Path | None = None,
) -> tuple[bool, str]:
    """Safely remove a leftover item via Trash (default) or permanent delete."""
    base_home = home or Path.home()
    target = Path(path_str)
    if not target.exists():
        return True, f"Already gone: {path_str}"
    if not _is_safe_target(target, base_home):
        return False, f"Blocked unsafe path: {path_str}"

    if not permanent:
        gio = shutil.which("gio")
        if gio:
            try:
                proc = subprocess.run(
                    [gio, "trash", "--", str(target)],
                    capture_output=True,
                    text=True,
                    check=False,
                    timeout=30,
                )
                if proc.returncode == 0:
                    return True, f"Moved to Trash: {target}"
                return False, f"Trash failed ({target}): {proc.stderr.strip() or proc.stdout.strip()}"
            except (OSError, subprocess.TimeoutExpired) as exc:
                return False, f"Trash error ({target}): {exc}"
        return False, f"`gio` not available to move {target} to Trash safely."

    try:
        if target.is_dir():
            shutil.rmtree(target)
        else:
            target.unlink()
        return True, f"Permanently deleted: {target}"
    except OSError as exc:
        return False, f"Delete failed ({target}): {exc}"
