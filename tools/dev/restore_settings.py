r"""Write test-artifacts/user-settings-backup-*.json back into chrome.storage.local and read it back."""
import glob
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import cdp  # noqa: E402

path = sys.argv[1] if len(sys.argv) > 1 else sorted(glob.glob(str(Path(__file__).resolve().parents[2] / "test-artifacts" / "user-settings-backup-*.json")))[-1]
bak = json.load(open(path, encoding="utf-8"))
c, _ = cdp.active_page()
c.eval_isolated("chrome.storage.local.set({settings: %s})" % json.dumps(bak))
cur = c.eval_isolated("chrome.storage.local.get('settings').then(r => r.settings)")
print("restored:", cur == bak)
