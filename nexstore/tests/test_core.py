"""nexStore core tests: python3 -m unittest discover -s nexstore/tests

Uses a temporary HOME and a local file:// catalog; no network or GTK needed.
"""
import importlib
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent


class CoreTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name)
        self.store = root / "store"
        (self.store / "packages").mkdir(parents=True)
        (self.store / "apps").mkdir()
        self.env = dict(os.environ)
        os.environ.update(XDG_DATA_HOME=str(root / "data"), XDG_CACHE_HOME=str(root / "cache"),
                          NEXSTORE_CATALOG_URL=(self.store / "catalog.json").as_uri())
        sys.path.insert(0, str(HERE.parent))
        import nexstore_core
        self.core = importlib.reload(nexstore_core)
        self.write_catalog([self.entry("nexClock", "1.0.0")])
        self.write_package("nexClock", entry="https://techmaster2013.github.io/missing/nexClock.html")
        (self.store / "apps/nexClock.html").write_text("<!doctype html><title>clock</title>")

    def tearDown(self):
        os.environ.clear()
        os.environ.update(self.env)
        sys.path.remove(str(HERE.parent))
        self.tmp.cleanup()

    def entry(self, app_id, version, **extra):
        # Mirrors nexHTML's catalog, including its stale package URL.
        return dict(id=app_id, name=app_id, version=version, description="d", icon="🕐",
                    package=f"https://raw.githubusercontent.com/techmaster2013/nexOS/main/store/packages/{app_id}.nexpkg",
                    **extra)

    def write_catalog(self, packages, schema="nexpkg-catalog-v1"):
        (self.store / "catalog.json").write_text(json.dumps({"schema": schema, "packages": packages}))

    def write_package(self, app_id, entry=None, **extra):
        data = dict(format="nexpkg", version=1, id=app_id, name=app_id, versionName="1.0.0",
                    description="pkg", icon="🕐", permissions=[], **extra)
        if entry:
            data["entry"] = entry
        (self.store / "packages" / f"{app_id}.nexpkg").write_text(json.dumps(data))

    def test_malformed_entries_are_skipped_not_fatal(self):
        self.write_catalog([self.entry("nexClock", "1.0.0"), {"id": "../evil", "version": "1"},
                            "nonsense", {"id": "noversion"}, self.entry("nexClock", "2")])
        result = self.core.load_catalog()
        self.assertEqual([e["id"] for e in result["entries"]], ["nexClock"])
        self.assertEqual(len(result["skipped"]), 4)

    def test_invalid_json_and_schema_raise_store_error(self):
        (self.store / "catalog.json").write_text("{not json")
        with self.assertRaisesRegex(self.core.StoreError, "not valid JSON"):
            self.core.load_catalog()
        self.write_catalog([], schema="other")
        with self.assertRaisesRegex(self.core.StoreError, "Unsupported catalog"):
            self.core.load_catalog()

    def test_offline_uses_cached_catalog(self):
        self.assertEqual(self.core.load_catalog()["source"], "network")
        (self.store / "catalog.json").unlink()
        cached = self.core.load_catalog()
        self.assertEqual(cached["source"], "cache")
        self.assertIn("Not found", cached["error"])
        self.assertEqual(cached["entries"][0]["id"], "nexClock")

    def test_unreachable_host_message(self):
        with self.assertRaisesRegex(self.core.StoreError, "Can't (find|reach)"):
            self.core.fetch("https://nexstore-test.invalid/catalog.json", 100)

    def test_insecure_urls_refused(self):
        with self.assertRaisesRegex(self.core.StoreError, "insecure"):
            self.core.fetch("http://example.com/x", 100)
        with self.assertRaisesRegex(self.core.StoreError, "insecure"):
            self.core.fetch("file:///etc/passwd", 100)  # https catalog cannot read files

    def test_install_falls_back_and_works_offline(self):
        entry = self.core.load_catalog()["entries"][0]
        manifest = self.core.install(entry)
        self.assertTrue(manifest["entry"].endswith("/apps/nexClock.html"))
        self.assertEqual(self.core.local_entry("nexClock").read_text()[:9], "<!doctype")
        launcher = self.core.launcher_path("nexClock").read_text()
        self.assertIn("Exec=nexstore --app nexClock", launcher)
        self.assertIn("Icon=nexapp-nexClock", launcher)
        state = self.core.state_for([entry], self.core.installed_apps())
        self.assertTrue(state[0]["installed"])
        self.assertFalse(state[0]["update"])

    def test_update_detection_and_removed_from_catalog(self):
        entry = self.core.load_catalog()["entries"][0]
        self.core.install(entry)
        newer = dict(entry, version="1.10.0")
        self.assertTrue(self.core.state_for([newer], self.core.installed_apps())[0]["update"])
        older = dict(entry, version="1.0.0")
        self.assertFalse(self.core.state_for([older], self.core.installed_apps())[0]["update"])
        orphan = self.core.state_for([], self.core.installed_apps())
        self.assertTrue(orphan[0]["removedFromCatalog"])
        offline = self.core.state_for([], self.core.installed_apps(), catalog_known=False)
        self.assertFalse(offline[0]["removedFromCatalog"])

    def test_legacy_install_is_offered_as_update(self):
        legacy = self.core.APPS_DIR / "nexClock"
        legacy.mkdir(parents=True)
        (legacy / "manifest.json").write_text(json.dumps({
            "format": "nexpkg", "version": 1, "id": "nexClock", "versionName": "1.0.0",
            "entry": "https://techmaster2013.github.io/nexHTML/store/apps/nexClock.html"}))
        entry = self.core.load_catalog()["entries"][0]
        self.assertTrue(self.core.state_for([entry], self.core.installed_apps())[0]["update"])

    def test_package_id_mismatch_rejected(self):
        self.write_package("nexClock", entry=None)
        data = json.loads((self.store / "packages/nexClock.nexpkg").read_text())
        data["id"] = "other"
        (self.store / "packages/nexClock.nexpkg").write_text(json.dumps(data))
        entry = self.core.load_catalog()["entries"][0]
        with self.assertRaisesRegex(self.core.StoreError, "invalid"):
            self.core.install(entry)
        self.assertFalse(self.core.app_dir("nexClock").exists())

    def test_failed_update_keeps_previous_install(self):
        entry = self.core.load_catalog()["entries"][0]
        self.core.install(entry)
        (self.store / "apps/nexClock.html").unlink()
        with self.assertRaises(self.core.StoreError):
            self.core.install(dict(entry, version="2.0.0"))
        self.assertIsNotNone(self.core.local_entry("nexClock"))

    def test_uninstall_removes_everything(self):
        entry = self.core.load_catalog()["entries"][0]
        self.core.install(entry)
        self.core.uninstall("nexClock")
        self.assertEqual(self.core.installed_apps(), {})
        self.assertFalse(self.core.launcher_path("nexClock").exists())
        with self.assertRaises(self.core.StoreError):
            self.core.uninstall("../../etc")

    def test_version_ordering(self):
        self.assertTrue(self.core.is_newer("1.10.0", "1.9.0"))
        self.assertFalse(self.core.is_newer("1.0.0", "1.0.0"))
        self.assertTrue(self.core.is_newer("1.0.0", ""))


if __name__ == "__main__":
    unittest.main()
