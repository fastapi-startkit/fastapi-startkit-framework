# Episode 1 — Teleprompter Narration Script

---

## [0:00] BEAT 1 — COLD OPEN & HOOK

If you build APIs with Python and FastAPI, you already know the ritual.

Start a new service, create a virtualenv, pin dependencies in `pyproject.toml`, run `ruff` for linting, `mypy` or `pyright` for type checking, `pytest` for tests — and still hope a `TypeError` or `NameError` isn't hiding in an untested branch waiting for production traffic.

[PAUSE 1s]

Welcome to *Rust for Python and FastAPI Developers*.

In this series, we're not starting from pointer arithmetic or systems textbooks. We're mapping the exact mental models you already use in FastAPI — type hints, Pydantic, `asyncio`, and dependency injection — straight onto Rust.

And in Episode 1, we're starting with the single best first impression Rust has to offer: Cargo.

---

## [0:45] TOOLING MAP

Cargo is your package manager, build tool, type-check runner, linter driver, and test runner in one binary.

There's no virtualenv to activate, and no debate about which linter or lockfile format to pick.

[PAUSE 0.5s]

Even better: in Python, type hints are optional guardrails — the interpreter ignores them at runtime. In Rust, `rustc` enforces every type before a single instruction runs.

By the end of this episode, we'll build a tiny CLI health-check pinger for a local FastAPI port, intentionally break it with a type mismatch and an unused variable, read `rustc` and `clippy` diagnostics like a pro, and fix them cleanly.

Let's open the terminal and create our first project.

---

## [2:00] BEAT 2 — CARGO NEW, CARGO.TOML & CARGO.LOCK

`cargo new health_ping` scaffolds a binary crate, initializes a Git repo with a `.gitignore`, and gives us two things to look at right away: `Cargo.toml` and `src/main.rs`.

[PAUSE 1s]

`Cargo.toml` is your `pyproject.toml`. Notice `edition = "2024"` — that's Rust's opt-in language edition, similar to pinning your Python version, except older crates stay compatible forever.

Look closely at the two commands I just ran: `cargo check` and `cargo run`.

`cargo check` runs the full type checker and borrow checker without generating a compiled binary. It's your fast feedback loop — think of it as running `mypy` on every save, except it's the real compiler.

Notice it also generated `Cargo.lock`, which pins exact dependency versions just like `uv.lock`, and a `target` directory where build artifacts live instead of a `.venv`.

When you actually want to compile and execute the binary, you run `cargo run`.

---

## [4:15] BEAT 3 — LET VS LET MUT & SCALAR TYPES

Before we write our pinger, there are four core Rust building blocks that feel subtly different from Python.

First: immutability by default.

In Python, any variable can be reassigned unless you layer on `Final` and hope your type checker catches it.

In Rust, `let` creates an immutable binding. If you try to increment `healthy_count` without `mut`, `rustc` refuses to compile. You have to write `let mut healthy_count: u32 = 0`.

That single keyword turns mutability into a visible signal when you read code — you immediately know which values stay fixed and which ones change across a loop.

[PAUSE 1s]

Second: scalar types.

Python has one `int` type that grows arbitrarily large and one `float`. Rust makes integer size and signedness explicit.

A TCP port is never negative and never exceeds 65,535, so `u16` — an unsigned 16-bit integer — models it directly. Signed integers start with `i` like `i32`, floats are `f64` by default, booleans are lowercase `true` and `false`, and a single Unicode character uses single quotes as a `char`.

You don't have to annotate every variable — Rust has strong local type inference — but when a domain constraint matters, like `port: u16`, the type system carries it for you.

---

## [6:45] BEAT 4 — EXPRESSIONS VS STATEMENTS & PRINTLN!

Third: expressions versus statements.

Almost everything in Rust is an expression that evaluates to a value. That means `if` and `else` can be assigned directly to a variable — no separate ternary syntax needed.

And inside a function, the last expression without a semicolon is its return value. Notice also we wrote `healthy as f64` — unlike Python, Rust never silently converts an integer into a float during division.

[PAUSE 0.5s]

Watch what happens if I accidentally put a semicolon at the end of `uptime_percent` and run `cargo check`.

Adding a semicolon turns an expression into a statement that evaluates to the empty tuple — Rust's unit type. And look at the compiler output: it doesn't just fail; it literally points at the semicolon and says, "help: remove this semicolon to return this value."

[PAUSE 1s]

Fourth: why does `println!` have an exclamation mark?

Because it's a macro, not a regular function. Rust functions have a fixed number of typed parameters; `println!` takes a variable number of arguments and checks the format string at compile time.

Use `{variable}` for display formatting, `{pct:.1}` for one decimal place — very close to Python f-strings — and `{sample:?}` when you want debug output, similar to Python's `!r` or `repr()`.

If you forget an argument or misspell a variable inside the braces, `cargo check` catches it before your code ever runs.

---

## [9:30] BEAT 5 — LIVE DEMO: HEALTH-CHECK PINGER

Now let's put all of this together into a real CLI health-check pinger that checks whether our local FastAPI server on port 8000 is accepting TCP connections.

We're using only the Rust standard library: `TcpStream::connect` to open a connection, `.is_ok()` to get a plain `bool` for now — we'll unpack `Result` properly in Episode 4 — and `Instant::now()` to measure latency in milliseconds.

Notice I've slipped in a couple of realistic mistakes: `port` is a string `"8000"` instead of a `u16`, `service_env` is declared and never used, and `if is_up == true` is redundant.

Let's see how Cargo handles them.

[PAUSE 1s — RUN `cargo check`]

First, `cargo check` stops us immediately with `E0308: mismatched types` — expected `u16`, found `&str`.

In Python, if `PORT="8000"` came out of an environment variable and slipped past validation, you might not discover it until a request hits that branch. Here, `rustc` points to the exact column and even gives us `rustc --explain E0308` if we want a full explanation.

Let's fix `port` to `8000`, and then run both `cargo check` and `cargo clippy`.

[PAUSE 1s — RUN `cargo check` & `cargo clippy`]

Now the code compiles, and look at the two layers of feedback.

`rustc` catches the unused variable `service_env` and tells us how to silence it if intentional — or, better, reminds us we forgot to include it in our output header.

Then `cargo clippy` — Rust's built-in equivalent to `ruff`'s idiomatic rules — catches `if is_up == true` with `clippy::bool_comparison` and suggests simplifying it to `if is_up`.

[PAUSE 1s — APPLY FIXES & RUN]

Passing `-- -D warnings` to `cargo clippy` treats every warning as an error — great for CI.

Zero warnings, clean compile, and `cargo run` executes our native binary in milliseconds, reporting all three probes and our formatted uptime summary.

---

## [12:00] BEAT 6 — RECAP & EPISODE 2 TEASER

Quick recap of what you just unlocked.

Cargo gives you project scaffolding, fast type checking with `cargo check`, idiomatic linting with `cargo clippy`, and native execution with `cargo run`. Variables are immutable unless marked `mut`, expressions return values without a trailing semicolon, and compiler diagnostics are designed to be read as a pair-programming partner — not fought against.

[PAUSE 1s]

You might have noticed one strange type in our pinger signature today: `host: &str`, with that little ampersand in front. Why didn't we pass a `String`?

In Episode 2, we're tackling Rust's defining feature: Ownership and Borrowing. We'll take a classic Python FastAPI bug — a helper function that silently mutates a list in place — port it to Rust, trigger a borrow-checker error on purpose, and see why Rust doesn't need a garbage collector to keep memory safe.

See you in Episode 2.
