"""nexStore source tests (catalog, Flathub parsing, progress): no network or GTK."""
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent


class SourcesTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        os.environ["XDG_CACHE_HOME"] = str(Path(self.tmp.name) / "cache")
        os.environ["XDG_DATA_HOME"] = str(Path(self.tmp.name) / "data")
        sys.path.insert(0, str(HERE.parent))
        for name in ("nexstore_sources", "nexstore_core"):
            sys.modules.pop(name, None)
        import nexstore_sources
        self.sources = nexstore_sources

    def tearDown(self):
        sys.path.remove(str(HERE.parent))
        self.tmp.cleanup()

    def test_shipped_catalog_is_valid(self):
        catalog = self.sources.load_catalog()
        raw = json.loads(self.sources.CATALOG_PATH.read_text())
        self.assertEqual(len(catalog["apps"]), len(raw["apps"]), "an app in catalog.json was rejected")
        self.assertTrue(catalog["featured"])
        ids = {c["id"] for c in catalog["categories"]}
        for app in catalog["apps"].values():
            self.assertIn(app["category"], ids)
        for collection in catalog["collections"]:
            for key in collection.get("apps", []):
                self.assertIn(key, catalog["apps"], f"collection {collection['title']} names unknown {key}")
            if "category" in collection:
                self.assertIn(collection["category"], ids)

    def test_invalid_refs_are_dropped(self):
        path = Path(self.tmp.name) / "catalog.json"
        path.write_text(json.dumps({"schema": "nexstore-catalog-v1", "categories": [{"id": "x", "name": "X"}],
                                    "apps": [{"source": "flatpak", "ref": "not-an-id"},
                                             {"source": "deb", "ref": "Bad Name"},
                                             {"source": "snap", "ref": "foo"},
                                             {"source": "deb", "ref": "gparted", "category": "nope"}]}))
        catalog = self.sources.load_catalog(path)
        self.assertEqual(list(catalog["apps"]), ["deb:gparted"])
        self.assertEqual(catalog["apps"]["deb:gparted"]["category"], "system")

    def test_flathub_parsing_keeps_https_and_text_only(self):
        meta = self.sources.parse_flathub({
            "name": "App", "summary": "Does things", "developer_name": "Dev",
            "project_license": "LicenseRef-proprietary=https://example.com",
            "icon": "http://insecure.example/icon.png",
            "urls": {"homepage": "javascript:alert(1)"},
            "description": "<p>First <em>paragraph</em>.</p><ul><li>One</li><li>Two</li></ul><script>x</script>",
            "screenshots": [{"caption": "Main", "sizes": [
                {"src": "https://e.example/a_orig.png", "width": "1920"},
                {"src": "https://e.example/a_1248.png", "width": "1248"},
                {"src": "https://e.example/a_624.png", "width": "624"}]}],
        })
        self.assertEqual(meta["license"], "Proprietary")
        self.assertEqual(meta["icon"], "")
        self.assertEqual(meta["homepage"], "")
        self.assertEqual(meta["description"][0], {"type": "p", "text": "First paragraph."})
        self.assertEqual([b["text"] for b in meta["description"] if b["type"] == "li"], ["One", "Two"])
        self.assertEqual(meta["screenshots"][0]["full"], "https://e.example/a_1248.png")
        self.assertEqual(meta["screenshots"][0]["thumb"], "https://e.example/a_624.png")

    def test_progress_parsing(self):
        seen = []
        script = Path(self.tmp.name) / "progress.sh"
        script.write_text("#!/bin/sh\nprintf 'Status:\\tDownloading\\nPercentage:\\t40\\n'\n"
                          "printf 'Installing 1/2… 75%%\\r'\nprintf 'Transaction:\\t3\\n'\n")
        script.chmod(0o755)
        self.sources.run_streaming([str(script)], seen.append)
        self.assertEqual(seen, [40, 75])

    def test_tty_progress_strips_colors(self):
        seen = []
        output = self.sources.run_streaming(
            ["sh", "-c", "[ -t 1 ] && echo tty; printf 'Installing 1/2 \\033[32m####\\033[0m 45%%\\r'"],
            seen.append, tty=True)
        self.assertEqual(output[0], "tty")
        self.assertEqual(seen, [45])

    def test_failures_report_last_lines(self):
        script = Path(self.tmp.name) / "fail.sh"
        script.write_text("#!/bin/sh\necho 'error: No remote refs found for x'\nexit 1\n")
        script.chmod(0o755)
        with self.assertRaises(self.sources.core.StoreError) as raised:
            self.sources.run_streaming([str(script)])
        self.assertIn("No remote refs", str(raised.exception))

    def test_ids_are_validated_before_commands(self):
        with self.assertRaises(self.sources.core.StoreError):
            self.sources.flatpak_install("--help")
        with self.assertRaises(self.sources.core.StoreError):
            self.sources.deb_install("-y; rm")


if __name__ == "__main__":
    unittest.main()
