"""Discover installed RPM/DNF5 packages, Flatpak apps, AppImages, and orphans."""

from __future__ import annotations

from pathlib import Path
import re
import subprocess

from .desktop_index import (
    DesktopMeta,
    collect_desktop_entries,
    index_desktop_by_rpm,
    pick_primary_desktop,
)
from .models import (
    AppEntry,
    OrphanItem,
    SourceKind,
    is_protected_rpm,
    parse_human_size,
)

_SEP = "\x1f"
_DNF_QF = (
    f"%{{name}}{_SEP}%{{evr}}{_SEP}%{{arch}}{_SEP}%{{installsize}}{_SEP}"
    f"%{{installtime}}{_SEP}%{{reason}}{_SEP}%{{from_repo}}{_SEP}"
    f"%{{vendor}}{_SEP}%{{url}}{_SEP}%{{summary}}\n"
)
_RPM_QF = (
    f"%{{NAME}}{_SEP}%{{EVR}}{_SEP}%{{ARCH}}{_SEP}%{{SIZE}}{_SEP}"
    f"%{{INSTALLTIME}}{_SEP}{_SEP}{_SEP}"
    f"%{{VENDOR}}{_SEP}%{{URL}}{_SEP}%{{SUMMARY}}\n"
)
_APPIMAGE_DIRS = (
    "",
    "Applications",
    "Apps",
    "AppImages",
    "Downloads",
    "Desktop",
    ".local/bin",
    ".local/share/applications",
)


def _safe_int(val: str) -> int:
    try:
        return int(val.strip())
    except (ValueError, TypeError):
        return 0


def _clean_aliases(*raw: str) -> tuple[str, ...]:
    seen: list[str] = []
    for item in raw:
        val = (item or "").strip()
        if val and val not in seen:
            seen.append(val)
    return tuple(seen)


def _scan_rpm_packages(
    rpm_desktop_map: dict[str, list[DesktopMeta]],
) -> list[AppEntry]:
    cmd = ["dnf5", "repoquery", "--installed", "--qf", _DNF_QF]
    try:
        proc = subprocess.run(
            cmd, capture_output=True, text=True, check=False, timeout=30
        )
        raw = proc.stdout if proc.returncode == 0 and proc.stdout.strip() else ""
    except (OSError, subprocess.TimeoutExpired):
        raw = ""

    if not raw:
        # Fallback to rpm directly if dnf5 is unavailable.
        try:
            proc = subprocess.run(
                ["rpm", "-qa", "--qf", _RPM_QF],
                capture_output=True,
                text=True,
                check=False,
                timeout=30,
            )
            raw = proc.stdout if proc.returncode == 0 else ""
        except (OSError, subprocess.TimeoutExpired):
            return []

    # Deduplicate multi-arch / multi-kernel entries by keeping highest-size entry per name-arch
    entries: list[AppEntry] = []
    seen_keys: set[str] = set()

    for line in raw.splitlines():
        parts = line.split(_SEP)
        if len(parts) < 10:
            continue
        name, evr, arch, size_s, time_s, reason, repo, vendor, url, summary = parts[:10]
        name = name.strip()
        if not name:
            continue
        arch = arch.strip()
        key = f"{name}.{arch}:{evr.strip()}"
        if key in seen_keys:
            continue
        seen_keys.add(key)

        metas = rpm_desktop_map.get(name, [])
        visible_metas = [m for m in metas if not m.no_display]
        is_gui = bool(visible_metas)
        primary = pick_primary_desktop(metas) if metas else None

        display_name = primary.name if (primary and is_gui) else name
        icon_name = primary.icon if primary else ""
        desktop_file = primary.path if primary else ""
        exec_cmd = primary.exec_cmd if primary else ""
        comment = (primary.comment if (primary and primary.comment) else summary).strip()

        aliases = _clean_aliases(
            name,
            display_name,
            primary.exec_bin if primary else "",
            primary.desktop_id if primary else "",
            primary.startup_wm_class if primary else "",
        )

        # If multiple versions exist (e.g. kernels), pass exact NEVRA or name for safe removal
        uninstall_ref = f"{name}-{evr.strip()}.{arch}" if (name.startswith("kernel") and evr.strip()) else name

        entries.append(
            AppEntry(
                id=f"rpm:{key}",
                name=display_name,
                source=SourceKind.RPM,
                version=evr.strip(),
                size_bytes=_safe_int(size_s),
                install_time=_safe_int(time_s),
                arch=arch,
                summary=comment,
                vendor=vendor.strip(),
                origin=repo.strip(),
                url=url.strip(),
                reason=reason.strip() or "RPM",
                icon_name=icon_name,
                desktop_file=desktop_file,
                exec_cmd=exec_cmd,
                installation="system",
                is_gui=is_gui,
                is_runtime=False,
                is_protected=is_protected_rpm(name),
                uninstall_ref=uninstall_ref,
                aliases=aliases,
            )
        )
    return entries


