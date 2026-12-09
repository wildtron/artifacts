// mytop: a process monitor in the spirit of htop. Reads /proc, draws with tui.hpp.
//   mytop [-d MILLISECONDS]        keys: arrows move, P M N T sort, / filter, k kill, q quit
#include <pwd.h>
#include <sys/stat.h>

#include <charconv>
#include <cmath>
#include <csignal>
#include <cstring>
#include <filesystem>
#include <fstream>
#include <iostream>
#include <map>
#include <ranges>
#include <sstream>
#include <thread>
#include <unordered_map>

#include "tui.hpp"

namespace fs = std::filesystem;
using namespace std::chrono_literals;
using tui::Style;

// ---- reading /proc -----------------------------------------------------------------------

struct CpuTimes { unsigned long long busy = 0, total = 0; };

std::vector<CpuTimes> read_cpus() {                      // [0] is all cores together, then one per core
    std::ifstream f("/proc/stat");
    std::vector<CpuTimes> v;
    for (std::string line; std::getline(f, line) && line.starts_with("cpu");) {
        std::istringstream is(line);
        std::string label;
        unsigned long long x[8] = {};                    // user nice system idle iowait irq softirq steal
        is >> label;
        for (auto& n : x) is >> n;
        unsigned long long total = 0;
        for (auto n : x) total += n;
        v.push_back({total - x[3] - x[4], total});       // busy = everything except idle and iowait
    }
    return v;
}

struct Mem { double total = 0, used = 0, swap_total = 0, swap_used = 0; };   // bytes

Mem read_mem() {
    std::ifstream f("/proc/meminfo");
    std::map<std::string, double> kb;
    for (std::string key, unit; f >> key;) { double n; f >> n; kb[key] = n * 1024; std::getline(f, unit); }
    return {kb["MemTotal:"], kb["MemTotal:"] - kb["MemAvailable:"], kb["SwapTotal:"], kb["SwapTotal:"] - kb["SwapFree:"]};
}

struct Proc {
    int pid = 0;
    std::string user, cmd;
    char state = '?';
    unsigned long long ticks = 0;                        // utime + stime, in clock ticks
    double rss = 0, cpu = 0, mem = 0;
};

std::string user_name(uid_t uid) {
    static std::unordered_map<uid_t, std::string> cache;
    auto [it, fresh] = cache.try_emplace(uid);
    if (fresh) { const passwd* p = getpwuid(uid); it->second = p ? p->pw_name : std::to_string(uid); }
    return it->second;
}

std::vector<Proc> read_procs(double total_mem) {
    static const double page = static_cast<double>(sysconf(_SC_PAGESIZE));
    std::vector<Proc> out;
    for (const auto& e : fs::directory_iterator("/proc", fs::directory_options::skip_permission_denied)) {
        const std::string pid_s = e.path().filename();
        if (!std::ranges::all_of(pid_s, [](unsigned char c) { return std::isdigit(c); })) continue;
        std::ifstream f(e.path() / "stat");
        std::string line;
        if (!std::getline(f, line)) continue;            // the process ended while we looked
        auto open = line.find('('), close = line.rfind(')');   // the name may hold spaces and ')'
        if (open == std::string::npos || close == std::string::npos) continue;
        std::istringstream rest(line.substr(close + 2));
        Proc p;
        p.pid = std::stoi(pid_s);
        std::string tmp;
        rest >> p.state;
        for (int i = 4; i <= 13; i++) rest >> tmp;       // skip ppid ... cmajflt
        unsigned long long ut = 0, st = 0;
        rest >> ut >> st;
        for (int i = 16; i <= 23; i++) rest >> tmp;      // skip cutime ... vsize
        long rss_pages = 0;
        rest >> rss_pages;
        p.ticks = ut + st;
        p.rss = static_cast<double>(rss_pages) * page;
        p.mem = total_mem > 0 ? p.rss * 100 / total_mem : 0;
        p.cmd = line.substr(open + 1, close - open - 1);
        std::ifstream cl(e.path() / "cmdline", std::ios::binary);
        std::string args((std::istreambuf_iterator<char>(cl)), {});
        if (!args.empty()) { std::ranges::replace(args, '\0', ' '); while (args.ends_with(' ')) args.pop_back(); p.cmd = args; }
        struct stat sb{};
        p.user = ::stat(e.path().c_str(), &sb) == 0 ? user_name(sb.st_uid) : "?";
        out.push_back(std::move(p));
    }
    return out;
}

