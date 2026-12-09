// tui.hpp: a tiny terminal UI library, written from scratch on top of termios. C++26, header only.
// The Terminal object IS the terminal mode: build it and the screen is yours, destroy it and it is given back.
#pragma once
#include <fcntl.h>
#include <poll.h>
#include <signal.h>
#include <sys/ioctl.h>
#include <termios.h>
#include <unistd.h>

#include <algorithm>
#include <cerrno>
#include <chrono>
#include <cstdint>
#include <format>
#include <iterator>
#include <string>
#include <string_view>
#include <system_error>
#include <vector>

namespace tui {

enum Attr : std::uint8_t { Bold = 1, Dim = 2, Underline = 4, Reverse = 8 };
inline constexpr int Default = -1;                       // the terminal's own colour

struct Style {
    int fg = Default, bg = Default;
    std::uint8_t attr = 0;
    bool operator==(const Style&) const = default;
};
struct Cell {
    char32_t ch = U' ';
    Style style;
    bool operator==(const Cell&) const = default;
};

enum class Code { None, Char, Enter, Esc, Tab, Backspace, Delete, Up, Down, Left, Right,
                  Home, End, PgUp, PgDn, Ctrl, Resize, Quit };
struct Key {
    Code code = Code::None;                              // None means the wait timed out
    char32_t ch = 0;                                     // Char: the character. Ctrl: the letter.
    bool is(char32_t c) const { return code == Code::Char && ch == c; }
};

inline volatile std::sig_atomic_t g_winch = 0, g_signal = 0;   // set by the handler, read by key()
inline void on_signal(int sig) { (sig == SIGWINCH ? g_winch : g_signal) = sig; }

inline void append_utf8(std::string& out, char32_t c) {
    if (c < 0x80) out += static_cast<char>(c);
    else if (c < 0x800) { out += static_cast<char>(0xc0 | c >> 6); out += static_cast<char>(0x80 | (c & 0x3f)); }
    else if (c < 0x10000) { out += static_cast<char>(0xe0 | c >> 12); out += static_cast<char>(0x80 | (c >> 6 & 0x3f)); out += static_cast<char>(0x80 | (c & 0x3f)); }
    else { out += static_cast<char>(0xf0 | c >> 18); out += static_cast<char>(0x80 | (c >> 12 & 0x3f));
           out += static_cast<char>(0x80 | (c >> 6 & 0x3f)); out += static_cast<char>(0x80 | (c & 0x3f)); }
}

inline std::u32string decode_utf8(std::string_view s) {
    std::u32string out;
    for (std::size_t i = 0; i < s.size();) {
        auto c = static_cast<unsigned char>(s[i++]);
        int more = c >= 0xf0 ? 3 : c >= 0xe0 ? 2 : c >= 0xc0 ? 1 : 0;
        char32_t cp = more ? c & (0x3f >> more) : c;
        while (more-- > 0 && i < s.size() && (s[i] & 0xc0) == 0x80) cp = cp << 6 | (static_cast<unsigned char>(s[i++]) & 0x3f);
        out += cp;
    }
    return out;
}

class Terminal {
public:
    Terminal() {
        tty_ = ::open("/dev/tty", O_RDWR | O_CLOEXEC);
        if (tty_ < 0) throw std::system_error(errno, std::generic_category(), "/dev/tty");
        ::tcgetattr(tty_, &saved_);
        termios raw = saved_;
        ::cfmakeraw(&raw);                               // no echo, no line editing, no Ctrl-C signal
        raw.c_cc[VMIN] = 1; raw.c_cc[VTIME] = 0;
        ::tcsetattr(tty_, TCSAFLUSH, &raw);

        struct sigaction sa{};
        sa.sa_handler = on_signal;
        for (int sig : {SIGTERM, SIGHUP, SIGINT, SIGQUIT, SIGWINCH}) ::sigaction(sig, &sa, nullptr);
        sigset_t block;                                  // SIGWINCH stays blocked except inside ppoll
        sigemptyset(&block); sigaddset(&block, SIGWINCH);
        ::sigprocmask(SIG_BLOCK, &block, &orig_mask_);

        write_all("\x1b[?1049h\x1b[?25l");               // alternate screen, hide the cursor
        resize();
    }
    ~Terminal() {                                        // runs on return AND when an exception unwinds
        write_all("\x1b[0m\x1b[?25h\x1b[?1049l");
        ::tcsetattr(tty_, TCSAFLUSH, &saved_);
        ::close(tty_);
    }
    Terminal(const Terminal&) = delete;
    Terminal& operator=(const Terminal&) = delete;

    int rows() const { return rows_; }
    int cols() const { return cols_; }
    int signal() const { return g_signal; }              // which signal ended the program, if one did

    void clear() { std::ranges::fill(back_, Cell{}); }
    void put(int r, int c, char32_t ch, Style s = {}) {
        if (r >= 0 && r < rows_ && c >= 0 && c < cols_) back_[r * cols_ + c] = {ch, s};
    }
    int text(int r, int c, std::string_view utf8, Style s = {}) {   // every code point takes one column
        int n = 0;
        for (char32_t ch : decode_utf8(utf8)) put(r, c + n++, ch, s);
        return n;
    }

