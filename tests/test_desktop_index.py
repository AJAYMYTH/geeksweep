from pathlib import Path
import tempfile
import unittest

from geeksweep.desktop_index import (
    _parse_desktop_file,
    extract_exec_binary,
    extract_flatpak_id,
    strip_desktop_field_codes,
)


class TestDesktopIndex(unittest.TestCase):
    def test_extract_exec_binary(self) -> None:
        self.assertEqual(extract_exec_binary("/usr/bin/blender %f"), "blender")
        self.assertEqual(extract_exec_binary("env BAMF_DESKTOP_FILE_HINT=foo /opt/app/mytool --flag"), "mytool")
        self.assertEqual(extract_exec_binary(""), "")

    def test_extract_flatpak_id(self) -> None:
        cmd = "/usr/bin/flatpak run --branch=stable --arch=x86_64 --command=mediawriter org.fedoraproject.MediaWriter @@ %u @@"
        self.assertEqual(extract_flatpak_id(cmd), "org.fedoraproject.MediaWriter")
        self.assertEqual(extract_flatpak_id("/usr/bin/firefox %u"), "")

    def test_strip_desktop_field_codes(self) -> None:
        self.assertEqual(
            strip_desktop_field_codes("/usr/bin/app --open %U %f"),
            ["/usr/bin/app", "--open"],
        )

    def test_parse_desktop_file(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "coolapp.desktop"
            p.write_text(
                "[Desktop Entry]\n"
                "Type=Application\n"
                "Name=Cool App\n"
                "Name[fr]=Application Cool\n"
                "Comment=Does cool things\n"
                "Exec=/usr/bin/coolapp %U\n"
                "Icon=coolapp\n"
                "[Desktop Action New]\n"
                "Name=New Window\n",
                encoding="utf-8",
            )
            meta = _parse_desktop_file(p, is_user_local=True, is_flatpak_export=False)
            self.assertIsNotNone(meta)
            assert meta is not None
            self.assertEqual(meta.name, "Cool App")
            self.assertEqual(meta.comment, "Does cool things")
            self.assertEqual(meta.exec_bin, "coolapp")
            self.assertEqual(meta.icon, "coolapp")


if __name__ == "__main__":
    unittest.main()
