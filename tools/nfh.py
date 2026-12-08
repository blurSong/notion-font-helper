"""Notion Font Helper 安装工具（仅标准库）。"""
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
        raise NfhError("Notion 正在运行。请先从任务栏托盘图标完全退出 Notion.")


def resolve_notion_dir(arg):
    if arg:
        p = Path(arg)
        if not p.is_dir():
            raise NfhError(f"找不到 Notion 目录：{p}")
        return p
    appdata = os.environ.get("APPDATA")
    if appdata and (Path(appdata) / "Notion").is_dir():
        return Path(appdata) / "Notion"
    local = os.environ.get("LOCALAPPDATA", "")
    for m in glob.glob(os.path.join(local, "Packages", "*Notion*", "LocalCache", "Roaming", "Notion")):
        print(f"提示：使用 MSIX 版 Notion 目录：{m}")
        return Path(m)
    raise NfhError("找不到 Notion 数据目录（%APPDATA%\\Notion），请用 --notion-dir 指定。")


class State:
    def __init__(self, path):
        self.path = Path(path)
        try:
            raw = self.path.read_bytes().decode("utf-8-sig")
            self.data = json.loads(raw)
        except FileNotFoundError:
            raise NfhError(f"找不到 state.json：{self.path}")
        except (ValueError, OSError) as e:
            raise NfhError(f"无法解析 state.json：{e}")
        if not isinstance(self.data, dict):
            raise NfhError("state.json 格式不正确。")
        self.trailing_newline = raw.endswith("\n")
        self._before = json.dumps(self.data, sort_keys=True)

    def prefs(self):
        app = self.data.setdefault("appState", {})
        if not isinstance(app, dict):
            raise NfhError("state.json 中的 appState 格式不正确。")
        prefs = app.setdefault("preferences", {})
        if not isinstance(prefs, dict):
            raise NfhError("state.json 中的 preferences 格式不正确。")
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
        raise NfhError(f"创建目录联接失败：{(r.stdout + r.stderr).strip()}")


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
    print(f"Notion 运行中：{'是' if notion_running() else '否'}")
    print(f"Notion 目录：{nd}")
    print(f"{FLAG_ENABLED}：{prefs.get(FLAG_ENABLED, '未设置')}")
    print(f"{FLAG_DEBUG}：{prefs.get(FLAG_DEBUG, '未设置')}")
    disabled = prefs.get("disabledExtensions")
    print(f"在 disabledExtensions 中：{'是' if isinstance(disabled, list) and EXT_NAME in disabled else '否'}")
    repo_v = ext_version(REPO_EXT)
    if not os.path.lexists(ext):
        print(f"扩展：未安装（仓库版本 {repo_v}）")
        return 0
    kind = "目录联接（开发模式）" if is_junction(ext) else "复制"
    v = ext_version(ext)
    note = "一致" if v == repo_v else "与仓库版本不同，请重新运行 install"
    print(f"扩展：{ext}（{kind}），已安装版本 {v}，仓库版本 {repo_v}，{note}")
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
        print(f"已备份 state.json：{backup}")
    else:
        print("state.json 无需修改。")
    dest = install_extension(nd / "extensions", args.dev_link)
    print(f"已安装扩展（{'目录联接' if args.dev_link else '复制'}）：{dest}")
    if args.debug_menu:
        print("\n首次安装的后续步骤：\n"
              "1. 打开 Notion，按 Alt 键调出菜单栏\n"
              "2. 菜单 Debug → 勾选「Extensions Enabled」\n"
              "3. 完全退出并重新启动 Notion")
    else:
        print("\n启动 Notion 后生效。")
    print("设置入口：Alt → 视图 → Extensions → Notion Font Helper")
    return 0


def cmd_uninstall(args, nd):
    require_stopped()
    state = State(nd / "state.json")
    ext_root = nd / "extensions"
    ours = ext_root / EXT_DIRNAME
    if os.path.lexists(ours):
        remove_path(ours)
        print(f"已移除：{ours}")
    else:
        print("未找到已安装的扩展。")
    if not ext_root.is_dir() or not any(ext_root.iterdir()):
        state.get_prefs().pop(FLAG_ENABLED, None)
        if state.changed:
            print(f"extensions 目录已空，已清除 {FLAG_ENABLED}。")
    backup = state.save(nd / "nfh-backups")
    if backup:
        print(f"已备份 state.json：{backup}")
    return 0


def cmd_debug_menu(args, nd):
    require_stopped()
    state = State(nd / "state.json")
    if args.mode == "on":
        state.prefs()[FLAG_DEBUG] = True
    else:
        state.get_prefs().pop(FLAG_DEBUG, None)
    backup = state.save(nd / "nfh-backups")
    print(f"已备份 state.json：{backup}" if backup else "state.json 无需修改。")
    print(f"Debug 菜单已{'开启' if args.mode == 'on' else '关闭'}。")
    return 0


def build_parser():
    p = argparse.ArgumentParser(prog="nfh.py", description="Notion Font Helper 安装工具")
    p.add_argument("--notion-dir", help="Notion 数据目录（默认 %%APPDATA%%\\Notion）")
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("status", help="查看状态").set_defaults(fn=cmd_status)
    ins = sub.add_parser("install", help="安装或更新扩展")
    ins.add_argument("--dev-link", action="store_true", help="用目录联接指向仓库的 extension/（开发用）")
    ins.add_argument("--debug-menu", action="store_true", help="同时开启 Notion 的 Debug 菜单")
    ins.set_defaults(fn=cmd_install)
    sub.add_parser("uninstall", help="卸载扩展").set_defaults(fn=cmd_uninstall)
    dm = sub.add_parser("debug-menu", help="开启或关闭 Debug 菜单")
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
        print(f"错误：{e}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
