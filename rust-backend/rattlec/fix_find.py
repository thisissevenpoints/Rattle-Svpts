import pathlib

p = pathlib.Path('src/main.rs')
t = p.read_text(encoding='utf-8')

old = '''/// `id=name` for every function, as digits: a name is the decimal codes of its
/// characters, so `view` is `0118010501010119`.
fn find_function(names: &str, wanted: &str) -> Option<u64> {
    let codes: Vec<u8> = wanted.bytes().collect();
    let mut digits = String::new();
    for code in codes {
        digits.push_str(&code.to_string());
    }
    let mut found = None;
    for line in names.lines() {
        let mut parts = line.splitn(2, '=');
        let at = parts.next()?.trim();
        let name = parts.next().unwrap_or("").trim();
        if name == digits {
            found = at.parse().ok();
        }
    }
    found
}'''

new = '''/// `id=name` for every function, as digits: a name is the decimal codes of its
/// characters, so `view` is `0118010501010119`.
fn find_function(names: &str, wanted: &str) -> Option<u64> {
    let mut digits = String::new();
    for code in wanted.bytes() {
        digits.push_str(&code.to_string());
    }
    for line in names.lines() {
        let mut parts = line.splitn(2, '=');
        let at = parts.next().unwrap_or("").trim();
        let name = parts.next().unwrap_or("").trim();
        if name == digits {
            return at.parse().ok();
        }
    }
    None
}'''
assert old in t
t = t.replace(old, new, 1)

# shell 里加 decode
t = t.replace(
    '        "use std::mem::MaybeUninit;\\\\n\\\\\n         mod program;\\\\n\\\\',
    '        "use std::mem::MaybeUninit;\\\\n\\\\\n         mod program;\\\\n\\\\\n         fn decode(v: u32) -> String {{\\\\n             let b = [(v >> 24) as u8, (v >> 16) as u8, (v >> 8) as u8, v as u8];\\\\n             b.iter().take_while(|&&c| c != 0).map(|&c| c as char).collect()\\\\n         }}\\\\n\\\\',
    1)
p.write_text(t, encoding='utf-8', newline='\n')
print('ok')