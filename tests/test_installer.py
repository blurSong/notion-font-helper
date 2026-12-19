import difflib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
import winreg
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools" / "dev"))
import build_installer  # noqa: E402

APP_ID = "{B1A4A6F5-3C8D-4EAB-93E7-EA43DAC63E1C}"
EXT = "Notion Font Helper"
BASE = '{\n  "appState": {\n    "preferences": {\n      "zeta": 1\n    }\n  },\n  "other": [1, 2]\n}\n'


def parse_strict(data):
    def hook(pairs):
        keys = [k for k, _ in pairs]
        if len(keys) != len(set(keys)):
            raise ValueError(f"duplicate keys in {keys}")
        return dict(pairs)
    return json.loads(data.decode("utf-8-sig"), object_pairs_hook=hook)


def installed_state():
    return (
        (Path(os.environ["LOCALAPPDATA"]) / "Programs" / "Notion Font Helper").exists(),
        _uninstall_key_exists(),
    )


def _uninstall_key_exists():
    try:
        winreg.CloseKey(winreg.OpenKey(winreg.HKEY_CURRENT_USER, rf"Software\Microsoft\Windows\CurrentVersion\Uninstall\{APP_ID}_is1"))
        return True
    except OSError:
        return False


def tree(root):
    return {p.relative_to(root).as_posix(): p.read_bytes() for p in sorted(root.rglob("*")) if p.is_file()}


