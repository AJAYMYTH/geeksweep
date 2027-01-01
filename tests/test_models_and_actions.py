import unittest

from geeksweep.actions import parse_dnf5_remove_output
from geeksweep.models import (
    format_date,
    format_size,
    is_protected_rpm,
    is_valid_package_ref,
    parse_human_size,
)


class TestModelsAndActions(unittest.TestCase):
    def test_valid_package_ref(self) -> None:
        self.assertTrue(is_valid_package_ref("btop"))
        self.assertTrue(is_valid_package_ref("org.fedoraproject.MediaWriter"))
        self.assertTrue(is_valid_package_ref("libstdc++"))
        self.assertTrue(is_valid_package_ref("kernel-core-6.12.1-1.fc45.x86_64"))
        self.assertTrue(is_valid_package_ref("org.kde.Platform/x86_64/6.11"))
        # Flag smuggling & traversal rejected
        self.assertFalse(is_valid_package_ref(""))
        self.assertFalse(is_valid_package_ref("-y"))
        self.assertFalse(is_valid_package_ref("--assumeyes"))
        self.assertFalse(is_valid_package_ref("../etc/passwd"))
        self.assertFalse(is_valid_package_ref("foo; rm -rf /"))

    def test_protected_rpm(self) -> None:
        self.assertTrue(is_protected_rpm("glibc"))
        self.assertTrue(is_protected_rpm("dnf5"))
        self.assertTrue(is_protected_rpm("plasma-desktop"))
        self.assertTrue(is_protected_rpm("kernel-core"))
        self.assertTrue(is_protected_rpm("kernel-modules-extra"))
        self.assertFalse(is_protected_rpm("btop"))
        self.assertFalse(is_protected_rpm("blender"))

    def test_format_and_parse_size(self) -> None:
        self.assertEqual(format_size(0), "—")
        self.assertEqual(format_size(512), "512 B")
        self.assertEqual(format_size(2048), "2.0 KB")
        self.assertEqual(format_size(5 * 1024 * 1024), "5.0 MB")
        self.assertEqual(parse_human_size("4.0\u00a0MB"), 4_000_000)
        self.assertEqual(parse_human_size("1.1 GB"), 1_100_000_000)
        self.assertEqual(parse_human_size("2.7 MiB"), int(round(2.7 * 1024 * 1024)))
        self.assertEqual(parse_human_size(""), 0)

    def test_format_date(self) -> None:
        self.assertEqual(format_date(0), "—")
        self.assertRegex(format_date(1_700_000_000), r"^\d{4}-\d{2}-\d{2}$")

    def test_parse_dnf5_remove_output(self) -> None:
        sample = """Package                  Arch    Version                  Repository        Size
Removing:
 btop                    x86_64  0:1.4.7-2.fc45           fedora         1.7 MiB
Removing dependent packages:
 foo-gui                 x86_64  0:2.0-1.fc45             updates        3.5 MiB
Removing unused dependencies:
 rocm-smi                x86_64  0:7.2.1-4.fc45           fedora         2.7 MiB

Transaction Summary:
 Removing:           3 packages

After this operation, 7.9 MiB will be freed (install 0 B, remove 7.9 MiB).
Operation aborted by the user.
"""
        removing, freed, warnings = parse_dnf5_remove_output(sample)
        self.assertEqual(len(removing), 3)
        self.assertEqual(removing[0][1], "Package")
        self.assertEqual(removing[1][1], "Dependent package")
        self.assertEqual(removing[2][1], "Unused dependency")
        self.assertGreater(freed, 7_000_000)
        self.assertEqual(warnings, [])

    def test_parse_dnf5_protected_warning(self) -> None:
        sample = "Error: The operation would result in removing the following protected packages: dnf5\n"
        removing, freed, warnings = parse_dnf5_remove_output(sample)
        self.assertEqual(removing, [])
        self.assertEqual(freed, 0)
        self.assertTrue(any("protected packages" in w.lower() for w in warnings))


if __name__ == "__main__":
    unittest.main()
