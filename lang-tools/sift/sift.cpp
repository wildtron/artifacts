// sift: ask questions of big CSV files. See cpp.html for the guide that builds it.
//   sift "select status, count(*), avg(ms) where ms > 10 and path contains 'api' group by status order by 2 desc limit 5" log.csv
#include <algorithm>
#include <array>
#include <cctype>
#include <charconv>
#include <cmath>
#include <cstdio>
#include <format>
#include <fstream>
#include <iostream>
#include <iterator>
#include <limits>
#include <map>
#include <memory>
#include <optional>
#include <print>
#include <span>
#include <stdexcept>
#include <string>
#include <string_view>
#include <variant>
#include <vector>

using std::string, std::string_view, std::vector;

struct Error : std::runtime_error { using runtime_error::runtime_error; };
template <class... A> [[noreturn]] void fail(std::format_string<A...> f, A&&... a) { throw Error(std::format(f, std::forward<A>(a)...)); }

std::optional<double> number(string_view s) {
    double d{};
    auto [end, ec] = std::from_chars(s.data(), s.data() + s.size(), d);
    if (ec != std::errc{} || end != s.data() + s.size() || !std::isfinite(d)) return std::nullopt;
    return d;
}
// Two numbers compare as numbers. Anything else compares as text, and numbers sort before text.
std::strong_ordering compare(string_view a, string_view b) {
    auto x = number(a), y = number(b);
    if (x && y) return *x < *y ? std::strong_ordering::less : *x > *y ? std::strong_ordering::greater : std::strong_ordering::equal;
    if (x.has_value() != y.has_value()) return x ? std::strong_ordering::less : std::strong_ordering::greater;
    return a <=> b;
}

// ---------- CSV (RFC 4180: "quoted, fields", doubled "" inside quotes, line breaks inside quotes) ----------

class Csv {
public:
    Csv(string_view text, char separator) : rest(text), sep(separator) {
        if (rest.starts_with("\xEF\xBB\xBF")) rest.remove_prefix(3); // the mark that Excel puts first
    }
    // Fills `row`, reusing its strings. False at the end of the data.
    bool next(vector<string>& row) {
        if (rest.empty()) return false;
        ++line;
        size_t n = 0;
        for (bool more = true; more; ++n) {
            if (n == row.size()) row.emplace_back();
            more = field(row[n]);
        }
        row.resize(n);
        return true;
    }
    size_t line = 0;

private:
    // Reads one field and its end. True if another field follows in this row.
    bool field(string& out) {
        out.clear();
        if (rest.starts_with('"')) {
            for (rest.remove_prefix(1);;) {
                size_t q = rest.find('"');
                if (q == rest.npos) fail("row {}: a quote is never closed", line);
                out += rest.substr(0, q);
                rest.remove_prefix(q + 1);
                if (!rest.starts_with('"')) break;
                out += '"';
                rest.remove_prefix(1);
            }
        }
        size_t i = 0;
        while (i < rest.size() && rest[i] != sep && rest[i] != '\n') ++i;
        string_view tail = rest.substr(0, i);
        bool more = i < rest.size() && rest[i] == sep;
        if (!more && tail.ends_with('\r')) tail.remove_suffix(1);
        out += tail;
        rest.remove_prefix(std::min(i + 1, rest.size()));
        return more;
    }
    string_view rest;
    char sep;
};

string quoted(string_view s, char sep) {
    if (s.find_first_of("\"\r\n") == s.npos && !s.contains(sep)) return string(s);
    string out = "\"";
    for (char c : s) { if (c == '"') out += '"'; out += c; }
    return out + '"';
}

// ---------- the query ----------

struct Expr;
using Node = std::unique_ptr<Expr>;
struct Compare { size_t column; string op, value; };
struct Logic { bool is_and; Node left, right; };
struct Not { Node inner; };
struct Expr { std::variant<Compare, Logic, Not> is; };
template <class... F> struct overloaded : F... { using F::operator()...; };

