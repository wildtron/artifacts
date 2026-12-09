//! myvi: a modal editor in the spirit of vi. Built on tui.rs and nothing else.
//!   myvi FILE      normal mode: h j k l 0 $ w b gg G x dd yy p P o O i a I A u   : :w :q :q! :wq
mod tui;

use std::{env, fs, process};
use tui::{Key, Shape, Style, Terminal};

#[derive(Clone, Copy, PartialEq)]
enum Mode { Normal, Insert, Command }

#[derive(Clone)]
struct Snapshot { lines: Vec<Vec<char>>, row: usize, col: usize }

struct Editor {
    lines: Vec<Vec<char>>,          // the text: one Vec of chars per line
    row: usize, col: usize,         // cursor, as indexes into lines
    top: usize, left: usize,        // what the window shows
    mode: Mode,
    cmd: String,                    // what has been typed after ':'
    path: Option<String>,
    saved: Vec<Vec<char>>,          // the text as it is on disk: "modified" means "differs from this"
    msg: String,
    register: Vec<Vec<char>>,       // lines taken by dd or yy
    pending: Option<char>,          // the first key of dd, yy or gg
    undo: Vec<Snapshot>,
}

#[derive(PartialEq)]
enum Class { Space, Word, Punct }
fn class(c: char) -> Class {
    if c.is_whitespace() { Class::Space } else if c.is_alphanumeric() || c == '_' { Class::Word } else { Class::Punct }
}

impl Editor {
    fn open(path: Option<String>) -> Editor {
        let mut msg = String::new();
        let text = match &path {
            Some(p) => fs::read_to_string(p).unwrap_or_else(|_| { msg = format!("\"{p}\" [New File]"); String::new() }),
            None => String::new(),
        };
        let mut lines: Vec<Vec<char>> = text.lines().map(|l| l.chars().collect()).collect();
        if lines.is_empty() { lines.push(vec![]); }
        let lines_copy = lines.clone();
        Editor { lines, row: 0, col: 0, top: 0, left: 0, mode: Mode::Normal, cmd: String::new(), path, saved: lines_copy,
                 msg, register: vec![], pending: None, undo: vec![] }
    }

    fn save(&mut self, path: Option<String>) -> Result<(), String> {
        let target = path.or_else(|| self.path.clone()).ok_or("No file name")?;
        let mut text: String = self.lines.iter().map(|l| l.iter().collect::<String>()).collect::<Vec<_>>().join("\n");
        text.push('\n');
        fs::write(&target, text).map_err(|e| format!("{target}: {e}"))?;
        self.msg = format!("\"{target}\" {}L written", self.lines.len());
        self.saved = self.lines.clone();
        if self.path.is_none() { self.path = Some(target); }
        Ok(())
    }

    fn line_len(&self) -> usize { self.lines[self.row].len() }

    /// Keep the cursor on the text. In normal mode it sits ON a character; in insert mode it may sit after the last.
    fn clamp(&mut self) {
        self.row = self.row.min(self.lines.len() - 1);
        let max = if self.mode == Mode::Insert { self.line_len() } else { self.line_len().saturating_sub(1) };
        self.col = self.col.min(max);
    }

    fn snapshot(&mut self) {                         // call before every change: that is all undo needs
        self.undo.push(Snapshot { lines: self.lines.clone(), row: self.row, col: self.col });
        if self.undo.len() > 200 { self.undo.remove(0); }
    }

    fn dirty(&self) -> bool { self.lines != self.saved }

    fn word_forward(&mut self) {
        let (mut r, mut c) = (self.row, self.col);
        let start = self.lines[r].get(c).map(|&ch| class(ch));
        if let Some(cl) = start { while c < self.lines[r].len() && class(self.lines[r][c]) == cl && cl != Class::Space { c += 1; } }
        loop {                                       // skip spaces, and line ends
            while c < self.lines[r].len() && class(self.lines[r][c]) == Class::Space { c += 1; }
            if c < self.lines[r].len() || r + 1 >= self.lines.len() { break; }
            r += 1; c = 0;
        }
        self.row = r; self.col = c.min(self.lines[r].len().saturating_sub(1));
    }

    fn word_back(&mut self) {
        let (mut r, mut c) = (self.row, self.col);
        loop {                                       // step back over spaces and line starts
            if c == 0 { if r == 0 { self.row = 0; self.col = 0; return; } r -= 1; c = self.lines[r].len(); continue; }
            if class(self.lines[r][c - 1]) == Class::Space { c -= 1; } else { break; }
        }
        let cl = class(self.lines[r][c - 1]);
        while c > 0 && class(self.lines[r][c - 1]) == cl { c -= 1; }
        self.row = r; self.col = c;
    }

    fn key(&mut self, k: Key, page: usize) -> bool { // returns false to quit
        self.msg.clear_if(|| self.mode != Mode::Command);
        match self.mode {
            Mode::Normal => self.normal(k, page),
            Mode::Insert => { self.insert(k); true }
            Mode::Command => self.command(k),
        }
    }

