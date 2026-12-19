r"""Offline screenshots of the settings page in our own headless Firefox (WebDriver BiDi). Never touches Notion or the user's Firefox.

  .venv\Scripts\python.exe tools\dev\settings_preview.py [--port 9444]

Our instance: -headless -no-remote with a fresh profile under .tools/ff-profiles/. It is closed through BiDi `browser.close`
(fallback: terminate the Popen handle we created). The real settings.html is loaded with a dev-only chrome.* shim.
Output: test-artifacts/design/<timestamp>/{light,dark}-<state>.png and report.json.
"""
import argparse
import base64
import io
import itertools
import json
import os
import shutil
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

import websocket

sys.path.insert(0, str(Path(__file__).resolve().parent))
import real_faces  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
FIREFOX = Path(os.environ["LOCALAPPDATA"]) / "Mozilla Firefox" / "firefox.exe"
PAGE = (ROOT / "extension" / "settings" / "settings.html").as_uri()
BACKUP = ROOT / "test-artifacts" / "user-settings-backup-20261208-v040.json"
FONTS = ROOT / "research" / "installed_fonts.txt"

SHIM = """() => {
  const seed = __SEED__;
  const store = JSON.parse(sessionStorage.getItem('__shim') || JSON.stringify(seed));
  const save = () => sessionStorage.setItem('__shim', JSON.stringify(store));
  const listeners = [];
  const clone = (v) => (v === undefined ? v : JSON.parse(JSON.stringify(v)));
  const fire = (changes) => setTimeout(() => listeners.forEach((l) => l(changes, 'local')), 0);
  const local = {
    get(keys) {
      return Promise.resolve().then(() => {
        const ks = keys == null ? Object.keys(store) : typeof keys === 'string' ? [keys] : Array.isArray(keys) ? keys : Object.keys(keys);
        const out = {};
        for (const k of ks) if (k in store) out[k] = clone(store[k]);
        return out;
      });
    },
    set(items) {
      const changes = {};
      for (const [k, v] of Object.entries(items)) { changes[k] = { oldValue: clone(store[k]), newValue: clone(v) }; store[k] = clone(v); }
      save();
      fire(changes);
      return Promise.resolve();
    },
    remove(keys) {
      const changes = {};
      for (const k of [].concat(keys)) { if (k in store) { changes[k] = { oldValue: clone(store[k]) }; delete store[k]; } }
      save();
      fire(changes);
      return Promise.resolve();
    },
  };
  window.chrome = { storage: { local, onChanged: { addListener: (f) => listeners.push(f) } }, runtime: { getManifest: () => ({ version: __VERSION__ }) } };
  window.__shim = { store, local };
  // stands in for the content script: answer a refresh request with a newer catalog
  listeners.push((ch) => {
    if (ch.catalogRequestAt && window.__shimAnswer !== false) {
      setTimeout(() => local.set({ fontCatalog: { ...store.fontCatalog, updatedAt: Date.now() } }), 500);
    }
  });
}"""


def free_port(preferred):
    import socket
    for p in itertools.chain([preferred], range(preferred + 1, preferred + 50)):
        with socket.socket() as s:
            if s.connect_ex(("127.0.0.1", p)) != 0:
                return p
    raise RuntimeError("no free port")


class Bidi:
    def __init__(self, port):
        end = time.time() + 60
        while True:
            try:
                self.ws = websocket.create_connection(f"ws://127.0.0.1:{port}/session", timeout=30, suppress_origin=True)
                break
            except Exception:
                if time.time() > end:
                    raise
                time.sleep(0.5)
        self.ids = itertools.count(1)

    def call(self, method, **params):
        i = next(self.ids)
        self.ws.send(json.dumps({"id": i, "method": method, "params": params}))
        while True:
            m = json.loads(self.ws.recv())
            if m.get("id") == i:
                if m.get("type") == "error":
                    raise RuntimeError(f"{method}: {m.get('error')} {m.get('message')}")
                return m["result"]