bool matches(const Expr& e, std::span<const string> row) {
    return std::visit(overloaded{
        [&](const Compare& c) {
            string_view v = row[c.column];
            if (c.op == "contains") return v.contains(c.value);
            auto o = compare(v, c.value);
            return c.op == "=" ? o == 0 : c.op == "!=" ? o != 0 : c.op == "<" ? o < 0 : c.op == "<=" ? o <= 0 : c.op == ">" ? o > 0 : o >= 0;
        },
        [&](const Logic& l) { return l.is_and ? matches(*l.left, row) && matches(*l.right, row) : matches(*l.left, row) || matches(*l.right, row); },
        [&](const Not& n) { return !matches(*n.inner, row); },
    }, e.is);
}

struct Item { string call; size_t column = 0; string title; }; // call: "", count, sum, min, max or avg
struct Query {
    vector<Item> items;
    Node where;
    vector<size_t> group;
    std::optional<size_t> order;
    bool descending = false;
    size_t limit = std::numeric_limits<size_t>::max();
};

struct Token { enum Kind { word, text, symbol, end } kind; string s; };

vector<Token> tokens(string_view q) {
    vector<Token> out;
    auto is_word = [](char c) { return std::isalnum(static_cast<unsigned char>(c)) || c == '_' || c == '.' || c == '-' || static_cast<unsigned char>(c) >= 0x80; };
    for (size_t i = 0; i < q.size();) {
        char c = q[i];
        if (std::isspace(static_cast<unsigned char>(c))) { ++i; continue; }
        if (c == '\'' || c == '"') { // 'text' or "a column name with spaces"; double the quote to get one inside
            string s;
            for (++i;; ++i) {
                if (i == q.size()) fail("a quote is never closed in the query");
                if (q[i] == c && !(i + 1 < q.size() && q[i + 1] == c)) break;
                if (q[i] == c) ++i;
                s += q[i];
            }
            ++i;
            out.push_back({c == '"' ? Token::word : Token::text, s});
        } else if (is_word(c)) {
            size_t b = i;
            while (i < q.size() && is_word(q[i])) ++i;
            out.push_back({Token::word, string(q.substr(b, i - b))});
        } else {
            size_t n = q.substr(i).starts_with("<=") || q.substr(i).starts_with(">=") || q.substr(i).starts_with("!=") ? 2 : 1;
            out.push_back({Token::symbol, string(q.substr(i, n))});
            i += n;
        }
    }
    out.push_back({Token::end, "the end"});
    return out;
}

class Parser {
public:
    Parser(string_view q, std::span<const string> names) : t(tokens(q)), header(names) {}

