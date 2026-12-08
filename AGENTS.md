# Notion Font Helper: dev notes

Unpacked MV3 Chrome extension that Notion Desktop loads via its hidden extension feature. Plain JS, no build step, no npm deps, no remote resources, no inline scripts.

## Layout

- `extension/manifest.json`: MV3; action popup = settings page (Notion opens it in a BrowserWindow); content script at `document_start` on `*.notion.so`/`*.notion.com`.
- `extension/shared/fonts.js`: UMD (content script, settings page, node). Stacks, **selectors (`SELECTORS`, the one place to edit)**, `normalizeSettings`, `quoteFamily`, `buildStack`, `buildCss`.
- `extension/content/content.js`: injects `<style id="notion-font-helper">`, live updates, font catalog via `queryLocalFonts()`.
- `extension/settings/`: Chinese settings UI (custom comboboxes, preview, import/export).
- `tools/nfh.py`: install/uninstall/status/debug-menu CLI (stdlib only, system Python via `py -3`).
- `tools/dev/`: `cdp.py`, `notion_debug.py`, `verify.py`, `make_icons.py` (run with `.venv`).
- `tests/`: `fonts.test.js` (node --test), `test_nfh.py` (unittest, temp dirs only).
- `research/`, `.tools/`, `.venv/`, `test-artifacts/`: gitignored. `.tools/node/` is portable Node.

## Tests

```
.tools\node\node.exe --test tests/
py -3 -m unittest discover -s tests -v
```

## Why the selectors look like this

Notion applies page fonts as React inline styles (never `!important`), so CSS matches on the stack signature inside `style`:
`Lyon-Text` (serif), `iawriter-mono` (mono), `Segoe UI Variable` (default sans), `SFMono-Regular` (code). Never use bare `Segoe UI` (the emoji stack contains `Segoe UI Emoji`).
`.notion-page-content` carries an inline family only for serif/mono pages; default-page body inherits sans, so the default slot targets `.notion-page-content` without those signatures plus title/headings with the sans signature. UI (`.notion-page-controls`, topbar, sidebar) must stay untouched. Selectors are validated live with `tools/dev/verify.py`.

## Tools

```
py -3 tools\nfh.py status | install [--dev-link] [--debug-menu] | uninstall | debug-menu on|off
.venv\Scripts\python.exe tools\dev\notion_debug.py launch|close|status
.venv\Scripts\python.exe tools\dev\verify.py
```

## Rules

- Never kill Notion processes; never send OS-level keyboard/mouse input (CDP `Input.*` only).
- `nfh.py` write commands only run with Notion fully quit; tests never touch `%APPDATA%\Notion`.
- Always close the debug port at the end of a session (`notion_debug.py close`).
- Never commit `research/`.
- User-facing text is zh-CN; code identifiers and this file are English.