class Session:
    def __init__(self, theme, port, out, locale='zh-CN', settings_path=None, dpr=None):
        self.theme, self.out, self.locale = theme, out, locale
        self.settings_path, self.dpr = settings_path or BACKUP, dpr
        self.profile = ROOT / ".tools" / "ff-profiles" / f"{time.strftime('%Y%m%d-%H%M%S')}-{theme}"
        self.profile.mkdir(parents=True)
        (self.profile / "user.js").write_text(
            f'user_pref("layout.css.prefers-color-scheme.content-override", {0 if theme == "dark" else 1});\n'
            'user_pref("browser.shell.checkDefaultBrowser", false);\n'
            'user_pref("datareporting.policy.dataSubmissionEnabled", false);\n', encoding="utf-8")
        self.port = free_port(port)
        self.proc = subprocess.Popen([str(FIREFOX), "-headless", "-no-remote", "-profile", str(self.profile),
                                      f"--remote-debugging-port={self.port}"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                     env={**os.environ, "MOZ_REMOTE_ALLOW_SYSTEM_ACCESS": "1"})
        try:
            self._setup()
        except BaseException:
            self.close()
            raise

    def _setup(self):
        self.b = Bidi(self.port)
        self.b.call("session.new", capabilities={})
        self.ctx = self.b.call("browsingContext.create", type="tab")["context"]
        families = sorted({l.strip() for l in FONTS.read_text(encoding="utf-8").splitlines() if l.strip()}, key=str.lower)
        if self.settings_path != BACKUP:  # README mode: the seeded settings' fonts are real, make sure they count as installed
            seeded = {f for sl in json.loads(Path(self.settings_path).read_text(encoding="utf-8"))["slots"].values() for f in (sl["latin"], sl["cjk"]) if f}
            families = sorted(set(families) | seeded, key=str.lower)
        self.settings = json.loads(Path(self.settings_path).read_text(encoding="utf-8"))
        manifest = json.loads((ROOT / "extension" / "manifest.json").read_text(encoding="utf-8"))
        seed = {"settings": self.settings, **({"notionLocale": self.locale} if self.locale else {}), "fontCatalog": {"version": 2, "updatedAt": int(time.time() * 1000), "families": families,
                                                                   "faces": real_faces.faces_for(sorted({f for sl in self.settings["slots"].values() for f in (sl["latin"], sl["cjk"]) if f}))}}
        self.b.call("script.addPreloadScript", functionDeclaration=SHIM.replace("__SEED__", json.dumps(seed)).replace("__VERSION__", json.dumps(manifest["version"])))
        self.viewport(784, 535, self.dpr)
        self.b.call("browsingContext.navigate", context=self.ctx, url=PAGE, wait="complete")
        time.sleep(1.0)

    def viewport(self, w, h, dpr=None):
        extra = {"devicePixelRatio": dpr} if dpr else {}
        self.b.call("browsingContext.setViewport", context=self.ctx, viewport={"width": w, "height": h}, **extra)
        time.sleep(0.3)

    def js(self, expr):
        r = self.b.call("script.evaluate", expression=f"(async () => JSON.stringify(await (async () => {{ {expr} }})()))()",
                        target={"context": self.ctx}, awaitPromise=True, resultOwnership="none")
        if r["type"] == "exception":
            raise RuntimeError(r["exceptionDetails"]["text"])
        v = r["result"].get("value")
        return None if v is None else json.loads(v)

    def shot(self, name):
        data = self.b.call("browsingContext.captureScreenshot", context=self.ctx, origin="viewport")["data"]
        (self.out / f"{(self.locale or 'nav')[:2]}-{self.theme}-{name}.png").write_bytes(base64.b64decode(data))

    def hover(self, selector):
        x, y = self.js(f"const r = document.querySelector({json.dumps(selector)}).getBoundingClientRect(); return [r.x + r.width / 2, r.y + r.height / 2];")
        self.b.call("input.performActions", context=self.ctx, actions=[{"type": "pointer", "id": "m", "parameters": {"pointerType": "mouse"},
                                                                         "actions": [{"type": "pointerMove", "x": int(x), "y": int(y)}]}])
        time.sleep(0.3)

    def leave(self):
        self.b.call("input.performActions", context=self.ctx, actions=[{"type": "pointer", "id": "m", "parameters": {"pointerType": "mouse"},
                                                                         "actions": [{"type": "pointerMove", "x": 700, "y": 500}]}])

    def set_settings(self, settings, slot):
        self.js("document.activeElement && document.activeElement.blur();")
        time.sleep(0.4)
        self.js(f"await window.__shim.local.set({{settings: {json.dumps(settings)}}}); localStorage.setItem('nfh.lastSlot', {json.dumps(slot)});"
                f"document.querySelector('[data-slot={slot}]').click();")
        time.sleep(0.5)

    def typed(self, selector, value):
        self.js(f"const e = document.querySelector({json.dumps(selector)}); e.focus(); e.value = {json.dumps(value)}; e.dispatchEvent(new Event('input', {{bubbles: true}}));")
        time.sleep(0.3)

    def overflow(self):
        return self.js("const p = document.getElementById('pane'); return [p.scrollHeight, p.clientHeight, document.documentElement.scrollWidth, document.documentElement.clientWidth];")

    def close(self):
        try:
            self.b.call("browser.close")
        except Exception:
            pass
        try:
            self.proc.wait(timeout=20)
        except subprocess.TimeoutExpired:
            self.proc.terminate()
            try:
                self.proc.wait(timeout=10)
            except subprocess.TimeoutExpired:
                self.proc.kill()
        shutil.rmtree(self.profile, ignore_errors=True)


class FxPage:
    """CDP-like adapter (eval/click_selector/type_text/key/mouse/call) over a Session, so check_settings.py runs offline."""
    KEYS = {"ArrowDown": "\ue015", "ArrowUp": "\ue013", "Enter": "\ue007", "Escape": "\ue00c", "Backspace": "\ue003", "Tab": "\ue004", "Space": " ", "ArrowRight": "\ue014", "ArrowLeft": "\ue012", "Home": "\ue011", "End": "\ue010"}

    def __init__(self, session):
        self.s = session

    def eval(self, expr):
        return self.s.js(f"return await (0, eval)({json.dumps(expr)});")

    def call(self, method, **params):
        if method == "Page.reload":
            self.s.b.call("browsingContext.navigate", context=self.s.ctx, url=PAGE, wait="complete")
            time.sleep(0.6)
        else:
            raise NotImplementedError(method)

    def _actions(self, source):
        self.s.b.call("input.performActions", context=self.s.ctx, actions=[source])

    def mouse(self, x, y, **_):
        self._actions({"type": "pointer", "id": "m", "parameters": {"pointerType": "mouse"}, "actions": [
            {"type": "pointerMove", "x": int(x), "y": int(y)}, {"type": "pointerDown", "button": 0}, {"type": "pointerUp", "button": 0}]})
        time.sleep(0.15)

    def click_selector(self, selector, index=0):
        pt = self.eval("(() => { const e = document.querySelectorAll(%s)[%d]; e.scrollIntoView({block: 'nearest'}); const r = e.getBoundingClientRect(); return [r.left + r.width / 2, r.top + r.height / 2]; })()" % (json.dumps(selector), index))
        self.mouse(*pt)

    def type_text(self, text):
        acts = []
        for ch in text:
            acts += [{"type": "keyDown", "value": ch}, {"type": "keyUp", "value": ch}]
        self._actions({"type": "key", "id": "k", "actions": acts})
        time.sleep(0.1)

    def mouse_move(self, x, y):
        self._actions({"type": "pointer", "id": "m", "parameters": {"pointerType": "mouse"}, "actions": [{"type": "pointerMove", "x": int(x), "y": int(y)}]})

    def key(self, key, code=None, vk=None, modifiers=0, text=None):
        v = self.KEYS[key]
        self._actions({"type": "key", "id": "k", "actions": [{"type": "keyDown", "value": v}, {"type": "keyUp", "value": v}]})
        time.sleep(0.1)


def with_slot(base, slot, **kw):
    s = json.loads(json.dumps(base))
    s["slots"][slot].update(kw)
    return s


def run_theme(theme, port, out, report, locale='zh-CN'):
    s = Session(theme, port, out, locale)
    try:
        base = s.settings
        states = {}

        def record(name):
            s.shot(name)
            states[name] = s.overflow()

        record("1-default")
        s.viewport(1100, 760)
        s.shot("1b-default-large")
        s.viewport(784, 535)
        s.set_settings(with_slot(base, "serif", size=20), "serif")
        record("2-serif-size20")
        s.set_settings(with_slot(base, "code", size=100), "code")
        record("3-code-100")
        s.set_settings(base, "default")
        s.typed("#cjk", "wen")
        record("4-combo-open")
        s.set_settings(base, "mono")
        s.typed("#latin", "Zoe Fakefont Mono")
        s.js("document.activeElement.blur();")
        s.typed("#size", "5")
        record("5-badge-invalid")
        s.set_settings(base, "default")
        s.js("document.getElementById('open-about').click();")
        time.sleep(0.4)
        record("6-about")
        s.js("document.getElementById('modal-close').click();")
        time.sleep(0.3)
        s.set_settings({**base, "enabled": False}, "default")
        record("7-disabled")
        s.set_settings(base, "default")
        s.hover('[data-slot="serif"]')
        record("8-nav-hover")
        s.leave()
        s.set_settings(base, "typography")
        record("9-settings-pane")
        s.hover('.group-row:nth-child(1) .group-label')
        time.sleep(0.6)
        record("10-popover-row1")
        s.hover('.group-row:nth-child(2) .group-label')
        time.sleep(0.6)
        record("11-popover-row2")
        s.leave()
        s.viewport(1100, 760)
        s.shot("12-settings-large")
        s.viewport(784, 535)
        ic = lambda color, background: {**base, "inlineCode": {"color": color, "background": background}}
        s.set_settings(base, "code")
        record("13-code-inline-default")
        s.set_settings(ic("inherit", "none"), "code")
        record("14-code-inline-inherit-none")
        s.set_settings(ic("blue", "gray"), "code")
        record("15-code-inline-blue-gray")
        s.js("document.querySelector('#ic-color .swatch[aria-checked=true]').focus();")
        fx = FxPage(s)
        fx.key("ArrowRight")
        fx.key("ArrowLeft")
        time.sleep(0.6)
        record("16-code-swatch-tooltip")
        s.leave()
        s.set_settings(ic("inherit", "none"), "code")
        s.viewport(1100, 760)
        s.shot("17-code-inline-large")
        s.viewport(784, 535)
        mono_on = {**base, "typography": {**base.get("typography", {}), "inlineCodeMono": True}}
        s.set_settings(mono_on, "typography")
        record("19-settings-inline-mono-on")
        edit_on = {**mono_on, "editing": {"trimDoubleClickSpace": True}}
        s.set_settings(edit_on, "typography")
        record("20-settings-editing-on")
        report[f"{locale[:2]}-{theme}"] = states
    finally:
        s.close()


README_SETTINGS = ROOT / "test-artifacts" / "user-settings-backup-20261208-v070.json"


def frame_readme_shot(raw):
    """Rounded corners (20 device px), 2 px border rgba(0,0,0,.10), soft drop shadow, transparent 48 px padding."""
    from PIL import Image, ImageChops, ImageDraw, ImageFilter
    img = Image.open(io.BytesIO(raw)).convert("RGBA")
    w, h = img.size
    pad, radius = 48, 20
    mask = Image.new("L", (w, h), 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, w - 1, h - 1), radius=radius, fill=255)
    img.putalpha(ImageChops.multiply(img.getchannel("A"), mask))
    border = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    ImageDraw.Draw(border).rounded_rectangle((0, 0, w - 1, h - 1), radius=radius, outline=(0, 0, 0, 26), width=2)
    img = Image.alpha_composite(img, border)
    canvas = Image.new("RGBA", (w + 2 * pad, h + 2 * pad), (0, 0, 0, 0))
    shadow = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
    sm = Image.new("L", canvas.size, 0)
    sm.paste(mask.point(lambda v: int(v * 0.16)), (pad, pad + 8))
    shadow.putalpha(sm.filter(ImageFilter.GaussianBlur(12)))
    canvas = Image.alpha_composite(canvas, shadow)
    canvas.alpha_composite(img, (pad, pad))
    return canvas