// ---- drawing helpers ---------------------------------------------------------------------

std::string human(double bytes) {
    const char* unit = "BKMGT";
    int i = 0;
    while (bytes >= 1024 && i < 4) { bytes /= 1024; i++; }
    return std::format("{:.{}f}{}", bytes, i == 0 ? 0 : bytes < 10 ? 2 : 1, unit[i]);
}

std::string clock_time(unsigned long long ticks) {       // 1:23.45 like htop's TIME+
    static const double hz = static_cast<double>(sysconf(_SC_CLK_TCK));
    double s = static_cast<double>(ticks) / hz;
    return std::format("{}:{:05.2f}", static_cast<int>(s) / 60, std::fmod(s, 60.0));
}

void bar(tui::Terminal& t, int r, int c, int w, std::string_view label, double frac, std::string_view tail, int colour) {
    int inner = w - static_cast<int>(label.size()) - 2;
    if (inner < 4) return;
    t.text(r, c, label, {6, tui::Default, tui::Bold});
    t.put(r, c + static_cast<int>(label.size()), '[');
    int fill = static_cast<int>(std::lround(std::clamp(frac, 0.0, 1.0) * inner));
    for (int i = 0; i < inner; i++) t.put(r, c + static_cast<int>(label.size()) + 1 + i, i < fill ? '|' : ' ', {i < fill ? colour : tui::Default});
    t.text(r, c + static_cast<int>(label.size()) + 1 + inner - static_cast<int>(tail.size()), tail, {tui::Default, tui::Default, tui::Dim});
    t.put(r, c + w - 1, ']');
}

// ---- the program -------------------------------------------------------------------------

enum class Sort { Cpu, Mem, Pid, Time };
enum class Mode { Normal, Filter, Kill };

struct App {
    tui::Terminal& t;
    std::chrono::milliseconds delay;
    std::vector<CpuTimes> cpu_now, cpu_prev;
    std::vector<double> cpu_pct;
    Mem mem;
    std::vector<Proc> procs;                             // sorted and filtered, ready to draw
    std::unordered_map<int, unsigned long long> last_ticks;
    int all_procs = 0, running = 0;
    Sort sort = Sort::Cpu;
    Mode mode = Mode::Normal;
    std::string filter, message;
    int selected_pid = -1, scroll = 0;

    App(tui::Terminal& term, std::chrono::milliseconds d) : t(term), delay(d) {}

    void sample() {
        cpu_prev = cpu_now;
        cpu_now = read_cpus();
        cpu_pct.assign(cpu_now.size(), 0);
        if (cpu_prev.size() == cpu_now.size())           // CPU use needs TWO samples: the change between them
            for (std::size_t i = 0; i < cpu_now.size(); i++) {
                double dt = static_cast<double>(cpu_now[i].total - cpu_prev[i].total);
                if (dt > 0) cpu_pct[i] = 100.0 * static_cast<double>(cpu_now[i].busy - cpu_prev[i].busy) / dt;
            }
        mem = read_mem();
        auto all = read_procs(mem.total);
        all_procs = static_cast<int>(all.size());
        running = static_cast<int>(std::ranges::count(all, 'R', &Proc::state));
        double cores = static_cast<double>(std::max<std::size_t>(cpu_now.size(), 2) - 1);
        double dtotal = cpu_prev.size() == cpu_now.size() ? static_cast<double>(cpu_now[0].total - cpu_prev[0].total) : 0;
        std::unordered_map<int, unsigned long long> ticks;
        for (auto& p : all) {
            ticks[p.pid] = p.ticks;
            auto it = last_ticks.find(p.pid);
            if (it != last_ticks.end() && dtotal > 0)    // 100% means one whole core, like htop
                p.cpu = static_cast<double>(p.ticks - it->second) * cores * 100.0 / dtotal;
        }
        last_ticks = std::move(ticks);
        std::erase_if(all, [&](const Proc& p) { return !filter.empty() && p.cmd.find(filter) == std::string::npos && p.user.find(filter) == std::string::npos; });
        switch (sort) {
            case Sort::Cpu: std::ranges::sort(all, std::greater{}, &Proc::cpu); break;
            case Sort::Mem: std::ranges::sort(all, std::greater{}, &Proc::mem); break;
            case Sort::Pid: std::ranges::sort(all, {}, &Proc::pid); break;
            case Sort::Time: std::ranges::sort(all, std::greater{}, &Proc::ticks); break;
        }
        procs = std::move(all);
    }

