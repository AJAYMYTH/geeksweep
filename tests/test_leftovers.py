from pathlib import Path
import tempfile
import unittest

from geeksweep.leftovers import remove_leftover_path, scan_leftovers
from geeksweep.models import AppEntry, SourceKind


class TestLeftovers(unittest.TestCase):
    def test_scan_leftovers_confidence_and_safety(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            # Exact high-confidence leftovers
            (home / ".config" / "foobar").mkdir(parents=True)
            (home / ".config" / "foobar" / "prefs.json").write_text("{}", encoding="utf-8")
            (home / ".cache" / "foobar").mkdir(parents=True)
            (home / ".foobar").mkdir()
            (home / ".config" / "autostart").mkdir(parents=True)
            (home / ".config" / "autostart" / "foobar.desktop").write_text("[Desktop Entry]\n", encoding="utf-8")
            # Similar (medium confidence) leftover
            (home / ".local" / "share" / "FooBarApp").mkdir(parents=True)
            # Protected/shared dirs that must NEVER be flagged even if name resembles stop token
            (home / ".config" / "plasma-workspace").mkdir(parents=True)
            (home / ".local" / "share" / "icons").mkdir(parents=True)
            # Symlink pointing outside HOME must be ignored
            outside = Path(tempfile.mkdtemp())
            try:
                (home / ".local" / "share" / "foobar").symlink_to(outside)
                app = AppEntry(
                    id="rpm:foobar",
                    name="FooBar",
                    source=SourceKind.RPM,
                    uninstall_ref="foobar",
                    aliases=("foobar", "FooBar", "foobarapp"),
                )
                items = scan_leftovers(app, home=home)
                paths = {i.path: i for i in items}

                self.assertIn(str((home / ".config" / "foobar").resolve()), paths)
                self.assertIn(str((home / ".cache" / "foobar").resolve()), paths)
                self.assertIn(str((home / ".foobar").resolve()), paths)
                self.assertIn(str((home / ".config" / "autostart" / "foobar.desktop").resolve()), paths)
                self.assertNotIn(str(outside.resolve()), paths)
                self.assertNotIn(str((home / ".config" / "plasma-workspace").resolve()), paths)
                self.assertNotIn(str((home / ".local" / "share" / "icons").resolve()), paths)

                cfg_item = paths[str((home / ".config" / "foobar").resolve())]
                self.assertEqual(cfg_item.confidence, "high")
                self.assertTrue(cfg_item.selected)
                self.assertEqual(cfg_item.size_bytes, 2)
            finally:
                outside.rmdir()

    def test_remove_leftover_blocks_unsafe_paths(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            (home / ".config").mkdir()
            (home / ".local" / "share" / "applications").mkdir(parents=True)

            ok, msg = remove_leftover_path(str(home), permanent=True, home=home)
            self.assertFalse(ok)
            self.assertIn("Blocked", msg)

            ok, _ = remove_leftover_path(str(home / ".config"), permanent=True, home=home)
            self.assertFalse(ok)

            ok, _ = remove_leftover_path(
                str(home / ".local" / "share" / "applications"),
                permanent=True,
                home=home,
            )
            self.assertFalse(ok)

    def test_remove_leftover_permanent_inside_home(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            target = home / ".cache" / "sample-app"
            target.mkdir(parents=True)
            (target / "blob.bin").write_bytes(b"abc")
            ok, _ = remove_leftover_path(str(target), permanent=True, home=home)
            self.assertTrue(ok)
            self.assertFalse(target.exists())


if __name__ == "__main__":
    unittest.main()
