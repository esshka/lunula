const B64: &[u8; 64] = b"ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/";

fn encode(data: &[u8]) -> String {
    let mut out = vec![b'='; (data.len() + 2) / 3 * 4];
    let mut blocks = data.chunks_exact(3);
    for (x, dst) in (&mut blocks).zip(out.chunks_exact_mut(4)) {
        let v = (x[0] as usize) << 16 | (x[1] as usize) << 8 | x[2] as usize;
        dst[0] = B64[v >> 18];
        dst[1] = B64[(v >> 12) & 63];
        dst[2] = B64[(v >> 6) & 63];
        dst[3] = B64[v & 63];
    }
    let rest = blocks.remainder();
    if !rest.is_empty() {
        let p = out.len() - 4;
        let v = (rest[0] as usize) << 16 | (*rest.get(1).unwrap_or(&0) as usize) << 8;
        out[p] = B64[v >> 18];
        out[p + 1] = B64[(v >> 12) & 63];
        if rest.len() == 2 {
            out[p + 2] = B64[(v >> 6) & 63];
        }
    }
    // Every output byte is from the ASCII alphabet or padding.
    unsafe { String::from_utf8_unchecked(out) }
}

fn decode(text: &str, rev: &[u8; 256]) -> Option<Vec<u8>> {
    let s = text.as_bytes();
    if s.len() % 4 != 0 {
        return None;
    }
    let pad = if s.ends_with(b"==") {
        2
    } else if s.ends_with(b"=") {
        1
    } else {
        0
    };
    let mut out = vec![0; s.len() / 4 * 3 - pad];
    let mut bad = 0;
    for (x, dst) in s.chunks_exact(4).zip(out.chunks_exact_mut(3)) {
        let a = rev[x[0] as usize];
        let b = rev[x[1] as usize];
        let c = rev[x[2] as usize];
        let d = rev[x[3] as usize];
        bad |= a | b | c | d;
        dst[0] = a << 2 | b >> 4;
        dst[1] = b << 4 | c >> 2;
        dst[2] = c << 6 | d;
    }
    if pad != 0 {
        let x = &s[s.len() - 4..];
        let p = out.len() + pad - 3;
        let a = rev[x[0] as usize];
        let b = rev[x[1] as usize];
        bad |= a | b;
        out[p] = a << 2 | b >> 4;
        if pad == 1 {
            let c = rev[x[2] as usize];
            bad |= c;
            out[p + 1] = b << 4 | c >> 2;
        }
    }
    if bad >= 64 {
        None
    } else {
        Some(out)
    }
}

fn main() {
    let mut data: Vec<u8> = (0..65537).map(|i| (i * 37) as u8).collect();
    let mut sum = 0u64;
    let mut rev = [255u8; 256];
    for (i, &c) in B64.iter().enumerate() {
        rev[c as usize] = i as u8;
    }
    for i in 0..256 {
        data[i] = i as u8;
        let text = encode(std::hint::black_box(&data));
        let decoded = decode(std::hint::black_box(&text), &rev).unwrap();
        sum += (text.as_bytes()[i] as usize + decoded[i] as usize + decoded.len()) as u64;
    }
    println!("{sum}");
}