def _flatpak_info_ids(kind_flag: str) -> list[dict[str, str]]:
    cmd = [
        "flatpak",
        "list",
        kind_flag,
        "--columns=application,name,version,size,installation,origin,arch,ref",
    ]
    try:
        proc = subprocess.run(
            cmd, capture_output=True, text=True, check=False, timeout=20
        )
    except (OSError, subprocess.TimeoutExpired):
        return []
    if proc.returncode != 0:
        return []

    items: list[dict[str, str]] = []
    for line in proc.stdout.splitlines():
        if not line.strip():
            continue
        cols = line.split("\t")
        if len(cols) < 8:
            cols.extend([""] * (8 - len(cols)))
        app_id, name, version, size, installation, origin, arch, ref = [
            c.strip() for c in cols[:8]
        ]
        if not app_id or app_id.lower() in ("application", "application id"):
            continue
        items.append(
            {
                "app_id": app_id,
                "name": name or app_id,
                "version": version,
                "size": size,
                "installation": installation.lower() or "system",
                "origin": origin,
                "arch": arch,
                "ref": ref or app_id,
            }
        )
    return items


def _scan_flatpak_packages(
    flatpak_desktop_map: dict[str, DesktopMeta],
) -> list[AppEntry]:
    entries: list[AppEntry] = []
    for is_runtime, flag in ((False, "--app"), (True, "--runtime")):
        for row in _flatpak_info_ids(flag):
            app_id = row["app_id"]
            desktop = flatpak_desktop_map.get(app_id)
            install_time = 0
            if desktop:
                try:
                    install_time = int(Path(desktop.path).stat().st_mtime)
                except OSError:
                    install_time = 0
            last_part = app_id.split(".")[-1] if "." in app_id else app_id
            entries.append(
                AppEntry(
                    id=f"flatpak:{row['installation']}:{row['ref']}",
                    name=desktop.name if (desktop and not is_runtime) else row["name"],
                    source=SourceKind.FLATPAK,
                    version=row["version"],
                    size_bytes=parse_human_size(row["size"]),
                    install_time=install_time,
                    arch=row["arch"],
                    summary=(desktop.comment if desktop else "")
                    or ("Flatpak Runtime" if is_runtime else "Flatpak Application"),
                    vendor=row["origin"],
                    origin=row["origin"],
                    reason="Runtime" if is_runtime else f"Flatpak ({row['installation']})",
                    icon_name=(desktop.icon if (desktop and desktop.icon) else app_id),
                    desktop_file=desktop.path if desktop else "",
                    exec_cmd=(desktop.exec_cmd if desktop else f"flatpak run {app_id}"),
                    installation=row["installation"],
                    is_gui=not is_runtime,
                    is_runtime=is_runtime,
                    is_protected=False,
                    uninstall_ref=row["ref"] if is_runtime else app_id,
                    aliases=_clean_aliases(app_id, row["name"], last_part),
                )
            )
    return entries


def _clean_appimage_name(stem: str) -> str:
    cleaned = re.sub(r"[-_](?:x86_64|amd64|aarch64|arm64|appimage|linux).*", "", stem, flags=re.IGNORECASE)
    cleaned = re.sub(r"[-_]+v?\d+(?:\.\d+)*.*", "", cleaned, flags=re.IGNORECASE)
    cleaned = cleaned.replace("_", " ").replace("-", " ").strip()
    return cleaned or stem


