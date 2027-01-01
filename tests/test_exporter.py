import csv
import json
from pathlib import Path
import tempfile
import unittest

from geeksweep.exporter import export_csv, export_html, export_json
from geeksweep.models import AppEntry, SourceKind


class TestExporter(unittest.TestCase):
    def _sample(self) -> list[AppEntry]:
        return [
            AppEntry(
                id="rpm:demo",
                name="Demo <App>",
                source=SourceKind.RPM,
                version="1.2.3",
                size_bytes=2048,
                install_time=1_700_000_000,
                summary="Test & verify",
                vendor="Fedora Project",
                url="https://example.org",
                uninstall_ref="demo",
            )
        ]

    def test_export_html_escapes(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "apps.html"
            export_html(self._sample(), out)
            text = out.read_text(encoding="utf-8")
            self.assertIn("Demo &lt;App&gt;", text)
            self.assertIn("Test &amp; verify", text)
            self.assertNotIn("Demo <App>", text)

    def test_export_csv(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "apps.csv"
            export_csv(self._sample(), out)
            with out.open("r", encoding="utf-8") as fh:
                rows = list(csv.reader(fh))
            self.assertEqual(len(rows), 2)
            self.assertEqual(rows[1][0], "Demo <App>")
            self.assertEqual(rows[1][1], "demo")

    def test_export_json(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "apps.json"
            export_json(self._sample(), out)
            data = json.loads(out.read_text(encoding="utf-8"))
            self.assertEqual(data["count"], 1)
            self.assertEqual(data["applications"][0]["id"], "rpm:demo")


if __name__ == "__main__":
    unittest.main()
