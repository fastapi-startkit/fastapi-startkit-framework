# Episode 1: Hello Cargo — Your First Rust Project Without Virtualenv Pain

**Series:** Rust for Python & FastAPI Developers  
**Arc:** 1 — Foundations  
**Target Runtime:** ~13 minutes (within 10–15 min target)  
**Pacing Breakdown:**
- **0:00–2:00 (~2 min):** Cold open, Python/FastAPI hook, and toolchain mapping
- **2:00–9:30 (~7.5 min):** Live coding walkthrough (`cargo new`, `Cargo.toml`/`Cargo.lock`, `cargo check`/`run`, `let` vs `let mut`, scalar types, expressions vs statements, `println!` macros)
- **9:30–13:00 (~3.5 min):** CLI health-check pinger demo, intentional `rustc` + `clippy` diagnostics, fixes, recap, and Episode 2 teaser

**Prerequisites Shown / Assumed:** `rustup` installed (`cargo`, `rustc`, `clippy`), terminal open in a clean workspace directory, VS Code / editor with `rust-analyzer`.

---

## Beat 1: Cold Open & Python/FastAPI Hook (0:00–2:00)

### 0:00–0:45 — Cold Open: The Virtualenv Tax

**[ON SCREEN]**  
Split screen:
- **Left (Python/FastAPI project):** A terminal showing `uv venv`, `source .venv/bin/activate`, `uv pip install`, `ruff check`, `mypy .`, `pytest`, and a traceback from a `TypeError` at runtime (`PORT="8000"` passed into an integer comparison).
- **Right (Rust project):** A clean terminal with a single command cursor: `cargo`.

**[NARRATION]**  
> If you build APIs with Python and FastAPI, you already know the ritual. Start a new service, create a virtualenv, pin dependencies in `pyproject.toml`, run `ruff` for linting, `mypy` or `pyright` for type checking, `pytest` for tests—and still hope a `TypeError` or `NameError` isn't hiding in an untested branch waiting for production traffic.
>
> Welcome to *Rust for Python & FastAPI Developers*. In this series, we're not starting from pointer arithmetic or systems textbooks. We're mapping the exact mental models you already use in FastAPI—type hints, Pydantic, `asyncio`, and dependency injection—straight onto Rust.
>
> And in Episode 1, we're starting with the single best first impression Rust has to offer: **Cargo**.

### 0:45–2:00 — Tooling Map: Python/FastAPI vs. Rust

**[ON SCREEN]**  
Full-screen comparison table animating in row by row:

| Job | Python / FastAPI Stack | Rust (Cargo) |
| :--- | :--- | :--- |
| Project scaffold | `uv init` / cookiecutter | `cargo new` |
| Manifest & lockfile | `pyproject.toml` + `uv.lock` | `Cargo.toml` + `Cargo.lock` |
| Type checker | `mypy` / `pyright` | `cargo check` (`rustc`) |
| Linter | `ruff check` | `cargo clippy` |
| Formatter | `ruff format` | `cargo fmt` |
| Test runner | `pytest` | `cargo test` |
| Run app | `uv run python main.py` | `cargo run` |

**[NARRATION]**  
> `cargo` is your package manager, build tool, type-check runner, linter driver, and test runner in one binary. There's no virtualenv to activate and no debate about which linter or lockfile format to pick.
>
> Even better: in Python, type hints are optional guardrails—the interpreter ignores them at runtime. In Rust, `rustc` enforces every type before a single instruction runs. By the end of this episode, we'll build a tiny CLI health-check pinger for a local FastAPI port, intentionally break it with a type mismatch and an unused variable, read `rustc` and `clippy` diagnostics like a pro, and fix them cleanly.
>
> Let's open the terminal and create our first project.

---

## Beat 2: Scaffolding with `cargo new`, `Cargo.toml`, and `Cargo.lock` (2:00–4:15)

### 2:00–3:00 — Creating the Project

**[ON SCREEN]**  
Terminal view. Type and run:

```bash
cargo new health_ping
cd health_ping
ls -la
```

Expected output:

```text
    Creating binary (application) `health_ping` package
note: see more `Cargo.toml` keys and their definitions at https://doc.rust-lang.org/cargo/reference/manifest.html
.git
.gitignore
Cargo.toml
src/
```

**[NARRATION]**  
> `cargo new health_ping` scaffolds a binary crate, initializes a Git repo with a `.gitignore`, and gives us two things to look at right away: `Cargo.toml` and `src/main.rs`.