    int index_of_selected() const {
        auto it = std::ranges::find(procs, selected_pid, &Proc::pid);
        return it == procs.end() ? -1 : static_cast<int>(it - procs.begin());
    }

    void draw() {
        const int R = t.rows(), C = t.cols();
        t.clear();
        const int cores = std::min<int>(static_cast<int>(cpu_now.size()) - 1, 12);
        const int cpu_rows = std::max(1, (cores + 1) / 2), half = C / 2;
        for (int i = 0; i < cores; i++) {
            int r = i % cpu_rows, c = i / cpu_rows * half;
            double pct = i + 1 < static_cast<int>(cpu_pct.size()) ? cpu_pct[i + 1] : 0;
            bar(t, r, c, half - 1, std::format("{:>3}", i), pct / 100, std::format("{:.1f}%", pct), 2);
        }
        bar(t, cpu_rows, 0, half - 1, "Mem", mem.total > 0 ? mem.used / mem.total : 0, human(mem.used) + "/" + human(mem.total), 2);
        bar(t, cpu_rows + 1, 0, half - 1, "Swp", mem.swap_total > 0 ? mem.swap_used / mem.swap_total : 0, human(mem.swap_used) + "/" + human(mem.swap_total), 1);
        double up = 0, l1 = 0, l5 = 0, l15 = 0;
        std::ifstream("/proc/uptime") >> up;
        std::ifstream("/proc/loadavg") >> l1 >> l5 >> l15;
        const int s = static_cast<int>(up);
        t.text(cpu_rows, half, std::format("Tasks: {}, {} running", all_procs, running));
        t.text(cpu_rows + 1, half, std::format("Load average: {:.2f} {:.2f} {:.2f}", l1, l5, l15));
        t.text(cpu_rows + 2, half, std::format("Uptime: {}:{:02}:{:02}", s / 3600, s / 60 % 60, s % 60));

        const int head = cpu_rows + 3, rows_for_list = R - head - 2;
        std::string title = std::format("{:>7} {:<9} {} {:>6}{} {:>6}{} {:>7} {:>9}{} COMMAND", "PID", "USER", "S",
            "CPU%", sort == Sort::Cpu ? "▽" : " ", "MEM%", sort == Sort::Mem ? "▽" : " ", "RES", "TIME+", sort == Sort::Time ? "▽" : " ");
        if (sort == Sort::Pid) title.replace(title.find("PID"), 3, "PID▽");
        for (int c = 0; c < C; c++) t.put(head, c, ' ', {0, 2});
        t.text(head, 0, title, {0, 2});
        if (rows_for_list > 0) {
            int sel = index_of_selected();
            if (sel < 0) { sel = procs.empty() ? -1 : std::min(scroll, static_cast<int>(procs.size()) - 1); if (sel >= 0) selected_pid = procs[sel].pid; }
            if (sel < scroll) scroll = std::max(sel, 0);
            if (sel >= scroll + rows_for_list) scroll = sel - rows_for_list + 1;
            for (int i = 0; i < rows_for_list && scroll + i < static_cast<int>(procs.size()); i++) {
                const Proc& p = procs[scroll + i];
                Style st = scroll + i == sel ? Style{0, 6} : Style{};
                if (scroll + i == sel) for (int c = 0; c < C; c++) t.put(head + 1 + i, c, ' ', st);
                t.text(head + 1 + i, 0, std::format("{:>7} {:<9.9} {} {:>6.1f} {:>6.1f} {:>7} {:>9}  {}", p.pid, p.user, p.state,
                       p.cpu, p.mem, human(p.rss), clock_time(p.ticks), p.cmd), st);
            }
        }
        std::string foot = mode == Mode::Filter ? "Filter: " + filter + "_"
            : mode == Mode::Kill ? std::format("Send SIGTERM to {}? (y/n)", selected_pid)
            : !message.empty() ? message
            : "q Quit  / Filter  k Kill  P CPU%  M MEM%  N PID  T TIME+  Up/Down Move";
        for (int c = 0; c < C; c++) t.put(R - 1, c, ' ', {0, 6});
        t.text(R - 1, 0, foot, {0, 6});
    }

