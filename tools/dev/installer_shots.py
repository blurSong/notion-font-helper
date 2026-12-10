"""Screenshots of the real installer wizard (test mode, nothing is installed machine-wide).

  .venv\\Scripts\\python.exe tools\\dev\\installer_shots.py [--exe dist\\NotionFontHelper-Setup-<v>.exe]

Drives the wizard with window messages only (BM_CLICK on its buttons), captures it with PrintWindow and kills its own
setup processes by PID at the finished page (Finish is never pressed, so Notion is never launched).
"""
import argparse
import csv
import ctypes
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import winreg
from ctypes import wintypes as wt
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(Path(__file__).resolve().parent))
import build_installer  # noqa: E402

APP_ID = "{B1A4A6F5-3C8D-4EAB-93E7-EA43DAC63E1C}"
BM_CLICK = 0x00F5
PW_RENDERFULLCONTENT = 2
user32 = ctypes.windll.user32
gdi32 = ctypes.windll.gdi32
user32.SetProcessDPIAware()
ENUMPROC = ctypes.WINFUNCTYPE(wt.BOOL, wt.HWND, wt.LPARAM)

ADVANCE = ("next", "install", "下一步", "安装")
FINISH = ("finish", "完成")


def machine_guard():
    key = False
    try:
        winreg.CloseKey(winreg.OpenKey(winreg.HKEY_CURRENT_USER, rf"Software\Microsoft\Windows\CurrentVersion\Uninstall\{APP_ID}_is1"))
        key = True
    except OSError:
        pass
    return (Path(os.environ["LOCALAPPDATA"], "Programs", "Notion Font Helper").exists(), key)


def pids_of(image):
    out = subprocess.run(["tasklist", "/FI", f"IMAGENAME eq {image}", "/FO", "CSV", "/NH"], capture_output=True, text=True).stdout
    return {int(r[1]) for r in csv.reader(io.StringIO(out)) if len(r) > 1 and r[0].lower() == image.lower()}


def image_path(pid):
    k = ctypes.windll.kernel32
    h = k.OpenProcess(0x1000, False, pid)
    if not h:
        return ""
    buf = ctypes.create_unicode_buffer(1040)
    n = wt.DWORD(1040)
    k.QueryFullProcessImageNameW(h, 0, buf, ctypes.byref(n))
    k.CloseHandle(h)
    return buf.value


def wizard_windows(image):
    """Setup re-runs itself from %TEMP%\\is-*.tmp, so the wizard belongs to a process whose image is a .tmp copy of our exe."""
    found = []

    def cb(hwnd, _):
        if user32.IsWindowVisible(hwnd) and "Notion Font Helper" in text_of(hwnd):
            pid = wt.DWORD()
            user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
            path = image_path(pid.value)
            if Path(path).name.lower() == image[:-4].lower() + ".tmp":
                found.append((hwnd, pid.value, path))
        return True

    user32.EnumWindows(ENUMPROC(cb), 0)
    return found


def text_of(hwnd):
    n = user32.GetWindowTextLengthW(hwnd)
    buf = ctypes.create_unicode_buffer(n + 1)
    user32.GetWindowTextW(hwnd, buf, n + 1)
    return buf.value


def class_of(hwnd):
    buf = ctypes.create_unicode_buffer(256)
    user32.GetClassNameW(hwnd, buf, 256)
    return buf.value


def buttons(hwnd):
    found = []

    def cb(child, _):
        if class_of(child) == "TNewButton" and user32.IsWindowVisible(child):
            found.append((child, text_of(child).replace("&", "").strip(), bool(user32.IsWindowEnabled(child))))
        return True

    user32.EnumChildWindows(hwnd, ENUMPROC(cb), 0)
    return found


def capture(hwnd, path):
    r = wt.RECT()
    user32.GetWindowRect(hwnd, ctypes.byref(r))
    w, h = r.right - r.left, r.bottom - r.top
    hdc = user32.GetWindowDC(hwnd)
    mem = gdi32.CreateCompatibleDC(hdc)
    bmp = gdi32.CreateCompatibleBitmap(hdc, w, h)
    gdi32.SelectObject(mem, bmp)
    user32.PrintWindow(hwnd, mem, PW_RENDERFULLCONTENT)

    class BMI(ctypes.Structure):
        _fields_ = [("biSize", wt.DWORD), ("biWidth", wt.LONG), ("biHeight", wt.LONG), ("biPlanes", wt.WORD), ("biBitCount", wt.WORD),
                    ("biCompression", wt.DWORD), ("biSizeImage", wt.DWORD), ("x", wt.LONG), ("y", wt.LONG), ("a", wt.DWORD), ("b", wt.DWORD)]

    bmi = BMI(ctypes.sizeof(BMI), w, -h, 1, 32, 0, 0, 0, 0, 0, 0)
    buf = ctypes.create_string_buffer(w * h * 4)
    gdi32.GetDIBits(mem, bmp, 0, h, buf, ctypes.byref(bmi), 0)
    gdi32.DeleteObject(bmp)
    gdi32.DeleteDC(mem)
    user32.ReleaseDC(hwnd, hdc)
    Image.frombuffer("RGBA", (w, h), buf, "raw", "BGRA", 0, 1).convert("RGB").save(path)