### 3:00–4:15 — `Cargo.toml`, `Cargo.lock`, `cargo check`, and `cargo run`

**[ON SCREEN]**  
Open `Cargo.toml` and `src/main.rs` side by side with a Python `pyproject.toml` callout.

`Cargo.toml`:
```toml
[package]
name = "health_ping"
version = "0.1.0"
edition = "2024"

[dependencies]
```

`src/main.rs`:
```rust
fn main() {
    println!("Hello, world!");
}
```

Side-by-side callout:
```toml
# Python: pyproject.toml                 # Rust: Cargo.toml
[project]                                [package]
name = "health-ping"                     name = "health_ping"
version = "0.1.0"                        version = "0.1.0"
requires-python = ">=3.11"               edition = "2024"
dependencies = []                        [dependencies]
```

Now run in terminal:

```bash
cargo check
ls -la
cargo run
```

Expected output:

```text
    Checking health_ping v0.1.0 (.../health_ping)
    Finished `dev` profile [unoptimized + debuginfo] target(s) in 0.30s
...
Cargo.lock
Cargo.toml
src/
target/
...
   Compiling health_ping v0.1.0 (.../health_ping)
    Finished `dev` profile [unoptimized + debuginfo] target(s) in 0.48s
     Running `target/debug/health_ping`
Hello, world!
```

**[NARRATION]**  
> `Cargo.toml` is your `pyproject.toml`. Notice `edition = "2024"`—that's Rust's opt-in language edition, similar to pinning your Python version, except older crates stay compatible forever.
>
> Look closely at the two commands I just ran: `cargo check` and `cargo run`.
>
> `cargo check` runs the full type checker and borrow checker *without* generating a compiled binary. It's your fast feedback loop—think of it as running `mypy` on every save, except it's the real compiler. Notice it also generated `Cargo.lock`, which pins exact dependency versions just like `uv.lock`, and a `target/` directory where build artifacts live instead of a `.venv`.
>
> When you actually want to compile and execute the binary, you run `cargo run`.

---

## Beat 3: `let` vs `let mut` and Scalar Types (4:15–6:45)

### 4:15–5:30 — Immutability by Default (`let` vs `let mut`)

**[ON SCREEN]**  
Side-by-side Python vs. Rust comparison graphic:

```python
# Python: rebindable by default
healthy_count: int = 0
healthy_count += 1
```

```rust
// Rust: immutable by default, opt into mutation
let max_attempts: u32 = 3;
let mut healthy_count: u32 = 0;
healthy_count += 1;
```

**[NARRATION]**  
> Before we write our pinger, there are four core Rust building blocks that feel subtly different from Python.
>
> First: **immutability by default**. In Python, any variable can be reassigned unless you layer on `Final` and hope your type checker catches it. In Rust, `let` creates an immutable binding. If you try to increment `healthy_count` without `mut`, `rustc` refuses to compile. You have to write `let mut healthy_count: u32 = 0;`.
>
> That single keyword turns mutability into a visible signal when you read code—you immediately know which values stay fixed and which ones change across a loop.

### 5:30–6:45 — Scalar Types

**[ON SCREEN]**  
Side-by-side scalar type mapping:

| Python | Rust Scalar Types | Example |
| :--- | :--- | :--- |
| `int` (arbitrary precision) | Signed: `i8`..`i128`, `isize` / Unsigned: `u8`..`u128`, `usize` | `let port: u16 = 8000;`, `let delta: i32 = -5;` |
| `float` (64-bit IEEE 754) | `f32`, `f64` (default) | `let budget_ms: f64 = 150.0;` |
| `bool` | `bool` (`true` / `false`, lowercase) | `let strict: bool = true;` |
| `str` (1-char string) | `char` (4-byte Unicode scalar, single quotes) | `let grade: char = 'A';` |

Type and run a quick check in `src/main.rs` (or show in editor):

```rust
fn main() {
    let port: u16 = 8000;
    let delta: i32 = -5;
    let budget_ms: f64 = 150.0;
    let strict: bool = true;
    let grade: char = 'A';

    let mut healthy_count: u32 = 0;
    healthy_count += 1;

    let sample = (port, delta, budget_ms, strict, grade, healthy_count);
    println!("sample: {sample:?}");
}
```

