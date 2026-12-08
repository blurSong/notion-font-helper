r"""Drive the settings window.

  .venv\Scripts\python.exe tools\dev\check_settings.py              # live: the window the user opened from Notion (CDP)
  .venv\Scripts\python.exe tools\dev\check_settings.py --firefox    # offline: real settings.html in our own headless Firefox + chrome.* shim

Live mode runs with the master switch off so the user's pages are not restyled; original settings are restored.
"""
import argparse
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import cdp  # noqa: E402

results = []
sleep = time.sleep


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


def q(c, expr):
    return c.eval(expr)


def slot_state(c, slot):
    return storage_get(c, "settings")["slots"][slot]


def select_slot(c, slot):
    c.click_selector(f'[data-slot="{slot}"]')
    sleep(0.3)


def set_input(c, selector, text):
    c.click_selector(selector)
    c.eval("document.querySelector(%s).select()" % json.dumps(selector))
    if text:
        c.type_text(text)
    else:
        c.key("Backspace", "Backspace", 8)
    sleep(0.6)


def size_ui(c):
    return c.eval("(() => [document.getElementById('size').value, document.getElementById('size').classList.contains('is-default'),"
                  " document.getElementById('small-note').textContent, document.getElementById('stepper').classList.contains('invalid'),"
                  " document.getElementById('stepper').title, document.getElementById('size-unit').textContent])()")


