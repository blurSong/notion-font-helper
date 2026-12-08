"""Minimal CDP client for the Notion debug port (needs websocket-client; use .venv).

CLI: cdp.py [--port 9333] targets | eval <js> | isolated <js> | shot <file.png>
"""
import argparse
import base64
import collections
import itertools
import json
import sys
import time
import urllib.request

import websocket

PORT = 9333
PAGE_URL = "app.notion.com"


def http_json(port, path):
    return json.load(urllib.request.urlopen(f"http://127.0.0.1:{port}{path}", timeout=5))


def list_targets(port=PORT):
    return http_json(port, "/json/list")


class CDP:
    def __init__(self, ws_url, timeout=30):
        self.ws = websocket.create_connection(ws_url, timeout=timeout, suppress_origin=True)
        self.ids = itertools.count(1)
        self.events = collections.deque()
        self._contexts = {}

    def close(self):
        self.ws.close()

    def call(self, method, **params):
        i = next(self.ids)
        self.ws.send(json.dumps({"id": i, "method": method, "params": params}))
        while True:
            msg = json.loads(self.ws.recv())
            if msg.get("id") == i:
                if "error" in msg:
                    raise RuntimeError(f"{method}: {msg['error']}")
                return msg["result"]
            if "method" in msg:
                self.events.append(msg)

    def pump(self, seconds=0.3):
        """Collect pending events for a short while."""
        old = self.ws.gettimeout()
        self.ws.settimeout(seconds)
        try:
            while True:
                self.events.append(json.loads(self.ws.recv()))
        except (websocket.WebSocketTimeoutException, TimeoutError):
            pass
        finally:
            self.ws.settimeout(old)

    def eval(self, expr, context_id=None):
        params = dict(expression=expr, returnByValue=True, awaitPromise=True)
        if context_id is not None:
            params["contextId"] = context_id
        r = self.call("Runtime.evaluate", **params)
        if "exceptionDetails" in r:
            d = r["exceptionDetails"]
            raise RuntimeError((d.get("exception") or {}).get("description") or d.get("text"))
        return r["result"].get("value")

    def isolated_contexts(self):
        """Execution contexts of content scripts (type 'isolated'), via Runtime.enable replay."""
        self.call("Runtime.enable")
        self.pump()
        while self.events:
            e = self.events.popleft()
            if e.get("method") == "Runtime.executionContextCreated":
                c = e["params"]["context"]
                self._contexts[c["id"]] = c
            elif e.get("method") == "Runtime.executionContextDestroyed":
                self._contexts.pop(e["params"]["executionContextId"], None)
            elif e.get("method") == "Runtime.executionContextsCleared":
                self._contexts.clear()
        return [c for c in self._contexts.values() if (c.get("auxData") or {}).get("type") == "isolated"]

    def extension_context(self, name="Notion Font Helper"):
        ctxs = self.isolated_contexts()
        for c in ctxs:
            if c.get("name") == name or c.get("origin", "").startswith("chrome-extension://"):
                return c["id"]
        raise RuntimeError(f"extension isolated world not found; isolated contexts: {[c.get('name') for c in ctxs]}")

    def eval_isolated(self, expr, name="Notion Font Helper"):
        return self.eval(expr, context_id=self.extension_context(name))

    def screenshot(self, path=None):
        data = base64.b64decode(self.call("Page.captureScreenshot", format="png")["data"])
        if path:
            with open(path, "wb") as f:
                f.write(data)
        return data

    def mouse(self, x, y, button="left", click_count=1):
        self.call("Input.dispatchMouseEvent", type="mouseMoved", x=x, y=y)
        self.call("Input.dispatchMouseEvent", type="mousePressed", x=x, y=y, button=button, clickCount=click_count)
        self.call("Input.dispatchMouseEvent", type="mouseReleased", x=x, y=y, button=button, clickCount=click_count)

    def click_selector(self, selector, index=0):
        pt = self.eval(
            "(()=>{const e=document.querySelectorAll(%s)[%d];if(!e)return null;"
            "e.scrollIntoView({block:'center'});const r=e.getBoundingClientRect();"
            "return [r.left+r.width/2,r.top+r.height/2]})()" % (json.dumps(selector), index))
        if not pt:
            raise RuntimeError(f"selector not found: {selector}")
        self.mouse(*pt)

    def mouse_move(self, x, y):
        self.call("Input.dispatchMouseEvent", type="mouseMoved", x=x, y=y)

    def key(self, key, code=None, vk=None, modifiers=0, text=None):
        base = dict(key=key, modifiers=modifiers)
        if code:
            base["code"] = code
        if vk:
            base["windowsVirtualKeyCode"] = vk
        if text is not None:
            self.call("Input.dispatchKeyEvent", type="keyDown", text=text, **base)
        else:
            self.call("Input.dispatchKeyEvent", type="rawKeyDown", **base)
        self.call("Input.dispatchKeyEvent", type="keyUp", **base)

    def type_text(self, text):
        self.call("Input.insertText", text=text)


def active_page(port=PORT, match=PAGE_URL):
    """Connect to the visible (preferably focused) page target on app.notion.com."""
    cands = [t for t in list_targets(port) if t["type"] == "page" and match in t["url"]]
    if not cands:
        raise RuntimeError("no app.notion.com page target")
    best = None
    for t in cands:
        c = CDP(t["webSocketDebuggerUrl"])
        try:
            vis = c.eval("document.visibilityState === 'visible'")
            focus = c.eval("document.hasFocus()")
        except Exception:
            c.close()
            continue
        score = (vis, focus)
        if best is None or score > best[0]:
            if best:
                best[1].close()
            best = (score, c, t)
        else:
            c.close()
    if best is None:
        raise RuntimeError("could not attach to any page target")
    return best[1], best[2]


def wait_for_port(port=PORT, timeout=60):
    end = time.time() + timeout
    while time.time() < end:
        try:
            return http_json(port, "/json/version")
        except Exception:
            time.sleep(0.5)
    raise TimeoutError(f"debug port {port} did not come up")


def browser_close(port=PORT):
    ws = websocket.create_connection(http_json(port, "/json/version")["webSocketDebuggerUrl"], timeout=10, suppress_origin=True)
    try:
        ws.send(json.dumps({"id": 1, "method": "Browser.close"}))
        try:
            ws.recv()
        except Exception:
            pass
    finally:
        try:
            ws.close()
        except Exception:
            pass


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--port", type=int, default=PORT)
    p.add_argument("cmd", choices=["targets", "eval", "isolated", "shot"])
    p.add_argument("arg", nargs="?")
    a = p.parse_args()
    if a.cmd == "targets":
        for t in list_targets(a.port):
            print(t["type"], t["url"][:100], t.get("title", ""))
        return
    c, _ = active_page(a.port)
    if a.cmd == "eval":
        print(json.dumps(c.eval(a.arg), ensure_ascii=False, indent=1))
    elif a.cmd == "isolated":
        print(json.dumps(c.eval_isolated(a.arg), ensure_ascii=False, indent=1))
    else:
        c.screenshot(a.arg or "shot.png")
        print("saved", a.arg or "shot.png")


if __name__ == "__main__":
    sys.exit(main())