@unittest.skipUnless(sys.platform == "win32", "Windows only")
class InstallerTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if not build_installer.find_iscc():
            raise unittest.SkipTest("ISCC.exe not found")
        cls.guard_before = installed_state()
        cls.tmp = Path(tempfile.mkdtemp(prefix="nfh-installer-"))
        cls.exe = build_installer.build(cls.tmp / "out", quiet=True)
        cls.exe_uninst = build_installer.build(cls.tmp / "out-uninst", quiet=True, defines=["UninstallInTest=1"], base="NfhTestUninstall")

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)
        if hasattr(cls, "guard_before"):
            assert installed_state() == cls.guard_before, "the test run changed the machine-wide install state"

    def setUp(self):
        self.work = Path(tempfile.mkdtemp(prefix="case-", dir=self.tmp))
        self.nd = self.work / "Notion"
        self.nd.mkdir()
        self.ext = self.nd / "extensions" / "notion-font-helper"

    def state(self, data=BASE, blob=False):
        if isinstance(data, str):
            data = data.encode("utf-8")
        (self.nd / "state.json").write_bytes(data)
        if blob:
            (self.nd / "state.blob").write_bytes(b"v10" + bytes(78))
        return data

    def run_setup(self, *extra):
        log = self.work / "setup.log"
        cmd = [str(self.exe), "/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART", f"/NFHTEST={self.nd}", f"/DIR={self.work / 'app'}", f"/LOG={log}", *extra]
        r = subprocess.run(cmd, capture_output=True, timeout=180)
        self.log = log.read_text(encoding="utf-8", errors="replace") if log.exists() else ""
        return r.returncode

    def ok(self, *extra):
        rc = self.run_setup(*extra)
        self.assertEqual(rc, 0, self.log)

    def new_state(self):
        return (self.nd / "state.json").read_bytes()

    def prefs(self):
        return parse_strict(self.new_state())["appState"]["preferences"]

    def assertOnlyInserted(self, old, new):
        ops = [o for o in difflib.SequenceMatcher(None, old, new, autojunk=False).get_opcodes() if o[0] != "equal"]
        self.assertTrue(ops and all(o[0] == "insert" for o in ops), ops)

    def test_a_fresh_install_without_blob(self):
        old = self.state()
        self.ok()
        p = self.prefs()
        self.assertIs(p["isChromeExtensionsEnabled"], True)
        self.assertIs(p["isDebugMenuEnabled"], True)
        self.assertEqual(p["zeta"], 1)
        new = self.new_state()
        self.assertOnlyInserted(old, new)
        stripped = parse_strict(new)
        del stripped["appState"]["preferences"]["isChromeExtensionsEnabled"], stripped["appState"]["preferences"]["isDebugMenuEnabled"]
        self.assertEqual(stripped, parse_strict(old))
        self.assertEqual(tree(self.ext), tree(ROOT / "extension"))
        backups = list((self.nd / "nfh-backups").glob("state-*.json"))
        self.assertEqual(len(backups), 1)
        self.assertEqual(backups[0].read_bytes(), old)
        self.assertFalse((self.nd / "state.blob").exists())

    def test_b_blob_present_no_debug_key(self):
        self.state(blob=True)
        self.ok()
        self.assertNotIn("isDebugMenuEnabled", self.prefs())
        self.assertIs(self.prefs()["isChromeExtensionsEnabled"], True)

    def test_c_blob_present_debug_true_turned_off(self):
        self.state('{"appState":{"preferences":{"isDebugMenuEnabled":true,"isChromeExtensionsEnabled":true,"zeta":1}}}', blob=True)
        self.ok("/DEBUGMENU=off")
        self.assertEqual(self.prefs(), {"isChromeExtensionsEnabled": True, "zeta": 1})
        self.assertTrue(self.new_state().startswith(b'{"appState":{"preferences":{"isChromeExtensionsEnabled":true,'))

    def test_c2_blob_present_debug_true_stays_by_default(self):
        old = self.state('{"appState":{"preferences":{"isDebugMenuEnabled":true,"isChromeExtensionsEnabled":true}}}', blob=True)
        self.ok()
        self.assertEqual(self.new_state(), old)
        self.assertFalse((self.nd / "nfh-backups").exists())

    def test_d_blob_present_debug_added(self):
        self.state(blob=True)
        self.ok("/DEBUGMENU=on")
        self.assertIs(self.prefs()["isDebugMenuEnabled"], True)

    def test_e_extensions_flag_false_becomes_true(self):
        self.state('{"appState":{"preferences":{"isChromeExtensionsEnabled":false,"zeta":1}}}', blob=True)
        self.ok()
        self.assertEqual(self.prefs(), {"isChromeExtensionsEnabled": True, "zeta": 1})
        self.assertEqual(self.new_state().count(b"isChromeExtensionsEnabled"), 1)

    def test_e2_flag_with_other_values(self):
        for odd in ('"yes"', "0", "null", "[]", "{}"):
            with self.subTest(odd=odd):
                self.state('{"appState":{"preferences":{"isChromeExtensionsEnabled":%s}}}' % odd, blob=True)
                self.ok()
                self.assertEqual(self.prefs(), {"isChromeExtensionsEnabled": True})

    def test_f_missing_structure(self):
        for text in ('{}', '{"other": 1}', '{"appState": {}}', '{"appState": {"x": [1]}}', '{"appState": {"preferences": {}}}', '{ "appState" : { "preferences" : { } } }'):
            with self.subTest(text=text):
                old = self.state(text)
                self.ok("/DEBUGMENU=off")
                new = self.new_state()
                doc = parse_strict(new)
                self.assertIs(doc["appState"]["preferences"]["isChromeExtensionsEnabled"], True)
                self.assertNotIn("isDebugMenuEnabled", doc["appState"]["preferences"])
                self.assertOnlyInserted(old, new)

    def test_g_disabled_extensions(self):
        cases = [
            ('["%s"]' % EXT, []),
            ('["%s","b"]' % EXT, ["b"]),
            ('["a", "%s" , "c"]' % EXT, ["a", "c"]),
            ('["a","%s"]' % EXT, ["a"]),
            ('["a","%s","%s","b"]' % (EXT, EXT), ["a", "b"]),
            ('[ "x" , "%s" ]' % EXT, ["x"]),
        ]
        for arr, want in cases:
            with self.subTest(arr=arr):
                self.state('{"appState":{"preferences":{"disabledExtensions":%s,"zeta":1}}}' % arr, blob=True)
                self.ok()
                p = self.prefs()
                self.assertEqual(p["disabledExtensions"], want)
                self.assertEqual(p["zeta"], 1)
                self.assertIs(p["isChromeExtensionsEnabled"], True)

    def test_h_bom_crlf_unicode_and_tricky_strings(self):
        text = ('{\r\n  "title": "中文 \\"quoted\\" {x} [y], z: w \\\\ \\u4e2d",\r\n  "nums": [1, -2.5e3, 0, true, false, null, [[]], {}],\r\n'
                '  "appState": {\r\n    "tricky": "}\\"{",\r\n    "preferences": {\r\n      "name": "名字 ]}",\r\n      "list": [{"a": [1, {"b": "]"}]}]\r\n    }\r\n  }\r\n}\r\n')
        old = b"\xef\xbb\xbf" + text.encode("utf-8")
        self.state(old)
        self.ok()
        new = self.new_state()
        self.assertTrue(new.startswith(b"\xef\xbb\xbf"))
        self.assertEqual(new.count(b"\r\n"), old.count(b"\r\n"))
        self.assertIn("中文".encode("utf-8"), new)
        self.assertOnlyInserted(old, new)
        doc, ref = parse_strict(new), parse_strict(old)
        for k in ("isChromeExtensionsEnabled", "isDebugMenuEnabled"):
            self.assertIs(doc["appState"]["preferences"].pop(k), True)
        self.assertEqual(doc, ref)

    def test_i_already_correct_is_untouched(self):
        old = self.state('{"appState":{"preferences":{"isChromeExtensionsEnabled":true,"zeta":1}}}', blob=True)
        self.ok()
        self.assertEqual(self.new_state(), old)
        self.assertFalse((self.nd / "nfh-backups").exists())

    def test_j_bad_state_is_refused(self):
        bad = {
            "invalid": "{not json",
            "trailing comma": '{"a":1,}',
            "root array": "[1,2]",
            "prefs not object": '{"appState":{"preferences":[]}}',
            "appState not object": '{"appState":"x"}',
            "trailing data": '{"a":1} x',
            "empty": "",
        }
        for name, text in bad.items():
            with self.subTest(name=name):
                old = self.state(text)
                rc = self.run_setup()
                self.assertEqual(rc, 1, self.log)
                self.assertEqual(self.new_state(), old)
                self.assertFalse((self.nd / "extensions").exists())
        (self.nd / "state.json").unlink()
        self.assertEqual(self.run_setup(), 1, self.log)
        self.assertFalse((self.nd / "extensions").exists())

    def test_j2_missing_notion_dir(self):
        shutil.rmtree(self.nd)
        self.assertEqual(self.run_setup(), 1, self.log)
        self.assertIn(r"%APPDATA%\Notion", self.log)
        self.assertNotIn("%%", self.log)

    def test_k_reinstall_removes_stale_files(self):
        self.state(blob=True)
        self.ext.mkdir(parents=True)
        (self.ext / "stale.txt").write_text("old")
        (self.ext / "settings").mkdir()
        (self.ext / "settings" / "old.js").write_text("old")
        self.ok()
        self.assertFalse((self.ext / "stale.txt").exists())
        self.assertFalse((self.ext / "settings" / "old.js").exists())
        self.assertEqual(tree(self.ext), tree(ROOT / "extension"))

    def test_l_junction_is_replaced_without_touching_its_target(self):
        self.state(blob=True)
        target = self.work / "devlink-target"
        target.mkdir()
        (target / "sentinel.txt").write_text("keep me")
        (target / "manifest.json").write_text("{}")
        self.ext.parent.mkdir(parents=True)
        subprocess.run(["cmd", "/c", "mklink", "/J", str(self.ext), str(target)], check=True, capture_output=True)
        self.assertTrue(os.path.isjunction(self.ext))
        self.ok()
        self.assertFalse(os.path.isjunction(self.ext))
        self.assertEqual(tree(self.ext), tree(ROOT / "extension"))
        self.assertEqual(tree(target), {"sentinel.txt": b"keep me", "manifest.json": b"{}"})

    def test_m_backup_pruning_keeps_ten(self):
        self.state()
        bdir = self.nd / "nfh-backups"
        bdir.mkdir()
        for i in range(12):
            (bdir / f"state-2020010{i // 10}-0000{i % 10}0.json").write_text(f"old {i}")
        self.ok()
        files = {p.name: p.read_text() for p in bdir.glob("state-*.json")}
        self.assertEqual(len(files), 10, sorted(files))
        olds = sorted(v for v in files.values() if v.startswith("old "))
        self.assertEqual(len(olds), 9)
        self.assertNotIn("old 0", olds)
        self.assertNotIn("old 2", olds)
        self.assertIn("old 11", olds)
        self.assertIn(BASE, files.values())

    def test_o_uninstall_cleans_up(self):
        """Uses a build whose test-mode Setup keeps its uninstaller (no registry entry), then runs that uninstaller."""
        self.state(blob=True)
        app = self.work / "app"
        cmd = [str(self.exe_uninst), "/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART", f"/NFHTEST={self.nd}", f"/DIR={app}", f"/LOG={self.work / 'setup.log'}"]
        self.assertEqual(subprocess.run(cmd, timeout=180).returncode, 0)
        self.assertTrue(self.ext.is_dir())
        uninstaller = app / "unins000.exe"
        self.assertTrue(uninstaller.is_file())
        self.assertEqual(_uninstall_key_exists(), self.guard_before[1])
        ulog = self.work / "uninstall.log"
        subprocess.run([str(uninstaller), "/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART", f"/NFHTEST={self.nd}", f"/LOG={ulog}"], timeout=120)
        deadline = time.time() + 60
        log = ""
        while time.time() < deadline:
            log = ulog.read_text(encoding="utf-8", errors="replace") if ulog.exists() else ""
            if "Log closed." in log and not self.ext.exists() and not uninstaller.exists():
                break
            time.sleep(0.2)
        self.assertIn("Log closed.", log, log)
        self.assertFalse(self.ext.exists(), log)
        prefs = parse_strict(self.new_state())["appState"]["preferences"]
        self.assertNotIn("isChromeExtensionsEnabled", prefs, log)
        self.assertEqual(len(list((self.nd / "nfh-backups").glob("state-*.json"))), 2)

    def test_o2_uninstall_keeps_flag_when_other_extensions_remain(self):
        self.state(blob=True)
        (self.nd / "extensions" / "other-ext").mkdir(parents=True)
        app = self.work / "app"
        cmd = [str(self.exe_uninst), "/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART", f"/NFHTEST={self.nd}", f"/DIR={app}"]
        self.assertEqual(subprocess.run(cmd, timeout=180).returncode, 0)
        uninstaller = app / "unins000.exe"
        ulog = self.work / "uninstall.log"
        subprocess.run([str(uninstaller), "/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART", f"/NFHTEST={self.nd}", f"/LOG={ulog}"], timeout=120)
        deadline = time.time() + 60
        log = ""
        while time.time() < deadline:
            log = ulog.read_text(encoding="utf-8", errors="replace") if ulog.exists() else ""
            if "Log closed." in log and not self.ext.exists() and not uninstaller.exists():
                break
            time.sleep(0.2)
        self.assertIn("Log closed.", log, log)
        self.assertFalse(self.ext.exists())
        self.assertTrue((self.nd / "extensions" / "other-ext").is_dir())
        self.assertIs(self.prefs()["isChromeExtensionsEnabled"], True)

    def test_n_no_temp_file_left_behind(self):
        self.state()
        self.ok()
        self.assertFalse((self.nd / "state.json.nfh-tmp").exists())


if __name__ == "__main__":
    unittest.main()
