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
