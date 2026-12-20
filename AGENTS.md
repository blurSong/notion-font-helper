# Notion Font Helper: dev notes

Unpacked MV3 Chrome extension that Notion Desktop loads via its hidden extension feature. Plain JS, no build step, no npm deps, no remote resources, no inline scripts.

## Layout

- `extension/manifest.json`: MV3; action popup = settings page (Notion opens it in a BrowserWindow); content script at `document_start` on `*.notion.so`/`*.notion.com`.
- `extension/shared/fonts.js`: UMD (content script, settings page, node). Stacks, **selectors (`SELECTORS`, the one place to edit)**, `normalizeSettings`, `quoteFamily`, `buildStack`, `buildCss`.
- `extension/shared/selection.js`: UMD (content script, node). Zero-flicker double-click trailing-space trimmer and word-granularity drag handler.
- `extension/content/content.js`: injects `<style id="notion-font-helper">`, live updates, font catalog via `queryLocalFonts()`, attaches `NFH_SEL.attachDoubleClickTrimmer`.
- `extension/settings/`: settings UI in zh-CN or English (`i18n.js` tables, custom comboboxes, preview, About dialog).
- `tools/nfh.py`: install/uninstall/status/debug-menu CLI (stdlib only, system Python via `py -3`).
- `tools/dev/`: `cdp.py`, `notion_debug.py`, `verify.py`, `verify_selection.py`, `make_icons.py` (run with `.venv`; also writes `installer/icon.ico`), `get_innosetup.py`, `build_installer.py`, `ci_installer_e2e.py` (CI only).
- `installer/`: `notion-font-helper.iss` (Inno Setup script, UTF-8 with BOM) + `nfh-code.iss` (Pascal Script, ASCII, `#include`d), `icon.ico`. `.github/workflows/build.yml` builds it.
- `tests/`: `fonts.test.js` and `selection.test.js` (node --test), `test_nfh.py` (unittest, temp dirs only), `test_installer.py` (builds the installer and runs it with `/NFHTEST`; skipped without ISCC).
- `research/`, `.tools/`, `.venv/`, `test-artifacts/`: gitignored. `.tools/node/` is portable Node.

## Tests

```
.tools\node\node.exe --test tests/
py -3 -m unittest discover -s tests -v
```