def run_readme(port):
    assets = ROOT / "assets"
    for locale, name in (("en", "screenshot-en.png"), ("zh-CN", "screenshot-zh.png")):
        s = Session("light", port, ROOT / "test-artifacts", locale, settings_path=README_SETTINGS, dpr=2)
        try:
            s.js("localStorage.setItem('nfh.lastSlot', 'serif'); document.querySelector('[data-slot=serif]').click(); document.activeElement && document.activeElement.blur();")
            s.leave()
            s.js("await document.fonts.ready; await new Promise((r) => requestAnimationFrame(() => requestAnimationFrame(r)));")
            time.sleep(0.6)
            state = s.js("return {title: document.getElementById('slot-title').textContent, focus: document.activeElement && document.activeElement.tagName, "
                         "badges: [...document.querySelectorAll('.badge')].filter(b => !b.hidden).length, toast: document.getElementById('toast').classList.contains('show'), "
                         "tip: document.getElementById('tooltip').classList.contains('show'), lists: [...document.querySelectorAll('.list')].filter(l => !l.hidden).length, dpr: devicePixelRatio, "
                         "lang: document.documentElement.lang, serif: [document.getElementById('latin').value, document.getElementById('cjk').value, document.getElementById('size').value]}")
            print(locale, state)
            data = s.b.call("browsingContext.captureScreenshot", context=s.ctx, origin="viewport")["data"]
            out = frame_readme_shot(base64.b64decode(data))
            out.save(assets / name, optimize=True)
            print(name, out.size, round((assets / name).stat().st_size / 1024, 1), "KB")
        finally:
            s.close()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=9444)
    ap.add_argument("--readme", action="store_true", help="render the README hero screenshots into assets/ instead of the review set")
    a = ap.parse_args()
    if a.readme:
        run_readme(a.port)
        return
    out = ROOT / "test-artifacts" / "design" / time.strftime("%Y%m%d-%H%M%S")
    out.mkdir(parents=True)
    report = {}
    for locale in ("zh-CN", "en"):
        for theme in ("light", "dark"):
            run_theme(theme, a.port, out, report, locale)
    (out / "report.json").write_text(json.dumps(report, indent=1), encoding="utf-8")
    print("saved to", out)
    for t, st in report.items():
        for n, (sh, ch, sw, cw) in st.items():
            print(f"{t} {n}: pane scroll {sh}/{ch}{' (SCROLLS)' if sh > ch else ''}; h-scroll {'YES' if sw > cw else 'no'}")


if __name__ == "__main__":
    main()
