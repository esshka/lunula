// Twin of strings.lun.
fn main() {
    let mut total = 0;
    for i in 0..3_000_000i64 {
        let s = format!("item-{}:{}", i, i * 7);
        total += s.len();
    }
    println!("{total}");
}
