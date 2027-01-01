"""Desktop entry (.desktop) parser and RPM ownership mapper."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import shlex
import subprocess


@dataclass(slots=True)
class DesktopMeta:
    path: str
    desktop_id: str
    name: str
    comment: str = ""
    icon: str = ""
    exec_cmd: str = ""
    exec_bin: str = ""
    startup_wm_class: str = ""
    categories: str = ""
    no_display: bool = False
    hidden: bool = False
    is_user_local: bool = False
    is_flatpak_export: bool = False
    flatpak_id: str = ""


def _parse_desktop_file(
    file_path: Path,
    *,
    is_user_local: bool,
    is_flatpak_export: bool,
) -> DesktopMeta | None:
    try:
        text = file_path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return None

    in_entry = False
    fields: dict[str, str] = {}
    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("[") and line.endswith("]"):
            if in_entry:
                break
            in_entry = line == "[Desktop Entry]"
            continue
        if not in_entry or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        # Keep only unlocalized canonical keys (skip Name[fr]= etc.)
        if "[" not in key and key not in fields:
            fields[key] = value.strip()

    if not fields:
        return None
    entry_type = fields.get("Type", "Application")
    if entry_type != "Application":
        return None

    name = fields.get("Name", "")
    if not name:
        return None

    exec_cmd = fields.get("Exec", "")
    exec_bin = extract_exec_binary(exec_cmd)
    flatpak_id = ""
    if is_flatpak_export or "flatpak run " in exec_cmd:
        flatpak_id = extract_flatpak_id(exec_cmd) or file_path.stem

    return DesktopMeta(
        path=str(file_path),
        desktop_id=file_path.stem,
        name=name,
        comment=fields.get("Comment", "") or fields.get("GenericName", ""),
        icon=fields.get("Icon", ""),
        exec_cmd=exec_cmd,
        exec_bin=exec_bin,
        startup_wm_class=fields.get("StartupWMClass", ""),
        categories=fields.get("Categories", ""),
        no_display=fields.get("NoDisplay", "").lower() == "true",
        hidden=fields.get("Hidden", "").lower() == "true",
        is_user_local=is_user_local,
        is_flatpak_export=is_flatpak_export,
        flatpak_id=flatpak_id,
    )


def extract_exec_binary(exec_cmd: str) -> str:
    """Extract the primary executable basename from a .desktop Exec= line."""
    if not exec_cmd:
        return ""
    try:
        tokens = shlex.split(exec_cmd)
    except ValueError:
        tokens = exec_cmd.split()
    if not tokens:
        return ""
    idx = 0
    # Skip `env VAR=val ...` wrappers
    if Path(tokens[idx]).name == "env":
        idx += 1
        while idx < len(tokens) and ("=" in tokens[idx] or tokens[idx].startswith("-")):
            idx += 1
    if idx >= len(tokens):
        return ""
    return Path(tokens[idx]).name


def extract_flatpak_id(exec_cmd: str) -> str:
    """Extract app ID from a `flatpak run ... <app-id>` command."""
    if not exec_cmd:
        return ""
    try:
        tokens = shlex.split(exec_cmd)
    except ValueError:
        tokens = exec_cmd.split()
    for i, token in enumerate(tokens):
        if Path(token).name == "flatpak" and i + 1 < len(tokens) and tokens[i + 1] == "run":
            for arg in tokens[i + 2 :]:
                if arg.startswith("-") or arg.startswith("@@"):
                    continue
                if "." in arg:
                    return arg
    return ""


def strip_desktop_field_codes(exec_cmd: str) -> list[str]:
    """Convert a .desktop Exec= command into argv suitable for subprocess launch."""
    if not exec_cmd:
        return []
    try:
        tokens = shlex.split(exec_cmd)
    except ValueError:
        return []
    cleaned: list[str] = []
    for token in tokens:
        if token in ("%f", "%F", "%u", "%U", "%d", "%D", "%n", "%N", "%i", "%c", "%k", "%v", "%m"):
            continue
        cleaned.append(token)
    return cleaned


def collect_desktop_entries(home: Path | None = None) -> list[DesktopMeta]:
    """Collect .desktop entries from standard Fedora system, Flatpak, and user paths."""
    base_home = home or Path.home()
    search_roots: list[tuple[Path, bool, bool]] = [
        (Path("/usr/share/applications"), False, False),
        (Path("/usr/local/share/applications"), False, False),
        (Path("/var/lib/flatpak/exports/share/applications"), False, True),
        (base_home / ".local/share/flatpak/exports/share/applications", True, True),
        (base_home / ".local/share/applications", True, False),
    ]
    entries: list[DesktopMeta] = []
    seen_paths: set[str] = set()
    for root, is_user_local, is_flatpak_export in search_roots:
        if not root.is_dir():
            continue
        for desktop_file in sorted(root.glob("*.desktop")):
            resolved = str(desktop_file)
            if resolved in seen_paths:
                continue
            seen_paths.add(resolved)
            meta = _parse_desktop_file(
                desktop_file,
                is_user_local=is_user_local,
                is_flatpak_export=is_flatpak_export,
            )
            if meta is not None:
                entries.append(meta)
    return entries


def _query_rpm_owners_chunk(chunk: list[str], mapping: dict[str, str]) -> None:
    """Map each file path in `chunk` to its owning RPM name, splitting on multi-owner output."""
    if not chunk:
        return
    try:
        proc = subprocess.run(
            ["rpm", "-qf", "--qf", "%{NAME}\n", "--", *chunk],
            capture_output=True,
            text=True,
            check=False,
            timeout=20,
        )
    except (OSError, subprocess.TimeoutExpired):
        return

    lines = proc.stdout.splitlines()
    if len(lines) == len(chunk):
        for path, owner in zip(chunk, lines):
            owner_clean = owner.strip()
            if owner_clean and not owner_clean.startswith("file ") and "is not owned" not in owner_clean:
                mapping[path] = owner_clean
        return

    if len(chunk) == 1:
        for owner in lines:
            owner_clean = owner.strip()
            if owner_clean and not owner_clean.startswith("file ") and "is not owned" not in owner_clean:
                mapping[chunk[0]] = owner_clean
                break
        return

    mid = len(chunk) // 2
    _query_rpm_owners_chunk(chunk[:mid], mapping)
    _query_rpm_owners_chunk(chunk[mid:], mapping)


def map_desktop_files_to_rpm(entries: list[DesktopMeta]) -> dict[str, str]:
    """Batch-map system .desktop files to owning RPM package names via rpm -qf."""
    candidates = [e.path for e in entries if not e.is_user_local and not e.is_flatpak_export]
    if not candidates:
        return {}

    mapping: dict[str, str] = {}
    # Chunk to avoid hitting ARG_MAX on unusually large systems.
    chunk_size = 200
    for i in range(0, len(candidates), chunk_size):
        _query_rpm_owners_chunk(candidates[i : i + chunk_size], mapping)
    return mapping


def index_desktop_by_rpm(entries: list[DesktopMeta]) -> tuple[dict[str, list[DesktopMeta]], dict[str, DesktopMeta], list[DesktopMeta]]:
    """Build lookups for RPM packages, Flatpak app IDs, and standalone user desktop apps.

    Returns (rpm_map, flatpak_map, standalone_user_entries).
    """
    rpm_owners = map_desktop_files_to_rpm(entries)
    rpm_map: dict[str, list[DesktopMeta]] = {}
    flatpak_map: dict[str, DesktopMeta] = {}
    standalone: list[DesktopMeta] = []

    for meta in entries:
        if meta.hidden:
            continue
        if meta.is_flatpak_export or meta.flatpak_id:
            if meta.flatpak_id and meta.flatpak_id not in flatpak_map:
                flatpak_map[meta.flatpak_id] = meta
            continue
        owner = rpm_owners.get(meta.path)
        if owner:
            rpm_map.setdefault(owner, []).append(meta)
        elif meta.is_user_local and not meta.no_display:
            standalone.append(meta)

    return rpm_map, flatpak_map, standalone


def pick_primary_desktop(metas: list[DesktopMeta]) -> DesktopMeta:
    """Choose the best representative .desktop file for a package with multiple launchers."""
    visible = [m for m in metas if not m.no_display]
    pool = visible if visible else metas
    # Prefer shorter/cleaner desktop IDs without settings/handler suffixes.
    return sorted(
        pool,
        key=lambda m: (
            any(k in m.desktop_id.lower() for k in ("handler", "settings", "daemon", "helper")),
            len(m.desktop_id),
            m.name.lower(),
        ),
    )[0]
