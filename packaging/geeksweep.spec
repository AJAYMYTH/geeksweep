Name:           geeksweep
Version:        %{?app_version}%{!?app_version:0.1.0}
Release:        1%{?dist}
Summary:        Application uninstaller and leftover cleaner for Fedora Linux

License:        MIT
URL:            https://github.com/AJAYMYTH/geeksweep
Source0:        %{name}-%{version}.tar.gz

BuildArch:      noarch
Requires:       python3 >= 3.10
Requires:       python3-pyside6
Requires:       dnf5
Requires:       rpm
Requires:       flatpak
Requires:       polkit
Requires:       glib2
Requires:       xdg-utils

%description
GeekSweep is a native desktop application inspired by Geek Uninstaller on
Windows. It lets you inspect, search, preview removal dependencies, uninstall
RPM/DNF5, Flatpak, AppImage, and local .desktop applications, and safely clean
leftover user files via XDG Trash.

%prep
%autosetup

%build
# Pure Python application; no compilation required.

%install
rm -rf %{buildroot}
mkdir -p %{buildroot}/usr/lib/geeksweep/assets
mkdir -p %{buildroot}/usr/bin
mkdir -p %{buildroot}/usr/share/applications
mkdir -p %{buildroot}/usr/share/icons/hicolor/scalable/apps

cp -r geeksweep %{buildroot}/usr/lib/geeksweep/
find %{buildroot}/usr/lib/geeksweep -type d -name "__pycache__" -exec rm -rf {} +
find %{buildroot}/usr/lib/geeksweep -type f -name "*.py[co]" -delete

cp assets/geeksweep.svg %{buildroot}/usr/lib/geeksweep/assets/geeksweep.svg
cp assets/geeksweep.svg %{buildroot}/usr/share/icons/hicolor/scalable/apps/geeksweep.svg
cp packaging/geeksweep.desktop %{buildroot}/usr/share/applications/geeksweep.desktop

cat > %{buildroot}/usr/bin/geeksweep <<'EOF'
#!/usr/bin/env bash
set -euo pipefail
export PYTHONPATH="/usr/lib/geeksweep${PYTHONPATH:+:$PYTHONPATH}"
exec python3 -m geeksweep "$@"
EOF
chmod 0755 %{buildroot}/usr/bin/geeksweep

%files
%license LICENSE
%doc README.md CHANGELOG.md
/usr/bin/geeksweep
/usr/lib/geeksweep/
/usr/share/applications/geeksweep.desktop
/usr/share/icons/hicolor/scalable/apps/geeksweep.svg

%changelog
* Fri Jan 01 2027 AJAYMYTH <javaliajayakumar8574@gmail.com> - 0.1.0-1
- Initial release of GeekSweep