    fn normal(&mut self, k: Key, page: usize) -> bool {
        let pending = self.pending.take();
        match (pending, k) {
            (Some('d'), Key::Char('d')) => {
                self.snapshot();
                self.register = vec![self.lines.remove(self.row)];
                if self.lines.is_empty() { self.lines.push(vec![]); }
            }
            (Some('y'), Key::Char('y')) => { self.register = vec![self.lines[self.row].clone()]; self.msg = "1 line yanked".into(); }
            (Some('g'), Key::Char('g')) => { self.row = 0; }
            (Some(_), _) => {}                                       // any other second key cancels
            (None, Key::Char(c)) => match c {
                'h' => self.col = self.col.saturating_sub(1),
                'l' => self.col += 1,
                'j' => self.row += 1,
                'k' => self.row = self.row.saturating_sub(1),
                '0' => self.col = 0,
                '$' => self.col = self.line_len(),
                'w' => self.word_forward(),
                'b' => self.word_back(),
                'G' => self.row = self.lines.len() - 1,
                'd' | 'y' | 'g' => self.pending = Some(c),
                'x' => if self.line_len() > 0 { self.snapshot(); self.lines[self.row].remove(self.col); },
                'p' | 'P' => if !self.register.is_empty() {
                    self.snapshot();
                    let at = if c == 'p' { self.row + 1 } else { self.row };
                    for (i, l) in self.register.clone().into_iter().enumerate() { self.lines.insert(at + i, l); }
                    self.row = at;
                },
                'u' => match self.undo.pop() {
                    Some(s) => { self.lines = s.lines; self.row = s.row; self.col = s.col; self.msg = "1 change undone".into(); }
                    None => self.msg = "Already at oldest change".into(),
                },
                'i' => { self.snapshot(); self.mode = Mode::Insert; }
                'a' => { self.snapshot(); self.mode = Mode::Insert; self.col = (self.col + 1).min(self.line_len()); }
                'I' => { self.snapshot(); self.mode = Mode::Insert; self.col = 0; }
                'A' => { self.snapshot(); self.mode = Mode::Insert; self.col = self.line_len(); }
                'o' | 'O' => {
                    self.snapshot();
                    if c == 'o' { self.row += 1; }
                    self.lines.insert(self.row, vec![]);
                    self.col = 0; self.mode = Mode::Insert;
                }
                ':' => { self.mode = Mode::Command; self.cmd.clear(); }
                _ => {}
            },
            (None, Key::Left) => self.col = self.col.saturating_sub(1),
            (None, Key::Right) => self.col += 1,
            (None, Key::Down) => self.row += 1,
            (None, Key::Up) => self.row = self.row.saturating_sub(1),
            (None, Key::Home) => self.col = 0,
            (None, Key::End) => self.col = self.line_len(),
            (None, Key::PgDn) => self.row += page,
            (None, Key::PgUp) => self.row = self.row.saturating_sub(page),
            _ => {}
        }
        self.clamp();
        true
    }

    fn insert(&mut self, k: Key) {
        match k {
            Key::Esc => { self.mode = Mode::Normal; self.col = self.col.saturating_sub(1); }
            Key::Char(c) => { self.lines[self.row].insert(self.col, c); self.col += 1; }
            Key::Tab => { self.lines[self.row].insert(self.col, '\t'); self.col += 1; }
            Key::Enter => {
                let rest = self.lines[self.row].split_off(self.col);
                self.row += 1; self.col = 0;
                self.lines.insert(self.row, rest);
            }
            Key::Backspace => {
                if self.col > 0 { self.col -= 1; self.lines[self.row].remove(self.col); }
                else if self.row > 0 {                               // at the start of a line: join it to the one above
                    let line = self.lines.remove(self.row);
                    self.row -= 1; self.col = self.line_len();
                    self.lines[self.row].extend(line);
                }
            }
            Key::Delete => {
                if self.col < self.line_len() { self.lines[self.row].remove(self.col); }
                else if self.row + 1 < self.lines.len() { let next = self.lines.remove(self.row + 1); self.lines[self.row].extend(next); }
            }
            Key::Left => self.col = self.col.saturating_sub(1),
            Key::Right => self.col += 1,
            Key::Up => self.row = self.row.saturating_sub(1),
            Key::Down => self.row += 1,
            _ => {}
        }
        self.clamp();
    }

    fn command(&mut self, k: Key) -> bool {
        match k {
            Key::Esc => self.mode = Mode::Normal,
            Key::Backspace => { if self.cmd.pop().is_none() { self.mode = Mode::Normal; } }
            Key::Char(c) => self.cmd.push(c),
            Key::Enter => {
                self.mode = Mode::Normal;
                let cmd = std::mem::take(&mut self.cmd);
                let (word, arg) = cmd.split_once(' ').map_or((cmd.as_str(), None), |(w, a)| (w, Some(a.trim().to_string())));
                match word {
                    "w" => { if let Err(e) = self.save(arg) { self.msg = e; } }
                    "wq" | "x" => match self.save(arg) { Ok(()) => return false, Err(e) => self.msg = e },
                    "q" if self.dirty() => self.msg = "No write since last change (add ! to override)".into(),
                    "q" | "q!" => return false,
                    "panic" => panic!("you asked for it with :panic"),   // lets you watch the panic hook restore the terminal
                    "" => {}
                    other => self.msg = format!("Not an editor command: {other}"),
                }
            }
            _ => {}
        }
        true
    }