**[NARRATION]**  
> Second: **scalar types**. Python has one `int` type that grows arbitrarily large and one `float`. Rust makes integer size and signedness explicit. A TCP port is never negative and never exceeds 65,535, so `u16`—an unsigned 16-bit integer—models it directly. Signed integers start with `i` like `i32`, floats are `f64` by default, booleans are lowercase `true` and `false`, and a single Unicode character uses single quotes as a `char`.
>
> You don't have to annotate every variable—Rust has strong local type inference—but when a domain constraint matters, like `port: u16`, the type system carries it for you.

---

## Beat 4: Expressions vs. Statements & `println!` Macros (6:45–9:30)

### 6:45–8:15 — Expressions vs. Statements (and the Semicolon Rule)

**[ON SCREEN]**  
Side-by-side comparison:

```python
# Python: if/else statement + ternary expression + explicit return
status = "UP" if is_up else "DOWN"

def uptime_percent(healthy: int, total: int) -> float:
    return (healthy / total) * 100.0
```

```rust
// Rust: if/else IS an expression, and the final expression returns implicitly
let status = if is_up { "UP" } else { "DOWN" };

fn uptime_percent(healthy: u32, total: u32) -> f64 {
    (healthy as f64 / total as f64) * 100.0
}
```

Now briefly add a trailing semicolon to line 2 of `uptime_percent` and run `cargo check`:

```rust
fn uptime_percent(healthy: u32, total: u32) -> f64 {
    (healthy as f64 / total as f64) * 100.0;
}
```

```bash
cargo check
```

Exact terminal output:

```text
error[E0308]: mismatched types
 --> src/main.rs:1:48
  |
1 | fn uptime_percent(healthy: u32, total: u32) -> f64 {
  |    --------------                              ^^^ expected `f64`, found `()`
  |    |
  |    implicitly returns `()` as its body has no tail or `return` expression
2 |     (healthy as f64 / total as f64) * 100.0;
  |                                            - help: remove this semicolon to return this value
```

Remove the semicolon to restore it.

**[NARRATION]**  
> Third: **expressions versus statements**. Almost everything in Rust is an expression that evaluates to a value. That means `if` and `else` can be assigned directly to a variable—no separate ternary syntax needed.
>
> And inside a function, the last expression without a semicolon is its return value. Notice also we wrote `healthy as f64`—unlike Python, Rust never silently converts an integer into a float during division.
>
> Watch what happens if I accidentally put a semicolon at the end of `uptime_percent` and run `cargo check`. Adding a semicolon turns an expression into a statement that evaluates to the empty tuple `()`—Rust's unit type. And look at the compiler output: it doesn't just fail; it literally points at the semicolon and says `help: remove this semicolon to return this value`.

### 8:15–9:30 — `println!` Macros

**[ON SCREEN]**  
Side-by-side formatting comparison:

```python
# Python: f-strings (checked at runtime)
print(f"[{label}] port={port} pct={pct:.1f}%")
print(f"debug sample: {sample!r}")
```

```rust
// Rust: println! macro (format string checked at compile time)
println!("[{label}] port={port} pct={pct:.1}%");
println!("debug sample: {sample:?}");
```

**[NARRATION]**  
> Fourth: why does `println!` have an exclamation mark? Because it's a **macro**, not a regular function. Rust functions have a fixed number of typed parameters; `println!` takes a variable number of arguments and checks the format string at compile time.
>
> Use `{variable}` for display formatting, `{pct:.1}` for one decimal place—very close to Python f-strings—and `{sample:?}` when you want debug output, similar to Python's `!r` / `repr()`. If you forget an argument or misspell a variable inside the braces, `cargo check` catches it before your code ever runs.

---

## Beat 5: Live Demo — CLI Health-Check Pinger & Compiler Diagnostics (9:30–12:00)

### 9:30–10:15 — Writing the Pinger (With Intentional Bugs)

**[ON SCREEN]**  
Replace `src/main.rs` in `health_ping` with the full health-check pinger containing three deliberate issues:
1. A **type mismatch** (`let port: u16 = "8000";`, mimicking an unparsed string env var).
2. An **unused variable** (`let service_env = "staging";`).
3. A non-idiomatic boolean check (`if is_up == true`) for **Clippy** to catch.

