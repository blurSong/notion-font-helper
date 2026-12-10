"""Install a pinned portable Inno Setup into a folder (used locally and in CI).

  py -3 tools\\dev\\get_innosetup.py .tools\\innosetup
"""
import hashlib
import subprocess
import sys
import tempfile
import urllib.request
from pathlib import Path

VERSION = "7.1.1"
URL = f"https://github.com/jrsoftware/issrc/releases/download/is-7_1_1/innosetup-{VERSION}-x64.exe"
SHA256 = "8a5a6711c3766a6e5fb74f280ba0e3551e719ce94538d901fdbd1f8f9920b3f0"


def main(argv):
    local = None
    if len(argv) == 4 and argv[2] == "--installer":
        local = Path(argv[3])
        argv = argv[:2]
    if len(argv) != 2:
        print("usage: get_innosetup.py <dest> [--installer <path>]", file=sys.stderr)
        return 2
    dest = Path(argv[1]).resolve()
    iscc = dest / "ISCC.exe"
    if iscc.exists():
        print(f"already installed: {iscc}")
        return 0
    with tempfile.TemporaryDirectory() as tmp:
        exe = local or Path(tmp) / f"innosetup-{VERSION}-x64.exe"
        if not local:
            with urllib.request.urlopen(URL, timeout=120) as r, open(exe, "wb") as f:
                while True:
                    chunk = r.read(1 << 20)
                    if not chunk:
                        break
                    f.write(chunk)
        digest = hashlib.sha256(exe.read_bytes()).hexdigest()
        if digest != SHA256:
            print(f"SHA256 mismatch: got {digest}, expected {SHA256}", file=sys.stderr)
            return 1
        dest.mkdir(parents=True, exist_ok=True)
        subprocess.run([str(exe), "/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART", "/CURRENTUSER", "/PORTABLE=1", f"/DIR={dest}"], check=True)
    if not iscc.exists():
        print(f"installation finished but {iscc} is missing", file=sys.stderr)
        return 1
    print(f"installed Inno Setup {VERSION} into {dest}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
