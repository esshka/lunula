// Twin of letters.lun: the same tests, written in the same way.
fn is_letter(c: i64) -> bool {
    (c >= 97 && c <= 122) || (c >= 65 && c <= 90)
}
fn is_space(c: i64) -> bool {
    c == 32 || c == 9 || c == 10 || c == 13
}
fn lower(c: i64) -> i64 {
    if c >= 65 && c <= 90 { c + 32 } else { c }
}
fn main() {
    let n = 4_000_000;
    let mut text = vec![0u8; n];
    let mut x = 42i64;
    for i in 0..n {
        x = x.wrapping_mul(1103515245).wrapping_add(12345) & 2147483647;
        text[i] = ((x >> 8) & 127) as u8;
    }
    let (mut letters, mut words, mut hash) = (0i64, 0i64, 0i64);
    for _ in 0..20 {
        for i in 0..n {
            if is_letter(text[i] as i64) {
                letters += 1;
            }
        }
        let mut inside = false;
        for i in 0..n {
            let space = is_space(text[i] as i64);
            if inside && space {
                words += 1;
            }
            inside = !space;
        }
        for i in 0..n {
            hash = hash.wrapping_mul(31) ^ lower(text[i] as i64);
        }
    }
    println!("{letters} {words} {hash}");
}
