r"""Drive the settings window.

  .venv\Scripts\python.exe tools\dev\check_settings.py              # live: the window the user opened from Notion (CDP)
  .venv\Scripts\python.exe tools\dev\check_settings.py --firefox    # offline: real settings.html in our own headless Firefox + chrome.* shim

The suite needs the master switch ON (the UI is read-only otherwise), so the user's pages briefly get the test values; original settings are restored.
"""
import argparse
import json
import re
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
                  " document.getElementById('size-label').textContent, document.getElementById('stepper').classList.contains('invalid'),"
                  " document.getElementById('stepper').title, document.querySelectorAll('#size-unit, #small-note, .unit, .small-note').length])()")


def run_checks(c):
    c.eval("chrome.storage.local.set({settings: {schemaVersion: 2, enabled: true, slots: {}}}); localStorage.removeItem('nfh.lastSlot')")
    c.call("Page.reload")
    sleep(1.5)

    # layout
    m = c.eval("[document.documentElement.scrollWidth, document.documentElement.clientWidth, document.getElementById('pane').scrollHeight, document.getElementById('pane').clientHeight, innerWidth, innerHeight]")
    check("no horizontal scroll", m[0] <= m[1], m)
    check("pane fits without vertical scroll (default slot)", m[2] <= m[3] + 1, m)
    check("sidebar is 232px", c.eval("document.querySelector('.sidebar').getBoundingClientRect().width") == 232)

    # nav
    check("five nav items (four slots + 设置), default selected first", c.eval("[...document.querySelectorAll('.nav-item')].map(b => b.getAttribute('aria-selected')).join()") == "true,false,false,false,false" and c.eval("document.querySelectorAll('.nav-sep').length") == 1)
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
    check("ArrowDown from 代码 reaches the 5th item 设置", c.eval("document.getElementById('slot-title').textContent") == "设置" and c.eval("!document.getElementById('typo-view').hidden"))
    c.key("ArrowDown", "ArrowDown", 40)
    sleep(0.3)
    check("ArrowDown wraps from 设置 to 默认", c.eval("document.getElementById('slot-title').textContent") == "默认")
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
    check("no nav summaries are rendered", c.eval("document.querySelectorAll('.nav-sum').length") == 0)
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
    c.eval("chrome.storage.local.set({settings: {schemaVersion: 2, enabled: true, slots: {}}})")
    sleep(0.6)
    select_slot(c, "default")
    v, gray, small, invalid, title, unit = size_ui(c)
    check("size shows Notion default 16 in gray, label 字号 (px), no unit span or small-text note", v == "16" and gray and small == "字号 (px)" and unit == 0, [v, gray, small, unit])
    c.click_selector("#size-inc")
    sleep(0.6)
    v, gray, small, *_ = size_ui(c)
    check("+ from gray steps from 16 to 17", v == "17" and not gray and slot_state(c, "default")["size"] == 17, [v, gray, small])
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
    check("18.3 -> 18.5 saved and shown after blur", v == "18.5" and slot_state(c, "default")["size"] == 18.5, [v, small])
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
    check("code size shows 85 gray, label 字号 (%)", v == "85" and gray and small == "字号 (%)" and unit == 0, [v, small, unit])
    select_slot(c, "serif")
    check("serif label 字号 (px)", size_ui(c)[2] == "字号 (px)")
    select_slot(c, "code")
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

    # inline code swatches
    c.eval("chrome.storage.local.set({settings: %s})" % json.dumps({"schemaVersion": 4, "enabled": True, "slots": {}}))
    sleep(0.5)
    for slot in ("default", "serif", "mono", "typography"):
        select_slot(c, slot)
        check(f"inline code section hidden on {slot}", c.eval("document.getElementById('inline-code').hidden"))
    select_slot(c, "code")
    check("inline code section visible on code", c.eval("!document.getElementById('inline-code').hidden") and c.eval("document.querySelector('#ic-label').textContent") == "行内代码")
    icst = lambda: storage_get(c, "settings")["inlineCode"]
    swatches = lambda g: c.eval("[...document.querySelectorAll('#%s .swatch')].map(b => [b.dataset.id, b.getAttribute('aria-checked'), b.tabIndex, b.getAttribute('aria-label')])" % g)
    col, bgs = swatches("ic-color"), swatches("ic-bg")
    check("swatch counts 11 / 11, roles and labelled groups", len(col) == 11 and len(bgs) == 11 and c.eval("document.querySelectorAll('#ic-color[role=radiogroup][aria-label], #ic-bg[role=radiogroup][aria-label]').length") == 2
          and c.eval("document.querySelectorAll('.swatch[role=radio]').length") == 22, [len(col), len(bgs)])
    check("default swatches checked, only the checked one tabbable", col[0][:3] == ["default", "true", 0] and bgs[0][:3] == ["default", "true", 0] and all(x[2] == -1 for x in col[1:] + bgs[1:]) and "red" in [x[0] for x in col])
    check("radiogroups carry aria-labels, the row has a visible label and a labelled group", c.eval("[document.getElementById('ic-color').getAttribute('aria-label'), document.getElementById('ic-bg').getAttribute('aria-label'), document.querySelectorAll('#inline-code label').length, document.querySelector('.ic-groups').getAttribute('role'), document.querySelector('.ic-groups').getAttribute('aria-labelledby'), document.querySelectorAll('.section-title').length]") == ["行内代码文字颜色", "行内代码背景颜色", 1, "group", "ic-label", 3])
    check("inline code row geometry: edges match the font inputs, label level, rows 8px apart", c.eval("(() => { const R = (q) => document.querySelector(q).getBoundingClientRect(), L = R('#latin'), a = R('#ic-color'), b = R('#ic-bg'), lab = R('#ic-label'), first = R('#ic-color .swatch'), lat = R('label[for=latin], #latin-label'); return Math.abs(a.left - L.left) <= 1 && Math.abs(a.right - L.right) <= 1 && Math.abs(b.left - L.left) <= 1 && Math.abs(b.right - L.right) <= 1 && Math.abs((lab.top + lab.height / 2) - (first.top + first.height / 2)) <= 2 && lab.left < L.left && Math.abs((b.top - a.bottom) - 8) <= 1 && a.top < b.top; })()") is True, c.eval("(() => { const R = (q) => document.querySelector(q).getBoundingClientRect(); return JSON.stringify(['#latin', '#ic-color', '#ic-bg', '#ic-label'].map((q) => [R(q).left, R(q).right, R(q).top, R(q).height])); })()"))
    check("hue columns align across both rows", c.eval("(() => { const a = [...document.querySelectorAll('#ic-color .swatch')].map((e) => Math.round(e.getBoundingClientRect().left)), b = [...document.querySelectorAll('#ic-bg .swatch')].map((e) => Math.round(e.getBoundingClientRect().left)); return JSON.stringify(a) === JSON.stringify(b) && a.length === 11; })()"))
    check("inline code row sits 24px below the size row", c.eval("(() => { const a = document.getElementById('stepper').getBoundingClientRect(), b = document.querySelector('#ic-color .swatch').getBoundingClientRect(); return Math.abs((b.top - a.bottom) - 24) <= 1; })()"))
    check("label fits its column without wrapping (no info icon)", c.eval("(() => { const l = document.getElementById('ic-label'), r = l.getBoundingClientRect(), col = l.parentElement.firstElementChild.getBoundingClientRect(); return r.height <= 30 && l.scrollWidth <= l.clientWidth + 1 && !l.querySelector('i.hint-icon') && r.right <= document.getElementById('latin').getBoundingClientRect().left; })()"))
    lp = c.eval("(() => { const r = document.getElementById('ic-label').getBoundingClientRect(); return [r.left + 10, r.top + r.height / 2]; })()")
    c.mouse_move(*lp)
    sleep(0.7)
    check("label hover shows no tooltip", c.eval("document.getElementById('tooltip').classList.contains('show')") is False and c.eval("document.getElementById('ic-label').hasAttribute('data-tip')") is False and c.eval("document.querySelector('.ic-groups').hasAttribute('aria-description')") is False)
    c.mouse_move(5, 5)
    sleep(0.3)
    check("reset button is back in the footer", c.eval("document.querySelectorAll('.pane-foot #reset').length") == 1)
    check("swatch names (zh)", [x[3] for x in col[:3]] == ["默认（Notion 原样）", "跟随正文", "灰色"] and [x[3] for x in bgs[:2]] == ["默认（Notion 原样）", "无"])
    c.click_selector('#ic-color .swatch[data-id="blue"]')
    c.click_selector('#ic-bg .swatch[data-id="gray"]')
    sleep(0.6)
    check("click stores inlineCode", icst() == {"color": "blue", "background": "gray"}, icst())
    check("click updates aria-checked / roving tabindex", [x for x in swatches("ic-color") if x[1] == "true"] == [["blue", "true", 0, "蓝色"]])

    c.eval("document.querySelector('#ic-color .swatch[aria-checked=true]').focus()")
    c.key("ArrowRight", "ArrowRight", 39)
    sleep(0.5)
    check("ArrowRight moves and selects the next color", icst()["color"] == "purple" and c.eval("document.activeElement.dataset.id") == "purple", icst())
    c.key("ArrowDown", "ArrowDown", 40)
    c.key("ArrowLeft", "ArrowLeft", 37)
    sleep(0.5)
    check("ArrowDown / ArrowLeft step forward / back", icst()["color"] == "purple", icst())
    c.key("Home", "Home", 36)
    sleep(0.4)
    check("Home jumps to default", icst()["color"] == "default" and c.eval("document.activeElement.dataset.id") == "default")
    c.key("ArrowLeft", "ArrowLeft", 37)
    sleep(0.4)
    check("ArrowLeft wraps to the last color (red)", icst()["color"] == "red")
    c.key("ArrowRight", "ArrowRight", 39)
    sleep(0.4)
    check("ArrowRight wraps to default", icst()["color"] == "default")
    c.key("End", "End", 35)
    sleep(0.4)
    check("End jumps to the last color", icst()["color"] == "red")
    c.eval("document.querySelector('#ic-bg .swatch[aria-checked=true]').focus()")
    c.key("End", "End", 35)
    sleep(0.4)
    check("background End selects red", icst()["background"] == "red" and len(swatches("ic-bg")) == 11)
    c.key("ArrowRight", "ArrowRight", 39)
    sleep(0.4)
    check("background ArrowRight wraps to default", icst()["background"] == "default")
    c.click_selector('#ic-color .swatch[data-id="inherit"]')
    c.click_selector('#ic-bg .swatch[data-id="none"]')
    sleep(0.6)
    check("reset enabled when only inline code differs", c.eval("!document.getElementById('reset').disabled"))
    c.click_selector("#reset")
    sleep(0.6)
    check("reset restores inline code to defaults", icst() == {"color": "default", "background": "default"} and c.eval("document.getElementById('reset').disabled"), icst())
    c.eval("document.querySelector('#ic-color .swatch[data-id=\"green\"]').click()")
    c.eval("document.getElementById('ic-bg').querySelector('[data-id=\"none\"]').click()")
    sleep(0.5)
    for slot in ("default", "serif", "mono"):
        select_slot(c, slot)
    check("slot Reset on another tab leaves inline code alone", icst() == {"color": "green", "background": "none"}, icst())
    select_slot(c, "code")
    pt = c.eval("(() => { const r = document.querySelector('#ic-color .swatch[data-id=\"blue\"]').getBoundingClientRect(); return [r.left + 12, r.top + 12]; })()")
    c.mouse_move(*pt)
    sleep(0.7)
    check("swatch tooltip shows the color name on hover", c.eval("[document.getElementById('tooltip').classList.contains('show'), document.getElementById('tooltip').textContent]") == [True, "蓝色"])
    c.mouse_move(5, 5)
    sleep(0.3)
    c.eval("document.querySelector('#ic-bg .swatch[aria-checked=true]').focus()")
    c.key("ArrowRight", "ArrowRight", 39)
    sleep(0.6)
    check("swatch tooltip shows on keyboard focus", c.eval("[document.getElementById('tooltip').classList.contains('show'), document.getElementById('tooltip').textContent]") == [True, "灰色"])
    c.eval("document.activeElement.blur()")
    c.eval("chrome.storage.local.set({settings: %s})" % json.dumps({"schemaVersion": 4, "enabled": False, "slots": {}, "inlineCode": {"color": "blue", "background": "gray"}}))
    sleep(0.6)
    check("swatches disabled while the master switch is off", c.eval("[...document.querySelectorAll('.swatch')].every(b => b.disabled)") and c.eval("document.querySelectorAll('.swatch').length") == 22)
    c.eval("chrome.storage.local.set({settings: %s})" % json.dumps({"schemaVersion": 4, "enabled": True, "slots": {}}))
    sleep(0.6)
    check("swatches enabled again", c.eval("[...document.querySelectorAll('.swatch')].every(b => !b.disabled)"))
    fits = []
    for slot in ("default", "serif", "mono", "code", "typography"):
        select_slot(c, slot)
        sleep(0.2)
        m = c.eval("[document.getElementById('pane').scrollHeight, document.getElementById('pane').clientHeight, document.documentElement.scrollWidth, document.documentElement.clientWidth]")
        fits.append(m[0] <= m[1] + 1 and m[2] <= m[3])
    check("no scrollbar on any tab", all(fits), fits)
    select_slot(c, "code")

    # 设置 pane
    c.eval("chrome.storage.local.set({settings: %s})" % json.dumps({"schemaVersion": 3, "enabled": True, "slots": {}}))
    sleep(0.5)
    select_slot(c, "typography")
    ui = lambda: c.eval("[document.getElementById('typo-punct').getAttribute('aria-checked'), document.getElementById('typo-light').getAttribute('aria-checked')]")
    check("设置 pane: title, no description, no preview card", c.eval("document.getElementById('slot-title').textContent") == "设置" and c.eval("document.getElementById('slot-desc').hidden") and c.eval("document.getElementById('typo-preview') === null && document.querySelectorAll('#typo-view .preview').length") == 0)
    check("heading 混合排版 and four rows", c.eval("document.querySelector('#typo-view .section-title').textContent") == "混合排版" and c.eval("[...document.querySelectorAll('.group-label')].map(e => e.textContent).join('|')") == "引号等标点显示为全角|自动选择字重|行内代码使用等宽字体|双击选词不包含右侧空格", c.eval("[...document.querySelectorAll('.group-label')].map(e => e.textContent)"))
    check("defaults: 引号等标点 OFF, 自动选择字重 ON", ui() == ["false", "true"], ui())
    c.click_selector("#typo-punct")
    sleep(0.6)
    st = storage_get(c, "settings")
    check("全角 toggle on: saved", st["typography"] == {"cjkPunctuation": True, "cjkLighterWeights": True, "inlineCodeMono": False} and ui() == ["true", "true"], [st.get("typography"), ui()])
    c.click_selector("#typo-light")
    sleep(0.6)
    check("自动选择字重 toggle off: saved", storage_get(c, "settings")["typography"] == {"cjkPunctuation": True, "cjkLighterWeights": False, "inlineCodeMono": False})
    c.call("Page.reload")
    sleep(1.5)
    check("toggles persist across reload", ui() == ["true", "false"], ui())
    c.click_selector("#typo-punct")
    c.click_selector("#typo-light")
    sleep(0.6)
    check("toggled back to the defaults", storage_get(c, "settings")["typography"] == {"cjkPunctuation": False, "cjkLighterWeights": True, "inlineCodeMono": False})

    # popovers
    TIP1 = "“ ” ‘ ’ — … · 等中英文重合的字符显示为全角（同 Vim 的 ambiwidth=double）。"
    TIP2 = "为非英文字体设置最合适的字重，缺少字重时采用较细版本"
    tip = lambda: c.eval("[document.getElementById('tooltip').classList.contains('show'), document.getElementById('tooltip').textContent]")
    check("tooltip hidden initially", tip()[0] is False)
    for i, text in ((1, TIP1), (2, TIP2)):
        pt = c.eval("(() => { const r = document.querySelector('.group-row:nth-child(%d) .group-label').getBoundingClientRect(); return [r.left + 20, r.top + r.height / 2]; })()" % i)
        c.mouse_move(*pt)
        sleep(0.12)
        early = tip()[0]
        sleep(0.5)
        shown = tip()
        inside = c.eval("(() => { const r = document.getElementById('tooltip').getBoundingClientRect(); return r.left >= 0 && r.top >= 0 && r.right <= innerWidth && r.bottom <= innerHeight && r.width <= 280; })()")
        check(f"row {i}: hover shows the popover after a delay, exact text, inside the window", early is False and shown == [True, text] and inside, [early, shown])
        c.mouse_move(5, 5)
        sleep(0.4)
        check(f"row {i}: popover hides on mouse leave", tip()[0] is False)
    c.eval("document.getElementById('open-about').focus()")
    c.key("Tab", "Tab", 9)
    sleep(0.4)
    check("keyboard focus on the first switch shows its popover", c.eval("document.activeElement.id") == "typo-punct" and tip() == [True, TIP1], [c.eval("document.activeElement.id"), tip()])
    check("switch has aria-describedby", c.eval("document.getElementById('typo-punct').getAttribute('aria-describedby')") == "tooltip")
    c.key("Escape", "Escape", 27)
    sleep(0.3)
    check("Esc hides the popover", tip()[0] is False)
    c.key("Tab", "Tab", 9)
    sleep(0.4)
    check("Tab to the second switch shows its popover", c.eval("document.activeElement.id") == "typo-light" and tip() == [True, TIP2], tip())
    c.eval("document.activeElement.blur()")
    sleep(0.3)
    check("blur hides the popover", tip()[0] is False)
    c.eval("document.getElementById('typo-light').focus()")
    c.key("Tab", "Tab", 9)
    sleep(0.4)
    check("Tab to the third switch shows no popover", c.eval("document.activeElement.id") == "typo-inline-mono" and tip()[0] is False, tip())
    c.key("Tab", "Tab", 9)
    sleep(0.4)
    check("Tab to the fourth switch shows no popover", c.eval("document.activeElement.id") == "edit-trim-space" and tip()[0] is False, tip())
    c.eval("document.activeElement.blur()")
    sleep(0.3)

    # inline code mono toggle
    im = lambda: c.eval("document.getElementById('typo-inline-mono').getAttribute('aria-checked')")
    check("code group: title 样式 and editing group: title 编辑", c.eval("[...document.querySelectorAll('#typo-view .section-title')].map(e => e.textContent).join('|')") == "混合排版|样式|编辑"
          and c.eval("document.querySelectorAll('#typo-view .group-row').length") == 4 and c.eval("!document.querySelector('#typo-inline-mono').closest('.group-row').querySelector('i.hint-icon') && !document.getElementById('typo-inline-mono').hasAttribute('aria-describedby')")
          and c.eval("document.getElementById('typo-inline-mono').getAttribute('role')") == "switch" and c.eval("document.getElementById('typo-inline-mono').getAttribute('aria-label')") == "行内代码使用等宽字体")
    check("inline code mono: default OFF", im() == "false" and storage_get(c, "settings")["typography"].get("inlineCodeMono") in (False, None))
    c.click_selector("#typo-inline-mono")
    sleep(0.6)
    check("inline code mono: click turns it ON and stores it", im() == "true" and storage_get(c, "settings")["typography"]["inlineCodeMono"] is True)
    c.call("Page.reload")
    sleep(1.5)
    check("inline code mono: persists across reload", im() == "true", im())
    c.eval("document.getElementById('typo-inline-mono').focus()")
    c.key("Space", "Space", 32)
    sleep(0.5)
    check("inline code mono: Space toggles OFF", im() == "false" and storage_get(c, "settings")["typography"]["inlineCodeMono"] is False)
    c.key("Enter", "Enter", 13)
    sleep(0.5)
    check("inline code mono: Enter toggles ON", im() == "true")
    c.click_selector("#typo-inline-mono")
    sleep(0.5)
    check("inline code mono: back to OFF", im() == "false" and storage_get(c, "settings")["typography"] == {"cjkPunctuation": False, "cjkLighterWeights": True, "inlineCodeMono": False})
    pt = c.eval("(() => { const r = document.getElementById('typo-inline-mono').closest('.group-row').querySelector('.group-label').getBoundingClientRect(); return [r.left + 20, r.top + r.height / 2]; })()")
    c.mouse_move(*pt)
    sleep(0.7)
    shown = tip()
    check("inline code mono: hovering its label shows no tooltip", shown[0] is False and c.eval("document.getElementById('typo-inline-mono').closest('.group-row').hasAttribute('data-tip')") is False, shown)
    c.mouse_move(5, 5)
    sleep(0.4)

    # double-click trim space toggle
    ts = lambda: c.eval("document.getElementById('edit-trim-space').getAttribute('aria-checked')")
    check("editing group: role switch, label 双击选词不包含右侧空格, no info icon", c.eval("!document.querySelector('#edit-trim-space').closest('.group-row').querySelector('i.hint-icon') && !document.getElementById('edit-trim-space').hasAttribute('aria-describedby')")
          and c.eval("document.getElementById('edit-trim-space').getAttribute('role')") == "switch" and c.eval("document.getElementById('edit-trim-space').getAttribute('aria-label')") == "双击选词不包含右侧空格")
    check("trim double-click space: default OFF", ts() == "false" and storage_get(c, "settings").get("editing", {}).get("trimDoubleClickSpace") in (False, None))
    c.click_selector("#edit-trim-space")
    sleep(0.6)
    check("trim double-click space: click turns it ON and stores it", ts() == "true" and storage_get(c, "settings")["editing"]["trimDoubleClickSpace"] is True)
    c.call("Page.reload")
    sleep(1.5)
    check("trim double-click space: persists across reload", ts() == "true", ts())
    c.eval("document.getElementById('edit-trim-space').focus()")
    c.key("Space", "Space", 32)
    sleep(0.5)
    check("trim double-click space: Space toggles OFF", ts() == "false" and storage_get(c, "settings")["editing"]["trimDoubleClickSpace"] is False)
    c.key("Enter", "Enter", 13)
    sleep(0.5)
    check("trim double-click space: Enter toggles ON", ts() == "true")
    c.click_selector("#edit-trim-space")
    sleep(0.5)
    check("trim double-click space: back to OFF", ts() == "false" and storage_get(c, "settings")["editing"] == {"trimDoubleClickSpace": False})
    pt = c.eval("(() => { const r = document.getElementById('edit-trim-space').closest('.group-row').querySelector('.group-label').getBoundingClientRect(); return [r.left + 20, r.top + r.height / 2]; })()")
    c.mouse_move(*pt)
    sleep(0.7)
    shown = tip()
    check("trim double-click space: hovering its label shows no tooltip", shown[0] is False and c.eval("document.getElementById('edit-trim-space').closest('.group-row').hasAttribute('data-tip')") is False, shown)
    c.mouse_move(5, 5)
    sleep(0.4)
    m = c.eval("[document.getElementById('pane').scrollHeight, document.getElementById('pane').clientHeight, document.documentElement.scrollHeight, innerHeight]")
    check("设置 page has no scrollbar with the new group", m[0] <= m[1] + 1 and m[2] <= m[3] + 1, m)

    # master switch row
    check("header is one row with the label and switch semantics", c.eval("document.getElementById('enabled').getAttribute('role')") == "switch" and "启用 Notion Font Helper" in c.eval("document.getElementById('enabled').textContent") and c.eval("document.querySelectorAll('.subtitle, h1').length") == 0)
    c.click_selector(".master-label")
    sleep(0.6)
    check("clicking the label area toggles the master switch OFF", storage_get(c, "settings")["enabled"] is False and c.eval("document.getElementById('enabled').getAttribute('aria-checked')") == "false")
    select_slot(c, "serif")
    check("OFF: nav click does nothing", c.eval("document.getElementById('slot-title').textContent") == "设置")
    check("OFF: every control in the pane is disabled", c.eval("document.querySelectorAll('#pane input:not(:disabled), #pane button:not(:disabled)').length") == 0)
    check("OFF: nav items are aria-disabled", c.eval("[...document.querySelectorAll('.nav-item')].every(b => b.getAttribute('aria-disabled') === 'true')"))
    c.eval("document.querySelector('[data-slot=serif]').focus()")
    c.key("ArrowDown", "ArrowDown", 40)
    sleep(0.3)
    check("OFF: keyboard nav ignored", c.eval("document.getElementById('slot-title').textContent") == "设置")
    c.click_selector("#typo-punct")
    sleep(0.5)
    check("OFF: switches in the pane do not toggle", storage_get(c, "settings")["typography"]["cjkPunctuation"] is False)
    c.click_selector("#open-about")
    sleep(0.3)
    check("OFF: 关于 still works", c.eval("!document.getElementById('modal').hidden"))
    check("关于: title is the app name, no 名称 row, version", c.eval("document.getElementById('modal-title').textContent") == "Notion Font Helper" and "名称" not in c.eval("document.querySelector('.about').textContent") and c.eval("document.getElementById('about-version').textContent") == "v" + c.eval("chrome.runtime.getManifest().version"))
    gh = c.eval("(() => { const a = document.querySelector('#about-github a'); return a && [a.getAttribute('href'), a.textContent, a.hasAttribute('target')]; })()")
    check("关于: GitHub link is a plain same-window anchor with the repo URL", gh == ["https://github.com/blurSong/notion-font-helper", "https://github.com/blurSong/notion-font-helper", False], gh)
    c.key("Escape", "Escape", 27)
    sleep(0.3)
    check("Esc closes 关于", c.eval("document.getElementById('modal').hidden"))
    c.click_selector("#open-about")
    sleep(0.3)
    c.mouse(5, 5)
    sleep(0.3)
    check("clicking the overlay closes 关于", c.eval("document.getElementById('modal').hidden"))
    c.click_selector("#open-about")
    sleep(0.3)
    c.click_selector("#modal-close")
    sleep(0.3)
    check("× closes 关于", c.eval("document.getElementById('modal').hidden"))
    c.eval("document.getElementById('enabled').focus()")
    c.key("Enter", "Enter", 13, text="\r")
    sleep(0.6)
    check("Enter on the header row toggles it ON", storage_get(c, "settings")["enabled"] is True and c.eval("document.getElementById('enabled').getAttribute('aria-checked')") == "true")
    check("ON again: nav and pane usable", c.eval("document.querySelectorAll('#pane button:not(:disabled)').length") > 0 and c.eval("document.querySelector('[data-slot=serif]').getAttribute('aria-disabled')") == "false")
    c.key("Space", "Space", 32, text=" ")
    sleep(0.6)
    check("Space on the header row toggles it OFF", storage_get(c, "settings")["enabled"] is False)
    c.key("Space", "Space", 32, text=" ")
    sleep(0.6)
    check("Space again toggles it ON", storage_get(c, "settings")["enabled"] is True)

    # external change
    c.eval("chrome.storage.local.set({settings: %s})" % json.dumps({"schemaVersion": 2, "enabled": True, "slots": {"code": {"latin": "External Change", "cjk": "", "size": 110}}}))
    sleep(0.6)
    select_slot(c, "code")
    check("external storage change reflected", c.eval("document.getElementById('latin').value") == "External Change" and size_ui(c)[0] == "110")
    c.click_selector("#latin")
    c.eval("chrome.storage.local.set({settings: %s})" % json.dumps({"schemaVersion": 2, "enabled": True, "slots": {"code": {"latin": "Other", "cjk": "", "size": None}}}))
    sleep(0.6)
    check("external change does not clobber a focused input", c.eval("document.getElementById('latin').value") == "External Change")
    c.eval("document.activeElement.blur()")

    # refresh
    before = storage_get(c, "fontCatalog")
    tip = c.eval("document.getElementById('refresh').title")
    c.eval("chrome.storage.local.set({settings: %s})" % json.dumps({"schemaVersion": 3, "enabled": False, "slots": {}}))
    sleep(0.5)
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
    check("OFF: refresh still works (it ran above with the switch off)", done)


