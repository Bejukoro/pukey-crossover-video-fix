import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch, Mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "source"))
import manage_fix as fix


class Installer(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.steam = Path(temp.name).resolve()
        apps = self.steam / "steamapps"
        self.exe = apps / "common" / fix.NP_FOLDER / fix.GAME_SUBPATH
        self.exe.parent.mkdir(parents=True)
        self.exe.write_bytes(b"original")
        self.manifest = apps / "appmanifest_4150720.acf"
        self.manifest.write_text('"appid" "4150720"\n"installdir" "PUKEY_GODDESS_SHOT_TRICK"')
        data = apps / "compatdata/4150720"
        dll = data / "pfx/drive_c/windows/system32/version.dll"
        dll.parent.mkdir(parents=True)
        dll.write_bytes(fix.PATCH_DLL_PATH.read_bytes())
        (data / "notproton-build").touch()
        self.reg = data / "pfx/user.reg"
        self.original = b"WINE REGISTRY Version 2\n\n[Other]\n\"test\"=\"abc\"\n"
        self.reg.write_bytes(self.original)
        self.proxy = self.exe.parent / "version.dll"

    def invoke(self, action, code=1):
        with patch.object(fix.subprocess, "run", return_value=Mock(returncode=code, stdout="")):
            fix.manage_notproton(action, self.steam)

    def test_roundtrip(self):
        self.invoke("install")
        self.invoke("install")
        self.assertEqual(self.reg.read_bytes().count(fix.NP_KEY), 1)
        self.assertEqual(self.proxy.read_bytes(), fix.PATCH_DLL_PATH.read_bytes())
        self.invoke("uninstall")
        self.assertEqual(self.reg.read_bytes(), self.original)
        self.assertEqual(list(self.exe.parent.iterdir()), [self.exe])
        self.assertEqual(self.exe.read_bytes(), b"original")

    def test_other_game(self):
        self.manifest.write_text(self.manifest.read_text().replace("4150720", "1971650"))
        with self.assertRaises(fix.FixError):
            self.invoke("install")
        self.assertFalse(self.proxy.exists())

    def test_modified(self):
        self.invoke("install")
        self.proxy.write_bytes(b"mod")
        with self.assertRaises(fix.FixError):
            self.invoke("uninstall")
        self.assertEqual(self.proxy.read_bytes(), b"mod")

    def test_conflict(self):
        self.proxy.write_bytes(b"other")
        with self.assertRaises(fix.FixError):
            self.invoke("install")
        self.assertEqual(self.reg.read_bytes(), self.original)

    def test_busy(self):
        with self.assertRaises(fix.FixError):
            self.invoke("install", 0)
        self.assertFalse(self.proxy.exists())

    def test_wine_rewrite(self):
        self.invoke("install")
        self.reg.write_bytes(self.reg.read_bytes().replace(fix.NP_KEY, fix.NP_KEY + b" 1234\n#time=123")
                             .replace(fix.NP_VALUE, fix.NP_VALUE + b'\n"other"="native"'))
        self.invoke("uninstall")
        self.assertIn(b'"other"="native"', self.reg.read_bytes())
        self.assertNotIn(fix.NP_VALUE, self.reg.read_bytes())


if __name__ == "__main__":
    unittest.main()
