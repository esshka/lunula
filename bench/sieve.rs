// Twin of sieve.lun.
fn main() {
    let n = 50_000_000usize;
    let mut composite = vec![0u8; n];
    let mut count = 0;
    for i in 2..n {
        if composite[i] == 0 {
            count += 1;
            if i < 7072 {
                let mut j = i * i;
                while j < n {
                    composite[j] = 1;
                    j += i;
                }
            }
        }
    }
    println!("{} {}", count, composite[49]);
}
