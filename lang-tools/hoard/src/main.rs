//! hoard: backups that store every piece of data once. See rust.html for the guide that builds it.
//! A store is a folder: chunks/ab/<sha256> holds file pieces, snaps/<sha256> holds one text file per backup.
use sha2::{Digest, Sha256};
use std::collections::{BTreeMap, HashMap, HashSet};
use std::ffi::OsString;
use std::fs::{self, File, Permissions};
use std::io::{self, Read, Write};
use std::os::unix::ffi::{OsStrExt, OsStringExt};
use std::os::unix::fs::{MetadataExt, PermissionsExt, symlink};
use std::path::{Component, Path, PathBuf};
use std::time::{Duration, SystemTime, UNIX_EPOCH};

// ponytail: fixed-size pieces. Inserting a byte at the front of a file re-stores all of it; content-defined chunking fixes that.
const CHUNK: usize = 1 << 20;
const FORMAT: &str = "hoard 1\n";
const USAGE: &str = "usage: hoard dupes DIR | init STORE | save STORE DIR | list STORE | restore STORE ID DEST | verify STORE";

type Res<T> = Result<T, Box<dyn std::error::Error>>;

fn main() {
    let args: Vec<OsString> = std::env::args_os().skip(1).collect();
    if let Err(e) = run(&args) {
        eprintln!("hoard: {e}");
        std::process::exit(1);
    }
}

fn run(args: &[OsString]) -> Res<()> {
    let cmd = args.first().and_then(|a| a.to_str()).unwrap_or("");
    let rest: Vec<&Path> = args.iter().skip(1).map(Path::new).collect();
    match (cmd, rest.as_slice()) {
        ("dupes", [dir]) => dupes(dir),
        ("init", [store]) => init(store),
        ("save", [store, dir]) => save(&open(store)?, dir),
        ("list", [store]) => list(&open(store)?),
        ("restore", [store, id, dest]) => restore(&open(store)?, &id.to_string_lossy(), dest),
        ("verify", [store]) => verify(&open(store)?),
        _ => Err(USAGE.into()),
    }
}

// ---------- helpers ----------

fn hex(bytes: &[u8]) -> String {
    bytes.iter().map(|b| format!("{b:02x}")).collect()
}
fn sha(bytes: &[u8]) -> String {
    hex(&Sha256::digest(bytes))
}
fn at<E: std::fmt::Display>(p: &Path) -> impl Fn(E) -> String {
    move |e| format!("{}: {e}", p.display())
}

/// Paths are bytes on Linux, not UTF-8. Write every awkward byte as %XX so that one entry is one line.
fn escape(p: &Path) -> String {
    p.as_os_str().as_bytes().iter()
        .map(|&b| if b.is_ascii_graphic() && b != b'%' { (b as char).to_string() } else { format!("%{b:02x}") })
        .collect()
}
fn unescape(s: &str) -> Option<PathBuf> {
    let (mut out, mut it) = (Vec::new(), s.bytes());
    while let Some(b) = it.next() {
        out.push(if b == b'%' {
            let (hi, lo) = (it.next()? as char, it.next()? as char);
            (hi.to_digit(16)? * 16 + lo.to_digit(16)?) as u8
        } else { b });
    }
    Some(PathBuf::from(OsString::from_vec(out)))
}

/// Everything under `dir`, parents before children, in a fixed order. Never follows links.
fn walk(dir: &Path, skip: Option<&Path>, out: &mut Vec<PathBuf>) -> Res<()> {
    let mut names: Vec<_> = fs::read_dir(dir).map_err(at(dir))?.collect::<Result<_, _>>()?;
    names.sort_by_key(|e| e.file_name());
    for e in names {
        let p = e.path();
        if skip.is_some_and(|s| p.canonicalize().is_ok_and(|c| c == s)) { continue }
        let is_dir = e.file_type()?.is_dir();
        out.push(p.clone());
        if is_dir { walk(&p, skip, out)? }
    }
    Ok(())
}

/// Read until the buffer is full or the file ends: one read() may return less.
fn read_full(f: &mut impl Read, buf: &mut [u8]) -> io::Result<usize> {
    let mut n = 0;
    while n < buf.len() {
        match f.read(&mut buf[n..]) {
            Ok(0) => break,
            Ok(k) => n += k,
            Err(e) if e.kind() == io::ErrorKind::Interrupted => {}
            Err(e) => return Err(e),
        }
    }
    Ok(n)
}

