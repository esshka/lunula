// Twin of hashmap.lun, with the map of the standard library.
use std::collections::HashMap;

fn main() {
    let mut m: HashMap<i64, i64> = HashMap::new();
    let mut x = 42i64;
    for _ in 0..5_000_000 {
        x = (x * 1103515245 + 12345) & 2147483647;
        *m.entry((x >> 8) % 500000).or_insert(0) += 1;
    }
    println!("{} {}", m.len(), m.values().max().unwrap());
}
