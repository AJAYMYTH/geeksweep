"""Preview, uninstall, launch, and safe file-action executors."""

from __future__ import annotations

from pathlib import Path
import re
import shutil
import subprocess
from typing import Callable

from .desktop_index import strip_desktop_field_codes
from .leftovers import remove_leftover_path
from .models import (
    AppEntry,
    OrphanItem,
    RemovalPreview,
    SourceKind,
    is_valid_package_ref,
    parse_human_size,
)

_FREED_RE = re.compile(r"([0-9]+(?:\.[0-9]+)?\s*[KMGTPE]?i?B)\s+will be freed", re.IGNORECASE)
_PKG_ROW_RE = re.compile(r"^\s+(\S+)\s+(\S+)\s+(\S+)\s+(\S+)\s+([0-9]+(?:\.[0-9]+)?\s*[KMGTPE]?i?B)\s*$")


def parse_dnf5_remove_output(text: str) -> tuple[list[tuple[str, str]], int, list[str]]:
    """Parse `dnf5 remove --assumeno --color=never` output.

    Returns (removing_packages, freed_bytes, warnings).
    """
    removing: list[tuple[str, str]] = []
    warnings: list[str] = []
    section = ""
    freed_bytes = 0

    for raw_line in text.splitlines():
        line = raw_line.rstrip()
        stripped = line.strip()
        if not stripped:
            continue
        low = stripped.lower()
        if low.startswith("removing unused dependencies:"):
            section = "Unused dependency"
            continue
        if low.startswith("removing dependent packages:"):
            section = "Dependent package"
            continue
        if low.startswith("removing:"):
            section = "Package"
            continue
        if low.startswith("transaction summary:"):
            section = ""
            continue
        if "protected package" in low or "error:" in low or "problem:" in low:
            warnings.append(stripped)
            continue

        freed_match = _FREED_RE.search(stripped)
        if freed_match:
            freed_bytes = parse_human_size(freed_match.group(1))
            continue

        if section:
            row = _PKG_ROW_RE.match(line)
            if row:
                pkg_name, arch, version, _repo, size_str = row.groups()
                label = f"{pkg_name}  {version}  ({arch}, {size_str})"
                removing.append((label, section))

    return removing, freed_bytes, warnings


def build_removal_preview(app: AppEntry) -> RemovalPreview:
    """Build a non-destructive preview of what uninstalling `app` will remove."""
    if app.source == SourceKind.RPM:
        if app.is_protected:
            return RemovalPreview(
                app=app,
                command_display=f"pkexec dnf5 remove -y -- {app.uninstall_ref}",
                blocked=True,
                block_reason=(
                    f"'{app.uninstall_ref}' is a protected core Fedora package. "
                    "GeekSweep blocks removing it to prevent breaking your system."
                ),
            )
        if not is_valid_package_ref(app.uninstall_ref):
            return RemovalPreview(
                app=app,
                command_display="(invalid package name)",
                blocked=True,
                block_reason=f"Invalid package identifier: {app.uninstall_ref!r}",
            )
        cmd_display = f"pkexec dnf5 remove -y -- {app.uninstall_ref}"
        try:
            proc = subprocess.run(
                [
                    "dnf5",
                    "remove",
                    "--assumeno",
                    "--color=never",
                    "--",
                    app.uninstall_ref,
                ],
                capture_output=True,
                text=True,
                check=False,
                timeout=45,
            )
            combined = "\n".join(part for part in (proc.stdout, proc.stderr) if part)
        except (OSError, subprocess.TimeoutExpired) as exc:
            return RemovalPreview(
                app=app,
                command_display=cmd_display,
                requires_auth=True,
                warnings=[f"Could not run dry-run preview: {exc}"],
            )

        removing, freed_bytes, warnings = parse_dnf5_remove_output(combined)
        dep_count = sum(1 for _, kind in removing if kind == "Dependent package")
        if dep_count > 0:
            warnings.insert(
                0,
                f"Removing this package will also remove {dep_count} dependent package(s)! Review carefully.",
            )
        blocked = any("protected package" in w.lower() for w in warnings)
        return RemovalPreview(
            app=app,
            command_display=cmd_display,
            removing_packages=removing,
            freed_bytes=freed_bytes or app.size_bytes,
            warnings=warnings,
            raw_output=combined,
            requires_auth=True,
            blocked=blocked,
            block_reason="DNF5 reported this as a protected package." if blocked else "",
        )

    if app.source == SourceKind.FLATPAK:
        if not is_valid_package_ref(app.uninstall_ref):
            return RemovalPreview(
                app=app,
                command_display="(invalid Flatpak reference)",
                blocked=True,
                block_reason=f"Invalid Flatpak identifier: {app.uninstall_ref!r}",
            )
        scope_flag = "--user" if app.installation == "user" else "--system"
        cmd_display = f"flatpak uninstall {scope_flag} -y -- {app.uninstall_ref}"
        return RemovalPreview(
            app=app,
            command_display=cmd_display,
            removing_packages=[(f"{app.name}  ({app.uninstall_ref})", "Flatpak")],
            freed_bytes=app.size_bytes,
            warnings=[],
            requires_auth=False,  # Flatpak uses its own polkit prompt if system-wide
        )

    if app.source == SourceKind.APPIMAGE:
        items = [(app.app_path, "AppImage file (moved to Trash)")]
        if app.desktop_file:
            items.append((app.desktop_file, "Desktop launcher (moved to Trash)"))
        return RemovalPreview(
            app=app,
            command_display=f"gio trash -- {app.app_path}",
            removing_packages=items,
            freed_bytes=app.size_bytes,
            requires_auth=False,
        )

    # Standalone desktop entry
    return RemovalPreview(
        app=app,
        command_display=f"gio trash -- {app.app_path}",
        removing_packages=[(app.app_path, "Local .desktop entry (moved to Trash)")],
        freed_bytes=0,
        warnings=["This removes only the local shortcut entry; if it points to another binary, that binary is left untouched."],
        requires_auth=False,
    )