```rust
use std::net::TcpStream;
use std::time::Instant;

fn uptime_percent(healthy: u32, total: u32) -> f64 {
    (healthy as f64 / total as f64) * 100.0
}

fn ping_tcp(host: &str, port: u16) -> (bool, u128) {
    let target = format!("{host}:{port}");
    let started = Instant::now();
    let is_up = TcpStream::connect(target).is_ok();
    let elapsed_ms = started.elapsed().as_millis();
    (is_up, elapsed_ms)
}

fn main() {
    let host = "127.0.0.1";
    let port: u16 = "8000";
    let max_attempts: u32 = 3;
    let service_env = "staging";
    let mut healthy_count: u32 = 0;

    println!("Pinging {host}:{port} ({max_attempts} attempts)...");

    for attempt in 1..=max_attempts {
        let (is_up, elapsed_ms) = ping_tcp(host, port);

        if is_up == true {
            healthy_count += 1;
        }

        let status = if is_up { "UP" } else { "DOWN" };
        println!("  attempt {attempt}/{max_attempts}: {status} ({elapsed_ms} ms)");
    }

    let uptime = uptime_percent(healthy_count, max_attempts);
    println!("Summary: {healthy_count}/{max_attempts} healthy ({uptime:.1}% uptime)");
}
```

**[NARRATION]**  
> Now let's put all of this together into a real CLI health-check pinger that checks whether our local FastAPI server on port `8000` is accepting TCP connections.
>
> We're using only the Rust standard library: `TcpStream::connect` to open a connection, `.is_ok()` to get a plain `bool` for now—we'll unpack `Result` properly in Episode 4—and `Instant::now()` to measure latency in milliseconds.
>
> Notice I've slipped in a couple of realistic mistakes: `port` is a string `"8000"` instead of a `u16`, `service_env` is declared and never used, and `if is_up == true` is redundant. Let's see how Cargo handles them.

### 10:15–11:15 — Inspecting `cargo check` and `cargo clippy` Diagnostics

**[ON SCREEN]**  
Run in terminal:

```bash
cargo check
```

Exact output:

```text
    Checking health_ping v0.1.0 (.../health_ping)
error[E0308]: mismatched types
  --> src/main.rs:18:21
   |
18 |     let port: u16 = "8000";
   |               ---   ^^^^^^ expected `u16`, found `&str`
   |               |
   |               expected due to this

For more information about this error, try `rustc --explain E0308`.
error: could not compile `health_ping` (bin "health_ping") due to 1 previous error
```

**[NARRATION]**  
> First, `cargo check` stops us immediately with `E0308: mismatched types`—expected `u16`, found `&str`. In Python, if `PORT="8000"` came out of an environment variable and slipped past validation, you might not discover it until a request hits that branch. Here, `rustc` points to the exact column and even gives us `rustc --explain E0308` if we want a full explanation.
>
> Let's fix `port` to `8000`, and then run both `cargo check` and `cargo clippy`.

**[ON SCREEN]**  
Edit line 18:

```rust
    let port: u16 = 8000;
```

Run in terminal:

```bash
cargo check
cargo clippy
```

Exact `cargo clippy` output:

```text
    Checking health_ping v0.1.0 (.../health_ping)
warning: unused variable: `service_env`
  --> src/main.rs:20:9
   |
20 |     let service_env = "staging";
   |         ^^^^^^^^^^^ help: if this is intentional, prefix it with an underscore: `_service_env`
   |
   = note: `#[warn(unused_variables)]` (part of `#[warn(unused)]`) on by default

warning: equality checks against true are unnecessary
  --> src/main.rs:28:12
   |
