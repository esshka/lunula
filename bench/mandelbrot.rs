// Twin of mandelbrot.lun.
const N: i64 = 1000;

fn stays(cr: f64, ci: f64) -> bool {
    let (mut zr, mut zi) = (0.0, 0.0);
    for _ in 0..50 {
        let (rr, ii) = (zr * zr, zi * zi);
        if rr + ii > 4.0 {
            return false;
        }
        zi = 2.0 * zr * zi + ci;
        zr = rr - ii + cr;
    }
    true
}

fn main() {
    let mut n = 0;
    for y in 0..N {
        let ci = 2.0 * y as f64 / N as f64 - 1.0;
        for x in 0..N {
            if stays(2.0 * x as f64 / N as f64 - 1.5, ci) {
                n += 1;
            }
        }
    }
    println!("{n}");
}
