// Twin of matmul.lun.
const N: usize = 400;

fn matrix(seed: f64) -> Vec<f64> {
    (0..N * N).map(|i| seed * ((i * 7) % 100) as f64).collect()
}

fn mul(a: &[f64], b: &[f64]) -> Vec<f64> {
    let mut c = vec![0.0; N * N];
    for i in 0..N {
        for k in 0..N {
            let x = a[i * N + k];
            for j in 0..N {
                c[i * N + j] += x * b[k * N + j];
            }
        }
    }
    c
}

fn main() {
    let c = mul(&matrix(0.5), &matrix(0.25));
    let trace: f64 = (0..N).map(|i| c[i * N + i]).sum();
    println!("{trace:?}");
}
