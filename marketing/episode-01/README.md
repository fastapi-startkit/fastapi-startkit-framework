# Episode 1 Production Package — Hello Cargo

Production assets for **Episode 1: Hello Cargo — Your First Rust Project Without Virtualenv Pain** (Arc 1: Foundations, *Rust for Python & FastAPI Developers*).

## Contents

| Path | Purpose |
| :--- | :--- |
| `shot-list.md` | Beat-by-beat shot list, timestamps, visual sources, and recording checklist |
| `narration-teleprompter.md` | Clean voice-over narration script formatted for teleprompter reading |
| `setup-notes.md` | Editor, terminal, recording environment, and terminal-capture tool notes |
| `slides/slides.html` | Self-contained 16:9 HTML slide deck (arrow-key navigation + Print-to-PDF) |
| `demo/health_ping/` | Ready-to-run Cargo project (final verified `src/main.rs`) |
| `demo/versions/` | Progressive `main.rs` snapshots for every live-coding beat (`01_hello.rs` .. `06_final.rs`) |
| `demo/Makefile` | One-command targets to load each beat, reproduce errors, and run the server |
| `demo/reproduce.sh` | Automated end-to-end reproduction of every compiler error, Clippy lint, and fix |
| `demo/mock_server.py` | Local stdlib HTTP/TCP server on `127.0.0.1:8000` for the `UP` demo run |
| `demo/demo.tape` | Ready-to-run VHS tape for automated terminal recording |

## Quickstart

```bash
cd marketing/episode-01/demo
make reproduce          # Verify every compiler diagnostic, Clippy lint, and UP run
make server             # Keep a local server listening on 127.0.0.1:8000 in a second tab
open ../slides/slides.html
```
