"""Installer for Notion Font Helper (standard library only)."""
import argparse
import glob
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

EXT_NAME = "Notion Font Helper"
EXT_DIRNAME = "notion-font-helper"
REPO_EXT = Path(__file__).resolve().parents[1] / "extension"
KEEP_BACKUPS = 10
FLAG_ENABLED = "isChromeExtensionsEnabled"
FLAG_DEBUG = "isDebugMenuEnabled"
SECURE_STATE = "state.blob"
TURN_ON_HINT = ('To turn on Debug -> Extensions Enabled: run "py -3 tools\\nfh.py debug-menu on", open Notion, '
                'press Alt and tick Debug -> Extensions Enabled, then fully quit and restart Notion.')


class NfhError(Exception):
    pass


def notion_running():
    out = subprocess.run(
        ["tasklist", "/FI", "IMAGENAME eq Notion.exe", "/FO", "CSV", "/NH"],
        capture_output=True, text=True, errors="replace",
    ).stdout
    return "notion.exe" in out.lower()


def require_stopped():
    if notion_running():
        raise NfhError("Notion is running. Fully quit it from the tray icon first.")


def resolve_notion_dir(arg):
    if arg:
        p = Path(arg)
        if not p.is_dir():
            raise NfhError(f"Notion directory not found: {p}")
        return p
    appdata = os.environ.get("APPDATA")
    if appdata and (Path(appdata) / "Notion").is_dir():
        return Path(appdata) / "Notion"
    local = os.environ.get("LOCALAPPDATA", "")
    for m in glob.glob(os.path.join(local, "Packages", "*Notion*", "LocalCache", "Roaming", "Notion")):
        print(f"Note: using the MSIX Notion directory: {m}")
        return Path(m)
    raise NfhError("Notion data directory (%APPDATA%\\Notion) not found; pass --notion-dir.")


class State:
    def __init__(self, path):
        self.path = Path(path)
        try:
            raw = self.path.read_bytes().decode("utf-8-sig")
            self.data = json.loads(raw)
        except FileNotFoundError:
            raise NfhError(f"state.json not found: {self.path}")
        except (ValueError, OSError) as e:
            raise NfhError(f"Cannot parse state.json: {e}")
        if not isinstance(self.data, dict):
            raise NfhError("state.json has an unexpected format.")
        self.trailing_newline = raw.endswith("\n")
        self._before = json.dumps(self.data, sort_keys=True)

    def prefs(self):
        app = self.data.setdefault("appState", {})
        if not isinstance(app, dict):
            raise NfhError("appState in state.json has an unexpected format.")
        prefs = app.setdefault("preferences", {})
        if not isinstance(prefs, dict):
            raise NfhError("preferences in state.json has an unexpected format.")
        return prefs

    def get_prefs(self):
        app = self.data.get("appState")
        prefs = app.get("preferences") if isinstance(app, dict) else None
        return prefs if isinstance(prefs, dict) else {}

    @property
    def changed(self):
        return json.dumps(self.data, sort_keys=True) != self._before

    def save(self, backup_dir):
        if not self.changed:
            return None
        backup = backup_state(self.path, backup_dir)
        text = json.dumps(self.data, indent="\t", ensure_ascii=False)
        if self.trailing_newline:
            text += "\n"
        fd, tmp = tempfile.mkstemp(dir=self.path.parent, prefix="state.", suffix=".nfh-tmp")
        try:
            with os.fdopen(fd, "wb") as f:
                f.write(text.encode("utf-8"))
            os.replace(tmp, self.path)
        except BaseException:
            Path(tmp).unlink(missing_ok=True)
            raise
        self._before = json.dumps(self.data, sort_keys=True)
        return backup


def backup_state(state_path, backup_dir):
    backup_dir.mkdir(parents=True, exist_ok=True)
    stamp = time.strftime("%Y%m%d-%H%M%S")
    dest = backup_dir / f"state-{stamp}.json"
    n = 1
    while dest.exists():
        dest = backup_dir / f"state-{stamp}-{n}.json"
        n += 1
    shutil.copy2(state_path, dest)
    for old in sorted(backup_dir.glob("state-*.json"), key=lambda p: p.stat().st_mtime)[:-KEEP_BACKUPS]:
        old.unlink(missing_ok=True)
    return dest


def is_junction(p):
    return os.path.isjunction(p)


def remove_path(p):
    """Remove a directory or junction; a junction's target is never touched."""
    if is_junction(p) or os.path.islink(p):
        os.rmdir(p)
    elif p.is_dir():
        shutil.rmtree(p)
    elif p.exists():
        p.unlink()


def make_junction(link, target):
    r = subprocess.run(["cmd", "/c", "mklink", "/J", str(link), str(target)], capture_output=True, text=True, errors="replace")
    if r.returncode != 0:
        raise NfhError(f"Failed to create the directory junction: {(r.stdout + r.stderr).strip()}")


def ext_version(path):
    try:
        return json.loads((Path(path) / "manifest.json").read_text(encoding="utf-8")).get("version")
    except (OSError, ValueError):
        return None


