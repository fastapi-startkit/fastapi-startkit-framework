# Episode 1 — Editor, Terminal & Recording Setup Notes

## Editor Setup (VS Code / Cursor)

- **Extensions:** `rust-lang.rust-analyzer`, `tamasfe.even-better-toml`
- **Theme:** High-contrast dark theme (e.g. *Catppuccin Mocha* or *GitHub Dark Default*) matching `slides/slides.html`
- **Font:** `JetBrains Mono`, size `18`–`20`, line height `1.5`, ligatures enabled
- **UI decluttering for 1920x1080 capture:**
  - Hide Activity Bar, Minimap, Breadcrumbs, and Status Bar notifications
  - Toggle Zen Mode or collapse the sidebar when showing code side-by-side with the terminal
  - Keep `rust-analyzer.inlayHints.typeHints.enable` ON during Beats 3–4 if you want inferred types visible, or OFF if you want cleaner screenshots (OFF is cleaner at 1080p)

Suggested `.vscode/settings.json` snippet for recording:

```json
{
  "editor.fontFamily": "JetBrains Mono",
  "editor.fontSize": 19,
  "editor.lineHeight": 1.5,
  "editor.minimap.enabled": false,
  "breadcrumbs.enabled": false,
  "workbench.activityBar.location": "hidden",
  "terminal.integrated.fontSize": 18
}
```

## Terminal Setup

- **Window size:** 1920x1080 (or bottom half of VS Code at 50% height with font size `18`–`20`)
- **Prompt:** Minimal prompt so directory paths don't wrap on camera:
  ```bash
  export PS1='%F{cyan}➜%f %F{blue}%1~%f $ '
  ```
- **Color output:** Keep Cargo color enabled (`CARGO_TERM_COLOR=always`) so `error[E0308]` (red), `warning:` (yellow), and `help:` (cyan) pop cleanly on screen.
- **Pre-warm target cache:** Run `make reset && make check` before rolling so incremental checks finish in < 0.1s on camera.

## Slides Rendering (`slides/slides.html`)

- Open `marketing/episode-01/slides/slides.html` in Chrome/Arc/Safari at 100% zoom in fullscreen (`1920x1080`).
- Use `ArrowRight` / `ArrowLeft` (or `Space` / `Backspace`) to step through slides, or jump directly by hash (`#1`..`#8`).
- To export static PNG/PDF overlays for an NLE (DaVinci Resolve / Final Cut / Premiere), use **Print → Save as PDF** (landscape, background graphics enabled) — `@media print` formats one 16:9 slide per page.

## Local Terminal Recording Tool Check

Checked on this machine:

| Tool | Status | Path / Notes |
| :--- | :--- | :--- |
| `ffmpeg` | Installed | `/opt/homebrew/bin/ffmpeg` (built without `drawtext` / `libfreetype`; usable for post-processing/encoding) |
| `vhs` | **Missing** | Needed to render `demo/demo.tape` directly to MP4/GIF |
| `asciinema` | **Missing** | Needed to record `.cast` terminal sessions |
| `agg` | **Missing** | Needed to convert `.cast` files to GIF/MP4 |

To render the automated terminal demo recording locally once installed:

```bash
brew install vhs
cd marketing/episode-01/demo
python3 mock_server.py 8000 &
vhs demo.tape
```

Alternatively, with `asciinema` + `agg` + `ffmpeg`:

```bash
brew install asciinema agg
cd marketing/episode-01/demo
asciinema rec -c "bash reproduce.sh" demo.cast
agg --font-family "JetBrains Mono" --font-size 20 demo.cast demo.gif
ffmpeg -y -i demo.gif -movflags faststart -pix_fmt yuv420p demo-recording.mp4
```
