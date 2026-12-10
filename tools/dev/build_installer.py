"""Build the Windows installer with Inno Setup.

  py -3 tools\\dev\\build_installer.py [--out dist] [--check-tag vX.Y.Z]

ISCC is taken from the ISCC environment variable, then .tools\\innosetup\\ISCC.exe (see get_innosetup.py), then PATH.
"""
import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "installer" / "notion-font-helper.iss"


def find_iscc():
    env = os.environ.get("ISCC")
    if env and Path(env).is_file():
        return Path(env)
    local = ROOT / ".tools" / "innosetup" / "ISCC.exe"
    if local.is_file():
        return local
    found = shutil.which("ISCC")
    return Path(found) if found else None


def manifest_version():
    return json.loads((ROOT / "extension" / "manifest.json").read_text(encoding="utf-8"))["version"]


def build(out_dir, quiet=False, defines=(), base=None):
    iscc = find_iscc()
    if not iscc:
        raise SystemExit("ISCC.exe not found: set ISCC, or run tools\\dev\\get_innosetup.py .tools\\innosetup")
    version = manifest_version()
    out_dir = Path(out_dir).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    cmd = [str(iscc), f"/DAppVersion={version}", f"/O{out_dir}"] + [f"/D{d}" for d in defines] + ([f"/F{base}"] if base else []) + [str(SCRIPT)]
    r = subprocess.run(cmd, capture_output=quiet, text=True)
    if r.returncode != 0:
        raise SystemExit(f"ISCC failed ({r.returncode})" + chr(10) + (r.stdout or "") + (r.stderr or ""))
    exe = out_dir / f"{base or 'NotionFontHelper-Setup-' + version}.exe"
    if not exe.is_file():
        raise SystemExit(f"expected {exe} was not produced")
    if not base:
        digest = hashlib.sha256(exe.read_bytes()).hexdigest()
        (out_dir / f"{exe.name}.sha256").write_text(f"{digest} *{exe.name}\n", encoding="utf-8")
    return exe


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--out", default="dist")
    p.add_argument("--check-tag", metavar="vX.Y.Z", help="fail unless this equals v<manifest version>")
    a = p.parse_args()
    if a.check_tag and a.check_tag != "v" + manifest_version():
        print(f"tag {a.check_tag} does not match extension/manifest.json version {manifest_version()}", file=sys.stderr)
        return 1
    exe = build(a.out)
    print(f"{exe} ({exe.stat().st_size} bytes)")
    print((exe.parent / f"{exe.name}.sha256").read_text(encoding="utf-8").strip())
    return 0


if __name__ == "__main__":
    sys.exit(main())