def install_extension(ext_root, dev_link):
    ext_root.mkdir(parents=True, exist_ok=True)
    dest = ext_root / EXT_DIRNAME
    tmp = ext_root / f".{EXT_DIRNAME}.nfh-new"
    old = ext_root / f".{EXT_DIRNAME}.nfh-old"
    for p in (tmp, old):
        remove_path(p)
    try:
        if dev_link:
            make_junction(tmp, REPO_EXT)
        else:
            shutil.copytree(REPO_EXT, tmp, ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
        if os.path.lexists(dest):
            os.replace(dest, old)
        os.replace(tmp, dest)
    except BaseException:
        remove_path(tmp)
        if not os.path.lexists(dest) and os.path.lexists(old):
            os.replace(old, dest)
        raise
    remove_path(old)
    return dest


def cmd_status(args, nd):
    state = State(nd / "state.json")
    prefs = state.get_prefs()
    ext = nd / "extensions" / EXT_DIRNAME
    print(f"Notion running: {'yes' if notion_running() else 'no'}")
    print(f"Notion directory: {nd}")
    print(f"{FLAG_ENABLED}: {prefs.get(FLAG_ENABLED, 'not set')}")
    allowed_off = not (nd / SECURE_STATE).exists()
    print(f"Debug -> Extensions Enabled: {'off (state.blob not found)' if allowed_off else 'cannot tell (state.blob is encrypted)'}")
    print(f"{FLAG_DEBUG}: {prefs.get(FLAG_DEBUG, 'not set')}")
    disabled = prefs.get("disabledExtensions")
    print(f"Listed in disabledExtensions: {'yes' if isinstance(disabled, list) and EXT_NAME in disabled else 'no'}")
    repo_v = ext_version(REPO_EXT)
    if not os.path.lexists(ext):
        print(f"Extension: not installed (repo version {repo_v})")
    else:
        kind = "directory junction (dev mode)" if is_junction(ext) else "copy"
        v = ext_version(ext)
        note = "up to date" if v == repo_v else "differs from the repo version; run install again"
        print(f"Extension: {ext} ({kind}), installed version {v}, repo version {repo_v}, {note}")
    if allowed_off:
        print(f"\n{TURN_ON_HINT}")
    return 0


def cmd_install(args, nd):
    require_stopped()
    state = State(nd / "state.json")
    prefs = state.prefs()
    prefs[FLAG_ENABLED] = True
    if args.debug_menu:
        prefs[FLAG_DEBUG] = True
    disabled = prefs.get("disabledExtensions")
    if isinstance(disabled, list) and EXT_NAME in disabled:
        prefs["disabledExtensions"] = [n for n in disabled if n != EXT_NAME]
    backup = state.save(nd / "nfh-backups")
    if backup:
        print(f"Backed up state.json: {backup}")
    else:
        print("state.json needs no changes.")
    dest = install_extension(nd / "extensions", args.dev_link)
    print(f"Installed the extension ({'directory junction' if args.dev_link else 'copy'}): {dest}")
    if args.debug_menu:
        print("\nNext steps for a first install:\n"
              "1. Open Notion and press Alt to show the menu bar\n"
              "2. Debug menu -> tick \"Extensions Enabled\"\n"
              "3. Fully quit and restart Notion")
    elif not (nd / SECURE_STATE).exists():
        print("\nNotion will not load the extension while Debug -> Extensions Enabled is off (state.blob not found).\n" + TURN_ON_HINT)
    else:
        print("\nTakes effect when Notion starts.")
    print("Settings: Alt -> View -> Extensions -> Notion Font Helper")
    return 0


def cmd_uninstall(args, nd):
    require_stopped()
    state = State(nd / "state.json")
    ext_root = nd / "extensions"
    ours = ext_root / EXT_DIRNAME
    if os.path.lexists(ours):
        remove_path(ours)
        print(f"Removed: {ours}")
    else:
        print("No installed extension found.")
    if not ext_root.is_dir() or not any(ext_root.iterdir()):
        state.get_prefs().pop(FLAG_ENABLED, None)
        if state.changed:
            print(f"The extensions directory is now empty; cleared {FLAG_ENABLED}.")
    backup = state.save(nd / "nfh-backups")
    if backup:
        print(f"Backed up state.json: {backup}")
    return 0


def cmd_debug_menu(args, nd):
    require_stopped()
    state = State(nd / "state.json")
    if args.mode == "on":
        state.prefs()[FLAG_DEBUG] = True
    else:
        state.get_prefs().pop(FLAG_DEBUG, None)
    backup = state.save(nd / "nfh-backups")
    print(f"Backed up state.json: {backup}" if backup else "state.json needs no changes.")
    print(f"Debug menu turned {'on' if args.mode == 'on' else 'off'}.")
    return 0


def build_parser():
    p = argparse.ArgumentParser(prog="nfh.py", description="Installer for Notion Font Helper")
    p.add_argument("--notion-dir", help="Notion data directory (default %%APPDATA%%\\Notion)")
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("status", help="show status").set_defaults(fn=cmd_status)
    ins = sub.add_parser("install", help="install or update the extension")
    ins.add_argument("--dev-link", action="store_true", help="link to the repo's extension/ with a directory junction (for development)")
    ins.add_argument("--debug-menu", action="store_true", help="also turn on Notion's Debug menu")
    ins.set_defaults(fn=cmd_install)
    sub.add_parser("uninstall", help="uninstall the extension").set_defaults(fn=cmd_uninstall)
    dm = sub.add_parser("debug-menu", help="turn the Debug menu on or off")
    dm.add_argument("mode", choices=["on", "off"])
    dm.set_defaults(fn=cmd_debug_menu)
    return p


def main(argv=None):
    for s in (sys.stdout, sys.stderr):
        if hasattr(s, "reconfigure") and not s.isatty():
            s.reconfigure(encoding="utf-8")
    args = build_parser().parse_args(argv)
    try:
        return args.fn(args, resolve_notion_dir(args.notion_dir))
    except NfhError as e:
        print(f"Error: {e}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