def _scan_appimages(
    standalone_desktop: list[DesktopMeta],
    home: Path | None = None,
) -> tuple[list[AppEntry], set[str]]:
    base_home = home or Path.home()
    found_paths: list[Path] = []
    seen_real: set[str] = set()

    for rel in _APPIMAGE_DIRS:
        folder = base_home / rel if rel else base_home
        if not folder.is_dir():
            continue
        try:
            children = list(folder.iterdir())
        except OSError:
            continue
        for child in children:
            if not child.name.lower().endswith(".appimage"):
                continue
            if not child.is_file():
                continue
            try:
                real = str(child.resolve())
            except OSError:
                real = str(child)
            if real in seen_real:
                continue
            seen_real.add(real)
            found_paths.append(child)

    matched_desktops: set[str] = set()
    entries: list[AppEntry] = []
    for path in found_paths:
        try:
            st = path.stat()
            size_bytes = st.st_size
            mtime = int(st.st_mtime)
        except OSError:
            size_bytes = 0
            mtime = 0

        linked: DesktopMeta | None = None
        for meta in standalone_desktop:
            if str(path) in meta.exec_cmd or path.name in meta.exec_cmd:
                linked = meta
                matched_desktops.add(meta.path)
                break

        friendly = linked.name if linked else _clean_appimage_name(path.stem)
        entries.append(
            AppEntry(
                id=f"appimage:{path}",
                name=friendly,
                source=SourceKind.APPIMAGE,
                version="",
                size_bytes=size_bytes,
                install_time=mtime,
                arch="",
                summary=(linked.comment if linked else f"Portable AppImage ({path.parent})"),
                vendor="Portable",
                origin=str(path.parent),
                reason="AppImage",
                icon_name=linked.icon if linked else "application-x-executable",
                desktop_file=linked.path if linked else "",
                exec_cmd=str(path),
                app_path=str(path),
                installation="user",
                is_gui=True,
                is_runtime=False,
                is_protected=False,
                uninstall_ref=str(path),
                aliases=_clean_aliases(friendly, path.stem, _clean_appimage_name(path.stem)),
            )
        )
    return entries, matched_desktops


def _scan_standalone_desktop_apps(
    standalone_desktop: list[DesktopMeta],
    matched_paths: set[str],
) -> list[AppEntry]:
    entries: list[AppEntry] = []
    for meta in standalone_desktop:
        if meta.path in matched_paths:
            continue
        try:
            mtime = int(Path(meta.path).stat().st_mtime)
        except OSError:
            mtime = 0
        # Skip pure browser web-app shortcuts? Keep them visible under Desktop source so user can manage them!
        is_webapp = meta.desktop_id.startswith("chrome-") or meta.desktop_id.startswith("msedge-")
        entries.append(
            AppEntry(
                id=f"desktop:{meta.path}",
                name=meta.name,
                source=SourceKind.DESKTOP,
                version="",
                size_bytes=0,
                install_time=mtime,
                summary=meta.comment or ("Browser Web App Shortcut" if is_webapp else "Local Desktop Entry"),
                vendor="User Local",
                origin="~/.local/share/applications",
                reason="Web App" if is_webapp else "Local Entry",
                icon_name=meta.icon or "application-x-executable",
                desktop_file=meta.path,
                exec_cmd=meta.exec_cmd,
                app_path=meta.path,
                installation="user",
                is_gui=True,
                is_runtime=False,
                is_protected=False,
                uninstall_ref=meta.path,
                aliases=_clean_aliases(meta.name, meta.desktop_id, meta.exec_bin, meta.startup_wm_class),
            )
        )
    return entries


def scan_all_applications(home: Path | None = None) -> list[AppEntry]:
    """Scan all installed applications across RPM/DNF5, Flatpak, AppImage, and Desktop."""
    desktop_entries = collect_desktop_entries(home)
    rpm_map, flatpak_map, standalone = index_desktop_by_rpm(desktop_entries)

    apps: list[AppEntry] = []
    apps.extend(_scan_rpm_packages(rpm_map))
    apps.extend(_scan_flatpak_packages(flatpak_map))
    appimages, matched_desktops = _scan_appimages(standalone, home)
    apps.extend(appimages)
    apps.extend(_scan_standalone_desktop_apps(standalone, matched_desktops))

    apps.sort(key=lambda a: (not a.is_user_facing_app, a.name.lower(), a.id))
    return apps