`test_installer.py` needs ISCC (see Installer below) and skips itself otherwise.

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
- Reply to the project owner in Chinese (zh-CN); code, comments and commit messages stay English.
- Public repo (https://github.com/blurSong/notion-font-helper): commit, merge and tag as `blurSong <40037074+blurSong@users.noreply.github.com>`. The machine's git identity uses a different email, so pass `-c user.name=blurSong -c user.email=40037074+blurSong@users.noreply.github.com` every time; do not change git config.
- The settings window is zh-CN or English depending on Notion's own language (`extension/settings/i18n.js`; both tables must keep identical key sets, checked by tests). CLI output, code comments and identifiers are English. READMEs: `README.md` (English) and `README.zh-CN.md`.

## Live-testing notes

- Extension ID (dev-link install): `pcgbealjblolhdgcfiehnndfomhdglop`. Settings window is `chrome-extension://<id>/settings/settings.html`; only the user can reopen it from Alt > 视图 > Extensions after a Notion restart.
- Content scripts are cached at load: `fonts.js`/`content.js` changes need a Notion restart. Iterate selectors by injecting CSS into the main world, then restart once.
- Test page: private page "Notion Font Helper 测试页" (all block types, inline database with table/board/gallery/list views, row with body for side peek). `tools/dev/verify.py` aborts unless the visible frame's title equals `--page-title`.
- Window visibility: launch with `notion_debug.py launch --keep-visible`. Without it a bottomed window goes `visibilityState=hidden`: timers throttle and Notion stops rendering off-screen blocks (census shrinks, latency probes fail). With the flag the window stays visible at the bottom; `notion_debug.py bottom` re-pushes it without activating.
- Notion has virtual tabs inside one page target: hidden tabs keep their `.notion-frame`/`.notion-topbar` under `[aria-hidden=true]`; always scope to the visible one. Long pages virtualize blocks, so the census scrolls.
- Page style menu: 操作 > 外观和布局 > 默认/衬线体/等宽体. Clicking an already-selected DB view tab opens its options menu.
- Scripts: `verify.py` (oracle: 3 styles x scenarios a_all/b_code/c_serif/d_disabled, DB views, "…" menu, side peek, update latency), `check_settings.py` (settings window), `perf.py`, `shots.py` (frame-clipped real-font screenshots), `blocks.py`/`paste.py` (build test page).
- Selector rationale (validated, all PASS): page-font elements carry or inherit `Lyon-Text`/`iawriter-mono` from `.notion-page-content`, titles/headings carry the page stack in `.notion-page-block`/`h*`; default pages are `.notion-page-content` without those signatures and without `Comic Sans MS` (comic stack also contains `Segoe UI Variable`). UI with inline sans (`.notion-page-controls`, topbar) is not matched.
- Untested: presentation mode, page hover previews of default-style pages (indistinguishable from UI sans).
- v0.7.0 live: Notion pages are on `app.notion.com` and, for the zh-CN user, `<html lang>` is really `zh` (plus Notion's inline stacks contain "PingFang SC"/"Songti SC", so the variant resolves to `zh-CN`, stored as `notionLocale`). With zh-CN the injected `style#notion-font-helper` was byte-identical to the v0.6.3 `buildCss` output (checked by running the v0.6.3 `fonts.js` in node on the stored settings and faces).
- Simulating other Notion languages without touching the user's data: in the page's main world set `document.documentElement.lang = 'en'` (en) or append `<div id="nfh-tc-probe" style="display:none;font-family:'PingFang TC'">` and set `lang = 'zh'` (zh-TW); remove the probe and set `lang = 'zh'` again to return to zh-CN (setting the same value still queues the mutation). The content script rewrites `notionLocale`, rebuilds the CSS, and the open settings window switches language live (en only for non-zh locales).
- Live `check_settings.py`: "Space on the header row toggles it OFF" fails over CDP (a synthetic Space keyDown does not activate the button; Enter does, and it passes in the Firefox harness with real key actions), so 86/87 is the expected live result.

## Font-size selectors (v0.2.0, schemaVersion 2)

`.notion-page-content` always carries an inline px `font-size` (default 16/14, serif 17/15, mono 15/14; second = small text). Headings (em), inline code and code blocks (85%) derive from it, so we override the container where Notion sets it: `<container>[style*="font-size: Npx"]` for the normal and the small value, small = size * small/normal (`SIZE_SPEC`, `SIZE_CONTAINERS` in `fonts.js`). The page title (fixed 40/32px, outside the container) and database cells (fixed px) stay put. Code slot size is a percent applied on `SFMono-Regular` elements. A size equal to Notion's own value emits no rule. `verify.py` checks it with the size oracle (relative/fixed/ambiguous classification from the three baselines, scenario default=20, serif=20, mono=18, code=100, also on small-text pages); not yet run live.

Live findings (v0.2.0): Notion's menu label is 小字号 (操作 > 外观和布局). Simple-table cell text (`.notion-table-cell-text`) carries its own inline px size that is always container - 2px, so it gets `calc(1em - 2px)` under each page container (verify classifies such elements as `offset`). Database cells/toolbars, the page title (40/32px) are fixed and untouched. `verify.py` rel tolerance is 0.3% (offset elements differ from a pure ratio by ~0.8%).

## Offline settings-page work (v0.3.0)

`tools/dev/settings_preview.py` renders the real `settings.html` in OUR OWN headless Firefox (WebDriver BiDi, fresh profile under `.tools/ff-profiles/`, `-no-remote`, closed via BiDi `browser.close`; needs `MOZ_REMOTE_ALLOW_SYSTEM_ACCESS=1` for setViewport) with a dev-only `chrome.*` shim, and writes light/dark screenshots to `test-artifacts/design/<ts>/`. `check_settings.py --firefox` runs the same checks as the live CDP mode against that shim. Never use Edge/Chrome/Prisma and never kill the user's Firefox: always close the session you started (a crashed run can leave an instance that holds the single BiDi session; close it through its own Popen handle).

## Typography rules (v0.4.0, schemaVersion 3)

`settings.typography = {cjkPunctuation, cjkLighterWeights}` (default on). `fonts.js` `buildStacks(settings, faces)` generates `@font-face` rules over `local()` names from `fontCatalog.faces` (catalog v2: `{family: [[fullName, postscriptName, style]]}`): `"NFH Punct <slot>"` (unicode-range limited to the seven ambiguous-width punctuation marks, only when latin and cjk are both set) and `"NFH CJK <slot>"` (weight ranges that map a missing CJK weight to the next lighter face, bold requests never below 500). Stack: `[Punct], latin, [CJK], cjk, Notion fallback`. Without faces the output equals v0.3.2. The settings window injects the same CSS (`#nfh-face`) for real previews. `verify.py --probe` checks the result with `CSS.getPlatformFontsForNode` on probe elements appended outside React; `tools/dev/real_faces.py` builds realistic faces from installed font files (fontTools) for the Firefox harness.

## Settings window v0.5.0

UI-only revision: header row `#enabled` is the master switch (whole row, `role=switch`); while OFF every pane control is `disabled`, nav items are `aria-disabled`, only 刷新字体列表 / 关于 work, so `check_settings.py` runs with the switch ON. Nav items have no summaries. The `typography` nav id is shown as 「设置」 (section 混合排版, custom tooltips via `data-tip`, `#tooltip`). Import/export was removed; 关于 modal renders `GITHUB_URL` (set to the GitHub repo; empty would show "—") at the top of `settings.js`. Settings-window links must be plain same-window `<a href>` (no `target=_blank` / `window.open`): from the Notion 7.46.1 main bundle, a navigation guard on every webContents (`will-navigate`) sends non-Notion http(s) URLs to `shell.openExternal`, while the extension popup has no window-open handler, so `target=_blank` would open a bare Electron window. `fonts.js`/`content.js` and the storage schema are unchanged.

## Small-text size (v0.6.0)

Small-text pages no longer use Notion's per-style ratios: with a size U set, the container rule for `[style*="font-size: <notionSmall>px"]` outputs `Math.round(U * SMALL_RATIO)` (0.875, integer px). `SIZE_SPEC.notionSmall` is still needed as the selector value. The settings size row is just the label 「字号 (px)」/「字号 (%)」 plus the stepper (no unit span, no note). `verify.py` expects `round(U*0.875)` as the container target on small-text pages.

## Notion language and per-locale fallback stacks (v0.7.0)

Notion web writes the first two letters of its locale to `<html lang>` (setDocumentLanguage in app-dd8e6f42ee4c8854.js), so zh-CN and zh-TW both give "zh"; Notion Desktop never passes its language to Chromium, so `navigator.language` is only a fallback. `content.js` resolves the locale with `NFH.resolveLocale(lang, variant, previous)` (the variant `TC`/`SC` comes from Notion's own inline stacks containing "PingFang TC/SC" or "Songti TC/SC"), stores it as `notionLocale` in `chrome.storage.local` only when it changes, and rebuilds the CSS. The fallback stacks appended to our font stacks come from `NFH.notionStacks(locale)`: the base table plus ja-JP / ko-KR / zh-CN / zh-TW overrides copied verbatim from module 699422 in `research/web/chunks/99676-72ff9b265712ce42.js` (quirks such as the duplicated Helvetica and ko-KR's missing space are kept). Unknown locale (not detected yet) = zh-CN, so older behaviour is unchanged. The settings window reads `notionLocale` for its language (`uiLanguage`) and re-renders live on change.

## Notion's extension switches and updates (checked in the 7.46.1 main bundle)

- Production Notion loads `<userData>\extensions\*` at startup only when both switches are true: `appState.preferences.isChromeExtensionsEnabled` in `state.json` (set by `nfh.py install`) and `secure.preferences.isChromeExtensionsAllowed`, set by the Debug menu's "Extensions Enabled" checkbox and stored in `state.blob`, encrypted with Electron safeStorage (unreadable for our tools). Notion deletes `state.blob` when every secure preference is undefined or decryption fails, so a missing file means the switch is off. `nfh.py status` prints `off (state.blob not found)` or `cannot tell (state.blob is encrypted)`; `install` without `--debug-menu` warns when the file is missing.
- Desktop updates (electron-updater, per-user install in `%LOCALAPPDATA%\Programs\Notion`) replace only the program folder. userData keeps the extension copy, both switches and our settings (`Partitions\notion\Local Extension Settings\<id>`; the manifest has no `key`, so the unpacked-extension ID derives from the install path and stays the same). Not yet observed across a real desktop update: Notion was 7.46.1 from v0.1.0 to v0.7.0.
- Notion's page code updates independently of the desktop version: in production the main process polls `assetCache.checkForUpdates()` every 30 minutes and applies new client versions, so selectors can break without a desktop update.

## Inline code (v0.8.0, schemaVersion 4)

- Notion renders inline code as ONE span whose inline style is `font-family:"SFMono-Regular", Menlo, …;line-height:normal;background:var(--ca-bacIntTra);color:var(--c-redTexSec);border-radius:4px;font-size:85%;padding:0.2em 0.4em;position:relative;bottom:0.065em` (module 150238; database cells serialize it with spaces and an unquoted SFMono-Regular). A user color replaces that span's own `color`/`background` var (no nesting) and also appends `fill:var(--c-<abbr>TexSec);isolation:auto` (v0.8.5: explicitly red-colored inline code has `color:var(--c-redTexSec)` plus `fill:var(--c-redTexSec)`, whereas uncolored default inline code never has `fill:`). Resetting colored inline code to Notion's "Default text" leaves `color:var(--c-texPri)` + `isolation:auto`; the color rule leaves it alone.
- `settings.inlineCode = {color, background}`; 'default' = Notion's look and emits nothing. color: default / inherit / gray…red; background: default / none / gray…red. Rules use Notion's own variables with light-theme fallbacks (`var(--c-<abbr>TexSec, hex)`, `var(--ca-<abbr>BacSecTra, hex)`), so dark mode follows; 'none' = `background: none` plus 0.25em horizontal padding. `SELECTORS.inlineCodeColor` matches `--c-redTexSec` with `:not([style*="fill:"])` and `inlineCodeBackground` matches `--ca-bacIntTra`, so user-colored properties (including red) stay. `PALETTE` (fonts.js) holds the hex values from research/web/77281-f6c7fffcc9c9d5a0.css for the settings swatches.
- `settings.typography.inlineCodeMono` (default false): `SELECTORS.inlineCodeFont` = `.notion-page-content span[style*="SFMono-Regular"]:not(.notion-code-block *)` gets the mono slot's stack (or `notionStacks(locale).mono`), emitted after the slot font rules. Code blocks: root `div.notion-code-block`, text in `div.content-editable-leaf-rtl` with inline SFMono; no code-block element carries the inline-code variables.
- Theme variables are scoped by the `notion-light-theme` / `notion-dark-theme` class (outer div and `.notion-app-inner`); swapping it in the test instance's page simulates dark mode without touching the owner's setting.
- Settings UI: Code tab row 行内代码 with two 11-swatch radiogroups (text, background) aligned with the font inputs; 设置 page section 样式 with the inline-mono switch (no tooltip). With everything at its defaults the injected CSS is byte-identical to v0.7.0 (checked live).
- `verify.py --inline-code` (S0–S3 + simulated dark) and `--inline-mono` (platform fonts); the size oracle treats SFMono elements in page content as code-relative (table and database cells too); code outside `.notion-page-content` (side-peek properties panel) is expected untouched. Full live run: 46 PASS. Live `check_settings.py` was not run for v0.8.0 (offline Firefox harness 150/150).

## Installer (v0.8.1)

- Windows installer built with Inno Setup 7.1.1, pinned (URL + SHA256 in `tools/dev/get_innosetup.py`; the vendor signature is Pyrsys B.V.). Install it portable with `py -3 tools\dev\get_innosetup.py .tools\innosetup` (add `--installer <exe>` if Python cannot download it); CI installs it into `%RUNNER_TEMP%`. Build: `py -3 tools\dev\build_installer.py` writes `dist\NotionFontHelper-Setup-<manifest version>.exe` and `.sha256`. Run ISCC from Python, or with `MSYS2_ARG_CONV_EXCL=*` in Git Bash, which otherwise rewrites `/D...` options.
- No admin, no Python, no PowerShell or helper executables (AV heuristics): all logic is Pascal Script in `installer/nfh-code.iss`. It edits `state.json` as raw bytes with a small JSON scanner (BOM, CRLF and non-ASCII pass through; edits are splices: insert after `{`, replace a value with `true`, remove a member with one adjacent comma), backs it up to `nfh-backups\`, writes `state.json.nfh-tmp` and swaps it in with MoveFileExW. Same semantics as `nfh.py`: sets `isChromeExtensionsEnabled`, optionally `isDebugMenuEnabled`, drops our name from `disabledExtensions`, replaces the extension folder (a dev-link junction is removed as a link only). Notion's second switch (`state.blob`) cannot be set; the finish page explains the Debug menu steps.
- Hidden parameters: `/NFHTEST=<dir>` uses `<dir>` as the Notion data folder, skips the Notion-running check and makes Setup non-uninstallable (tests never touch the machine); `/DEBUGMENU=on|off` overrides the Debug menu option (silent installs); `/NFHSHOWLAUNCH=1` (only with `/NFHTEST`) shows the "Open Notion" checkbox for screenshots (never press Finish then). `tools/dev/installer_shots.py` (run with `.venv`) drives the real wizard in test mode with window messages only, captures it with PrintWindow into `test-artifacts/installer/<timestamp>/` and kills its own setup processes by PID. Exit codes: 1 = state.json or the Notion folder is unusable, 7 = Notion is running / the edit failed.
- `tools/dev/ci_installer_e2e.py` does a real install, reinstall and uninstall and only runs on GitHub Actions (it refuses if `%APPDATA%\Notion` exists).
- Release: bump `extension/manifest.json`, commit, create an annotated tag `vX.Y.Z` whose message is the release notes (`git tag -a vX.Y.Z`), push main and the tag. `.github/workflows/build.yml` tests, builds, checks the tag against the manifest version and publishes the exe and `.sha256` to GitHub Releases with `--notes-from-tag`. The exe is not code-signed (SmartScreen warns; the READMEs say how to proceed). Actions are pinned to commit SHAs.

## Double-click trailing space (v0.8.2, schemaVersion 5)

- `settings.editing = {trimDoubleClickSpace}` (default false), controlled by the master switch, Settings page section 编辑 / Editing (no CSS impact; defaults emit CSS byte-identical to v0.7.0).
- `extension/shared/selection.js` (`NFH_SEL.attachDoubleClickTrimmer`) trims trailing horizontal whitespace (`TRAILING_SPACE`, excluding line breaks and zero-width chars) on double-click and double-click-drag in both DOM and `<input>`/`<textarea>`, skipping pure-space selections, triple-clicks, modifiers, and unrelated UI targets. Notion wraps inline code in `<div class="notion-inline-code-container" style="display:inline">`, so `isBarrier` lets `display: inline` block-tag wrappers pass so selection ends cleanly inside the inline-code span.
- Zero-flicker timing: Chromium paints `"word "` on the 2nd `mousedown` (80–120ms before `mouseup`). Trimming on `requestAnimationFrame` (with capture `selectionchange` and `setTimeout(0)` fallbacks) runs inside `BeginMainFrame` before Paint, so zero frames of the trailing space are painted and Notion's `selectionchange` never sees it. Because mutating selection mid-click resets Blink's `kWord` drag granularity to `kCharacter` (and `e.preventDefault()` on `mousemove` does not stop Blink's `HandleMouseDraggedEvent`), we save the trimmed anchor word and restore/extend word-by-word via `Intl.Segmenter` + `caretPositionFromPoint` (DOM) or Blink's cursor offset (`<input>`) inside pre-paint `rAF` / `selectionchange` / `mouseup`, with a 4px drag threshold to protect against finger tremor.
- Verified with `tests/selection.test.js` (51 total Node tests), `check_settings.py --firefox` (159/159), and `tools/dev/verify_selection.py` live in Notion (32/32, covering mid-hold pre-mouseup checks, 2px micro-jitter, hold-60ms forward/backward/reverse drags, inline code, tables, code blocks, Quick Find `<input>`, Ctrl+B/Ctrl+E, triple-click, Shift+double-click, and toggle OFF).
