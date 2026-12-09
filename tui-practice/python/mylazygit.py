"""mylazygit: a git client in the spirit of lazygit. Runs real git; draws with tui.py.

    python3 mylazygit.py [REPO]

    Tab / 1 2 3     switch panel          j k / arrows   move          PgUp PgDn   scroll the right side
    Files:          space stage or unstage   a stage all   c commit   d discard   q quit
    Branches:       Enter check out          n new branch
"""
import os
import subprocess
import sys
from dataclasses import dataclass, field

import tui
from tui import Key, Style

GREEN, RED, CYAN, GREY = Style(fg=2), Style(fg=1), Style(fg=6), Style(fg=244)
ACTIVE = Style(fg=2, attr=tui.BOLD)
SELECTED = Style(attr=tui.REVERSE)


@dataclass
class Panel:
    title: str
    items: list = field(default_factory=list)
    sel: int = 0
    top: int = 0                                  # first visible item

    def move(self, d: int):
        self.sel = max(0, min(self.sel + d, len(self.items) - 1))

    def current(self):
        return self.items[self.sel] if self.items else None


class App:
    def __init__(self, term: tui.Terminal, repo: str):
        self.term, self.repo = term, repo
        self.panels = [Panel("Files"), Panel("Branches"), Panel("Commits")]
        self.focus = 0
        self.main: list[str] = []
        self.mscroll = 0
        self.message = ""
        self.prompt: tuple[str, str, str] | None = None     # (what we are asking, what was typed, what to do with it)
        self.refresh()

    # ---- git ------------------------------------------------------------------------------

    def git(self, *args: str, merge: bool = False) -> tuple[int, str]:
        """Run git. Returns (exit code, output). merge=True puts error text into the output too."""
        p = subprocess.run(["git", "-C", self.repo, *args], stdout=subprocess.PIPE, text=True,
                           stderr=subprocess.STDOUT if merge else subprocess.DEVNULL,
                           env=dict(os.environ, LC_ALL="C", GIT_PAGER="cat"))
        return p.returncode, p.stdout

    def run(self, *args: str, ok: str = ""):
        """Run a git command that changes things; say on the message line what happened."""
        rc, out = self.git(*args, merge=True)
        last = (out.strip().splitlines() or ["failed"])[-1]     # git puts the useful line last
        self.message = ok if rc == 0 else f"git: {last}"
        self.refresh()

    def refresh(self):
        files, branches, commits = self.panels
        rc, out = self.git("status", "--porcelain=v1", "-z", "-uall")
        entries, parts, i = [], out.split("\0") if rc == 0 else [], 0
        while i < len(parts):
            e = parts[i]
            if e:
                xy, path = e[:2], e[3:]
                if xy[0] in "RC":
                    i += 1                              # a rename has the old name as the next entry
                entries.append((xy, path))
            i += 1
        files.items = entries
        rc, out = self.git("branch", "--format=%(HEAD)%(refname:short)")
        branches.items = [(line[0] == "*", line[1:]) for line in out.splitlines()] if rc == 0 else []
        rc, out = self.git("log", "--oneline", "--no-color", "-n", "200")
        commits.items = [tuple(line.split(" ", 1)) for line in out.splitlines()] if rc == 0 else []
        for p in self.panels:
            p.sel = max(0, min(p.sel, len(p.items) - 1))
        self.show()

    def show(self):
        """Fill the right side for whatever is selected."""
        self.mscroll = 0
        item = self.panels[self.focus].current()
        if item is None:
            self.main = ["(nothing here)"]
        elif self.focus == 0:
            xy, path = item
            if xy == "??":
                _, out = self.git("diff", "--no-index", "--no-color", "--", os.devnull, path)
            else:
                out = ""
                if xy[0] not in " ?":
                    out += "Staged:\n" + self.git("diff", "--cached", "--no-color", "--", path)[1]
                if xy[1] != " ":
                    out += "Unstaged:\n" + self.git("diff", "--no-color", "--", path)[1]
            self.main = out.splitlines() or ["(no changes)"]
        elif self.focus == 1:
            self.main = self.git("log", "--oneline", "--no-color", "-n", "30", item[1])[1].splitlines()
        else:
            self.main = self.git("show", "--stat", "--patch", "--no-color", item[0])[1].splitlines()

    # ---- keys -----------------------------------------------------------------------------

    def key(self, k: Key) -> bool:
        """Handle one key. Returns False to quit."""
        if k.code == "quit":
            return False
        if self.prompt:
            return self.typing(k)
        self.message = ""
        panel = self.panels[self.focus]
        match k:
            case Key("char", "q") | Key("ctrl", "c"):
                return False
            case Key("tab") | Key("right"):
                self.focus = (self.focus + 1) % 3; self.show()
            case Key("left"):
                self.focus = (self.focus - 1) % 3; self.show()
            case Key("char", "1" | "2" | "3" as n):
                self.focus = int(n) - 1; self.show()
            case Key("char", "j") | Key("down"):
                panel.move(1); self.show()
            case Key("char", "k") | Key("up"):
                panel.move(-1); self.show()
            case Key("pgdn"):
                self.mscroll = min(self.mscroll + 10, max(0, len(self.main) - 1))
            case Key("pgup"):
                self.mscroll = max(self.mscroll - 10, 0)
            case Key("char", "R"):
                self.refresh()
            case _ if self.focus == 0:
                self.files_key(k, panel)
            case _ if self.focus == 1:
                self.branches_key(k, panel)
        return True

    def files_key(self, k: Key, panel: Panel):
        item = panel.current()
        match k:
            case Key("char", " ") if item:
                xy, path = item
                if xy[0] not in " ?" and xy[1] == " ":           # only staged: take it out of the index
                    self.run("restore", "--staged", "--", path, ok=f"unstaged {path}")
                else:
                    self.run("add", "--", path, ok=f"staged {path}")
            case Key("char", "a"):
                self.run("add", "-A", ok="staged everything")
            case Key("char", "c"):
                self.prompt = ("Commit message", "", "commit")
            case Key("char", "d") if item:
                self.prompt = (f"Discard changes to {item[1]}? (y/n)", "", "discard")

    def branches_key(self, k: Key, panel: Panel):
        match k:
            case Key("enter") if panel.current():
                self.run("checkout", panel.current()[1], ok=f"checked out {panel.current()[1]}")
            case Key("char", "n"):
                self.prompt = ("New branch name", "", "branch")

    def typing(self, k: Key) -> bool:
        what, text, action = self.prompt
        if action == "discard":                                   # a yes/no question: one key answers it
            self.prompt = None
            if k == Key("char", "y"):
                xy, path = self.panels[0].current()
                if xy == "??":
                    self.run("clean", "-f", "--", path, ok=f"deleted {path}")
                else:
                    self.run("checkout", "HEAD", "--", path, ok=f"discarded changes to {path}")
            return True
        match k:
            case Key("esc"):
                self.prompt = None
            case Key("enter"):
                self.prompt = None
                if text.strip():
                    if action == "commit":
                        self.run("commit", "-m", text, ok=f"committed: {text}")
                    else:
                        self.run("checkout", "-b", text.strip(), ok=f"created branch {text.strip()}")
            case Key("backspace"):
                self.prompt = (what, text[:-1], action)
            case Key("char", ch):
                self.prompt = (what, text + ch, action)
        return True

    # ---- drawing ----------------------------------------------------------------------------

    def draw(self):
        t = self.term
        t.clear()
        body = t.rows - 2
        left = max(24, t.cols // 3)
        h1 = body // 3
        heights = [h1, h1, body - 2 * h1]
        y = 0
        for n, (panel, h) in enumerate(zip(self.panels, heights)):
            active = n == self.focus
            t.box(y, 0, h, left, f"{n + 1} {panel.title}", ACTIVE if active else GREY)
            self.draw_items(panel, y + 1, h - 2, left - 2, active)
            y += h
        t.box(0, left, body, t.cols - left, "Main", GREY)
        for r in range(body - 2):
            if (i := self.mscroll + r) < len(self.main):
                line = self.main[i]
                style = GREEN if line.startswith("+") and not line.startswith("+++") else RED if line.startswith("-") and not line.startswith("---") \
                    else CYAN if line.startswith("@@") else Style()
                t.text(1 + r, left + 2, line.replace("\t", "    "), style, t.cols - left - 4)
        t.text(t.rows - 2, 0, self.message, Style(fg=3), t.cols)
        hints = ["tab panel", "j/k move", "q quit"]
        if self.focus == 0:
            hints = ["space stage", "a all", "c commit", "d discard"] + hints
        elif self.focus == 1:
            hints = ["enter checkout", "n new"] + hints
        t.text(t.rows - 1, 0, "  ".join(hints), GREY, t.cols)
        if self.prompt:
            what, text, action = self.prompt
            w = min(t.cols - 4, 60)
            r, c = t.rows // 2 - 1, (t.cols - w) // 2
            for rr in range(r, r + 3):
                for cc in range(c, c + w):
                    t.put(rr, cc, " ")
            t.box(r, c, 3, w, what, ACTIVE)
            if action != "discard":
                t.text(r + 1, c + 2, text, Style(), w - 4)
                t.set_cursor(r + 1, c + 2 + min(len(text), w - 4))
        t.flush()

    def draw_items(self, panel: Panel, row: int, h: int, w: int, active: bool):
        if panel.sel < panel.top:
            panel.top = panel.sel
        if panel.sel >= panel.top + h:
            panel.top = panel.sel - h + 1
        for r in range(h):
            i = panel.top + r
            if i >= len(panel.items):
                break
            style = SELECTED if i == panel.sel and active else Style()
            item = panel.items[i]
            if panel.title == "Files":
                xy, path = item
                self.term.text(row + r, 1, f"{xy} {path}", style, w)
                if style == Style():
                    self.term.text(row + r, 1, xy[0], GREEN if xy[0] not in " ?" else RED)
                    self.term.text(row + r, 2, xy[1], RED)
            elif panel.title == "Branches":
                here, name = item
                self.term.text(row + r, 1, f"{'*' if here else ' '} {name}", style if style != Style() else (GREEN if here else Style()), w)
            else:
                h_, subject = item if len(item) == 2 else (item[0], "")
                self.term.text(row + r, 1, f"{h_} {subject}", style, w)
                if style == Style():
                    self.term.text(row + r, 1, h_, Style(fg=3))


def main():
    repo = sys.argv[1] if len(sys.argv) > 1 else "."
    if subprocess.run(["git", "-C", repo, "rev-parse", "--git-dir"], capture_output=True).returncode:
        sys.exit(f"mylazygit: {repo} is not a git repository")
    code = 0
    with tui.Terminal() as term:                    # restores the terminal however this block ends
        app = App(term, repo)
        while True:
            app.draw()
            k = term.key()
            if not app.key(k):
                code = 128 + k.sig if k.code == "quit" else 0
                break
            if k.code == "resize":
                app.refresh()
    sys.exit(code)


if __name__ == "__main__":
    main()
