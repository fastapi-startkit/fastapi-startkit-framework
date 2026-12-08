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
