#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
MANIFEST="$SCRIPT_DIR/health_ping/Cargo.toml"
MAIN_RS="$SCRIPT_DIR/health_ping/src/main.rs"
SERVER_PID=""

cleanup() {
    if [[ -n "$SERVER_PID" ]]; then
        kill "$SERVER_PID" 2>/dev/null || true
        wait "$SERVER_PID" 2>/dev/null || true
    fi
    cp "$SCRIPT_DIR/versions/06_final.rs" "$MAIN_RS"
}
trap cleanup EXIT

section() {
    printf "\n============================================================\n"
    printf " %s\n" "$1"
    printf "============================================================\n"
}

section "Step 1 (Beat 4): Trailing semicolon expression error (expected E0308)"
cp "$SCRIPT_DIR/versions/03_semicolon_bug.rs" "$MAIN_RS"
cargo check --manifest-path "$MANIFEST" || true

section "Step 2 (Beat 5): Buggy pinger — type mismatch on port (expected E0308)"
cp "$SCRIPT_DIR/versions/04_buggy.rs" "$MAIN_RS"
cargo check --manifest-path "$MANIFEST" || true

section "Step 3 (Beat 5): Type fixed — unused variable + clippy::bool_comparison"
cp "$SCRIPT_DIR/versions/05_type_fixed.rs" "$MAIN_RS"
cargo check --manifest-path "$MANIFEST"
cargo clippy --manifest-path "$MANIFEST"

section "Step 4 (Beat 5): Final pinger — strict clippy (-D warnings)"
cp "$SCRIPT_DIR/versions/06_final.rs" "$MAIN_RS"
cargo clippy --manifest-path "$MANIFEST" -- -D warnings

section "Step 5 (Beat 5): Run final pinger against 127.0.0.1:8000 (UP case)"
if ! python3 -c "import socket; s = socket.create_connection(('127.0.0.1', 8000), 0.2); s.close()" 2>/dev/null; then
    python3 "$SCRIPT_DIR/mock_server.py" 8000 &
    SERVER_PID=$!
    sleep 0.4
fi
cargo run --manifest-path "$MANIFEST"
