# Wano Archive — Omarchy Zoro Theme

A **One Piece Roronoa Zoro theme for the Folio file manager on Omarchy Linux**. Midnight jade surfaces, Enma violet, illustrated Wano scenery, and five animated character scenes — with a one-command installer and update recovery.

[![Checks](https://github.com/Rohan-Dh/omarchy-zoro-theme/actions/workflows/ci.yml/badge.svg)](https://github.com/Rohan-Dh/omarchy-zoro-theme/actions/workflows/ci.yml)
[![Code license: MIT](https://img.shields.io/badge/code-MIT-sagegreen)](LICENSE)

![Omarchy Zoro theme showing Wano Archive's jade folder cards, Enma artwork, bamboo background and redesigned Folio sidebar](docs/images/omarchy-zoro-grid.png)

## Install in one command

Run this in your Omarchy terminal:

```bash
curl -fsSL https://raw.githubusercontent.com/Rohan-Dh/omarchy-zoro-theme/main/install.sh | bash
```

Then open a **fresh Files window** with **Super+Shift+F**. Use **Ctrl+3** for the folder-card grid, **Ctrl+2** for list view, or **Ctrl+1** for columns.

The installer downloads the theme, builds a personal Folio binary, runs its regression tests, saves integration backups, and registers Omarchy hooks. The first build can take several minutes. Missing packages are installed through `omarchy pkg add`, which can ask for your sudo password. Existing file-manager windows can stay open and pick up the new presentation when reopened.

Want to inspect the installer first? [Read install.sh](install.sh) or clone this repository and run `./install.sh`.

## What you get

- **Wano-inspired interface:** layered folder cards, jade Colloid icons, a stronger sidebar, rounded surfaces, readable typography and a moonlit bamboo backdrop.
- **Five Zoro scenes:** Quiet Resolve, Enma, Three-Sword Style, King of Hell, and Nothing Happened.
- **Subtle interactions:** artwork hover movement, a short slash on click, double-click pose changes, and crossfades.
- **Full-pose viewer:** expand the header artwork to see the complete illustration; close with Escape or ×.
- **Optional automatic rotation:** a new pose every minute while the window is active. Hovering the portrait or opening a dialog pauses rotation. **Auto/Hold** remembers your preference.
- **Native Folio behavior:** grid, list, columns, split view, search, file previews, file operations, keyboard navigation and plugins.
- **User-owned installation:** configurable palette, backed-up launchers, automatic repair hooks and a stock-Folio fallback.

![Wano Archive's Zoro theme in a smaller Folio window, with readable cards and an adaptive character header](docs/images/omarchy-zoro-compact.png)

## Requirements

- **Omarchy on Arch Linux with Folio available**; developed and tested on Omarchy 4.6 / Folio 0.8.4.
- **Python 3.12+**, Bash, Git and curl. Python and Git can be installed by the bootstrap; curl is needed for the one-command download.
- The standard Omarchy `~/.local/bin` in your `PATH`.
- Free disk space for a Qt/C++ build; allow several GB for the source and build cache.

The installer checks and installs these Arch packages if missing:

```text
folio cmake gcc pkgconf qt6-base qt6-declarative qt6-svg qt6-wayland
glib2 fontconfig zlib wayland git adwaita-fonts noto-fonts-cjk
```

Folio brings its normal runtime dependencies. No Python packages, API keys, 3D engine or always-running theme daemon are required.

For a machine where you manage packages yourself:

```bash
./install.sh --no-deps
```

## Controls

| Action | Control |
| --- | --- |
| Choose a scene | Click its thumbnail |
| Next scene | Double-click Zoro or **Alt+Shift+Z** |
| Pause/resume rotation | **Auto/Hold** or **Alt+Shift+P** |
| Short sword-light effect | Click the artwork |
| View the entire pose | Expand icon in the header |
| Close the full-pose viewer | **Escape**, ×, or click outside |
| Folder cards / list / columns | **Ctrl+3 / Ctrl+2 / Ctrl+1** |
| Split native file panes | **Ctrl+Alt+N** |

## Help and maintenance commands

| Command | What it does |
| --- | --- |
| `wano-archive --help` | List all commands and flags |
| `wano-archive status` | Show installation state and paths |
| `wano-archive doctor` | Check dependencies, binary, artwork and hooks |
| `wano-archive doctor --json` | Machine-readable diagnostics |
| `wano-archive repair` | Restore managed launchers and hooks |
| `wano-archive repair --rebuild-if-needed` | Also rebuild after Folio, Qt or patch changes |
| `wano-archive update` | Download the latest manager and presentation patch |
| `wano-archive rebuild` | Force a verified native rebuild |
| `wano-archive launch` | Open themed Files |
| `wano-archive launch ~/Downloads` | Open a specific folder |
| `wano-archive demo` | Open clean sample folders for a preview or screenshots |
| `wano-archive config` | Print your editable palette path |
| `wano-archive logs` | Show recent build output |
| `wano-archive uninstall` | Restore previous integrations and keep reusable config/cache |

On a low-memory machine, reduce build parallelism:

```bash
WANO_BUILD_JOBS=1 wano-archive rebuild
```

## How update recovery works

The active theme and its native binary live in your user directories. Omarchy's packaged files remain available.

1. A **theme-set hook** repairs the user launchers and integration files.
2. A **post-update hook** also compares the installed Folio/Qt versions and presentation patch.
3. When a rebuild is needed, the manager gets the matching official Folio release, checks the patch, builds it, and runs regression tests before replacing the personal binary.
4. A failed build preserves the previous binary. If that binary cannot run after a library change, the launcher opens the packaged Folio so file access keeps working.

**Compatibility has limits:** arbitrary future changes to Folio's source or Omarchy's launcher architecture can require a new adapter. The manager reports those failures. Run `wano-archive update`, then `wano-archive doctor`; a theme cannot promise compatibility with every future redesign. This targets **Folio**, rather than Nautilus, Dolphin or Thunar.

## Configuration and backups

Default locations follow the XDG directories:

| Location | Purpose |
| --- | --- |
| `~/.config/wano-archive/colors.toml` | Your editable palette; preserved on reinstall/update |
| `~/.local/share/wano-archive/` | Manager, theme assets and tested personal binary |
| `~/.local/state/wano-archive/` | Backups, integration registry, logs and build metadata |
| `~/.cache/wano-archive/` | Downloaded native source and build cache |
| `~/.local/bin/wano-archive` | Management command |
| `~/.local/bin/folio` | Themed launcher with fallback |

The installer creates user desktop/D-Bus overrides and `theme-set` / `post-update` hooks under `~/.config/omarchy/hooks/`. It preserves Folio's view/sort preferences. Uninstall restores the pre-install launchers and MIME association when they are still managed; subsequent user edits are kept. Config, assets and cache remain available for reinstall.

If you use the earlier local Zoro setup, the installer recognizes a matching build, verifies it, and migrates its update hook.

## Development and validation

```bash
python3 -m unittest discover -s tests -v
python3 scripts/check_assets.py
bash -n install.sh
```

The native build runs all Folio suites plus Zoro-specific checks for image loading, control visibility, window sizes, hover, double-click, keyboard shortcuts, pause behavior and the modal full-pose viewer. CI checks the manager, assets and patch against the supported upstream release. Screenshots show the actual application in demo mode.

## Credits and licenses

- [Folio](https://github.com/omacom/folio): MIT; the native file manager.
- [Colloid icons](https://github.com/vinceliuice/Colloid-icon-theme): GPL-3.0; folder icons adapted to jade.
- [Lucide](https://github.com/lucide-icons/lucide): ISC; sword and expand symbols.
- Design references: [Omarchy's gallery](https://omarchy.org/themes/), [Osaka Jade](https://github.com/omacom/omarchy-osaka-jade-theme), [Jade Crane](https://github.com/rafalyovson/omarchy-jade-crane-dark-theme), and [Forest Night](https://github.com/ForrestKnight/omarchy-forest-night-theme).

Theme-manager code is [MIT](LICENSE); third-party licenses are included in [licenses/](licenses/). Character illustrations and the Wano backdrop are generated fan artwork; they are interpretations, not official anime frames. **One Piece and Roronoa Zoro belong to their respective rights holders.** This is an unofficial fan project with no affiliation to Omarchy, Shueisha or Toei Animation.