def _stream_command(
    cmd: list[str],
    on_line: Callable[[str], None],
) -> tuple[bool, str]:
    on_line(f"$ {' '.join(cmd)}")
    try:
        proc = subprocess.Popen(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            bufsize=1,
        )
    except OSError as exc:
        msg = f"Failed to start command: {exc}"
        on_line(msg)
        return False, msg

    assert proc.stdout is not None
    for line in proc.stdout:
        on_line(line.rstrip("\n"))
    exit_code = proc.wait()
    if exit_code == 0:
        on_line("Completed successfully.")
        return True, "Completed successfully."
    if exit_code in (126, 127):
        msg = f"Authorization cancelled or command unavailable (exit {exit_code})."
    else:
        msg = f"Command exited with status {exit_code}."
    on_line(msg)
    return False, msg


def execute_uninstall(
    app: AppEntry,
    on_line: Callable[[str], None],
    *,
    home: Path | None = None,
) -> tuple[bool, str]:
    """Execute uninstall for `app`, streaming progress lines to `on_line`."""
    if app.source == SourceKind.RPM:
        if app.is_protected or not is_valid_package_ref(app.uninstall_ref):
            msg = f"Refusing to remove protected or invalid package: {app.uninstall_ref}"
            on_line(msg)
            return False, msg
        pkexec = shutil.which("pkexec")
        if not pkexec:
            msg = "`pkexec` is not installed; cannot elevate privileges to run dnf5 remove."
            on_line(msg)
            return False, msg
        return _stream_command(
            [pkexec, "dnf5", "remove", "-y", "--", app.uninstall_ref],
            on_line,
        )

    if app.source == SourceKind.FLATPAK:
        if not is_valid_package_ref(app.uninstall_ref):
            msg = f"Invalid Flatpak reference: {app.uninstall_ref}"
            on_line(msg)
            return False, msg
        scope_flag = "--user" if app.installation == "user" else "--system"
        return _stream_command(
            ["flatpak", "uninstall", scope_flag, "-y", "--", app.uninstall_ref],
            on_line,
        )

    if app.source in (SourceKind.APPIMAGE, SourceKind.DESKTOP):
        ok, msg = remove_leftover_path(app.app_path, permanent=False, home=home)
        on_line(msg)
        if ok and app.source == SourceKind.APPIMAGE and app.desktop_file:
            _, d_msg = remove_leftover_path(app.desktop_file, permanent=False, home=home)
            on_line(d_msg)
        return ok, msg

    return False, f"Unsupported source: {app.source}"


def execute_orphan_cleanup(
    items: list[OrphanItem],
    on_line: Callable[[str], None],
    *,
    home: Path | None = None,
) -> tuple[bool, str]:
    """Remove selected orphan items safely, batching DNF5 removals into one pkexec prompt."""
    dnf_names = [i.identifier for i in items if i.kind == "dnf_unneeded" and is_valid_package_ref(i.identifier)]
    fp_unused = [i.identifier for i in items if i.kind == "flatpak_unused" and is_valid_package_ref(i.identifier)]
    fp_dirs = [i.path for i in items if i.kind == "flatpak_data" and i.path]

    all_ok = True
    messages: list[str] = []

    if dnf_names:
        pkexec = shutil.which("pkexec")
        if not pkexec:
            msg = "`pkexec` not found; skipped DNF5 packages."
            on_line(msg)
            all_ok = False
            messages.append(msg)
        else:
            ok, msg = _stream_command([pkexec, "dnf5", "remove", "-y", "--", *dnf_names], on_line)
            if not ok:
                all_ok = False
                messages.append(msg)

    for ref in fp_unused:
        ok, msg = _stream_command(["flatpak", "uninstall", "-y", "--", ref], on_line)
        if not ok:
            all_ok = False
            messages.append(msg)

    for path_str in fp_dirs:
        ok, msg = remove_leftover_path(path_str, permanent=False, home=home)
        on_line(msg)
        if not ok:
            all_ok = False
            messages.append(msg)

    return all_ok, "; ".join(messages) if messages else "Cleanup complete."


def launch_application(app: AppEntry) -> tuple[bool, str]:
    argv = strip_desktop_field_codes(app.exec_cmd)
    if not argv:
        return False, "No launch command found for this entry."
    try:
        subprocess.Popen(
            argv,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            start_new_session=True,
        )
        return True, f"Launched {app.name}."
    except OSError as exc:
        return False, f"Failed to launch {app.name}: {exc}"


def open_path(target_path: str) -> tuple[bool, str]:
    if not target_path:
        return False, "No path available."
    path = Path(target_path)
    folder = path if path.is_dir() else path.parent
    if not folder.exists():
        return False, f"Path does not exist: {folder}"
    opener = shutil.which("xdg-open")
    if not opener:
        return False, "`xdg-open` not available."
    try:
        subprocess.Popen(
            [opener, str(folder)],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            start_new_session=True,
        )
        return True, f"Opened {folder}"
    except OSError as exc:
        return False, f"Could not open folder: {exc}"


def open_url(url: str) -> tuple[bool, str]:
    if not url or not url.startswith(("https://", "http://")):
        return False, "No valid HTTP/HTTPS URL available."
    opener = shutil.which("xdg-open")
    if not opener:
        return False, "`xdg-open` not available."
    try:
        subprocess.Popen(
            [opener, url],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            start_new_session=True,
        )
        return True, f"Opened {url}"
    except OSError as exc:
        return False, f"Could not open URL: {exc}"