    fn draw(&mut self, t: &mut Terminal) {
        let (rows, cols) = (t.rows(), t.cols());
        let text_rows = rows.saturating_sub(2).max(1);
        if self.row < self.top { self.top = self.row; }                      // scroll so the cursor stays visible
        if self.row >= self.top + text_rows { self.top = self.row + 1 - text_rows; }
        if self.col < self.left { self.left = self.col; }
        if self.col >= self.left + cols { self.left = self.col + 1 - cols; }

        t.clear();
        for r in 0..text_rows {
            match self.lines.get(self.top + r) {
                Some(line) => {
                    let shown: String = line.iter().skip(self.left).take(cols).map(|&c| if c == '\t' { ' ' } else { c }).collect();
                    t.text(r, 0, &shown, Style::PLAIN);
                }
                None => { t.put(r, 0, '~', Style::DIM); }
            }
        }
        let name = self.path.as_deref().unwrap_or("[No Name]");
        let left = format!(" {name}{}", if self.dirty() { " [+]" } else { "" });
        let right = format!("{},{} ", self.row + 1, self.col + 1);
        let mut bar = format!("{left:<w$}{right}", w = cols.saturating_sub(right.chars().count()));
        bar.truncate(bar.char_indices().nth(cols).map_or(bar.len(), |(i, _)| i));
        t.text(rows - 2, 0, &format!("{bar:<cols$}"), Style::REVERSE);

        let last = match self.mode {
            Mode::Command => format!(":{}", self.cmd),
            Mode::Insert => "-- INSERT --".to_string(),
            Mode::Normal => self.msg.clone(),
        };
        t.text(rows - 1, 0, &last, Style::PLAIN);
        let (cursor, shape) = match self.mode {
            Mode::Command => ((rows - 1, 1 + self.cmd.chars().count()), Shape::Bar),
            Mode::Insert => ((self.row - self.top, self.col - self.left), Shape::Bar),
            Mode::Normal => ((self.row - self.top, self.col - self.left), Shape::Block),
        };
        t.set_cursor(Some(cursor), shape);
    }
}

trait ClearIf { fn clear_if(&mut self, f: impl FnOnce() -> bool); }
impl ClearIf for String { fn clear_if(&mut self, f: impl FnOnce() -> bool) { if f() { self.clear(); } } }

fn main() {
    let mut ed = Editor::open(env::args().nth(1));
    let mut term = match Terminal::new() {
        Ok(t) => t,
        Err(e) => { eprintln!("myvi: {e}"); process::exit(1); }
    };
    let code = loop {
        ed.draw(&mut term);
        term.flush();
        match term.key(None) {
            Key::Quit(sig) => break 128 + sig,
            k => if !ed.key(k, term.rows().saturating_sub(3).max(1)) { break 0; },
        }
    };
    drop(term);                                      // give the terminal back before exiting
    process::exit(code);
}

#[cfg(test)]
mod tests {
    use super::*;
    fn ed(text: &str) -> Editor {
        let mut e = Editor::open(None);
        e.lines = text.lines().map(|l| l.chars().collect()).collect();
        e
    }
    fn type_keys(e: &mut Editor, keys: &str) { for c in keys.chars() { e.key(if c == '\x1b' { Key::Esc } else { Key::Char(c) }, 10); } }

    #[test]
    fn dd_then_p_moves_a_line_and_u_undoes_it() {
        let mut e = ed("a\nb\nc");
        type_keys(&mut e, "ddp");
        assert_eq!(e.lines, vec![vec!['b'], vec!['a'], vec!['c']]);
        type_keys(&mut e, "uu");
        assert_eq!(e.lines.len(), 3);
        assert_eq!(e.lines[0], vec!['a']);
    }

    #[test]
    fn words_move_like_vi() {
        let mut e = ed("foo.bar baz");
        type_keys(&mut e, "w");  assert_eq!(e.col, 3);   // ".": punctuation is its own word
        type_keys(&mut e, "w");  assert_eq!(e.col, 4);
        type_keys(&mut e, "w");  assert_eq!(e.col, 8);
        type_keys(&mut e, "b");  assert_eq!(e.col, 4);
    }

    #[test]
    fn backspace_at_line_start_joins_lines() {
        let mut e = ed("ab\ncd");
        type_keys(&mut e, "ji");
        e.key(Key::Backspace, 10);
        assert_eq!(e.lines, vec![vec!['a', 'b', 'c', 'd']]);
        assert_eq!(e.col, 2);
    }
}