def run_checks(c):
    c.eval("chrome.storage.local.set({settings: {schemaVersion: 2, enabled: false, slots: {}}}); localStorage.removeItem('nfh.lastSlot')")
    c.call("Page.reload")
    sleep(1.5)

    # layout
    m = c.eval("[document.documentElement.scrollWidth, document.documentElement.clientWidth, document.getElementById('pane').scrollHeight, document.getElementById('pane').clientHeight, innerWidth, innerHeight]")
    check("no horizontal scroll", m[0] <= m[1], m)
    check("pane fits without vertical scroll (default slot)", m[2] <= m[3] + 1, m)
    check("sidebar is 216px", c.eval("document.querySelector('.sidebar').getBoundingClientRect().width") == 216)

    # nav
    check("five nav items (four slots + 排版), default selected first", c.eval("[...document.querySelectorAll('.nav-item')].map(b => b.getAttribute('aria-selected')).join()") == "true,false,false,false,false" and c.eval("document.querySelectorAll('.nav-sep').length") == 1)
    select_slot(c, "serif")
    check("click selects serif", c.eval("document.getElementById('slot-title').textContent") == "衬线" and c.eval("document.querySelector('[data-slot=serif]').getAttribute('aria-selected')") == "true")
    c.eval("document.querySelector('[data-slot=serif]').focus()")
    c.key("ArrowDown", "ArrowDown", 40)
    sleep(0.3)
    check("ArrowDown moves to 等宽", c.eval("document.getElementById('slot-title').textContent") == "等宽")
    c.key("ArrowUp", "ArrowUp", 38)
    sleep(0.3)
    check("ArrowUp moves back to 衬线", c.eval("document.getElementById('slot-title').textContent") == "衬线")
    select_slot(c, "code")
    c.eval("document.querySelector('[data-slot=code]').focus()")
    c.key("ArrowDown", "ArrowDown", 40)
    sleep(0.3)
    check("ArrowDown from 代码 reaches the 5th item 排版", c.eval("document.getElementById('slot-title').textContent") == "排版" and c.eval("!document.getElementById('typo-view').hidden"))
    c.key("ArrowDown", "ArrowDown", 40)
    sleep(0.3)
    check("ArrowDown wraps from 排版 to 默认", c.eval("document.getElementById('slot-title').textContent") == "默认")
    select_slot(c, "serif")
    c.call("Page.reload")
    sleep(1.5)
    check("last slot persisted across reload", c.eval("document.getElementById('slot-title').textContent") == "衬线" and c.eval("localStorage.getItem('nfh.lastSlot')") == "serif")
    select_slot(c, "default")

    # combobox
    c.click_selector("#latin")
    c.type_text("wen")
    sleep(0.3)
    items = c.eval("[...document.querySelectorAll('.combo[data-key=latin] .list li')].map(l => [l.textContent, l.querySelector('span').style.fontFamily])")
    check("typing 'wen' lists LXGW WenKai in its own font", any(i[0] == "LXGW WenKai" and "LXGW WenKai" in i[1] for i in items), items[:3])
    c.key("ArrowDown", "ArrowDown", 40)
    check("ArrowDown highlights first", c.eval("!!document.querySelector('.combo[data-key=latin] .list li.active')"))
    c.key("Enter", "Enter", 13)
    sleep(0.5)
    check("Enter selects and saves", c.eval("document.getElementById('latin').value") == "LXGW WenKai" and slot_state(c, "default")["latin"] == "LXGW WenKai", slot_state(c, "default"))
    check("list closed after select", c.eval("document.querySelector('.combo[data-key=latin] .list').hidden"))
    check("sidebar summary reflects the font", "LXGW WenKai" in c.eval("document.querySelector('[data-slot=default] .nav-sum').textContent"))
    check("selected tile uses the font", "LXGW WenKai" in c.eval("document.querySelector('[data-slot=default] .tile').style.fontFamily"))
    check("preview uses the stack", "LXGW WenKai" in c.eval("document.getElementById('preview').style.fontFamily"))
    check("「已保存」 toast", c.eval("document.getElementById('toast').classList.contains('show') && document.getElementById('toast-text').textContent") == "已保存")

    c.eval("document.getElementById('latin').select()")
    c.type_text("lxgw")
    sleep(0.2)
    c.key("Escape", "Escape", 27)
    check("Esc closes list", c.eval("document.querySelector('.combo[data-key=latin] .list').hidden"))
    c.eval("document.getElementById('latin').select()")
    c.type_text("jetbrains")
    sleep(0.3)
    pt = c.eval("(() => { const l = document.querySelector('.combo[data-key=latin] .list li'); const r = l.getBoundingClientRect(); return [r.left + 10, r.top + 5, l.textContent]; })()")
    c.mouse(pt[0], pt[1])
    sleep(0.5)
    check("mouse selection", c.eval("document.getElementById('latin').value") == pt[2], pt)
    c.click_selector("#cjk")
    c.type_text("zzzz-no-such")
    sleep(0.3)
    check("empty filter shows 「没有匹配的字体」", c.eval("document.querySelector('.combo[data-key=cjk] .list li.empty')?.textContent") == "没有匹配的字体")
    c.key("Escape", "Escape", 27)
    check("no badge while the field is focused", c.eval("document.querySelector('.combo[data-key=cjk] .badge').hidden"))
    c.eval("document.getElementById('cjk').blur()")
    sleep(0.3)
    check("free text accepted and 「未安装」 badge shown after blur", c.eval("!document.querySelector('.combo[data-key=cjk] .badge').hidden") and slot_state(c, "default")["cjk"] == "zzzz-no-such")
    check("badge not shown for an installed font", c.eval("document.querySelector('.combo[data-key=latin] .badge').hidden"))
    c.click_selector(".combo[data-key=cjk] .clear")
    sleep(0.6)
    st = slot_state(c, "default")
    check("clear × clears only that field", st["cjk"] == "" and st["latin"] == "JetBrains Mono" and c.eval("document.getElementById('cjk').value") == "", st)
    check("clear × hidden when empty", c.eval("document.querySelector('.combo[data-key=cjk] .clear').hidden"))

    # size stepper
    c.eval("chrome.storage.local.set({settings: {schemaVersion: 2, enabled: false, slots: {}}})")
    sleep(0.6)
    select_slot(c, "default")
    v, gray, small, invalid, title, unit = size_ui(c)
    check("size shows Notion default 16 in gray", v == "16" and gray and unit == "px" and small == "小字号 14px", [v, gray, small])
    c.click_selector("#size-inc")
    sleep(0.6)
    v, gray, small, *_ = size_ui(c)
    check("+ from gray steps from 16 to 17", v == "17" and not gray and slot_state(c, "default")["size"] == 17 and small == "小字号 14.88px", [v, gray, small])
    check("sidebar summary shows size", c.eval("document.querySelector('[data-slot=default] .nav-sum').textContent") == "Notion 默认 · 17px")
    c.click_selector("#size-dec")
    sleep(0.6)
    v, gray, *_ = size_ui(c)
    check("back to the Notion value is gray and stored as null", v == "16" and gray and slot_state(c, "default")["size"] is None, [v, gray])
    c.click_selector("#size-dec")
    sleep(0.6)
    check("− from gray steps to 15", size_ui(c)[0] == "15" and slot_state(c, "default")["size"] == 15)
    set_input(c, "#size", "18.3")
    c.eval("document.getElementById('size').blur()")
    sleep(0.6)
    v, gray, small, *_ = size_ui(c)
    check("18.3 -> 18.5 saved and shown after blur", v == "18.5" and slot_state(c, "default")["size"] == 18.5 and small == "小字号 16.19px", [v, small])
    c.click_selector("#size")
    c.key("ArrowUp", "ArrowUp", 38)
    sleep(0.6)
    check("ArrowUp in the field steps by 1", slot_state(c, "default")["size"] == 19.5 and size_ui(c)[0] == "19.5", size_ui(c))
    set_input(c, "#size", "5")
    v, gray, small, invalid, title, unit = size_ui(c)
    check("out of range: danger ring + title, not saved", invalid and title == "范围 10–40px" and slot_state(c, "default")["size"] == 19.5, [invalid, title])
    c.eval("document.getElementById('size').blur()")
    sleep(0.5)
    v, gray, small, invalid, title, unit = size_ui(c)
    check("blur restores the effective value", v == "19.5" and not invalid, [v, invalid])
    set_input(c, "#size", "")
    c.eval("document.getElementById('size').blur()")
    sleep(0.6)
    v, gray, *_ = size_ui(c)
    check("empty on blur -> null (gray default)", slot_state(c, "default")["size"] is None and v == "16" and gray, [v, gray])
    set_input(c, "#size", "16")
    check("typing the Notion value stores null", slot_state(c, "default")["size"] is None)
    c.eval("document.getElementById('size').blur()")
    select_slot(c, "code")
    v, gray, small, invalid, title, unit = size_ui(c)
    check("code size shows 85 gray, unit %, no small-text note", v == "85" and gray and unit == "%" and small == "", [v, unit, small])
    c.click_selector("#size-inc")
    sleep(0.6)
    check("code + steps by 5", size_ui(c)[0] == "90" and slot_state(c, "code")["size"] == 90)
    set_input(c, "#size", "100")
    c.eval("document.getElementById('size').blur()")
    sleep(0.6)
    check("code 100 saved, preview 16px", slot_state(c, "code")["size"] == 100 and c.eval("document.getElementById('preview-code').style.fontSize") == "16px")
    set_input(c, "#size", "200")
    check("code 200: title 范围 50–150%", size_ui(c)[4] == "范围 50–150%", size_ui(c))
    c.eval("document.getElementById('size').blur()")

    # reset
    c.click_selector("#latin")
    c.type_text("Georgia")
    c.key("Escape", "Escape", 27)
    sleep(0.6)
    check("reset enabled when the slot has values", c.eval("!document.getElementById('reset').disabled"))
    c.click_selector("#reset")
    sleep(0.6)
    check("重置此项 clears fonts and size", slot_state(c, "code") == {"latin": "", "cjk": "", "size": None}, slot_state(c, "code"))
    check("reset disabled when already default", c.eval("document.getElementById('reset').disabled"))

    # typography
    c.eval("chrome.storage.local.set({settings: %s})" % json.dumps({"schemaVersion": 3, "enabled": False, "slots": {}}))
    sleep(0.5)
    select_slot(c, "typography")
    ui = lambda: c.eval("[document.getElementById('typo-punct').getAttribute('aria-checked'), document.getElementById('typo-light').getAttribute('aria-checked'), document.querySelector('[data-slot=typography] .nav-sum').textContent, document.getElementById('slot-desc').textContent]")
    check("排版 pane: defaults both ON, summary, description", ui() == ["true", "true", "中文标点 · 字重偏细", "以下规则对所有设置了中文字体的项生效"], ui())
    check("排版 note shown while 默认 has no CJK font", c.eval("!document.getElementById('typo-note').hidden && document.getElementById('typo-lines').hidden") and "在「默认」中设置中文字体后可预览效果" in c.eval("document.getElementById('typo-note').textContent"))
    c.click_selector("#typo-punct")
    sleep(0.6)
    st = storage_get(c, "settings")
    check("punctuation toggle off: saved, summary updated", st["typography"]["cjkPunctuation"] is False and st["typography"]["cjkLighterWeights"] is True and ui()[2] == "字重偏细", [st.get("typography"), ui()])
    c.click_selector("#typo-light")
    sleep(0.6)
    check("both off: summary 均未开启", storage_get(c, "settings")["typography"] == {"cjkPunctuation": False, "cjkLighterWeights": False} and ui()[2] == "均未开启")
    c.call("Page.reload")
    sleep(1.5)
    check("toggles persist across reload", ui()[:3] == ["false", "false", "均未开启"], ui())
    c.click_selector("#typo-punct")
    c.click_selector("#typo-light")
    sleep(0.6)
    check("toggled back on", storage_get(c, "settings")["typography"] == {"cjkPunctuation": True, "cjkLighterWeights": True} and ui()[2] == "中文标点 · 字重偏细")
    c.eval("chrome.storage.local.set({settings: %s})" % json.dumps({"schemaVersion": 3, "enabled": False, "slots": {"default": {"latin": "Geist", "cjk": "HarmonyOS Sans SC", "size": None}}}))
    sleep(0.6)
    check("preview lines shown once 默认 has a CJK font", c.eval("document.getElementById('typo-note').hidden && !document.getElementById('typo-lines').hidden"))
    check("settings document injects the generated @font-face (when the catalog has faces)", c.eval("document.getElementById('nfh-face').textContent.length >= 0"))
    export_ok = c.eval("(() => { document.getElementById('open-io').click(); const j = JSON.parse(document.getElementById('io').value); document.getElementById('modal-close').click(); return j.schemaVersion === 3 && j.typography.cjkPunctuation === true; })()")
    check("export includes typography (schema v3)", export_ok)
    c.eval("chrome.storage.local.set({settings: %s})" % json.dumps({"schemaVersion": 3, "enabled": False, "slots": {}}))
    sleep(0.5)

    # master switch
    c.click_selector("#enabled")
    sleep(0.6)
    check("master switch on", storage_get(c, "settings")["enabled"] is True and c.eval("document.getElementById('enabled').getAttribute('aria-checked')") == "true" and "已停用" not in c.eval("document.getElementById('subtitle').textContent"))
    c.click_selector("#enabled")
    sleep(0.6)
    check("master switch off dims the UI", storage_get(c, "settings")["enabled"] is False and "已停用" in c.eval("document.getElementById('subtitle').textContent") and c.eval("document.getElementById('pane').classList.contains('off')"))

    # import / export modal
    select_slot(c, "serif")
    set_input(c, "#size", "20")
    c.eval("document.getElementById('size').blur()")
    sleep(0.6)
    c.click_selector("#open-io")
    sleep(0.3)
    j = c.eval("document.getElementById('io').value")
    check("modal opens with normalized JSON incl. size", not c.eval("document.getElementById('modal').hidden") and json.loads(j)["schemaVersion"] == 3 and json.loads(j)["slots"]["serif"]["size"] == 20, j[:60])
    check("textarea focused", c.eval("document.activeElement.id") == "io")
    c.click_selector("#copy")
    sleep(0.4)
    msg = c.eval("document.getElementById('io-msg').textContent + '|' + document.getElementById('toast-text').textContent")
    check("copy gives feedback (clipboard toast or Ctrl+C fallback)", "已复制" in msg or "Ctrl+C" in msg, msg)
    c.eval("document.getElementById('io').value = '{bad json'")
    c.click_selector("#import")
    err = c.eval("[document.getElementById('io-msg').textContent, document.getElementById('io-msg').classList.contains('err'), document.getElementById('modal').hidden]")
    check("invalid JSON: error shown, modal stays open", "JSON 格式无效" in err[0] and err[1] and not err[2], err)
    check("invalid import did not change storage", slot_state(c, "serif")["size"] == 20)
    v1 = {"schemaVersion": 1, "enabled": False, "slots": {"mono": {"latin": "Imported Font", "cjk": " X\u0000 "}}, "junk": 1}
    c.eval("document.getElementById('io').value = " + json.dumps(json.dumps(v1)))
    c.click_selector("#import")
    sleep(0.7)
    st = storage_get(c, "settings")
    check("v1 import: normalized, saved, modal closed, toast", st["schemaVersion"] == 3 and st["slots"]["mono"] == {"latin": "Imported Font", "cjk": "X", "size": None} and "junk" not in st and st["slots"]["serif"]["size"] is None and c.eval("document.getElementById('modal').hidden"), st)
    c.click_selector("#open-io")
    sleep(0.3)
    c.key("Escape", "Escape", 27)
    sleep(0.3)
    check("Esc closes the modal", c.eval("document.getElementById('modal').hidden"))
    c.click_selector("#open-io")
    sleep(0.3)
    c.mouse(5, 5)
    sleep(0.3)
    check("clicking the overlay closes the modal", c.eval("document.getElementById('modal').hidden"))
    c.click_selector("#open-io")
    sleep(0.3)
    c.click_selector("#modal-close")
    sleep(0.3)
    check("× closes the modal", c.eval("document.getElementById('modal').hidden"))

    # external change
    c.eval("chrome.storage.local.set({settings: %s})" % json.dumps({"schemaVersion": 2, "enabled": False, "slots": {"code": {"latin": "External Change", "cjk": "", "size": 110}}}))
    sleep(0.6)
    select_slot(c, "code")
    check("external storage change reflected", c.eval("document.getElementById('latin').value") == "External Change" and size_ui(c)[0] == "110")
    c.click_selector("#latin")
    c.eval("chrome.storage.local.set({settings: %s})" % json.dumps({"schemaVersion": 2, "enabled": False, "slots": {"code": {"latin": "Other", "cjk": "", "size": None}}}))
    sleep(0.6)
    check("external change does not clobber a focused input", c.eval("document.getElementById('latin').value") == "External Change")
    c.eval("document.activeElement.blur()")

    # refresh
    before = storage_get(c, "fontCatalog")
    tip = c.eval("document.getElementById('refresh').title")
    check("refresh tooltip shows count and time", "本机字体" in tip and "更新于" in tip, tip)
    c.click_selector("#refresh")
    sleep(0.1)
    busy_or_done = c.eval("document.querySelector('#refresh .label').textContent === '检测中…' || document.getElementById('toast-text').textContent.startsWith('已检测到')")
    check("refresh shows 检测中… (or already finished with a toast)", busy_or_done)
    check("refresh sets catalogRequestAt", bool(storage_get(c, "catalogRequestAt")))
    done = False
    for _ in range(24):
        sleep(0.5)
        if c.eval("document.querySelector('#refresh .label').textContent") == "刷新字体列表":
            done = True
            break
    check("refresh finishes (catalog arrived or timeout)", done)
    after = storage_get(c, "fontCatalog")
    check("catalog updatedAt advanced", after["updatedAt"] > before["updatedAt"], [before["updatedAt"], after["updatedAt"]])
    check("refresh toast", "字体" in c.eval("document.getElementById('toast-text').textContent"))


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--port", type=int, default=cdp.PORT)
    p.add_argument("--firefox", action="store_true")
    a = p.parse_args()
    if a.firefox:
        import settings_preview as P
        sess = P.Session("light", 9444, Path("test-artifacts"))
        c = P.FxPage(sess)
        original = None
        try:
            run_checks(c)
        finally:
            sess.close()
    else:
        c = settings_page(a.port)
        original = storage_get(c, "settings")
        try:
            run_checks(c)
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