    void flush() {                                       // send only the cells that changed
        std::string out;
        int cr = -1, cc = -1;                            // where the terminal's cursor is
        Style cur{-2, -2, 0xff};                         // the style it is in ("unknown")
        for (int r = 0; r < rows_; r++)
            for (int c = 0; c < cols_; c++) {
                Cell& b = back_[r * cols_ + c];
                if (b == front_[r * cols_ + c]) continue;
                if (cr != r || cc != c) std::format_to(std::back_inserter(out), "\x1b[{};{}H", r + 1, c + 1);
                if (!(cur == b.style)) {
                    out += "\x1b[0";
                    if (b.style.attr & Bold) out += ";1";
                    if (b.style.attr & Dim) out += ";2";
                    if (b.style.attr & Underline) out += ";4";
                    if (b.style.attr & Reverse) out += ";7";
                    if (b.style.fg >= 0) std::format_to(std::back_inserter(out), ";38;5;{}", b.style.fg);
                    if (b.style.bg >= 0) std::format_to(std::back_inserter(out), ";48;5;{}", b.style.bg);
                    out += 'm';
                    cur = b.style;
                }
                append_utf8(out, b.ch);
                front_[r * cols_ + c] = b; cr = r; cc = c + 1;
            }
        write_all(out);                                  // one write for the whole frame
    }

    Key key(std::chrono::milliseconds timeout = std::chrono::milliseconds(-1)) {
        int c = rd(static_cast<int>(timeout.count()));
        if (c == -1) return {};
        if (c == -2) {
            if (g_signal) return {Code::Quit};
            g_winch = 0; resize(); return {Code::Resize};
        }
        if (c == 0x1b) return escape();
        if (c == '\r' || c == '\n') return {Code::Enter};
        if (c == 0x7f || c == 8) return {Code::Backspace};
        if (c == '\t') return {Code::Tab};
        if (c < 32) return {Code::Ctrl, static_cast<char32_t>('a' + c - 1)};
        if (c < 0x80) return {Code::Char, static_cast<char32_t>(c)};
        int more = c >= 0xf0 ? 3 : c >= 0xe0 ? 2 : 1;    // a UTF-8 lead byte says how many bytes follow
        char32_t cp = static_cast<char32_t>(c) & (0x3f >> more);
        while (more--) { int b = rd(25); if (b < 0) return {Code::Char, 0xfffd}; cp = cp << 6 | (b & 0x3f); }
        return {Code::Char, cp};
    }

private:
    int tty_ = -1;
    termios saved_{};
    sigset_t orig_mask_{};
    int rows_ = 0, cols_ = 0;
    std::vector<Cell> back_, front_;                     // what we want on screen / what is there now

    void write_all(std::string_view s) const {
        while (!s.empty()) {
            ssize_t w = ::write(tty_, s.data(), s.size());
            if (w < 0) { if (errno == EINTR) continue; return; }
            s.remove_prefix(static_cast<std::size_t>(w));
        }
    }

    void resize() {
        winsize w{};
        if (::ioctl(tty_, TIOCGWINSZ, &w) < 0 || !w.ws_col) { w.ws_row = 24; w.ws_col = 80; }
        rows_ = w.ws_row; cols_ = w.ws_col;
        back_.assign(static_cast<std::size_t>(rows_) * cols_, Cell{});
        front_.assign(back_.size(), Cell{U'\0', {}});        // U+0000 never matches: the next flush draws everything
        write_all("\x1b[2J");
    }

    int rd(int ms) {                                     // one byte; -1 timeout; -2 resize or signal
        pollfd p{tty_, POLLIN, 0};
        timespec ts{ms / 1000, (ms % 1000) * 1000000L};
        for (;;) {
            if (g_winch || g_signal) return -2;
            int r = ::ppoll(&p, 1, ms < 0 ? nullptr : &ts, &orig_mask_);
            if (r == 0) return -1;
            if (r > 0) {
                unsigned char c;
                ssize_t n = ::read(tty_, &c, 1);
                if (n == 1) return c;
                if (n == 0) { g_signal = SIGHUP; return -2; }     // the terminal went away
            } else if (errno != EINTR) return -1;
        }
    }

    Key escape() {
        int c = rd(25);                                  // a real Esc key is not followed by anything
        if (c != '[' && c != 'O') return {Code::Esc};
        int param = 0, first = 0, f;
        bool semi = false;
        while ((f = rd(25)) >= 0) {                      // digits and ';' up to the final letter
            if (f >= '0' && f <= '9') { param = param * 10 + f - '0'; continue; }
            if (f == ';') { if (!semi) first = param; semi = true; param = 0; continue; }
            break;
        }
        if (!semi) first = param;
        switch (f) {
        case 'A': return {Code::Up};    case 'B': return {Code::Down};
        case 'C': return {Code::Right}; case 'D': return {Code::Left};
        case 'H': return {Code::Home};  case 'F': return {Code::End};
        case '~': switch (first) {
            case 1: case 7: return {Code::Home};  case 4: case 8: return {Code::End};
            case 3: return {Code::Delete};        case 5: return {Code::PgUp};
            case 6: return {Code::PgDn};
        }
        }
        return {};
    }
};

}  // namespace tui