// ---------- dupes ----------

fn dupes(dir: &Path) -> Res<()> {
    let mut all = Vec::new();
    walk(dir, None, &mut all)?;
    let mut by_size: BTreeMap<u64, Vec<PathBuf>> = BTreeMap::new();
    let mut seen = HashSet::new();
    for p in all {
        let m = fs::symlink_metadata(&p)?;
        // Two hard links to one file waste nothing, so count each inode once.
        if m.is_file() && m.len() > 0 && seen.insert((m.dev(), m.ino())) { by_size.entry(m.len()).or_default().push(p) }
    }
    let mut wasted = 0;
    for (size, files) in by_size.into_iter().rev().filter(|(_, f)| f.len() > 1) {
        let mut by_hash: BTreeMap<String, Vec<PathBuf>> = BTreeMap::new();
        for p in files {
            let mut h = Sha256::new();
            io::copy(&mut File::open(&p).map_err(at(&p))?, &mut h)?;
            by_hash.entry(hex(&h.finalize())).or_default().push(p);
        }
        for same in by_hash.into_values().filter(|v| v.len() > 1) {
            wasted += size * (same.len() as u64 - 1);
            println!("{size} bytes x {}", same.len());
            for p in same { println!("  {}", p.display()) }
        }
    }
    println!("wasted: {wasted} bytes");
    Ok(())
}

// ---------- the store ----------

struct Store { root: PathBuf }

fn init(root: &Path) -> Res<()> {
    if fs::read_dir(root).is_ok_and(|mut d| d.next().is_some()) { return Err(format!("{}: not empty", root.display()).into()) }
    fs::create_dir_all(root.join("chunks"))?;
    fs::create_dir_all(root.join("snaps"))?;
    write_safely(&root.join("format"), FORMAT.as_bytes())?;
    println!("created {}", root.display());
    Ok(())
}
fn open(root: &Path) -> Res<Store> {
    match fs::read_to_string(root.join("format")) {
        Ok(f) if f == FORMAT => Ok(Store { root: root.canonicalize()? }),
        _ => Err(format!("{}: not a hoard store (run hoard init)", root.display()).into()),
    }
}

/// A crash leaves either the old state or the complete new file, never half of one.
fn write_safely(path: &Path, data: &[u8]) -> Res<()> {
    let dir = path.parent().ok_or("no parent folder")?;
    let tmp = dir.join(format!(".tmp-{}", std::process::id()));
    let mut f = File::create(&tmp).map_err(at(&tmp))?;
    f.write_all(data)?;
    f.sync_all()?;
    fs::rename(&tmp, path)?;
    File::open(dir)?.sync_all()?; // the rename itself lives in the folder
    Ok(())
}

impl Store {
    fn chunk_path(&self, id: &str) -> PathBuf { self.root.join("chunks").join(&id[..2]).join(id) }

    /// Store one piece. Returns its id and whether it was new.
    fn put(&self, data: &[u8]) -> Res<(String, bool)> {
        let id = sha(data);
        let path = self.chunk_path(&id);
        if path.exists() { return Ok((id, false)) }
        fs::create_dir_all(path.parent().ok_or("no parent folder")?)?;
        write_safely(&path, data)?;
        Ok((id, true))
    }
    /// Load one piece and check that it still is what its name says.
    fn get(&self, id: &str) -> Res<Vec<u8>> {
        let data = fs::read(self.chunk_path(id)).map_err(|e| format!("chunk {id}: {e}"))?;
        if sha(&data) != id { return Err(format!("chunk {id}: damaged").into()) }
        Ok(data)
    }
    fn snaps(&self) -> Res<Vec<String>> {
        let mut v = Vec::new();
        for e in fs::read_dir(self.root.join("snaps"))? {
            let name = e?.file_name().to_string_lossy().into_owned();
            if !name.starts_with('.') { v.push(name) }
        }
        Ok(v)
    }
    fn load(&self, id: &str) -> Res<Snapshot> {
        let text = fs::read(self.root.join("snaps").join(id))?;
        if sha(&text) != id { return Err(format!("snapshot {id}: damaged").into()) }
        Snapshot::parse(std::str::from_utf8(&text)?).ok_or_else(|| format!("snapshot {id}: cannot read it").into())
    }
}

