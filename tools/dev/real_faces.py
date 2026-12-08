r"""Build FontData-like faces {family: [[fullName, postscriptName, style], ...]} from the installed font files (registry list, HKLM + HKCU).

Mirrors what queryLocalFonts() returns: nameID 4 = fullName, 6 = postscriptName, 17 (fallback 2) = style, family = nameID 16 (fallback 1).
Needs fontTools (.venv).
"""
import os
import sys
import winreg

from fontTools.ttLib import TTCollection, TTFont

KEYS = ((winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\Windows NT\CurrentVersion\Fonts"),
        (winreg.HKEY_CURRENT_USER, r"SOFTWARE\Microsoft\Windows NT\CurrentVersion\Fonts"))


def font_files():
    out = []
    for hive, path in KEYS:
        try:
            k = winreg.OpenKey(hive, path)
        except OSError:
            continue
        i = 0
        while True:
            try:
                n, v, _ = winreg.EnumValue(k, i)
            except OSError:
                break
            i += 1
            if isinstance(v, str):
                out.append((n, v if os.path.isabs(v) else os.path.join(r"C:\Windows\Fonts", v)))
    return out


def faces_for(families):
    want = {f.lower() for f in families}
    faces = {}
    for _, path in font_files():
        try:
            fonts = TTCollection(path).fonts if path.lower().endswith(".ttc") else [TTFont(path, fontNumber=0, lazy=True)]
        except Exception:
            continue
        for f in fonts:
            nm = f["name"]

            def g(i):
                n = nm.getName(i, 3, 1, 0x409) or nm.getName(i, 1, 0, 0)
                return str(n) if n else ""

            fam = g(16) or g(1)
            if fam.lower() not in want:
                continue
            row = [g(4), g(6), g(17) or g(2)]
            if row not in faces.setdefault(fam, []):
                faces[fam].append(row)
    return faces


if __name__ == "__main__":
    import json
    print(json.dumps(faces_for(sys.argv[1:] or ["Geist", "Geist Mono", "HarmonyOS Sans SC", "Source Han Serif SC", "Source Code Pro"]), ensure_ascii=False, indent=1))
