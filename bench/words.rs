// Twin of words.lun.
use std::collections::HashMap;
use std::fmt::Write;

fn main() {
    let mut text = String::new();
    let mut x = 42i64;
    for _ in 0..1_000_000 {
        x = (x * 1103515245 + 12345) & 2147483647;
        write!(text, "w{} ", (x >> 8) % 20000).unwrap();
    }
    let mut m: HashMap<&str, i64> = HashMap::new();
    for w in text.split(' ') {
        if !w.is_empty() {
            *m.entry(w).or_insert(0) += 1;
        }
    }
    println!("{} {} {}", text.len(), m.len(), m["w777"]);
}