// ---------- snapshots ----------

#[derive(Debug, PartialEq)]
enum Kind { Dir, Link(PathBuf), File { mtime: (u64, u32), chunks: Vec<String> } }
#[derive(Debug, PartialEq)]
struct Entry { path: PathBuf, mode: u32, kind: Kind }
#[derive(Debug, PartialEq)]
struct Snapshot { time: u64, source: PathBuf, entries: Vec<Entry> }

impl Snapshot {
    fn to_text(&self) -> String {
        let mut s = format!("time {}\nsource {}\n", self.time, escape(&self.source));
        for e in &self.entries {
            let (p, m) = (escape(&e.path), e.mode);
            s += &match &e.kind {
                Kind::Dir => format!("d {m:o} {p}\n"),
                Kind::Link(to) => format!("l {m:o} {p} {}\n", escape(to)),
                Kind::File { mtime, chunks } => format!("f {m:o} {p} {}.{} {}\n", mtime.0, mtime.1, chunks.join(",")),
            };
        }
        s
    }
    fn parse(text: &str) -> Option<Snapshot> {
        let mut lines = text.lines();
        let time = lines.next()?.strip_prefix("time ")?.parse().ok()?;
        let source = unescape(lines.next()?.strip_prefix("source ")?)?;
        let entries = lines.map(|l| {
            let f: Vec<&str> = l.split(' ').collect();
            let (mode, path) = (u32::from_str_radix(f.get(1)?, 8).ok()?, unescape(f.get(2)?)?);
            // A store may come from someone else: a path must stay inside the folder we restore into.
            if !path.components().all(|c| matches!(c, Component::Normal(_))) { return None }
            let kind = match (f[0], &f[3..]) {
                ("d", []) => Kind::Dir,
                ("l", [to]) => Kind::Link(unescape(to)?),
                ("f", [t, ids]) => {
                    let (s, n) = t.split_once('.')?;
                    let chunks: Vec<String> = ids.split(',').filter(|i| !i.is_empty()).map(String::from).collect();
                    if !chunks.iter().all(|c| c.len() == 64 && c.bytes().all(|b| b.is_ascii_hexdigit())) { return None }
                    Kind::File { mtime: (s.parse().ok()?, n.parse().ok().filter(|&n| n < 1_000_000_000)?), chunks }
                }
                _ => return None,
            };
            Some(Entry { path, mode, kind })
        }).collect::<Option<_>>()?;
        Some(Snapshot { time, source, entries })
    }
}

fn save(store: &Store, dir: &Path) -> Res<()> {
    let mut paths = Vec::new();
    walk(dir, Some(&store.root), &mut paths)?;
    let (mut entries, mut buf) = (Vec::new(), vec![0; CHUNK]);
    let (mut read, mut added) = (0, 0);
    for p in &paths {
        let m = fs::symlink_metadata(p).map_err(at(p))?;
        let kind = if m.is_dir() { Kind::Dir }
        else if m.is_symlink() { Kind::Link(fs::read_link(p)?) }
        else if m.is_file() {
            let (mut f, mut chunks) = (File::open(p).map_err(at(p))?, Vec::new());
            loop {
                let n = read_full(&mut f, &mut buf).map_err(at(p))?;
                if n == 0 { break }
                let (id, new) = store.put(&buf[..n])?;
                read += n;
                if new { added += n }
                chunks.push(id);
            }
            let t = m.modified()?.duration_since(UNIX_EPOCH).unwrap_or_default();
            Kind::File { mtime: (t.as_secs(), t.subsec_nanos()), chunks }
        } else { eprintln!("hoard: skipped {} (not a file, folder or link)", p.display()); continue };
        entries.push(Entry { path: p.strip_prefix(dir)?.to_path_buf(), mode: m.permissions().mode() & 0o7777, kind });
    }
    let time = SystemTime::now().duration_since(UNIX_EPOCH)?.as_secs();
    let n = entries.len();
    let text = Snapshot { time, source: dir.canonicalize()?, entries }.to_text();
    let id = sha(text.as_bytes());
    write_safely(&store.root.join("snaps").join(&id), text.as_bytes())?; // last, so a snapshot never names a missing chunk
    println!("snapshot {} ({n} entries, {read} bytes read, {added} bytes new)", &id[..12]);
    Ok(())
}

