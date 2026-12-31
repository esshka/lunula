// Twin of quicksort.lun. The indexes are i64 because hi can become -1.
fn qsort(a: &mut [i64], lo: i64, hi: i64) {
    if lo >= hi {
        return;
    }
    let pivot = a[(lo + ((hi - lo) >> 1)) as usize];
    let (mut i, mut j) = (lo, hi);
    while i <= j {
        while a[i as usize] < pivot {
            i += 1;
        }
        while a[j as usize] > pivot {
            j -= 1;
        }
        if i <= j {
            a.swap(i as usize, j as usize);
            i += 1;
            j -= 1;
        }
    }
    if lo < j {
        qsort(a, lo, j);
    }
    if i < hi {
        qsort(a, i, hi);
    }
}

fn main() {
    let n = 5_000_000;
    let mut a = Vec::with_capacity(n);
    let mut st = 42i64;
    for _ in 0..n {
        st = (st * 1103515245 + 12345) & 2147483647;
        a.push(st);
    }
    qsort(&mut a, 0, n as i64 - 1);
    let mut chk = 0i64;
    for x in &a {
        chk = (chk * 31 + x) & 2147483647;
    }
    println!("{chk}");
}