def _dir_size(path: Path, max_entries: int = 25000) -> int:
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
            with os_scandir(current) as it:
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


import os as _os  # noqa: E402

os_scandir = _os.scandir


def scan_orphans(home: Path | None = None) -> list[OrphanItem]:
    """Find unused DNF5 deps, unused Flatpak runtimes, and orphaned ~/.var/app data dirs."""
    orphans: list[OrphanItem] = []

    # 1. Unused DNF5 packages
    try:
        proc = subprocess.run(
            [
                "dnf5",
                "repoquery",
                "--installed",
                "--unneeded",
                "--qf",
                f"%{{name}}{_SEP}%{{evr}}{_SEP}%{{installsize}}{_SEP}%{{summary}}\n",
            ],
            capture_output=True,
            text=True,
            check=False,
            timeout=25,
        )
        if proc.returncode == 0:
            seen: set[str] = set()
            for line in proc.stdout.splitlines():
                parts = line.split(_SEP)
                if len(parts) < 4:
                    continue
                name, evr, size_s, summary = [p.strip() for p in parts[:4]]
                if not name or name in seen:
                    continue
                seen.add(name)
                orphans.append(
                    OrphanItem(
                        kind="dnf_unneeded",
                        identifier=name,
                        name=f"{name} ({evr})",
                        size_bytes=_safe_int(size_s),
                        description=summary or "Marked unneeded by DNF5 (verify before removing!)",
                        requires_auth=True,
                    )
                )
    except (OSError, subprocess.TimeoutExpired):
        pass

    # 2. Unused Flatpak runtimes (dry-run preview via `flatpak uninstall --unused` is interactive;
    # detect via `flatpak list --runtime` compared against `flatpak list --app --columns=runtime`.)
    installed_runtimes = _flatpak_info_ids("--runtime")
    used_runtime_prefixes: set[str] = set()
    try:
        proc = subprocess.run(
            ["flatpak", "list", "--app", "--columns=runtime"],
            capture_output=True,
            text=True,
            check=False,
            timeout=15,
        )
        if proc.returncode == 0:
            for line in proc.stdout.splitlines():
                rt = line.strip()
                if rt and rt.lower() != "runtime":
                    used_runtime_prefixes.add(rt.split("/")[0])
                    used_runtime_prefixes.add(rt)
    except (OSError, subprocess.TimeoutExpired):
        pass

    # Only report base Platform/Sdk runtimes cleanly when no app references them (skip extensions).
    for rt in installed_runtimes:
        app_id = rt["app_id"]
        if any(ext in app_id for ext in (".GL.", ".VAAPI.", ".codecs", ".Locale", ".Gtk3theme", ".KStyle")):
            continue
        ref = rt["ref"]
        if ref not in used_runtime_prefixes and app_id not in used_runtime_prefixes:
            orphans.append(
                OrphanItem(
                    kind="flatpak_unused",
                    identifier=ref,
                    name=f"{rt['name']} ({app_id})",
                    size_bytes=parse_human_size(rt["size"]),
                    description="Flatpak runtime not directly referenced by installed apps",
                    requires_auth=rt["installation"] == "system",
                )
            )

    # 3. Orphaned ~/.var/app/<app-id> directories with no matching Flatpak app
    installed_app_ids = {row["app_id"] for row in _flatpak_info_ids("--app")}
    var_app = (home or Path.home()) / ".var" / "app"
    if var_app.is_dir():
        for child in sorted(var_app.iterdir()):
            if not child.is_dir() or child.is_symlink():
                continue
            if child.name not in installed_app_ids:
                orphans.append(
                    OrphanItem(
                        kind="flatpak_data",
                        identifier=child.name,
                        name=child.name,
                        size_bytes=_dir_size(child),
                        description="Data folder in ~/.var/app with no installed Flatpak app (may belong to a browser policy or removed Flatpak)",
                        requires_auth=False,
                        path=str(child),
                    )
                )

    return orphans
