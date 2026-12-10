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
- Changes apply instantly, with no reload.
- Font fallback order: Latin font → Chinese font → Notion's own fonts (which depend on Notion's language).

## First-time install

Requires Windows and Python 3.12 (`py -3`).

1. Get the code: `git clone https://github.com/blurSong/notion-font-helper.git`, or choose Code → Download ZIP on the repository page and unzip it.
2. **Fully quit** Notion from the tray icon (closing the window is not enough).
3. In the repository folder, run:

   ```
   py -3 tools\nfh.py install --debug-menu
   ```

4. Open Notion, press `Alt` to show the menu bar, and choose `Debug` → tick `Extensions Enabled`.
5. Fully quit and restart Notion.
6. (Optional) After quitting Notion, run `py -3 tools\nfh.py debug-menu off` to hide the Debug menu. The extensions switch is already saved and is not affected.

## Opening the settings

`Alt` → `View` → `Extensions` → `Notion Font Helper` opens the settings window. The window follows Notion's language: Chinese when Notion is set to Chinese, English otherwise.

The whole top-left row is the master switch, "Enable Notion Font Helper"; while it is off, nothing below can be changed. Pick an item on the left (Default / Serif / Mono / Code) and edit it on the right: preview, Latin font, Chinese font and size. The size field shows Notion's default value in gray; click + / − or press ↑ / ↓ to start adjusting from it. "Refresh font list" at the bottom left re-detects the installed fonts, and "About" shows the version and the GitHub address.

On the Code page, the "Inline code" row recolors inline code (code blocks are not affected). The top row of swatches sets the text color ("Default" keeps Notion's red, "Same as text" matches the surrounding text), and the bottom row sets the background ("Default" keeps Notion's light gray, "None" removes it). The colors come from Notion's own palette, so they follow dark mode. Inline code you colored yourself in Notion keeps its color, except red text: it looks exactly like the default, so it follows the setting.

The "Settings" page on the left has two "Mixed typesetting" options. They only apply to slots that have a Chinese font (hover a name to see its description):

- **Full-width punctuation** (off by default): the seven characters “ ” ‘ ’ — … · are drawn full-width with the Chinese font (this only makes a difference if a Latin font is also set), the same as Vim's `ambiwidth=double`. Note that Notion automatically turns typed `"`, `'`, `--` and `...` into these characters, so with this on, quotes, dashes and ellipses in English text also become full-width.
- **Automatic font weight** (on by default): when the Chinese font lacks a requested weight, the next lighter weight is used; bold (600 and above) is never mapped below 500, so it still looks bolder than body text.

Its "Style" section has one option:

- **Mono font for inline code** (off by default): inline code uses the fonts from the Mono page instead of the Code page (Notion's own mono font if the Mono page is empty), while code blocks keep the Code page's fonts. For example: Geist on Default, Geist Mono on Mono and JetBrains Mono on Code. The Mono page's fonts still apply to pages whose style is Mono as well.

The font dropdown lists the fonts installed on this computer. On first use, click once anywhere in a Notion page to let the extension detect them.

## Font size

The Default, Serif and Mono slots have a Size setting (body size in px, 10–40, in 0.5 steps). Leave it empty to keep Notion's default (16px for Default, 17px for Serif, 15px for Mono).

- What it affects: body text and headings scale together in Notion's own proportions, and inline code and code blocks follow. Pages with "Small text" turned on use 0.875 × the chosen size rounded to a whole px (for example 18px gives 16px on small-text pages).
- What it does not affect: fixed-size parts such as the page title and database cells, and all UI elements.
- The Code slot's size is a percentage of the surrounding text (50–150%); Notion's default is 85%.
- You can set a size without setting fonts. "Reset" clears this item's fonts and size.
- At very large sizes, the drag handles (⋮⋮ and +) that appear on hover may be slightly misplaced. This is cosmetic only.

## Font tips

- If only the Chinese font is set, Latin characters use that font's own Latin glyphs.
- If only the Latin font is set, Chinese text still uses Notion's own Chinese font.
- For mixed text: choose a Latin font as the Latin font and a Chinese font as the Chinese font.
- The font name must match the font family name on your system. A warning is shown when it is not found, but the value is still saved.

## Updating

After quitting Notion, run `py -3 tools\nfh.py install` again to install the latest version over the old one. To check the status:

```
py -3 tools\nfh.py status
```

Updates to Notion itself normally need no reinstall: the extension, its switches and your settings are stored in Notion's data folder (`%APPDATA%\Notion`), which Notion updates do not clear. If something stops working after Notion updates, see [Troubleshooting](#troubleshooting).

For development, `install --dev-link` creates a directory junction to the repository's `extension\` folder, so you only need to restart Notion after editing the code.

## Uninstalling

After quitting Notion, run:

```
py -3 tools\nfh.py uninstall
```

Only this extension is removed; if the `extensions` folder becomes empty, the extensions switch is cleared as well. Before every change to `state.json`, a backup is saved to `nfh-backups\` in the Notion folder (the latest 10 are kept).

## Troubleshooting

- **No Extensions entry in the View menu** (for example after a Notion update): Notion only loads extensions when both of its extension switches are on. Run `py -3 tools\nfh.py status` to check them; the commands below need Notion fully quit.
  - `isChromeExtensionsEnabled` is not `True`, or it shows `Extension: not installed`: run `install` again.
  - `Debug -> Extensions Enabled` shows `off`: run `debug-menu on`, open Notion, press `Alt` and tick `Debug` → `Extensions Enabled`, then fully quit and restart Notion. You can then hide the Debug menu again with `debug-menu off`.
  - It shows `cannot tell`: Notion keeps this switch encrypted in `state.blob`, so `status` cannot read it. If everything else looks fine and the entry is still missing, tick it again as in the previous step.
- **Fonts do not change**: make sure "Enable Notion Font Helper" is on, the slot has a font, and the page's style matches the slot. If the settings window still opens but fonts suddenly stop changing, Notion has probably changed its page structure and the extension's selectors need updating; reinstalling does not help. Notion updates its page code in the background, separately from the desktop app version. Please [open an issue](https://github.com/blurSong/notion-font-helper/issues) and include the output of `status`.
- **The font dropdown is empty**: click once in a Notion page, then go back to the settings and click "Refresh font list".
- **Install says `Notion is running. Fully quit it from the tray icon first.`**: quit Notion fully from the tray icon and try again.

## Limitations

- It relies on a hidden internal Notion feature and on Notion's page structure, so it may break after a Notion update.
- Exported files (PDF, HTML, etc.) are not affected.
- Inline code colored red in Notion cannot be told apart from the default style, so it follows the inline-code text color setting.
- Line height is not supported yet.

## License

Released under the [Apache License 2.0](LICENSE).

## Credits

Logo glyph: Source Han Serif (SIL OFL 1.1).

This is an unofficial tool. It is not affiliated with Notion Labs, Inc.; Notion is their trademark.
