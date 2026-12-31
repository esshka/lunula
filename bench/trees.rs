// Twin of trees.lun.
struct Tree { left: Option<Box<Tree>>, right: Option<Box<Tree>> }
fn build(d: i64) -> Option<Box<Tree>> { if d == 0 { None } else { Some(Box::new(Tree { left: build(d - 1), right: build(d - 1) })) } }
fn count(t: &Option<Box<Tree>>) -> i64 { match t { Some(x) => 1 + count(&x.left) + count(&x.right), None => 0 } }
fn main() {
    let mut s = 0;
    for _ in 0..200 { let t = build(14); s += count(&t); }
    let long = build(20);
    println!("{} {}", s, count(&long));
}