    void move(int d) {
        if (procs.empty()) return;
        int i = std::clamp(std::max(index_of_selected(), 0) + d, 0, static_cast<int>(procs.size()) - 1);
        selected_pid = procs[i].pid;
    }

    bool handle(tui::Key k) {                            // returns false to quit
        using tui::Code;
        if (k.code == Code::Quit) return false;
        if (mode == Mode::Filter) {
            if (k.code == Code::Enter) mode = Mode::Normal;
            else if (k.code == Code::Esc) { filter.clear(); mode = Mode::Normal; }
            else if (k.code == Code::Backspace && !filter.empty()) { while ((filter.back() & 0xc0) == 0x80) filter.pop_back(); filter.pop_back(); }
            else if (k.code == Code::Char) tui::append_utf8(filter, k.ch);
            sample();
            return true;
        }
        if (mode == Mode::Kill) {
            mode = Mode::Normal;
            if (k.is('y')) message = ::kill(selected_pid, SIGTERM) == 0 ? std::format("Sent SIGTERM to {}", selected_pid)
                                                                         : std::format("kill {}: {}", selected_pid, std::strerror(errno));
            return true;
        }
        message.clear();
        if (k.code == Code::Down) move(1);
        else if (k.code == Code::Up) move(-1);
        else if (k.is('k')) { if (!procs.empty()) mode = Mode::Kill; }
        else if (k.code == Code::PgDn) move(t.rows() - 8);
        else if (k.code == Code::PgUp) move(-(t.rows() - 8));
        else if (k.code == Code::Home) move(-100000);
        else if (k.code == Code::End) move(100000);
        else if (k.is('q') || (k.code == Code::Ctrl && k.ch == 'c')) return false;
        else if (k.is('/')) { mode = Mode::Filter; }
        else if (k.is('P')) { sort = Sort::Cpu; sample(); }
        else if (k.is('M')) { sort = Sort::Mem; sample(); }
        else if (k.is('N')) { sort = Sort::Pid; sample(); }
        else if (k.is('T')) { sort = Sort::Time; sample(); }
        return true;
    }

    int run() {
        sample();
        auto next = std::chrono::steady_clock::now() + delay;
        for (;;) {
            draw();
            t.flush();
            auto left = std::chrono::duration_cast<std::chrono::milliseconds>(next - std::chrono::steady_clock::now());
            tui::Key k = t.key(std::max(left, 1ms));
            if (k.code == tui::Code::None || std::chrono::steady_clock::now() >= next) {
                sample();
                next = std::chrono::steady_clock::now() + delay;
            }
            if (!handle(k)) return t.signal() ? 128 + t.signal() : 0;
        }
    }
};

int main(int argc, char** argv) {
    int delay = 1500;
    if (argc == 3 && std::string_view(argv[1]) == "-d") std::from_chars(argv[2], argv[2] + std::strlen(argv[2]), delay);
    try {
        tui::Terminal term;
        return App(term, std::chrono::milliseconds(delay)).run();
    } catch (const std::exception& e) {                  // an uncaught exception would skip the destructor
        std::cerr << "mytop: " << e.what() << '\n';
        return 1;
    }
}
