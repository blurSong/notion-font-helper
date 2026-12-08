"""Drive the open settings window over CDP (the user must have opened it from Notion's View > Extensions).

  .venv\\Scripts\\python.exe tools\\dev\\check_settings.py [--shots DIR]

Runs with the master switch off so the user's pages are not restyled; original settings are restored.
"""
import argparse
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import cdp  # noqa: E402

results = []


def check(name, ok, detail=""):
    results.append((name, bool(ok), detail))
    print(("PASS " if ok else "FAIL ") + name + (f"  [{detail}]" if detail and not ok else ""))


def settings_page(port):
    t = [t for t in cdp.list_targets(port) if t["type"] == "page" and "settings/settings.html" in t["url"]]
    if not t:
        raise SystemExit("settings window not open")
    return cdp.CDP(t[0]["webSocketDebuggerUrl"])


def storage_get(c, key):
    return c.eval(f"chrome.storage.local.get({json.dumps(key)}).then(r => r[{json.dumps(key)}])")


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--port", type=int, default=cdp.PORT)
    p.add_argument("--shots", default="test-artifacts/live")
    a = p.parse_args()
    shots = Path(a.shots)
    shots.mkdir(parents=True, exist_ok=True)
    c = settings_page(a.port)
    original = storage_get(c, "settings")
    c.eval("chrome.storage.local.set({settings: {schemaVersion: 1, enabled: false, slots: {}}})")
    c.call("Page.reload")
    time.sleep(1.5)
    sleep = time.sleep
    try:
        m = c.eval("[document.documentElement.scrollWidth, document.documentElement.clientWidth, innerWidth, innerHeight]")
        check("no horizontal scroll", m[0] <= m[1], m)
        check("master switch reflects storage (off)", c.eval("!document.getElementById('enabled').checked"))

        c.click_selector("#default-latin")
        c.type_text("wen")
        sleep(0.2)
        items = c.eval("[...document.querySelectorAll('#default-latin ~ .list li, #default-latin + .list li')].map(l => [l.textContent, l.style.fontFamily])")
        check("typing 'wen' lists LXGW WenKai", any("LXGW WenKai" == i[0] for i in items), items[:5])
        check("suggestions rendered in own font", all(i[0] in i[1] for i in items) and items, items[:2])
        c.screenshot(str(shots / "settings-combobox.png"))

        c.key("ArrowDown", "ArrowDown", 40)
        check("ArrowDown highlights first", c.eval("document.querySelector('.list:not([hidden]) li.active') !== null"))
        c.key("Enter", "Enter", 13)
        sleep(0.2)
        v = c.eval("document.getElementById('default-latin').value")
        check("Enter selects", v and "wen" in v.lower(), v)
        check("list closed after select", c.eval("![...document.querySelectorAll('.list')].some(l => !l.hidden)"))
        pv = c.eval("document.querySelector('.card .preview').style.fontFamily")
        check("preview font updated", v and v in pv, pv)

        c.eval("document.getElementById('default-latin').select()")
        c.type_text("lxgw")
        sleep(0.2)
        c.key("Escape", "Escape", 27)
        check("Esc closes list", c.eval("![...document.querySelectorAll('.list')].some(l => !l.hidden)"))

        c.eval("document.getElementById('default-latin').select()")
        c.type_text("jetbrains")
        sleep(0.2)
        pt = c.eval("(() => { const l = document.querySelector('.list:not([hidden]) li'); const r = l.getBoundingClientRect(); return [r.left + 10, r.top + 5, l.textContent]; })()")
        c.mouse(pt[0], pt[1])
        sleep(0.2)
        check("mouse selection", c.eval("document.getElementById('default-latin').value") == pt[2], pt)

        c.eval("document.getElementById('serif-cjk').focus()")
        c.type_text("Totally Fake Font 123")
        sleep(0.2)
        w = c.eval("document.querySelector('#serif-cjk').closest('.field').querySelector('.warn').textContent")
        check("missing-font warning", w == "本机字体列表中没有找到该字体", w)
        c.key("Escape", "Escape", 27)
        sleep(0.5)
        saved = c.eval("document.getElementById('saved').textContent + '|' + document.getElementById('saved').classList.contains('show')")
        check("「已保存」 shown", saved.startswith("已保存"), saved)
        st = storage_get(c, "settings")
        check("saved to storage", st["slots"]["serif"]["cjk"] == "Totally Fake Font 123" and st["slots"]["default"]["latin"], st)

        c.screenshot(str(shots / "settings-filled.png"))
        c.click_selector(".card:nth-child(2) .card-foot button")
        sleep(0.6)
        st = storage_get(c, "settings")
        check("恢复 Notion 默认 clears slot", st["slots"]["serif"] == {"latin": "", "cjk": "", "size": None} and c.eval("document.getElementById('serif-cjk').value") == "", st)

        c.click_selector("#enabled")
        sleep(0.6)
        st = storage_get(c, "settings")
        check("master switch on", st["enabled"] is True and c.eval("!document.querySelector('.card').classList.contains('off')"))
        c.click_selector("#enabled")
        sleep(0.6)
        check("master switch off", storage_get(c, "settings")["enabled"] is False)

        c.click_selector("#export")
        j = c.eval("document.getElementById('io').value")
        check("export is normalized JSON", json.loads(j)["slots"]["default"]["latin"] != "" and json.loads(j)["schemaVersion"] == 1, j[:80])
        c.click_selector("#copy")
        sleep(0.3)
        msg = c.eval("document.getElementById('io-msg').textContent")
        check("copy gives feedback (clipboard or fallback)", "复制" in msg, msg)
        imp = {"enabled": False, "slots": {"mono": {"latin": "Imported Font", "cjk": " X\u0000 "}}, "junk": 1}
        c.eval("document.getElementById('io').value = " + json.dumps(json.dumps(imp)))
        c.click_selector("#import")
        sleep(0.6)
        st = storage_get(c, "settings")
        check("valid import normalized + saved", st["slots"]["mono"] == {"latin": "Imported Font", "cjk": "X", "size": None} and "junk" not in st and st["slots"]["default"]["latin"] == "", st)
        check("import reflected in fields", c.eval("document.getElementById('mono-latin').value") == "Imported Font")
        c.eval("document.getElementById('io').value = '{bad json'")
        c.click_selector("#import")
        err = c.eval("[document.getElementById('io-msg').textContent, document.getElementById('io-msg').classList.contains('err')]")
        check("invalid JSON error", "无效" in err[0] and err[1], err)
        check("invalid import did not change storage", storage_get(c, "settings")["slots"]["mono"]["latin"] == "Imported Font")

        ext = {"schemaVersion": 1, "enabled": False, "slots": {"code": {"latin": "External Change", "cjk": ""}}}
        c.eval("chrome.storage.local.set({settings: %s})" % json.dumps(ext))
        sleep(0.5)
        check("external storage change reflected", c.eval("document.getElementById('code-latin').value") == "External Change")

        before = storage_get(c, "fontCatalog")["updatedAt"]
        c.click_selector("#rescan")
        sleep(0.3)
        req = storage_get(c, "catalogRequestAt")
        check("rescan sets catalogRequestAt", req and req > before, [req, before])
        for _ in range(20):
            sleep(0.5)
            cat = storage_get(c, "fontCatalog")
            if cat["updatedAt"] > before:
                break
        check("catalog updatedAt advances (content script refreshes)", cat["updatedAt"] > before, [cat["updatedAt"], before])
        c.screenshot(str(shots / "settings-after.png"))
    finally:
        if original:
            c.eval("chrome.storage.local.set({settings: %s})" % json.dumps(original))
        else:
            c.eval("chrome.storage.local.remove('settings')")
    failed = [r for r in results if not r[1]]
    print(f"\n{len(results) - len(failed)}/{len(results)} passed")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
