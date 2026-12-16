// A Rust program starts with SIGPIPE ignored, and a raw execv passes that on. std::process::Command puts it back.
use std::{ffi::CString, os::raw::c_char, process::Command, ptr};
unsafe extern "C" { fn execv(path: *const c_char, argv: *const *const c_char) -> i32; }
fn ignores_sigpipe(status: &str) -> bool {
    let hex = status.lines().find_map(|l| l.strip_prefix("SigIgn:")).expect("SigIgn line").trim();
    u64::from_str_radix(hex, 16).unwrap() & (1 << 12) != 0
}
fn main() {
    let args: Vec<String> = std::env::args().collect();
    if args.get(1).is_some_and(|a| a == "raw") {
        let v: Vec<CString> = ["/bin/cat", "/proc/self/status"].iter().map(|s| CString::new(*s).unwrap()).collect();
        let p = [v[0].as_ptr(), v[1].as_ptr(), ptr::null()];
        unsafe { execv(p[0], p.as_ptr()) };
        std::process::exit(127);
    }
    let read = |c: &mut Command| String::from_utf8(c.output().unwrap().stdout).unwrap();
    let own = ignores_sigpipe(&std::fs::read_to_string("/proc/self/status").unwrap());
    let raw = ignores_sigpipe(&read(Command::new(&args[0]).arg("raw")));
    let std_child = ignores_sigpipe(&read(Command::new("/bin/cat").arg("/proc/self/status")));
    println!("SIGPIPE ignored: in the Rust program {own}, after a raw execv {raw}, in a child of std::process::Command {std_child}");
    std::process::exit(if own && raw && !std_child { 0 } else { 1 });
}
