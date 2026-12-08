# Episode 1 — Shot List & Recording Checklist

**Episode:** Hello Cargo — Your First Rust Project Without Virtualenv Pain  
**Target Runtime:** ~13:00 (10–15 min window)  
**Resolution / FPS:** 1920x1080 @ 60fps (screen capture), 48 kHz mono/stereo WAV voice-over

---

## Pre-Recording Checklist

- [ ] Close notifications (macOS Do Not Disturb ON), Slack, mail, and browser tabs.
- [ ] Open `slides/slides.html` in a fullscreen 1920x1080 browser window (zoom 100%, bookmarks bar hidden).
- [ ] Open VS Code in `marketing/episode-01/demo/health_ping` with settings from `setup-notes.md`.
- [ ] Run `make reset` in `marketing/episode-01/demo` and verify `cargo check` finishes cleanly (warms incremental cache).
- [ ] In a background terminal tab, start `make server` (`python3 mock_server.py 8000`) and verify `curl -s http://127.0.0.1:8000/health` returns `{"status":"ok"}`.
- [ ] For Beat 2 (`cargo new health_ping`), prepare a clean temporary workspace directory (`mkdir -p /tmp/ep1-take && cd /tmp/ep1-take`) so `cargo new` runs fresh on camera.
- [ ] Check mic gain (-12 dB to -6 dB peaks), clap/room-tone 5 seconds before Beat 1.

---

## Beat-by-Beat Shot List

| Shot | Timestamp | Duration | Beat | Visual Source | Slide / Demo Command | Key On-Screen Action |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **1A** | `0:00–0:45` | 0:45 | Cold Open | Split Screen + Slide 1 | `slides/slides.html#1` | Left: Python virtualenv/mypy/ruff/TypeError montage; Right: single `cargo` prompt. Cut to Title Card. |
| **1B** | `0:45–2:00` | 1:15 | Tooling Map | Full-Screen Slide | `slides/slides.html#2` | Walk through Python/FastAPI vs. Rust/Cargo table row by row. |
| **2A** | `2:00–3:00` | 1:00 | `cargo new` | Terminal (full) | `cargo new health_ping && cd health_ping && ls -la` | Show scaffolded binary crate, `.git`, `.gitignore`, `Cargo.toml`, `src/`. |
| **2B** | `3:00–4:15` | 1:15 | Manifest, Lockfile, Check & Run | Editor + Slide 3 + Terminal | `slides/slides.html#3`, `cargo check`, `ls -la`, `cargo run` | Show `Cargo.toml` vs `pyproject.toml`; run `cargo check` (creates `Cargo.lock` + `target/`), then `cargo run`. |
| **3A** | `4:15–5:30` | 1:15 | `let` vs `let mut` | Full-Screen Slide | `slides/slides.html#4` | Contrast Python default mutability with Rust `let` vs `let mut`. |
| **3B** | `5:30–6:45` | 1:15 | Scalar Types | Slide 5 + Editor | `slides/slides.html#5`, `make beat-scalars` | Walk through `u16`, `i32`, `f64`, `bool`, `char`; run `versions/02_scalars.rs`. |
| **4A** | `6:45–8:15` | 1:30 | Expressions vs. Statements | Slide 6 + Editor + Terminal | `slides/slides.html#6`, `make beat-semicolon` | Show `if/else` expression and `uptime_percent`. Add `;` to trigger `E0308: expected f64, found ()` + `help: remove this semicolon`. |
| **4B** | `8:15–9:30` | 1:15 | `println!` Macros | Slide 6 (bottom) + Editor | `slides/slides.html#6` | Contrast Python f-strings (`!r`) with `println!` (`{var}`, `{pct:.1}`, `{sample:?}`) and explain `!`. |
| **5A** | `9:30–10:15` | 0:45 | Write Pinger (Buggy) | Editor (`src/main.rs`) | `cp versions/04_buggy.rs health_ping/src/main.rs` | Walk through `ping_tcp` (`TcpStream::connect().is_ok()`, `Instant::now()`) and `main()` with intentional bugs. |
| **5B** | `10:15–10:45` | 0:30 | `rustc` Type Mismatch | Terminal | `cargo check` | Pause on `error[E0308]: mismatched types` (`expected u16, found &str`) and `rustc --explain E0308`. |
| **5C** | `10:45–11:15` | 0:30 | Fix Type + `cargo clippy` | Editor + Terminal | `make beat-type-fixed` | Fix `port: u16 = 8000;`. Run `cargo check` (`unused variable: service_env`) and `cargo clippy` (`clippy::bool_comparison`). |
| **5D** | `11:15–12:00` | 0:45 | Fix Warnings + Live Run | Editor + Terminal | `make beat-final` (with `make server` running) | Use `{service_env}` in header, change `if is_up == true` to `if is_up`. Run `cargo clippy -- -D warnings` and `cargo run` -> `3/3 healthy (100.0% uptime)`. |
| **6A** | `12:00–12:35` | 0:35 | Recap | Full-Screen Slide | `slides/slides.html#7` | Animate/step through the 5 recap takeaways. |
| **6B** | `12:35–13:00` | 0:25 | Episode 2 Teaser | Full-Screen Slide | `slides/slides.html#8` | Call out `host: &str`, preview Ownership & Borrowing and the Python in-place list mutation bug. |

---

## Editing & Post-Production Checklist

- [ ] Zoom 130% on terminal error spans during Shot 4A (`remove this semicolon`), Shot 5B (`E0308: expected u16, found &str`), and Shot 5C (`unused_variables` + `clippy::bool_comparison`).
- [ ] Highlight `Cargo.lock` appearing in `ls -la` after `cargo check` in Shot 2B.
- [ ] Keep 0.5–1.0s breathing room between compiler output appearing and narration explaining it.
- [ ] Add lower-third command callouts for `cargo new`, `cargo check`, `cargo clippy`, `cargo run`.
- [ ] Verify final export loudness (-14 LUFS integrated, -1 dBTP true peak) and chapter markers matching Beat 1–6 timestamps.
