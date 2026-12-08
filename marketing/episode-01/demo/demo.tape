Output demo-recording.mp4
Set Shell "bash"
Set FontFamily "JetBrains Mono"
Set FontSize 22
Set Width 1920
Set Height 1080
Set Padding 40
Set Theme "Catppuccin Mocha"
Set TypingSpeed 45ms

Type "cp versions/04_buggy.rs health_ping/src/main.rs && clear"
Enter
Sleep 500ms

Type "cargo check --manifest-path health_ping/Cargo.toml"
Enter
Sleep 3s

Type "cp versions/05_type_fixed.rs health_ping/src/main.rs"
Enter
Sleep 500ms

Type "cargo clippy --manifest-path health_ping/Cargo.toml"
Enter
Sleep 3s

Type "cp versions/06_final.rs health_ping/src/main.rs"
Enter
Sleep 500ms

Type "cargo clippy --manifest-path health_ping/Cargo.toml -- -D warnings"
Enter
Sleep 2s

Type "cargo run --manifest-path health_ping/Cargo.toml"
Enter
Sleep 3s