    Query query() {
        Query q;
        need("select");
        do items(q); while (accept(","));
        if (accept("where")) q.where = either();
        if (accept("group")) { need("by"); do q.group.push_back(column()); while (accept(",")); }
        if (accept("order")) {
            need("by");
            q.order = position(q);
            q.descending = accept("desc");
            if (!q.descending) accept("asc");
        }
        if (accept("limit")) q.limit = whole();
        if (t[at].kind != Token::end) fail("did not expect '{}'", t[at].s);
        bool calls = std::ranges::any_of(q.items, [](auto& i) { return !i.call.empty(); });
        if (calls || !q.group.empty())
            for (auto& i : q.items)
                if (i.call.empty() && !std::ranges::contains(q.group, i.column)) fail("'{}' must be in group by", i.title);
        return q;
    }

private:
    static bool same(string_view a, string_view b) {
        return std::ranges::equal(a, b, {}, [](unsigned char c) { return std::tolower(c); });
    }
    bool accept(string_view s) { bool yes = t[at].kind != Token::text && same(t[at].s, s); at += yes; return yes; }
    void need(string_view s) { if (!accept(s)) fail("expected '{}' before '{}'", s, t[at].s); }
    const string& word() { if (t[at].kind != Token::word) fail("expected a name before '{}'", t[at].s); return t[at++].s; }
    size_t find(const string& name) {
        auto it = std::ranges::find(header, name);
        if (it == header.end()) fail("no column '{}'", name);
        return static_cast<size_t>(it - header.begin());
    }
    size_t column() { return find(word()); }
    size_t whole() {
        const string& s = word();
        size_t n{};
        auto [end, ec] = std::from_chars(s.data(), s.data() + s.size(), n);
        if (ec != std::errc{} || end != s.data() + s.size()) fail("'{}' is not a whole number", s);
        return n;
    }
    void items(Query& q) {
        if (accept("*")) { for (size_t i = 0; i < header.size(); ++i) q.items.push_back({"", i, header[i]}); return; }
        string name = word();
        if (!accept("(")) { size_t c = find(name); q.items.push_back({"", c, name}); return; }
        std::ranges::transform(name, name.begin(), [](unsigned char c) { return static_cast<char>(std::tolower(c)); });
        if (!std::ranges::contains(std::array{"count", "sum", "min", "max", "avg"}, name)) fail("no function '{}'", name);
        if (name == "count") { need("*"); need(")"); q.items.push_back({name, 0, "count(*)"}); return; }
        size_t c = column();
        need(")");
        q.items.push_back({name, c, std::format("{}({})", name, header[c])});
    }
    // "order by 2" is the second output column; "order by name" is the output column with that name.
    size_t position(const Query& q) {
        for (size_t i = 0; i < q.items.size(); ++i) if (t[at].kind == Token::word && q.items[i].title == t[at].s) { ++at; return i; }
        size_t n = whole();
        if (n < 1 || n > q.items.size()) fail("order by {}: there are {} output columns", n, q.items.size());
        return n - 1;
    }
    Node either() { Node l = both(); while (accept("or")) l = join(false, std::move(l), both()); return l; }
    Node both() { Node l = one(); while (accept("and")) l = join(true, std::move(l), one()); return l; }
    static Node join(bool is_and, Node l, Node r) { return std::make_unique<Expr>(Logic{is_and, std::move(l), std::move(r)}); }
    Node one() {
        // ponytail: one level of calls per "(" or "not", so cap the depth; a query a person types stays far below it.
        if (++depth > 500) fail("the condition is nested too deeply");
        Node n;
        if (accept("not")) n = std::make_unique<Expr>(Not{one()});
        else if (accept("(")) { n = either(); need(")"); }
        else {
            size_t c = column();
            string op = t[at].s;
            if (!std::ranges::contains(std::array{"=", "!=", "<", "<=", ">", ">=", "contains"}, op)) fail("expected a comparison before '{}'", op);
            ++at;
            if (t[at].kind == Token::end || t[at].kind == Token::symbol) fail("expected a value before '{}'", t[at].s);
            n = std::make_unique<Expr>(Compare{c, op, t[at++].s});
        }
        --depth;
        return n;
    }
    vector<Token> t;
    std::span<const string> header;
    size_t at = 0;
    int depth = 0;
};

// ---------- running it ----------

struct Total {
    size_t count = 0;
    double sum = 0;
    std::optional<string> low, high;
    void add(const string& v) {
        if (v.empty()) return; // an empty cell is "unknown", not zero
        if (auto d = number(v)) { sum += *d; ++count; }
        if (!low || compare(v, *low) < 0) low = v;
        if (!high || compare(v, *high) > 0) high = v;
    }
};
struct Group { size_t rows = 0; vector<Total> totals; };