HAN_SCAN = """(() => {
  const han = /[\u3400-\u9fff\uff00-\uffef\u3000-\u303f]/;
  const skip = (el) => el.closest('#preview, .list, #nfh-face, script, style');
  const bad = [];
  for (const el of document.querySelectorAll('body *')) {
    if (skip(el)) continue;
    for (const n of el.childNodes) if (n.nodeType === 3 && han.test(n.nodeValue)) bad.push('text:' + n.nodeValue.trim().slice(0, 30));
    for (const a of ['aria-label', 'title', 'placeholder', 'data-tip']) if (el.hasAttribute(a) && han.test(el.getAttribute(a))) bad.push(a + ':' + el.getAttribute(a).slice(0, 30));
  }
  return bad;
})()"""


def run_en_checks(c):
    txt = lambda sel: c.eval("document.querySelector(%s).textContent" % json.dumps(sel))
    check("en: <html lang> is en", c.eval("document.documentElement.lang") == "en")
    check("en: master row and footer labels", txt("#enabled .master-label") == "Enable Notion Font Helper" and txt("#refresh .label") == "Refresh font list" and txt("#open-about .label") == "About")
    check("en: nav labels", c.eval("[...document.querySelectorAll('.nav-label')].map(e => e.textContent).join('|')") == "Default|Serif|Mono|Code|Settings")
    check("en: default slot texts", txt("#slot-title") == "Default" and txt("#slot-desc") == "Body text and headings when the page style is Default"
          and txt("label[for=latin]") == "Latin font" and txt("label[for=cjk]") == "Chinese font" and txt("#size-label") == "Size (px)" and txt("#reset .label") == "Reset"
          and c.eval("document.getElementById('latin').placeholder") == "Notion default" and txt("#preview .pv-cite") == "Wei Zhuang · Pusa Man")
    check("en: no Han characters in the default slot UI", c.eval(HAN_SCAN) == [], c.eval(HAN_SCAN))
    select_slot(c, "code")
    check("en: code slot", txt("#slot-title") == "Code" and txt("#slot-desc") == "Code blocks and inline code" and txt("#size-label") == "Size (%)" and "Wei Zhuang" in txt("#preview-code"))
    check("en: inline code row labelled, edges match the font inputs, label level", c.eval("(() => { const R = (q) => document.querySelector(q).getBoundingClientRect(), L = R('#latin'), a = R('#ic-color'), b = R('#ic-bg'), lab = R('#ic-label'), f = R('#ic-color .swatch'); return document.getElementById('ic-label').textContent === 'Inline code' && document.getElementById('ic-color').getAttribute('aria-label') === 'Inline code text color' && Math.abs(a.left - L.left) <= 1 && Math.abs(a.right - L.right) <= 1 && Math.abs(b.left - L.left) <= 1 && Math.abs(b.right - L.right) <= 1 && Math.abs((lab.top + lab.height / 2) - (f.top + f.height / 2)) <= 2 && lab.right <= L.left; })()") is True)
    check("en: no Han characters in the code slot UI", c.eval(HAN_SCAN) == [], c.eval(HAN_SCAN))
    c.eval("chrome.storage.local.set({settings: %s})" % json.dumps({"schemaVersion": 3, "enabled": True, "slots": {"default": {"latin": "Zzz Missing", "cjk": "", "size": None}}}))
    sleep(0.5)
    select_slot(c, "default")
    check("en: not-installed badge and clear button labels", c.eval("document.querySelector('.combo[data-key=latin] .badge').textContent") == "Not installed" and c.eval("document.querySelector('.combo[data-key=latin] .badge').title") == "This font is not in the list of installed fonts"
          and c.eval("document.querySelector('.combo[data-key=latin] .clear').getAttribute('aria-label')") == "Clear Latin font")
    c.click_selector("#cjk")
    c.type_text("zzzz-none")
    sleep(0.3)
    check("en: empty filter text", c.eval("document.querySelector('.combo[data-key=cjk] .list li.empty')?.textContent") == "No matching fonts")
    c.key("Escape", "Escape", 27)
    c.eval("document.activeElement.blur()")
    c.eval("chrome.storage.local.set({settings: %s})" % json.dumps({"schemaVersion": 3, "enabled": True, "slots": {}}))
    sleep(0.4)
    set_input(c, "#size", "5")
    check("en: size range message", c.eval("document.getElementById('stepper').title") == "Range 10–40px")
    c.eval("document.getElementById('size').blur()")
    select_slot(c, "typography")
    check("en: settings view labels and tooltips", txt("#slot-title") == "Settings" and txt("#typo-view .section-title") == "Mixed typesetting"
          and c.eval("[...document.querySelectorAll('.group-label')].map(e => e.textContent).join('|')") == "Full-width punctuation|Automatic font weight|Mono font for inline code|Exclude trailing space on double-click"
          and c.eval("document.querySelector('.group-label').dataset.tip").startswith("Shows “ ” ‘ ’ — … · and other characters") and
          c.eval("document.querySelectorAll('.group-label')[1].dataset.tip") == "Picks the best-fitting weight for non-English fonts, using the lighter one when a weight is missing." and c.eval("document.querySelectorAll('.group-label')[2].hasAttribute('data-tip')") is False and c.eval("document.querySelectorAll('.group-label')[3].hasAttribute('data-tip')") is False and c.eval("[...document.querySelectorAll('#typo-view .section-title')].map(e => e.textContent).join('|')") == "Mixed typesetting|Style|Editing")
    pt = c.eval("(() => { const r = document.querySelector('.group-label').getBoundingClientRect(); return [r.left + 20, r.top + r.height / 2]; })()")
    c.mouse_move(*pt)
    sleep(0.7)
    check("en: tooltip shows English text inside the window", c.eval("document.getElementById('tooltip').classList.contains('show')") and c.eval("(() => { const r = document.getElementById('tooltip').getBoundingClientRect(); return r.left >= 0 && r.right <= innerWidth && r.bottom <= innerHeight; })()"))
    c.mouse_move(5, 5)
    check("en: no Han characters in the settings view", c.eval(HAN_SCAN) == [], c.eval(HAN_SCAN))
    c.click_selector("#open-about")
    sleep(0.3)
    check("en: about dialog", txt("#modal-title") == "Notion Font Helper" and c.eval("document.querySelector('.about dt').textContent") == "Version" and txt(".hint") == "Custom fonts for Notion Desktop's page styles and code")
    check("en: no Han characters in the about dialog", c.eval(HAN_SCAN) == [], c.eval(HAN_SCAN))
    c.click_selector("#modal-close")
    sleep(0.2)
    c.eval("chrome.storage.local.set({notionLocale: 'zh-CN'})")
    sleep(0.6)
    check("live switch en -> zh without reload", c.eval("document.documentElement.lang") == "zh-CN" and txt("#slot-title") == "设置" and txt("#enabled .master-label") == "启用 Notion Font Helper" and txt("#typo-view .section-title") == "混合排版")
    c.eval("chrome.storage.local.set({notionLocale: 'en'})")
    sleep(0.6)
    check("live switch zh -> en without reload", c.eval("document.documentElement.lang") == "en" and txt("#slot-title") == "Settings" and txt("#typo-view .section-title") == "Mixed typesetting")
    c.eval("chrome.storage.local.set({notionLocale: 'ja-JP'})")
    sleep(0.5)
    check("non-Chinese Notion locales (ja-JP) use English", c.eval("document.documentElement.lang") == "en")
    c.eval("chrome.storage.local.remove('notionLocale')")
    c.call("Page.reload")
    sleep(1.5)
    nav_zh = c.eval("navigator.language.toLowerCase().startsWith('zh')")
    check("no notionLocale: navigator.language decides", c.eval("document.documentElement.lang") == ("zh-CN" if nav_zh else "en"), c.eval("[document.documentElement.lang, navigator.language]"))


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--port", type=int, default=cdp.PORT)
    p.add_argument("--firefox", action="store_true")
    a = p.parse_args()
    if a.firefox:
        import settings_preview as P
        for locale, fn in (("zh-CN", run_checks), ("en", run_en_checks)):
            sess = P.Session("light", 9444, Path("test-artifacts"), locale)
            try:
                fn(P.FxPage(sess))
            finally:
                sess.close()
        original = None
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
