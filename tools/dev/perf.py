r"""Style-recalc cost of our CSS: scripted scroll of the test page with and without all four slots set.

  .venv\Scripts\python.exe tools\dev\perf.py [--rounds 3]
"""
import argparse
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import cdp  # noqa: E402
import verify as V  # noqa: E402

SCROLL = """(async () => { const f = %s; const s = f.querySelector('.notion-scroller'); const max = s.scrollHeight - s.clientHeight;
  for (let r = 0; r < 3; r++) { for (let i = 0; i <= 30; i++) { s.scrollTop = max * i / 30; await new Promise(res => setTimeout(res, 30)); }
  for (let i = 30; i >= 0; i--) { s.scrollTop = max * i / 30; await new Promise(res => setTimeout(res, 30)); } } return max; })()""" % V.VISIBLE_FRAME


def metric(c, name):
    return {m["name"]: m["value"] for m in c.call("Performance.getMetrics")["metrics"]}[name]


def run(c):
    keys = ("RecalcStyleDuration", "RecalcStyleCount", "LayoutDuration", "TaskDuration")
    before = {k: metric(c, k) for k in keys}
    c.eval(SCROLL)
    return {k: round(metric(c, k) - before[k], 4) for k in keys}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--rounds", type=int, default=3)
    ap.add_argument("--page-title", default="Notion Font Helper 测试页")
    a = ap.parse_args()
    c, _ = cdp.active_page()
    V.require_test_page(c, a.page_title)
    original = c.eval_isolated("chrome.storage.local.get('settings').then(r => r.settings || null)")
    c.call("Performance.enable")
    res = {"without": [], "with": []}
    try:
        for _ in range(a.rounds):
            for label, s in (("without", None), ("with", V.ALL)):
                V.set_storage(c, s)
                time.sleep(0.5)
                res[label].append(run(c))
    finally:
        V.set_storage(c, original)
        c.eval(f"{V.SCROLL_JS % V.VISIBLE_FRAME}(0, 0)")
    for label, rows in res.items():
        avg = {k: round(sum(r[k] for r in rows) / len(rows), 4) for k in rows[0]}
        print(label, avg)
    print(json.dumps(res))


if __name__ == "__main__":
    main()
