"""Paste HTML/markdown/text into the focused Notion editor via a synthetic ClipboardEvent (test page only)."""
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import cdp  # noqa: E402

PASTE_JS = """((html, text) => { const dt = new DataTransfer(); if (html) dt.setData('text/html', html); dt.setData('text/plain', text || '');
  const t = document.activeElement; t.dispatchEvent(new ClipboardEvent('paste', {clipboardData: dt, bubbles: true, cancelable: true}));
  return t.tagName + '.' + t.className.toString().slice(0, 30); })(%s, %s)"""


def paste(c, html=None, text=""):
    return c.eval(PASTE_JS % (json.dumps(html), json.dumps(text)))


if __name__ == "__main__":
    c, _ = cdp.active_page()
    src = Path(sys.argv[1]).read_text(encoding="utf-8")
    print(paste(c, html=src if sys.argv[1].endswith(".html") else None, text=src if not sys.argv[1].endswith(".html") else ""))
    time.sleep(1.5)
