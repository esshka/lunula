// Validate the same grammar as json/parse and retain top-level offsets.
struct Parser<'a> {
    bytes: &'a [u8],
    i: usize,
    tops: Vec<usize>,
}

impl Parser<'_> {
    fn ch(&self) -> u8 {
        *self.bytes.get(self.i).unwrap_or(&0)
    }
    fn ws(&mut self) {
        while matches!(self.ch(), b' ' | b'\t' | b'\r' | b'\n') {
            self.i += 1;
        }
    }
    fn eat(&mut self, c: u8) -> bool {
        if self.ch() != c {
            return false;
        }
        self.i += 1;
        true
    }
    fn string(&mut self) -> bool {
        if !self.eat(b'"') {
            return false;
        }
        loop {
            let c = self.ch();
            self.i += 1;
            match c {
                b'"' => return true,
                0..=31 => return false,
                b'\\' => {
                    let x = self.ch();
                    self.i += 1;
                    match x {
                        b'u' => {
                            for _ in 0..4 {
                                if !self.ch().is_ascii_hexdigit() {
                                    return false;
                                }
                                self.i += 1;
                            }
                        }
                        b'"' | b'\\' | b'/' | b'b' | b'f' | b'n' | b'r' | b't' => (),
                        _ => return false,
                    }
                }
                _ => (),
            }
        }
    }
    fn digits(&mut self) -> bool {
        let start = self.i;
        while self.ch().is_ascii_digit() {
            self.i += 1;
        }
        self.i > start
    }
    fn word(&mut self, s: &[u8]) -> bool {
        s.iter().all(|&x| self.eat(x))
    }
    fn value(&mut self, depth: usize) -> bool {
        if depth > 512 {
            return false;
        }
        self.ws();
        match self.ch() {
            c @ (b'[' | b'{') => {
                let end = if c == b'[' { b']' } else { b'}' };
                self.i += 1;
                self.ws();
                if self.eat(end) {
                    return true;
                }
                loop {
                    self.ws();
                    if depth == 0 {
                        self.tops.push(self.i);
                    }
                    if c == b'{' {
                        if !self.string() {
                            return false;
                        }
                        self.ws();
                        if !self.eat(b':') {
                            return false;
                        }
                    }
                    if !self.value(depth + 1) {
                        return false;
                    }
                    self.ws();
                    if self.eat(end) {
                        return true;
                    }
                    if !self.eat(b',') {
                        return false;
                    }
                }
            }
            b'"' => self.string(),
            b't' => self.word(b"true"),
            b'f' => self.word(b"false"),
            b'n' => self.word(b"null"),
            b'-' | b'0'..=b'9' => {
                self.eat(b'-');
                if !self.eat(b'0') && !self.digits() {
                    return false;
                }
                if self.eat(b'.') && !self.digits() {
                    return false;
                }
                if self.eat(b'e') || self.eat(b'E') {
                    if !self.eat(b'-') {
                        self.eat(b'+');
                    }
                    return self.digits();
                }
                true
            }
            _ => false,
        }
    }
}

fn main() {
    let mut text = String::from("[");
    for i in 0..1024 {
        if i > 0 {
            text.push(',');
        }
        text.push_str("{\"id\":");
        text.push_str(&i.to_string());
        text.push_str(",\"name\":\"A short message with an escaped\\nline\",\"active\":true,\"data\":[null,-2.5e3]}");
    }
    text.push(']');
    let mut sum = 0;
    for i in 0..256 {
        let mut p = Parser {
            bytes: std::hint::black_box(text.as_bytes()),
            i: 0,
            tops: Vec::new(),
        };
        assert!(p.value(0));
        p.ws();
        assert_eq!(p.i, text.len());
        sum += p.tops.len() + p.tops[i * 4];
    }
    println!("{sum}");
}
