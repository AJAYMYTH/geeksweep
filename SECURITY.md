# Security Policy

## Safety Design

GeekSweep modifies installed packages and user configuration files. It enforces the following invariants:

1. **Least privilege:** The GUI always runs as the regular user. Only exact package-manager removal commands run through `pkexec` / polkit.
2. **No shell interpolation:** All system commands execute via `subprocess` argument lists with `shell=False` and `--` separating options from package identifiers.
3. **Identifier validation:** Package names and Flatpak references are checked against a strict allowlist regex before execution.
4. **Protected system packages:** Core Fedora packages (`glibc`, `systemd`, `dnf5`, `rpm`, `kernel-core`, `plasma-desktop`, etc.) are blocked from removal in the UI and preview engine.
5. **Safe leftover cleanup:** Leftover scanning operates only on direct children of user XDG directories under `$HOME`, refuses symlinks and shared system directories, pre-selects only high-confidence matches, and defaults to recoverable XDG Trash (`gio trash`).

## Reporting a Vulnerability

If you discover a security issue (e.g., command injection, path traversal, unsafe privilege escalation, or unintended deletion), please open a private security advisory on GitHub rather than a public issue:

- **GitHub Security Advisories:** `https://github.com/AJAYMYTH/geeksweep/security/advisories/new`

Please include steps to reproduce, affected version, and Linux distribution details.
