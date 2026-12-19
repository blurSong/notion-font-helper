"""End-to-end test of the real installer (install, reinstall, uninstall). Only runs on GitHub Actions runners.

  python tools\\dev\\ci_installer_e2e.py [dist]
"""
import json
import os
import subprocess
import sys
import time
import winreg
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
APP_ID = "{B1A4A6F5-3C8D-4EAB-93E7-EA43DAC63E1C}"
UNINSTALL_KEY = rf"Software\Microsoft\Windows\CurrentVersion\Uninstall\{APP_ID}_is1"


def fail(msg):
    print("FAIL:", msg)
    sys.exit(1)


def check(cond, msg):
    if not cond:
        fail(msg)
    print("ok:", msg)


def key_value(name):
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, UNINSTALL_KEY) as k:
            return winreg.QueryValueEx(k, name)[0]
    except OSError:
        return None


def tree(root):
    return {p.relative_to(root).as_posix(): p.read_bytes() for p in sorted(root.rglob("*")) if p.is_file()}


def prefs(nd):
    return json.loads((nd / "state.json").read_text(encoding="utf-8"))["appState"]["preferences"]


def run_setup(exe, log, *extra):
    r = subprocess.run([str(exe), "/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART", f"/LOG={log}", *extra], timeout=300)
    if r.returncode != 0:
        print(Path(log).read_text(encoding="utf-8", errors="replace") if Path(log).exists() else "(no log)")
    check(r.returncode == 0, f"setup exit code {r.returncode} == 0")


def main():
    if os.environ.get("GITHUB_ACTIONS") != "true":
        print("refusing to run outside GitHub Actions", file=sys.stderr)
        return 2
    nd = Path(os.environ["APPDATA"]) / "Notion"
    if nd.exists():
        print(f"refusing to run: {nd} exists", file=sys.stderr)
        return 2
    dist = Path(sys.argv[1] if len(sys.argv) > 1 else ROOT / "dist")
    version = json.loads((ROOT / "extension" / "manifest.json").read_text(encoding="utf-8"))["version"]
    exe = dist / f"NotionFontHelper-Setup-{version}.exe"
    check(exe.is_file(), f"{exe.name} exists")
    tmp = Path(os.environ.get("RUNNER_TEMP", os.environ["TEMP"]))
    nd.mkdir(parents=True)
    (nd / "state.json").write_text('{"appState": {"preferences": {"zeta": 1, "disabledExtensions": ["Notion Font Helper"]}}}', encoding="utf-8")
    ext = nd / "extensions" / "notion-font-helper"

    run_setup(exe, tmp / "e2e-install.log")
    check("WMI process query failed" not in (tmp / "e2e-install.log").read_text(encoding="utf-8", errors="replace"), "the real-mode Notion-running check worked (no WMI failure)")
    check(tree(ext) == tree(ROOT / "extension"), "extension copied byte for byte")
    p = prefs(nd)
    check(p.get("isChromeExtensionsEnabled") is True and p.get("isDebugMenuEnabled") is True and p.get("disabledExtensions") == [] and p.get("zeta") == 1, f"state.json edited: {p}")
    check(key_value("DisplayVersion") == version, f"uninstall entry DisplayVersion == {version}")
    uninstall = key_value("UninstallString")
    check(bool(uninstall), "UninstallString present")
    app_dir = Path(key_value("InstallLocation") or "")
    check(app_dir.is_dir(), f"app dir {app_dir} exists")
    check(len(list((nd / "nfh-backups").glob("state-*.json"))) == 1, "one state.json backup")

    (ext / "stale.txt").write_text("stale")
    run_setup(exe, tmp / "e2e-reinstall.log", "/DEBUGMENU=off")
    check(not (ext / "stale.txt").exists(), "stale file removed on reinstall")
    p = prefs(nd)
    check(p.get("isChromeExtensionsEnabled") is True and "isDebugMenuEnabled" not in p, f"debug menu flag removed: {p}")

    ulog = tmp / "e2e-uninstall.log"
    subprocess.run(f'{uninstall} /VERYSILENT /SUPPRESSMSGBOXES /NORESTART "/LOG={ulog}"', shell=True, timeout=120)
    deadline = time.time() + 60
    log = ""
    while time.time() < deadline:
        log = ulog.read_text(encoding="utf-8", errors="replace") if ulog.exists() else ""
        if "Log closed." in log and key_value("DisplayVersion") is None and not app_dir.exists():
            break
        time.sleep(0.5)
    check("Log closed." in log, "uninstaller finished cleanly")
    check(key_value("DisplayVersion") is None, "uninstall entry removed")
    check(not app_dir.exists(), "app dir removed")
    check(not ext.exists(), "extension folder removed")
    check("isChromeExtensionsEnabled" not in prefs(nd), "isChromeExtensionsEnabled removed from state.json")
    check(len(list((nd / "nfh-backups").glob("state-*.json"))) >= 3, "backups present")
    print("e2e OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
