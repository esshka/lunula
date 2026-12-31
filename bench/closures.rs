// Twin of closures.lun: each step makes a new Vec, as there.
fn main() {
    let v: Vec<i64> = (0..1_000_000).collect();
    let mut total = 0i64;
    for r in 0..50 {
        let squares: Vec<i64> = v.iter().map(|x| x * x + r).collect();
        let some: Vec<i64> = squares.iter().copied().filter(|x| x % 3 == 1).collect();
        total += some.iter().fold(0, |a, x| a ^ x);
    }
    println!("{total}");
}
