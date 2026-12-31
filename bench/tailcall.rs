// Twin of tailcall.lun. Rust has no guaranteed tail call, but its optimizer makes a loop here.
fn count(left: i64, sum: i64) -> i64 {
    if left <= 0 { sum } else { count(left - 1, sum + (left & 7)) }
}

fn main() {
    println!("{}", count(std::hint::black_box(50_000_000), 0));
}