vector<vector<string>> run(const Query& q, Csv& csv, size_t width) {
    vector<vector<string>> out;
    vector<string> row;
    bool grouped = !q.group.empty() || std::ranges::any_of(q.items, [](auto& i) { return !i.call.empty(); });
    std::map<vector<string>, Group> groups;
    if (grouped && q.group.empty()) groups[{}].totals.resize(q.items.size()); // "select count(*)" of nothing is still one row
    while (csv.next(row)) {
        if (row.size() == 1 && row[0].empty() && width > 1) continue; // a blank line
        if (row.size() != width) fail("row {} has {} fields, the header has {}", csv.line, row.size(), width);
        if (q.where && !matches(*q.where, row)) continue;
        if (!grouped) {
            auto& r = out.emplace_back();
            for (auto& i : q.items) r.push_back(row[i.column]);
            if (!q.order && out.size() >= q.limit) break;
            continue;
        }
        vector<string> key;
        for (size_t c : q.group) key.push_back(row[c]);
        auto& g = groups[key];
        g.totals.resize(q.items.size());
        ++g.rows;
        for (size_t i = 0; i < q.items.size(); ++i) if (!q.items[i].call.empty()) g.totals[i].add(row[q.items[i].column]);
    }
    for (auto& [key, g] : groups) {
        auto& r = out.emplace_back();
        for (size_t i = 0; i < q.items.size(); ++i) {
            auto& item = q.items[i];
            auto& t = g.totals[i];
            if (item.call.empty()) r.push_back(key[static_cast<size_t>(std::ranges::find(q.group, item.column) - q.group.begin())]);
            else if (item.call == "count") r.push_back(std::format("{}", g.rows));
            else if (item.call == "min") r.push_back(t.low.value_or(""));
            else if (item.call == "max") r.push_back(t.high.value_or(""));
            else if (t.count == 0) r.emplace_back();
            else r.push_back(std::format("{}", item.call == "sum" ? t.sum : t.sum / static_cast<double>(t.count)));
        }
    }
    if (q.order) std::ranges::stable_sort(out, [&](auto& a, auto& b) {
        auto o = compare(a[*q.order], b[*q.order]);
        return q.descending ? o > 0 : o < 0;
    });
    if (out.size() > q.limit) out.resize(q.limit);
    return out;
}

void print_csv(std::span<const vector<string>> rows, char sep) {
    string line;
    for (auto& r : rows) {
        line.clear();
        for (size_t i = 0; i < r.size(); ++i) { if (i) line += sep; line += quoted(r[i], sep); }
        std::println("{}", line);
    }
}
void print_table(std::span<const vector<string>> rows) {
    vector<size_t> w(rows[0].size());
    for (auto& r : rows) for (size_t i = 0; i < r.size(); ++i) w[i] = std::max(w[i], r[i].size());
    for (auto& r : rows) {
        for (size_t i = 0; i < r.size(); ++i) std::print("{}{:<{}}", i ? "  " : "", r[i], i + 1 < r.size() ? w[i] : 0);
        std::println("");
    }
}

// ponytail: the whole file goes into memory. mmap it, or read in blocks, for files bigger than RAM.
string slurp(const string& path) {
    auto all = [](std::istream& in) { return string(std::istreambuf_iterator<char>(in), {}); };
    if (path == "-") return all(std::cin);
    std::ifstream f(path, std::ios::binary);
    if (!f) fail("cannot open {}", path);
    string s = all(f);
    if (f.bad()) fail("cannot read {}", path);
    return s;
}

int main(int argc, char** argv) try {
    std::ios::sync_with_stdio(false);
    vector<string> args(argv + 1, argv + argc);
    char sep = ',';
    bool table = false;
    while (!args.empty() && args[0].size() > 1 && args[0][0] == '-') {
        if (args[0] == "-t") { table = true; args.erase(args.begin()); }
        else if (args[0] == "-d" && args.size() > 1 && args[1].size() == 1 && args[1] != "\"") { sep = args[1][0]; args.erase(args.begin(), args.begin() + 2); }
        else break;
    }
    if (args.size() != 2) { std::println(stderr, "usage: sift [-t] [-d SEPARATOR] QUERY FILE   (- reads standard input, -t prints a table)"); return 2; }
    string data = slurp(args[1]);
    Csv csv(data, sep);
    vector<string> header;
    if (!csv.next(header)) fail("{} is empty", args[1]);
    Query q = Parser(args[0], header).query();
    auto rows = run(q, csv, header.size());
    vector<string> titles;
    for (auto& i : q.items) titles.push_back(i.title);
    rows.insert(rows.begin(), std::move(titles));
    if (table) print_table(rows); else print_csv(rows, sep);
    if (std::fflush(stdout) != 0) fail("cannot write the output");
} catch (const std::exception& e) {
    std::println(stderr, "sift: {}", e.what());
    return 1;
}