def wait_for(cond, timeout, what):
    end = time.time() + timeout
    while time.time() < end:
        v = cond()
        if v:
            return v
        time.sleep(0.4)
    raise SystemExit(f"timeout waiting for {what}")


class Run:
    def __init__(self, exe_src, work, lang, debug, blob):
        self.work = work
        self.image = f"nfh-shot-{work.name}.exe"
        self.exe = work / self.image
        shutil.copy2(exe_src, self.exe)
        self.nd = work / "Notion"
        self.nd.mkdir()
        (self.nd / "state.json").write_text('{"appState": {"preferences": {}}}', encoding="utf-8")
        if blob:
            (self.nd / "state.blob").write_bytes(b"v10" + bytes(78))
        self.extra_pids = set()
        self.tmp_dir = None
        self.proc = subprocess.Popen([str(self.exe), f"/LANG={lang}", f"/NFHTEST={self.nd}", "/NFHSHOWLAUNCH=1", f"/DIR={work / 'app'}", f"/LOG={work / 'setup.log'}"] + ([f"/DEBUGMENU={debug}"] if debug else []))

    def window(self):
        def find():
            for h, pid, path in wizard_windows(self.image):
                if buttons(h):
                    self.extra_pids.add(pid)
                    self.tmp_dir = Path(path).parent
                    return h
        return wait_for(find, 30, "the wizard window")

    def click(self, hwnd, words):
        def find():
            for b, text, enabled in buttons(hwnd):
                if enabled and text.lower().startswith(words):
                    return b
        user32.SendMessageW(wait_for(find, 30, f"button {words}"), BM_CLICK, 0, 0)

    def finish_visible(self, hwnd):
        return any(t.lower().startswith(FINISH) for _, t, _ in buttons(hwnd))

    def alive(self):
        return {p for p in pids_of(self.image) | pids_of(self.image[:-4] + ".tmp") | self.extra_pids if image_path(p)}

    def kill(self):
        for pid in sorted(self.alive()):
            subprocess.run(["taskkill", "/PID", str(pid), "/F"], capture_output=True)
        try:
            self.proc.kill()
        except OSError:
            pass
        wait_for(lambda: not self.alive(), 15, "setup processes to exit")
        if self.tmp_dir and self.tmp_dir.name.lower().startswith("is-"):
            shutil.rmtree(self.tmp_dir, ignore_errors=True)


def shoot(exe_src, out, name, lang, debug, blob, stop_at):
    work = Path(tempfile.mkdtemp(prefix="nfh-shot-"))
    run = Run(exe_src, work, lang, debug, blob)
    try:
        hwnd = run.window()
        time.sleep(1.5)
        if stop_at == "option":
            capture(hwnd, out / f"{name}.png")
            return
        run.click(hwnd, ADVANCE)
        time.sleep(1.0)
        run.click(hwnd, ADVANCE)
        wait_for(lambda: run.finish_visible(hwnd), 60, "the finished page")
        time.sleep(1.0)
        capture(hwnd, out / f"{name}.png")
    finally:
        run.kill()
        shutil.rmtree(work, ignore_errors=True)


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--exe")
    a = p.parse_args()
    exe = Path(a.exe) if a.exe else ROOT / "dist" / f"NotionFontHelper-Setup-{build_installer.manifest_version()}.exe"
    if not exe.is_file():
        exe = build_installer.build(ROOT / "dist", quiet=True)
    out = ROOT / "test-artifacts" / "installer" / time.strftime("%Y%m%d-%H%M%S")
    out.mkdir(parents=True)
    before = machine_guard()
    shots = [("option-zh", "chinesesimplified", "on", False, "option"), ("option-en", "english", "on", False, "option")]
    for blob in (False, True):
        for debug in ("on", "off"):
            shots.append((f"finished-zh-{'blobpresent' if blob else 'blobmissing'}-{debug}", "chinesesimplified", debug, blob, "finished"))
    shots.append(("finished-en-blobmissing-on", "english", "on", False, "finished"))
    shots.append(("finished-en-blobpresent-off", "english", "off", True, "finished"))
    for name, lang, debug, blob, stop in shots:
        shoot(exe, out, name, lang, debug, blob, stop)
        print("saved", out / f"{name}.png")
    after = machine_guard()
    leftovers = subprocess.run(["tasklist"], capture_output=True, text=True).stdout
    print("machine guard before/after:", before, after, "OK" if before == after else "CHANGED")
    print("no leftover setup processes" if "nfh-shot" not in leftovers else "LEFTOVER: " + leftovers)
    return 0 if before == after else 1


if __name__ == "__main__":
    sys.exit(main())
