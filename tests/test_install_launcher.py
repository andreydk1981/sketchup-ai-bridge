import tempfile
import unittest
from pathlib import Path

import install_launcher as inst


def make_plugins(base: Path, version: str) -> Path:
    plugins = inst.plugins_dir(base, version)
    plugins.mkdir(parents=True)
    return plugins


class InstallLauncherTests(unittest.TestCase):
    def test_macos_installs_into_newest_version_with_lf(self):
        with tempfile.TemporaryDirectory() as home:
            base = Path(home) / "Library" / "Application Support"
            make_plugins(base, "2024")
            plugins = make_plugins(base, "2025")
            inst.install(system="Darwin", env={}, home=home)
            data = (plugins / inst.LOADER_NAME).read_bytes()
            self.assertNotIn(b"\r\n", data)
            self.assertIn(b'require "', data)
            self.assertIn((inst.ROOT / "extension" / "launcher.rb").as_posix().encode(), data)
            self.assertFalse((inst.plugins_dir(base, "2024") / inst.LOADER_NAME).exists())

    def test_windows_uses_appdata_and_crlf(self):
        with tempfile.TemporaryDirectory() as appdata:
            plugins = make_plugins(Path(appdata) / "SketchUp", "2025")
            inst.install(version="2025", system="Windows", env={"APPDATA": appdata})
            self.assertIn(b"\r\n", (plugins / inst.LOADER_NAME).read_bytes())

    def test_identical_loader_under_another_name_is_reused_not_duplicated(self):
        with tempfile.TemporaryDirectory() as appdata:
            plugins = make_plugins(Path(appdata) / "SketchUp", "2025")
            legacy = plugins / "older_name_for_the_same_loader.rb"
            legacy.write_text(inst.loader_content("\r\n"), encoding="utf-8", newline="")
            message = inst.install(system="Windows", env={"APPDATA": appdata})
            self.assertIn("Already installed", message)
            self.assertFalse((plugins / inst.LOADER_NAME).exists())

    def test_refuses_to_overwrite_foreign_loader(self):
        with tempfile.TemporaryDirectory() as home:
            plugins = make_plugins(Path(home) / "Library" / "Application Support", "2025")
            (plugins / inst.LOADER_NAME).write_text("# someone else's file\n", encoding="utf-8")
            with self.assertRaises(SystemExit):
                inst.install(system="Darwin", env={}, home=home)
            self.assertEqual((plugins / inst.LOADER_NAME).read_text(encoding="utf-8"), "# someone else's file\n")

    def test_uninstall_removes_only_own_loader(self):
        with tempfile.TemporaryDirectory() as home:
            plugins = make_plugins(Path(home) / "Library" / "Application Support", "2025")
            inst.install(system="Darwin", env={}, home=home)
            inst.install(system="Darwin", env={}, home=home, uninstall=True)
            self.assertFalse((plugins / inst.LOADER_NAME).exists())

    def test_fresh_sketchup_without_plugins_folder_gets_one(self):
        with tempfile.TemporaryDirectory() as home:
            base = Path(home) / "Library" / "Application Support"
            (base / "SketchUp 2025" / "SketchUp").mkdir(parents=True)
            inst.install(system="Darwin", env={}, home=home)
            self.assertTrue((inst.plugins_dir(base, "2025") / inst.LOADER_NAME).is_file())

    def test_unknown_version_does_not_create_folders(self):
        with tempfile.TemporaryDirectory() as home:
            base = Path(home) / "Library" / "Application Support"
            make_plugins(base, "2025")
            with self.assertRaises(SystemExit):
                inst.install(version="2019", system="Darwin", env={}, home=home)
            self.assertFalse((base / "SketchUp 2019").exists())

    def test_missing_sketchup_gives_clear_error(self):
        with tempfile.TemporaryDirectory() as home:
            with self.assertRaises(SystemExit):
                inst.install(system="Darwin", env={}, home=home)


if __name__ == "__main__":
    unittest.main()