fn list(store: &Store) -> Res<()> {
    let mut all = Vec::new();
    for id in store.snaps()? { all.push((store.load(&id)?, id)) }
    all.sort_by(|a, b| (a.0.time, &a.1).cmp(&(b.0.time, &b.1)));
    for (s, id) in all { println!("{} time={} entries={} {}", &id[..12], s.time, s.entries.len(), s.source.display()) }
    Ok(())
}

fn restore(store: &Store, id: &str, dest: &Path) -> Res<()> {
    let found: Vec<String> = store.snaps()?.into_iter().filter(|s| !id.is_empty() && s.starts_with(id)).collect();
    let [full] = found.as_slice() else { return Err(format!("{} snapshots match {id:?}", found.len()).into()) };
    let snap = store.load(full)?;
    if fs::read_dir(dest).is_ok_and(|mut d| d.next().is_some()) { return Err(format!("{}: not empty", dest.display()).into()) }
    fs::create_dir_all(dest)?;
    for e in &snap.entries {
        let to = dest.join(&e.path);
        match &e.kind {
            Kind::Dir => fs::create_dir_all(&to).map_err(at(&to))?,
            Kind::Link(_) => {}
            Kind::File { mtime, chunks } => {
                let mut f = File::create_new(&to).map_err(at(&to))?;
                for c in chunks { f.write_all(&store.get(c)?)? }
                f.set_permissions(Permissions::from_mode(e.mode))?;
                f.set_modified(UNIX_EPOCH + Duration::new(mtime.0, mtime.1))?;
            }
        }
    }
    // Links after files, so no file is ever written through one. Folder modes last, children first: a read-only folder takes no files.
    for e in &snap.entries { if let Kind::Link(to) = &e.kind { symlink(to, dest.join(&e.path))? } }
    for e in snap.entries.iter().rev() { if e.kind == Kind::Dir { fs::set_permissions(dest.join(&e.path), Permissions::from_mode(e.mode))? } }
    println!("restored {} entries to {}", snap.entries.len(), dest.display());
    Ok(())
}

fn verify(store: &Store) -> Res<()> {
    let (mut checked, mut bad): (HashMap<String, bool>, usize) = (HashMap::new(), 0);
    let snaps = store.snaps()?;
    for id in &snaps {
        let snap = match store.load(id) { Ok(s) => s, Err(e) => { println!("BAD {e}"); bad += 1; continue } };
        for e in &snap.entries {
            let Kind::File { chunks, .. } = &e.kind else { continue };
            for c in chunks {
                let ok = *checked.entry(c.clone()).or_insert_with(|| store.get(c).inspect_err(|e| println!("BAD {e}")).is_ok());
                if !ok { println!("  needed by {} in {}", e.path.display(), &id[..12]); bad += 1 }
            }
        }
    }
    if bad > 0 { return Err(format!("{bad} problems").into()) }
    println!("ok: {} snapshots, {} chunks", snaps.len(), checked.len());
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn paths_survive_the_text_form() {
        let p = PathBuf::from(OsString::from_vec(vec![b'a', b' ', b'%', b'\n', 0xff, 0xc3, 0xa9]));
        assert_eq!(unescape(&escape(&p)), Some(p));
        assert_eq!(unescape("%zz"), None);
        assert_eq!(unescape("%é"), None);
    }
    #[test]
    fn a_path_cannot_leave_the_folder() {
        for bad in ["../x", "/etc/x", "a/../../x"] {
            assert_eq!(Snapshot::parse(&format!("time 1\nsource /s\nf 644 {bad} 1.0 \n")), None, "{bad}");
        }
        assert!(Snapshot::parse("time 1\nsource /s\nf 644 a/x 1.0 \n").is_some());
    }
    #[test]
    fn broken_lines_are_refused_not_a_crash() {
        for bad in ["", "f", "f 644", "f 644 a", "f 644 a 1.0 zz", "q 1 a", "f 9 a 1.0 ", "f 644 a 1.4000000000 "] {
            assert_eq!(Snapshot::parse(&format!("time 1\nsource /s\n{bad}\n")), None, "{bad:?}");
        }
    }
}
