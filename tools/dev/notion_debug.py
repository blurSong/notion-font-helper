"""Start/stop Notion with a debug port for live testing. Never kills processes, never sends OS input.

  notion_debug.py launch [--foreground]
  notion_debug.py close
  notion_debug.py status
"""
import argparse
import ctypes
import ctypes.wintypes as wt
import os
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import cdp  # noqa: E402

EXE = Path(os.environ.get("LOCALAPPDATA", "")) / "Programs" / "Notion" / "Notion.exe"
u32, k32 = ctypes.windll.user32, ctypes.windll.kernel32
HWND_BOTTOM = 1
SWP_NOSIZE_NOMOVE_NOACTIVATE = 0x1 | 0x2 | 0x10


def notion_running():
    out = subprocess.run(["tasklist", "/FI", "IMAGENAME eq Notion.exe", "/FO", "CSV", "/NH"],
                         capture_output=True, text=True, errors="replace").stdout
    return "notion.exe" in out.lower()


def port_up(port):
    try:
        cdp.http_json(port, "/json/version")
        return True
    except Exception:
        return False


def exe_of(pid):
    h = k32.OpenProcess(0x1000, False, pid)  # PROCESS_QUERY_LIMITED_INFORMATION
    if not h:
        return ""
    buf = ctypes.create_unicode_buffer(1024)
    n = wt.DWORD(1024)
    k32.QueryFullProcessImageNameW(h, 0, buf, ctypes.byref(n))
    k32.CloseHandle(h)
    return buf.value


def notion_windows():
    out = []

    @ctypes.WINFUNCTYPE(wt.BOOL, wt.HWND, wt.LPARAM)
    def cb(hwnd, _):
        if u32.IsWindowVisible(hwnd):
            pid = wt.DWORD()
            u32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
            if exe_of(pid.value).lower().endswith("\\notion.exe"):
                t = ctypes.create_unicode_buffer(512)
                u32.GetWindowTextW(hwnd, t, 512)
                if t.value:
                    out.append(hwnd)
        return True

    u32.EnumWindows(cb, 0)
    return out


def send_to_bottom(hwnd):
    u32.SetWindowPos(hwnd, HWND_BOTTOM, 0, 0, 0, 0, SWP_NOSIZE_NOMOVE_NOACTIVATE)


def cmd_launch(a):
    if notion_running():
        if port_up(a.port):
            print(f"Notion is already running with the debug port {a.port}.")
            return 0
        print("Notion is running without a debug port; ask the user to quit it fully (this tool never kills processes).", file=sys.stderr)
        return 1
    if not EXE.exists():
        print(f"Not found: {EXE}", file=sys.stderr)
        return 1
    prev = u32.GetForegroundWindow()
    flags = [f"--remote-debugging-port={a.port}"]
    if a.keep_visible:
        flags += ["--disable-features=CalculateNativeWinOcclusion", "--disable-renderer-backgrounding",
                  "--disable-background-timer-throttling"]
    subprocess.Popen([str(EXE), *flags], close_fds=True,
                     creationflags=0x00000008 | 0x00000200)  # DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP
    end = time.time() + 90
    seen = set()
    up = False
    while time.time() < end and not (up and seen):
        up = up or port_up(a.port)
        if not a.foreground:
            for h in notion_windows():
                if h not in seen:
                    send_to_bottom(h)
                    seen.add(h)
        elif up:
            break
        time.sleep(0.2)
    if not up:
        print("The debug port did not come up in time.", file=sys.stderr)
        return 1
    if not a.foreground:
        for _ in range(5):  # newly shown windows may appear a little later
            time.sleep(0.4)
            for h in notion_windows():
                if h not in seen:
                    send_to_bottom(h)
                    seen.add(h)
        if prev:
            u32.SetForegroundWindow(prev)
    print(f"Notion started with debug port {a.port}.")
    return 0


def cmd_bottom(a):
    hs = notion_windows()
    for h in hs:
        send_to_bottom(h)
    print(f"Sent {len(hs)} Notion window(s) to the bottom (not activated).")
    return 0


def cmd_close(a):
    if not notion_running():
        print("Notion is not running.")
        return 0
    if port_up(a.port):
        cdp.browser_close(a.port)
    else:
        print("No debug port, so it cannot be closed safely; ask the user to quit from the tray.", file=sys.stderr)
        return 1
    end = time.time() + 60
    while time.time() < end:
        if not notion_running():
            print("Notion closed.")
            return 0
        time.sleep(0.5)
    print("Notion processes are still running (not force-killed).", file=sys.stderr)
    return 1


def cmd_status(a):
    print(f"Notion running: {'yes' if notion_running() else 'no'}")
    up = port_up(a.port)
    print(f"Debug port {a.port}: {'open' if up else 'closed'}")
    if up:
        for t in cdp.list_targets(a.port):
            print(f"  {t['type']}\t{t['url'][:90]}")
    return 0


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--port", type=int, default=cdp.PORT)
    sub = p.add_subparsers(dest="cmd", required=True)
    l = sub.add_parser("launch")
    l.add_argument("--foreground", action="store_true")
    l.set_defaults(fn=cmd_launch)
    l.add_argument("--keep-visible", action="store_true", help="disable occlusion/background throttling")
    sub.add_parser("close").set_defaults(fn=cmd_close)
    sub.add_parser("bottom").set_defaults(fn=cmd_bottom)
    sub.add_parser("status").set_defaults(fn=cmd_status)
    a = p.parse_args()
    return a.fn(a)


if __name__ == "__main__":
    sys.exit(main())
