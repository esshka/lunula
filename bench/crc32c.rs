use std::convert::TryInto;

// Castagnoli, slicing by eight, like hash/crc32c.
fn make_table() -> [u32; 2048] {
    let mut t = [0; 2048];
    for i in 0..256 {
        let mut c = i as u32;
        for _ in 0..8 {
            c = (c >> 1) ^ if c & 1 == 1 { 0x82f63b78 } else { 0 };
        }
        t[i] = c;
    }
    for i in 256..2048 {
        let p = t[i - 256];
        t[i] = (p >> 8) ^ t[p as u8 as usize];
    }
    t
}

fn crc32c(data: &[u8], table: &[u32; 2048]) -> u32 {
    let mut c = !0u32;
    let mut chunks = data.chunks_exact(8);
    for block in &mut chunks {
        c ^= u32::from_le_bytes(block[..4].try_into().unwrap());
        c = table[1792 + c as u8 as usize]
            ^ table[1536 + (c >> 8) as u8 as usize]
            ^ table[1280 + (c >> 16) as u8 as usize]
            ^ table[1024 + (c >> 24) as usize]
            ^ table[768 + block[4] as usize]
            ^ table[512 + block[5] as usize]
            ^ table[256 + block[6] as usize]
            ^ table[block[7] as usize];
    }
    for &x in chunks.remainder() {
        c = (c >> 8) ^ table[(c as u8 ^ x) as usize];
    }
    !c
}

fn main() {
    let mut data: Vec<u8> = (0..65537).map(|i| (i * 37) as u8).collect();
    let mut sum = 0u64;
    let table = make_table();
    for i in 0..1024 {
        data[i] = i as u8;
        sum += crc32c(std::hint::black_box(&data), &table) as u64;
    }
    println!("{sum}");
}
