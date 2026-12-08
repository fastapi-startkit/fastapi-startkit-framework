fn uptime_percent(healthy: u32, total: u32) -> f64 {
    (healthy as f64 / total as f64) * 100.0;
}

fn main() {
    let pct = uptime_percent(2, 3);
    println!("{pct:.1}%");
}
