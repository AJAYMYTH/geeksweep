"""Core data models, formatting helpers, and safety rules for GeekSweep."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
import re


class SourceKind(str, Enum):
    RPM = "RPM / DNF"
    FLATPAK = "Flatpak"
    APPIMAGE = "AppImage"
    DESKTOP = "Desktop"


class ViewMode(str, Enum):
    APPS = "apps"
    USER_INSTALLED = "user_installed"
    ALL = "all"


# Critical system packages that GeekSweep refuses to remove without manual CLI intervention.
PROTECTED_RPM_PACKAGES: frozenset[str] = frozenset(
    {
        "bash",
        "coreutils",
        "dbus",
        "dbus-broker",
        "dnf5",
        "dracut",
        "fedora-gpg-keys",
        "fedora-release",
        "fedora-release-common",
        "fedora-release-kde",
        "fedora-release-workstation",
        "fedora-repos",
        "filesystem",
        "glibc",
        "glibc-common",
        "grub2-common",
        "grub2-efi-x64",
        "grub2-pc",
        "grub2-tools",
        "initscripts",
        "kernel",
        "kernel-core",
        "kernel-modules",
        "kernel-modules-core",
        "kwin",
        "libdnf5",
        "libgcc",
        "libstdc++",
        "NetworkManager",
        "openssl-libs",
        "pam",
        "plasma-desktop",
        "plasma-workspace",
        "polkit",
        "python3",
        "python3-libs",
        "rpm",
        "rpm-libs",
        "sddm",
        "setup",
        "shadow-utils",
        "sudo",
        "systemd",
        "systemd-libs",
        "systemd-udev",
        "util-linux",
        "wayland",
        "xdg-desktop-portal",
        "xorg-x11-server-Xwayland",
    }
)

_PKG_NAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._+:~/-]{0,199}$")
_SIZE_RE = re.compile(r"^\s*([0-9]+(?:\.[0-9]+)?)\s*([KMGTPE]?i?B)\s*$", re.IGNORECASE)

_UNIT_MULTIPLIERS: dict[str, int] = {
    "b": 1,
    "kb": 1000,
    "mb": 1000**2,
    "gb": 1000**3,
    "tb": 1000**4,
    "pb": 1000**5,
    "eb": 1000**6,
    "kib": 1024,
    "mib": 1024**2,
    "gib": 1024**3,
    "tib": 1024**4,
    "pib": 1024**5,
    "eib": 1024**6,
}


@dataclass(slots=True)
class AppEntry:
    id: str
    name: str
    source: SourceKind
    version: str = ""
    size_bytes: int = 0
    install_time: int = 0
    arch: str = ""
    summary: str = ""
    vendor: str = ""
    origin: str = ""
    url: str = ""
    reason: str = ""
    icon_name: str = ""
    desktop_file: str = ""
    exec_cmd: str = ""
    app_path: str = ""
    installation: str = "system"
    is_gui: bool = False
    is_runtime: bool = False
    is_protected: bool = False
    uninstall_ref: str = ""
    aliases: tuple[str, ...] = field(default_factory=tuple)

    @property
    def is_user_facing_app(self) -> bool:
        """True for applications shown in the default Geek Uninstaller 'Apps' view."""
        if self.is_runtime:
            return False
        if self.source in (SourceKind.FLATPAK, SourceKind.APPIMAGE, SourceKind.DESKTOP):
            return True
        return self.is_gui

    @property
    def is_user_installed(self) -> bool:
        if self.is_runtime:
            return False
        if self.source in (SourceKind.FLATPAK, SourceKind.APPIMAGE, SourceKind.DESKTOP):
            return True
        return self.reason.lower() in ("user", "external user") or self.is_gui

    @property
    def search_blob(self) -> str:
        return " ".join(
            part
            for part in (
                self.name,
                self.id,
                self.uninstall_ref,
                self.summary,
                self.vendor,
                self.origin,
                self.source.value,
            )
            if part
        ).lower()


@dataclass(slots=True)
class LeftoverItem:
    path: str
    category: str
    size_bytes: int
    confidence: str  # "high" or "medium"
    reason: str
    selected: bool = False


@dataclass(slots=True)
class RemovalPreview:
    app: AppEntry
    command_display: str
    removing_packages: list[tuple[str, str]] = field(default_factory=list)
    freed_bytes: int = 0
    warnings: list[str] = field(default_factory=list)
    raw_output: str = ""
    requires_auth: bool = False
    blocked: bool = False
    block_reason: str = ""


@dataclass(slots=True)
class OrphanItem:
    kind: str  # "dnf_unneeded" | "flatpak_unused" | "flatpak_data"
    identifier: str
    name: str
    size_bytes: int = 0
    description: str = ""
    requires_auth: bool = False
    path: str = ""


def is_valid_package_ref(ref: str) -> bool:
    """Validate an RPM or Flatpak identifier so it can never be parsed as a CLI flag."""
    if not ref or ref.startswith("-") or ".." in ref or "\x00" in ref:
        return False
    return bool(_PKG_NAME_RE.match(ref))


def is_protected_rpm(name: str) -> bool:
    """Return True if an RPM package is core to Fedora and must be guarded."""
    if name in PROTECTED_RPM_PACKAGES:
        return True
    if name.startswith("kernel-") and any(
        name.startswith(prefix)
        for prefix in ("kernel-core", "kernel-modules", "kernel-uki")
    ):
        return True
    return False


def format_size(num_bytes: int) -> str:
    if num_bytes <= 0:
        return "—"
    units = ("B", "KB", "MB", "GB", "TB")
    value = float(num_bytes)
    for unit in units:
        if value < 1024.0 or unit == units[-1]:
            if unit == "B":
                return f"{int(value)} B"
            return f"{value:.1f} {unit}"
        value /= 1024.0
    return f"{num_bytes} B"


def format_date(timestamp: int) -> str:
    if not timestamp or timestamp <= 0:
        return "—"
    try:
        return datetime.fromtimestamp(timestamp).strftime("%Y-%m-%d")
    except (OverflowError, OSError, ValueError):
        return "—"


def parse_human_size(text: str) -> int:
    """Parse human-readable size strings like '462.0 MB' or '1.1 GB' (including NBSP)."""
    cleaned = text.replace("\u00a0", " ").strip()
    if not cleaned:
        return 0
    match = _SIZE_RE.match(cleaned)
    if not match:
        return 0
    amount = float(match.group(1))
    unit = match.group(2).lower()
    multiplier = _UNIT_MULTIPLIERS.get(unit, 1)
    return int(round(amount * multiplier))
