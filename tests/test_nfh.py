import contextlib
import filecmp
import io
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import nfh  # noqa: E402

STATE = {
    "appState": {
        "preferences": {
            "locale": "zh-CN",
            "disabledExtensions": ["React Developer Tools", "Notion Font Helper"],
            "nested": {"名称": "字体", "list": [1, {"a": None}]},
        },
        "other": {"x": [True, False]},
    },
    "version": 3,
}


def run(*argv, running=False):
    out, err = io.StringIO(), io.StringIO()
    with mock.patch.object(nfh, "notion_running", return_value=running), \
            contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        try:
            code = nfh.main(list(argv))
        except SystemExit as e:
            code = e.code
    return code, out.getvalue(), err.getvalue()


class NfhTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)
        self.state = self.dir / "state.json"
        self.write_state(STATE)
        self.ext = self.dir / "extensions" / "notion-font-helper"

    def write_state(self, obj, trailing="\n"):
        self.state.write_bytes((json.dumps(obj, indent="\t", ensure_ascii=False) + trailing).encode("utf-8"))

    def cli(self, *argv, **kw):
        return run("--notion-dir", str(self.dir), *argv, **kw)

    def load(self):
        return json.loads(self.state.read_text(encoding="utf-8"))

    def test_install_sets_flags_and_preserves_content(self):
        code, _, _ = self.cli("install", "--debug-menu")
        self.assertEqual(code, 0)
        d = self.load()
        prefs = d["appState"]["preferences"]
        self.assertIs(prefs["isChromeExtensionsEnabled"], True)
        self.assertIs(prefs["isDebugMenuEnabled"], True)
        self.assertEqual(prefs["disabledExtensions"], ["React Developer Tools"])
        for k in ("isChromeExtensionsEnabled", "isDebugMenuEnabled"):
            prefs.pop(k)
        expected = json.loads(json.dumps(STATE))
        expected["appState"]["preferences"]["disabledExtensions"] = ["React Developer Tools"]
        self.assertEqual(d, expected)

    def test_format_preserved(self):
        self.cli("install")
        raw = self.state.read_bytes()
        self.assertFalse(raw.startswith(b"\xef\xbb\xbf"))
        self.assertNotIn(b"\r", raw)
        self.assertTrue(raw.endswith(b"}\n"))
        text = raw.decode("utf-8")
        self.assertIn('\n\t"appState": {', text)
        self.assertIn("字体", text)
        self.assertEqual(text, json.dumps(json.loads(text), indent="\t", ensure_ascii=False) + "\n")

    def test_no_trailing_newline_preserved(self):
        self.write_state(STATE, trailing="")
        self.cli("install")
        self.assertFalse(self.state.read_bytes().endswith(b"\n"))

    def test_backup_created_and_pruned(self):
        self.cli("install")
        backups = list((self.dir / "nfh-backups").glob("state-*.json"))
        self.assertEqual(len(backups), 1)
        self.assertEqual(json.loads(backups[0].read_text(encoding="utf-8")), STATE)
        for i in range(12):
            self.cli("debug-menu", "on" if i % 2 == 0 else "off")
        self.assertEqual(len(list((self.dir / "nfh-backups").glob("state-*.json"))), nfh.KEEP_BACKUPS)

    def test_second_install_idempotent(self):
        self.cli("install")
        before = self.state.read_bytes()
        mtime = self.state.stat().st_mtime_ns
        nbackups = len(list((self.dir / "nfh-backups").glob("*")))
        code, _, _ = self.cli("install")
        self.assertEqual(code, 0)
        self.assertEqual(self.state.read_bytes(), before)
        self.assertEqual(self.state.stat().st_mtime_ns, mtime)
        self.assertEqual(len(list((self.dir / "nfh-backups").glob("*"))), nbackups)

    def test_copy_install_matches_extension(self):
        self.cli("install")
        self.assertFalse(os.path.isjunction(self.ext))
        cmp = filecmp.dircmp(nfh.REPO_EXT, self.ext)

        def same(c):
            self.assertEqual((c.left_only, c.right_only, c.diff_files), ([], [], []))
            for sub in c.subdirs.values():
                same(sub)
        same(cmp)
        self.assertEqual([p.name for p in (self.dir / "extensions").iterdir()], ["notion-font-helper"])

    def test_copy_then_devlink_then_copy(self):
        self.cli("install", "--dev-link")
        self.assertTrue(os.path.isjunction(self.ext))
        self.assertEqual(os.path.realpath(self.ext), os.path.realpath(nfh.REPO_EXT))
        self.assertEqual(self.cli("install")[0], 0)
        self.assertFalse(os.path.isjunction(self.ext))
        self.assertTrue((nfh.REPO_EXT / "manifest.json").exists())

    def test_uninstall_removes_only_ours(self):
        sibling = self.dir / "extensions" / "other-ext"
        sibling.mkdir(parents=True)
        (sibling / "manifest.json").write_text("{}")
        self.cli("install", "--dev-link")
        code, _, _ = self.cli("uninstall")
        self.assertEqual(code, 0)
        self.assertFalse(os.path.lexists(self.ext))
        self.assertTrue((sibling / "manifest.json").exists())
        self.assertTrue((nfh.REPO_EXT / "manifest.json").exists())
        self.assertTrue((nfh.REPO_EXT / "content" / "content.js").exists())
        self.assertIs(self.load()["appState"]["preferences"].get("isChromeExtensionsEnabled"), True)

    def test_uninstall_clears_flag_when_empty(self):
        self.cli("install")
        self.cli("uninstall")
        self.assertNotIn("isChromeExtensionsEnabled", self.load()["appState"]["preferences"])
        self.assertFalse(self.ext.exists())

    def test_refuses_while_running(self):
        for argv in (["install"], ["uninstall"], ["debug-menu", "on"]):
            before = self.state.read_bytes()
            code, _, err = self.cli(*argv, running=True)
            self.assertEqual(code, 1)
            self.assertIn("Fully quit it from the tray icon first", err)
            self.assertEqual(self.state.read_bytes(), before)
        self.assertFalse(self.ext.exists())

    def test_missing_state(self):
        self.state.unlink()
        code, _, err = self.cli("install")
        self.assertEqual(code, 1)
        self.assertIn("state.json", err)
        self.assertFalse(self.state.exists())
        self.assertFalse(self.ext.exists())

    def test_invalid_state(self):
        self.state.write_text("{not json", encoding="utf-8")
        code, _, _ = self.cli("install")
        self.assertEqual(code, 1)
        self.assertEqual(self.state.read_text(encoding="utf-8"), "{not json")
        self.assertFalse((self.dir / "nfh-backups").exists())
        self.assertFalse(self.ext.exists())

    def test_debug_menu_toggle(self):
        self.cli("debug-menu", "on")
        self.assertIs(self.load()["appState"]["preferences"]["isDebugMenuEnabled"], True)
        self.cli("debug-menu", "off")
        self.assertEqual(self.load(), STATE)

    def test_status(self):
        code, out, _ = self.cli("status")
        self.assertEqual(code, 0)
        self.assertIn("not set", out)
        self.cli("install")
        code, out, _ = self.cli("status")
        self.assertIn("(copy)", out)
        self.assertIn("up to date", out)

    def test_status_reports_extensions_enabled(self):
        blob = self.dir / "state.blob"
        code, out, _ = self.cli("status")
        self.assertEqual(code, 0)
        self.assertIn("Debug -> Extensions Enabled: off (state.blob not found)", out)
        self.assertIn('run "py -3 tools\\nfh.py debug-menu on"', out)
        self.assertFalse(blob.exists())
        blob.write_bytes(b"v10" + bytes(78))
        code, out, _ = self.cli("status")
        self.assertEqual(code, 0)
        self.assertIn("Debug -> Extensions Enabled: cannot tell (state.blob is encrypted)", out)
        self.assertNotIn("debug-menu on", out)
        self.assertEqual(blob.read_bytes(), b"v10" + bytes(78))

    def test_install_warns_when_extensions_enabled_is_off(self):
        blob = self.dir / "state.blob"
        code, out, _ = self.cli("install")
        self.assertEqual(code, 0)
        self.assertIn("Debug -> Extensions Enabled is off (state.blob not found)", out)
        self.assertIn("debug-menu on", out)
        self.assertNotIn("Takes effect when Notion starts.", out)
        self.assertFalse(blob.exists())
        blob.write_bytes(b"v10" + bytes(78))
        code, out, _ = self.cli("install")
        self.assertEqual(code, 0)
        self.assertIn("Takes effect when Notion starts.", out)
        self.assertNotIn("is off", out)
        code, out, _ = self.cli("install", "--debug-menu")
        self.assertEqual(code, 0)
        self.assertIn("Next steps for a first install", out)
        self.assertEqual(blob.read_bytes(), b"v10" + bytes(78))


if __name__ == "__main__":
    unittest.main()
