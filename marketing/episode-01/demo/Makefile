.PHONY: help beat-hello beat-scalars beat-semicolon beat-buggy beat-type-fixed beat-final \
        check clippy clippy-strict run server reproduce reset

CARGO_MANIFEST := health_ping/Cargo.toml
MAIN_RS := health_ping/src/main.rs

help:
	@echo "Episode 1 Demo Targets:"
	@echo "  make beat-hello       Load Beat 2 initial Hello World and run cargo check/run"
	@echo "  make beat-scalars     Load Beat 3 scalar types demo and run"
	@echo "  make beat-semicolon   Load Beat 4 trailing-semicolon bug and show rustc E0308"
	@echo "  make beat-buggy       Load Beat 5 buggy pinger and show rustc type mismatch"
	@echo "  make beat-type-fixed  Load Beat 5 after port fix and show unused var + clippy lint"
	@echo "  make beat-final       Load Beat 5 final pinger, run strict clippy and cargo run"
	@echo "  make server           Start local health-check server on 127.0.0.1:8000"
	@echo "  make reproduce        Run the full step-by-step diagnostic and fix sequence"
	@echo "  make reset            Restore health_ping/src/main.rs to final verified version"

beat-hello:
	cp versions/01_hello.rs $(MAIN_RS)
	cargo check --manifest-path $(CARGO_MANIFEST)
	cargo run --manifest-path $(CARGO_MANIFEST)

beat-scalars:
	cp versions/02_scalars.rs $(MAIN_RS)
	cargo clippy --manifest-path $(CARGO_MANIFEST) -- -D warnings
	cargo run --manifest-path $(CARGO_MANIFEST)

beat-semicolon:
	cp versions/03_semicolon_bug.rs $(MAIN_RS)
	-cargo check --manifest-path $(CARGO_MANIFEST)

beat-buggy:
	cp versions/04_buggy.rs $(MAIN_RS)
	-cargo check --manifest-path $(CARGO_MANIFEST)

beat-type-fixed:
	cp versions/05_type_fixed.rs $(MAIN_RS)
	cargo check --manifest-path $(CARGO_MANIFEST)
	cargo clippy --manifest-path $(CARGO_MANIFEST)

beat-final:
	cp versions/06_final.rs $(MAIN_RS)
	cargo clippy --manifest-path $(CARGO_MANIFEST) -- -D warnings
	cargo run --manifest-path $(CARGO_MANIFEST)

check:
	cargo check --manifest-path $(CARGO_MANIFEST)

clippy:
	cargo clippy --manifest-path $(CARGO_MANIFEST)

clippy-strict:
	cargo clippy --manifest-path $(CARGO_MANIFEST) -- -D warnings

run:
	cargo run --manifest-path $(CARGO_MANIFEST)

server:
	python3 mock_server.py 8000

reproduce:
	bash reproduce.sh

reset:
	cp versions/06_final.rs $(MAIN_RS)