28 |         if is_up == true {
   |            ^^^^^^^^^^^^^ help: try: `is_up`
   |
   = help: for further information visit https://rust-lang.github.io/rust-clippy/rust-1.100.0/index.html#bool_comparison
   = note: `#[warn(clippy::bool_comparison)]` on by default

warning: `health_ping` (bin "health_ping") generated 2 warnings (run `cargo clippy --fix --bin "health_ping" -p health_ping -- ` to apply 2 suggestions)
```

**[NARRATION]**  
> Now the code compiles, and look at the two layers of feedback:
>
> `rustc` catches the unused variable `service_env` and tells us how to silence it if intentional—or, better, reminds us we forgot to include it in our output header.
>
> Then `cargo clippy`—Rust's built-in equivalent to `ruff`'s idiomatic rules—catches `if is_up == true` with `clippy::bool_comparison` and suggests simplifying it to `if is_up`.

### 11:15–12:00 — Fixing Diagnostics and Running the Pinger

**[ON SCREEN]**  
Apply the two fixes in `src/main.rs`:

```rust
    println!("[{service_env}] Pinging {host}:{port} ({max_attempts} attempts)...");
```

```rust
        if is_up {
            healthy_count += 1;
        }
```

Run in terminal:

```bash
cargo clippy -- -D warnings
cargo run
```

Exact output (with a local server listening on `127.0.0.1:8000`; note if no server is running, attempts report `DOWN` and `0/3 healthy (0.0% uptime)`):

```text
    Checking health_ping v0.1.0 (.../health_ping)
    Finished `dev` profile [unoptimized + debuginfo] target(s) in 0.06s
   Compiling health_ping v0.1.0 (.../health_ping)
    Finished `dev` profile [unoptimized + debuginfo] target(s) in 0.48s
     Running `target/debug/health_ping`
[staging] Pinging 127.0.0.1:8000 (3 attempts)...
  attempt 1/3: UP (0 ms)
  attempt 2/3: UP (0 ms)
  attempt 3/3: UP (0 ms)
Summary: 3/3 healthy (100.0% uptime)
```

**[NARRATION]**  
> Passing `-- -D warnings` to `cargo clippy` treats every warning as an error—great for CI. Zero warnings, clean compile, and `cargo run` executes our native binary in milliseconds, reporting all three probes and our formatted uptime summary.

---

## Beat 6: Recap & Teaser for Episode 2 (12:00–13:00)

### 12:00–12:35 — Recap

**[ON SCREEN]**  
Bullet checklist fading in one item at a time:
- **`cargo new` / `check` / `run` / `clippy`:** One unified toolchain replacing `uv` + `mypy` + `ruff` + `pytest`.
- **`Cargo.toml` + `Cargo.lock`:** Manifest and deterministic lockfile, zero virtualenvs.
- **`let` vs `let mut`:** Immutable by default; mutation is explicit.
- **Scalar types & expressions:** Explicit integer/float types (`u16`, `f64`), `if/else` returns values, no trailing `;` on implicit returns.
- **`println!` & compiler diagnostics:** Compile-time checked formatting, and `rustc`/`clippy` guide you directly to the fix.

**[NARRATION]**  
> Quick recap of what you just unlocked: Cargo gives you project scaffolding, fast type checking with `cargo check`, idiomatic linting with `cargo clippy`, and native execution with `cargo run`. Variables are immutable unless marked `mut`, expressions return values without a trailing semicolon, and compiler diagnostics are designed to be read as a pair-programming partner—not fought against.

### 12:35–13:00 — Episode 2 Teaser: Ownership & Borrowing

**[ON SCREEN]**  
Preview card: **Episode 2 — Ownership and Borrowing: Why Rust Has No Garbage Collector**  
Small teaser snippet showing a Python FastAPI helper silently mutating a `list` passed into it vs. Rust's `&T` and `&mut T`.

**[NARRATION]**  
> You might have noticed one strange type in our pinger signature today: `host: &str`, with that little ampersand in front. Why didn't we pass a `String`?
>
> In **Episode 2**, we're tackling Rust's defining feature: **Ownership and Borrowing**. We'll take a classic Python FastAPI bug—a helper function that silently mutates a list in place—port it to Rust, trigger a borrow-checker error on purpose, and see why Rust doesn't need a garbage collector to keep memory safe.
>
> See you in Episode 2.

---

## Appendix: Complete Verified `src/main.rs` (Final State)

Verified with `cargo check`, `cargo clippy -- -D warnings`, and `cargo run` on `cargo 1.100.1` / `rustc 1.100.1` (edition `2024`).

```rust
use std::net::TcpStream;
use std::time::Instant;

fn uptime_percent(healthy: u32, total: u32) -> f64 {
    (healthy as f64 / total as f64) * 100.0
}

fn ping_tcp(host: &str, port: u16) -> (bool, u128) {
    let target = format!("{host}:{port}");
    let started = Instant::now();
    let is_up = TcpStream::connect(target).is_ok();
    let elapsed_ms = started.elapsed().as_millis();
    (is_up, elapsed_ms)
}

fn main() {
    let host = "127.0.0.1";
    let port: u16 = 8000;
    let max_attempts: u32 = 3;
    let service_env = "staging";
    let mut healthy_count: u32 = 0;

    println!("[{service_env}] Pinging {host}:{port} ({max_attempts} attempts)...");

    for attempt in 1..=max_attempts {
        let (is_up, elapsed_ms) = ping_tcp(host, port);

        if is_up {
            healthy_count += 1;
        }

        let status = if is_up { "UP" } else { "DOWN" };
        println!("  attempt {attempt}/{max_attempts}: {status} ({elapsed_ms} ms)");
    }

    let uptime = uptime_percent(healthy_count, max_attempts);
    println!("Summary: {healthy_count}/{max_attempts} healthy ({uptime:.1}% uptime)");
}
```
