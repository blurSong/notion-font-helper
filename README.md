<p align="center"><img src="assets/logo.svg" width="96" alt="Notion Font Helper"></p>

# Notion Font Helper

English | [简体中文](README.zh-CN.md)

A Chrome extension (MV3) that customizes fonts and styles in Notion Desktop, with separate Latin and Chinese fonts. It is loaded through a hidden extension feature built into Notion and does not modify the Notion app itself.

<p align="center"><img src="assets/screenshot-en.png" width="832" alt="Notion Font Helper settings window"></p>

## Features

There are four font slots, following Notion's own page styles:

| Slot | What it affects |
|---|---|
| Default | Pages whose style is Default: body text, headings and page title |
| Serif | Pages whose style is Serif |
| Mono | Pages whose style is Mono |
| Code | Code blocks and inline code inside page content |

- **The UI stays unchanged**: sidebar, top bar, tab bar, menus, comments, properties panel, search and settings are never modified.
- A slot with both fonts empty is left untouched; there is also a master switch.
- **Inline code colors**: Notion's red-on-gray inline code can be recolored with Notion's own palette, which follows dark mode. Inline code can also use the Mono slot's fonts.
- **Double-click selection**: optionally exclude the trailing space that Windows Chromium selects on double-click (in page content and inputs, off by default).
- Changes apply instantly, with no reload.
- Font fallback order: Latin font → Chinese font → Notion's own fonts (which depend on Notion's language).

## First-time install

Requires Windows. No admin rights and no Python needed.

1. Download `NotionFontHelper-Setup-<version>.exe` from the [latest release](https://github.com/blurSong/notion-font-helper/releases/latest).
2. **Fully quit** Notion from the tray icon (closing the window is not enough), then run the installer. It is not code-signed, so Windows may show "Windows protected your PC": click More info → Run anyway.
3. Keep "Show Notion's Debug menu" ticked. When the installer is done, open Notion, press `Alt` and choose `Debug` → tick `Extensions Enabled`, then fully quit and reopen Notion.
4. (Optional) Run the installer again with that option cleared to hide the Debug menu. The extensions switch is already saved and is not affected.

### Install from source

Requires Python 3.12 (`py -3`).

1. Get the code: `git clone https://github.com/blurSong/notion-font-helper.git`, or choose Code → Download ZIP on the repository page and unzip it.
2. Fully quit Notion, then run in the repository folder: `py -3 tools\nfh.py install --debug-menu`
3. Open Notion, press `Alt`, choose `Debug` → tick `Extensions Enabled`, then fully quit and restart Notion.
4. (Optional) After quitting Notion, run `py -3 tools\nfh.py debug-menu off` to hide the Debug menu.

## Opening the settings

`Alt` → `View` → `Extensions` → `Notion Font Helper`. The window follows Notion's language (Chinese or English). On first use, click once in any Notion page so the extension can read your installed fonts.

- **Default / Serif / Mono / Code**: Latin font, Chinese font and size for each.
- **Inline code** (on the Code page): text color and background from Notion's palette. It follows dark mode and leaves code blocks alone. Inline code you colored yourself keeps its color (except red).
- **Settings**:
  - Full-width punctuation (off by default): “ ” ‘ ’ — … · use the Chinese font, like Vim's `ambiwidth=double`. Notion turns typed `"`, `'` and the like into these characters, so English text gets full-width ones too.
  - Automatic font weight (on by default): if the Chinese font lacks a weight, the next lighter one is used.
  - Mono font for inline code (off by default): inline code uses the Mono page's fonts, while code blocks keep the Code page's.
  - Exclude trailing space on double-click (off by default): removes the trailing horizontal space Windows selects on double-click and double-click-drag, in page content and inputs, without flicker.

  The first two only apply to items that have a Chinese font.

## Font size

- Default / Serif / Mono: body size in px. Headings and code scale with it in Notion's proportions, and "Small text" pages use 0.875×. Leave it empty to keep Notion's default (16 / 17 / 15px).
- Code: a percentage of the surrounding text; Notion's default is 85%.
- The page title, database cells and the UI are not affected.

## Font tips

- With only a Chinese font, Latin text uses that font's own Latin glyphs; with only a Latin font, Chinese text keeps Notion's own font.
- The font name must match the font family name on your system.

## Updating

Run the newer installer; your settings are kept. From source: after quitting Notion, run `py -3 tools\nfh.py install` again to install over the old version. For source installs, check the status with:

```
py -3 tools\nfh.py status
```

Updates to Notion itself normally need no reinstall: the extension, its switches and your settings are stored in Notion's data folder (`%APPDATA%\Notion`), which Notion updates do not clear. If something stops working after Notion updates, see [Troubleshooting](#troubleshooting).

For development, `install --dev-link` creates a directory junction to the repository's `extension\` folder, so you only need to restart Notion after editing the code.

## Uninstalling

After quitting Notion, open Windows Settings → Apps → Installed apps → Notion Font Helper → Uninstall. From source: run `py -3 tools\nfh.py uninstall`.

Only this extension is removed; if the `extensions` folder becomes empty, the extensions switch is cleared as well. Before every change to `state.json`, a backup is saved to `nfh-backups\` in the Notion folder (the latest 10 are kept).

## Troubleshooting

- **No Extensions entry in the View menu** (for example after a Notion update): Notion only loads extensions when both of its extension switches are on. Run the installer again with "Show Notion's Debug menu" ticked (source: `py -3 tools\nfh.py install --debug-menu`), open Notion, press `Alt`, tick `Debug` → `Extensions Enabled`, then fully quit and restart Notion. For source installs, `py -3 tools\nfh.py status` shows both switches (Notion fully quit for the commands below):
  - `isChromeExtensionsEnabled` is not `True`, or it shows `Extension: not installed`: run `install` again.
  - `Debug -> Extensions Enabled` shows `off`: run `debug-menu on`, open Notion, press `Alt` and tick `Debug` → `Extensions Enabled`, then fully quit and restart Notion. You can then hide the Debug menu again with `debug-menu off`.
  - It shows `cannot tell`: Notion keeps this switch encrypted in `state.blob`, so `status` cannot read it. If everything else looks fine and the entry is still missing, tick it again as in the previous step.
- **Fonts do not change**: make sure "Enable Notion Font Helper" is on, the slot has a font, and the page's style matches the slot. If the settings window still opens but fonts suddenly stop changing, Notion has probably changed its page structure and the extension's selectors need updating; reinstalling does not help. Notion updates its page code in the background, separately from the desktop app version. Please [open an issue](https://github.com/blurSong/notion-font-helper/issues) and include the Notion version, the extension version (the About button at the bottom left of the settings window) and, for source installs, the output of `status`.
- **The font dropdown is empty**: click once in a Notion page, then go back to the settings and click "Refresh font list".
- **"Notion is running"** (installer), or `Notion is running. Fully quit it from the tray icon first.` (command line): quit Notion fully from the tray icon and try again.

## Limitations

- It relies on a hidden internal Notion feature and on Notion's page structure, so it may break after a Notion update.
- Exported files (PDF, HTML, etc.) are not affected.
- Inline code colored red in Notion cannot be told apart from the default style, so it follows the inline-code text color setting.
- Line height is not supported yet.
- At very large sizes, the drag handles (⋮⋮ and +) shown on hover may be slightly misplaced. This is cosmetic only.

## License

Released under the [Apache License 2.0](LICENSE).

## Credits

Logo glyph: Source Han Serif (SIL OFL 1.1).

This is an unofficial tool. It is not affiliated with Notion Labs, Inc.; Notion is their trademark.
