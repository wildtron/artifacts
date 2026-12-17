// spot: find text in files. With an index it only opens the files that can hold the text.
//   spot TEXT [FILE...]         look through these files, or standard input
//   spot index INDEX FOLDER     make an index of every text file under FOLDER
//   spot find INDEX TEXT        search with the index
// Like grep, it exits with 0 if it found something, 1 if not, and 2 after an error.
#define _GNU_SOURCE
#include <dirent.h>
#include <errno.h>
#include <fcntl.h>
#include <stdarg.h>
#include <stdckdint.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mman.h>
#include <sys/stat.h>
#include <unistd.h>

// The index file: a header, then the parts below, each at the place the header gives. Numbers are in the byte
// order of this machine, so the magic number does not match on a machine with the other order.
//   struct file[files]   uint8_t names[]   struct gram[grams], sorted   uint32_t posts[]: file numbers, rising
#define MAGIC 0x31544f5053ull   // "SPOT1"
struct header { uint64_t magic, files, names, grams, posts; };   // how many of each; names counts bytes
struct file { uint64_t name; int64_t size, sec, nsec; };         // name is a place in names
struct gram { uint64_t first; uint32_t value, count; };          // value is three bytes of text in one number

static bool failed;   // something went wrong on the way: exit with 2
[[gnu::format(printf, 1, 2)]] static void warn(const char *fmt, ...) {
    va_list ap;
    va_start(ap, fmt);
    fputs("spot: ", stderr);
    vfprintf(stderr, fmt, ap);
    fputc('\n', stderr);
    va_end(ap);
    failed = true;
}
#define die(...) (warn(__VA_ARGS__), exit(2))

// Make room for one more item. The size doubles, so adding n items costs about n steps in all.
static void *grow(void *p, size_t count, size_t *cap, size_t item) {
    if (count < *cap) return p;
    size_t want = *cap ? *cap * 2 : 16, bytes;
    if (ckd_mul(&bytes, want, item) || !(p = realloc(p, bytes))) die("out of memory");
    *cap = want;
    return p;
}
static void *need(void *p) { if (!p) die("out of memory"); return p; }

struct text { char *data; size_t size, cap; };
// Read all of fd into t, using its memory again. Adds no zero byte: text may hold zeros itself.
static bool read_all(int fd, struct text *t) {
    t->size = 0;
    for (;;) {
        t->data = grow(t->data, t->size, &t->cap, 1);
        ssize_t n = read(fd, t->data + t->size, t->cap - t->size);
        if (n < 0 && errno == EINTR) continue;
        if (n <= 0) return n == 0;
        t->size += (size_t)n;
    }
}
static bool is_binary(const struct text *t) { return memchr(t->data, 0, t->size); }

// Print each line that holds the needle, once.
static bool scan(const char *name, const struct text *t, const char *needle, size_t len) {
    const char *end = t->data + t->size, *line = t->data, *from = t->data, *hit;
    size_t number = 1;
    bool found = false;
    while (from < end && (hit = memmem(from, (size_t)(end - from), needle, len))) {
        for (const char *nl; (nl = memchr(line, '\n', (size_t)(hit - line))); line = nl + 1) number++;
        const char *stop = memchr(hit, '\n', (size_t)(end - hit));
        if (!stop) stop = end;
        printf("%s:%zu:", name, number);
        fwrite(line, 1, (size_t)(stop - line), stdout);
        putchar('\n');
        found = true;
        from = stop;   // go on after this line
    }
    return found;
}
// Open, read and scan one file. O_NONBLOCK: opening a named pipe must not wait for a writer.
static bool scan_file(const char *path, const char *needle, size_t len, struct text *t) {
    int fd = open(path, O_RDONLY | O_CLOEXEC | O_NONBLOCK);
    if (fd < 0) return warn("%s: %s", path, strerror(errno)), false;
    bool ok = read_all(fd, t);
    if (!ok) warn("%s: %s", path, strerror(errno));
    close(fd);
    return ok && !is_binary(t) && scan(path, t, needle, len);
}

// ---- making the index ----
struct names { char **path; size_t count, cap; };
static int by_bytes(const void *a, const void *b) { return strcmp(*(char *const *)a, *(char *const *)b); }
// Collect every plain file under path. Links are not followed, so there are no loops. Skips .git.
static void walk(const char *path, struct names *out) {
    DIR *d = opendir(path);
    if (!d) { warn("%s: %s", path, strerror(errno)); return; }
    struct names here = {};
    for (struct dirent *e; (errno = 0, e = readdir(d));) {
        if (!strcmp(e->d_name, ".") || !strcmp(e->d_name, "..") || !strcmp(e->d_name, ".git")) continue;
        here.path = grow(here.path, here.count, &here.cap, sizeof *here.path);
        if (asprintf(&here.path[here.count++], "%s/%s", strcmp(path, "/") ? path : "", e->d_name) < 0) die("out of memory");
    }
    if (errno) warn("%s: %s", path, strerror(errno));
    closedir(d);   // before going deeper, or a deep tree runs out of open files
    for (size_t i = 0; i < here.count; i++) {
        struct stat st;
        char *p = here.path[i];
        if (lstat(p, &st)) warn("%s: %s", p, strerror(errno));
        else if (S_ISDIR(st.st_mode)) walk(p, out);
        else if (S_ISREG(st.st_mode)) {
            out->path = grow(out->path, out->count, &out->cap, sizeof *out->path);
            out->path[out->count++] = p;
            continue;   // out owns it now
        }
        free(p);
    }
    free(here.path);
}

struct list { uint32_t *id; uint32_t count, cap; };
static uint32_t gram_at(const char *p) { return (uint32_t)(uint8_t)p[0] << 16 | (uint32_t)(uint8_t)p[1] << 8 | (uint8_t)p[2]; }
static void put(const void *p, size_t item, size_t n, FILE *f) { if (n && fwrite(p, item, n, f) != n) die("writing the index: %s", strerror(errno)); }

static int make_index(const char *index, const char *folder) {
    char *root = realpath(folder, nullptr);   // full paths: find works from any folder
    if (!root) die("%s: %s", folder, strerror(errno));
    struct names names = {};
    walk(root, &names);
    if (names.count) qsort(names.path, names.count, sizeof *names.path, by_bytes);

    // One list for each possible group of three bytes. Linux only gives memory to the parts we touch.
    // ponytail: all lists live in memory, about 4 bytes for each entry. Write them out in parts if a tree is too big.
    struct list *lists = need(calloc(1 << 24, sizeof *lists));
    struct file *files = need(calloc(names.count + 1, sizeof *files));
    struct header h = {.magic = MAGIC};
    struct text t = {};
    for (size_t i = 0; i < names.count; i++) {
        struct stat st;
        int fd = open(names.path[i], O_RDONLY | O_CLOEXEC | O_NOFOLLOW | O_NONBLOCK);
        // The times come before the bytes: a change while we read makes the entry look old, and find reads it again.
        bool ok = fd >= 0 && !fstat(fd, &st) && S_ISREG(st.st_mode) && read_all(fd, &t);
        if (!ok) warn("%s: %s", names.path[i], strerror(errno));
        if (fd >= 0) close(fd);
        if (!ok) continue;
        if (h.files == UINT32_MAX) die("too many files");
        uint32_t id = (uint32_t)h.files++;
        files[id] = (struct file){.name = h.names, .size = st.st_size, .sec = st.st_mtim.tv_sec, .nsec = st.st_mtim.tv_nsec};
        h.names += strlen(names.path[i]) + 1;
        names.path[id] = names.path[i];   // close the gaps that unreadable files leave
        if (is_binary(&t)) continue;      // in the list of files, but it has no text to find
        for (size_t k = 0; k + 3 <= t.size; k++) {
            struct list *l = &lists[gram_at(t.data + k)];
            if (l->count && l->id[l->count - 1] == id) continue;   // this file is in the list already
            size_t cap = l->cap;
            l->id = grow(l->id, l->count, &cap, sizeof *l->id);
            l->cap = (uint32_t)cap;
            l->id[l->count++] = id;
        }
    }

    // Write to a new file and then rename it: a crash never leaves half an index.
    char *tmp;
    if (asprintf(&tmp, "%s.tmp", index) < 0) die("out of memory");
    FILE *f = fopen(tmp, "wbe");
    if (!f) die("%s: %s", tmp, strerror(errno));
    for (uint32_t g = 0; g < 1 << 24; g++) { h.grams += lists[g].count > 0; h.posts += lists[g].count; }
    put(&h, sizeof h, 1, f);
    put(files, sizeof *files, h.files, f);
    for (size_t i = 0; i < h.files; i++) put(names.path[i], 1, strlen(names.path[i]) + 1, f);
    for (uint64_t pad = 0; (h.names + pad) % 8; pad++) put("", 1, 1, f);
    uint64_t first = 0;
    for (uint32_t g = 0; g < 1 << 24; g++) {
        if (!lists[g].count) continue;
        put(&(struct gram){.first = first, .value = g, .count = lists[g].count}, sizeof(struct gram), 1, f);
        first += lists[g].count;
    }
    for (uint32_t g = 0; g < 1 << 24; g++) put(lists[g].id, sizeof *lists[g].id, lists[g].count, f);
    if (fflush(f) || fsync(fileno(f)) || fclose(f) || rename(tmp, index)) die("%s: %s", index, strerror(errno));
    printf("%ju files, %ju different groups of three bytes\n", (uintmax_t)h.files, (uintmax_t)h.grams);
    return failed ? 2 : 0;   // the program ends here, and the system takes all memory back
}

// ---- searching with the index ----
struct index { struct header h; const struct file *files; const char *names; const struct gram *grams; const uint32_t *posts; };
// Never trust a file: every place and number is checked before it is used.
static struct index open_index(const char *path) {
    int fd = open(path, O_RDONLY | O_CLOEXEC);
    struct stat st;
    if (fd < 0 || fstat(fd, &st)) die("%s: %s", path, strerror(errno));
    struct index x;
    if (!S_ISREG(st.st_mode) || (size_t)st.st_size < sizeof x.h) die("%s: this is not an index", path);
    size_t size = (size_t)st.st_size, files, grams, posts, names, total;
    const char *p = mmap(nullptr, size, PROT_READ, MAP_PRIVATE, fd, 0);   // make_index only ever replaces the file whole
    if (p == MAP_FAILED) die("%s: %s", path, strerror(errno));
    close(fd);
    memcpy(&x.h, p, sizeof x.h);
    bool bad = x.h.magic != MAGIC || x.h.files > UINT32_MAX || ckd_mul(&files, x.h.files, sizeof *x.files) || ckd_add(&names, x.h.names, 7)
        || ckd_mul(&grams, x.h.grams, sizeof *x.grams) || ckd_mul(&posts, x.h.posts, sizeof *x.posts);
    names &= ~(size_t)7;   // the names are filled up to a multiple of eight, so that what follows is aligned
    bad = bad || ckd_add(&total, sizeof x.h, files) || ckd_add(&total, total, names) || ckd_add(&total, total, grams) || ckd_add(&total, total, posts) || total != size;
    if (bad) die("%s: this is not an index, or it is damaged", path);
    x.files = (const void *)(p + sizeof x.h);
    x.names = p + sizeof x.h + files;
    x.grams = (const void *)(x.names + names);
    x.posts = (const void *)(x.names + names + grams);
    if (x.h.files && (!x.h.names || x.names[x.h.names - 1])) die("%s: damaged", path);   // so every name ends
    return x;
}
static int by_value(const void *key, const void *item) {
    uint32_t a = *(const uint32_t *)key, b = ((const struct gram *)item)->value;
    return (a > b) - (a < b);
}

static bool find(const char *index, const char *needle, size_t len) {
    struct index x = open_index(index);
    // votes[i] counts how many of the needle's groups file i has. Only files with all of them can hold the needle.
    uint32_t *votes = need(calloc(x.h.files + 1, sizeof *votes)), groups = 0;
    for (size_t k = 0; k + 3 <= len; k++, groups++) {
        uint32_t value = gram_at(needle + k);
        const struct gram *g = x.h.grams ? bsearch(&value, x.grams, x.h.grams, sizeof *g, by_value) : nullptr;
        if (!g) continue;   // no file has it. Go on: a file that changed may have it now
        if (g->first > x.h.posts || g->count > x.h.posts - g->first) die("%s: damaged", index);
        for (uint32_t i = 0; i < g->count; i++) {
            uint32_t id = x.posts[g->first + i];
            if (id >= x.h.files) die("%s: damaged", index);
            votes[id] += votes[id] == groups;   // stays behind for ever once a group is missing
        }
    }
    struct text t = {};
    bool found = false;
    for (size_t i = 0; i < x.h.files; i++) {
        const struct file *f = &x.files[i];
        if (f->name >= x.h.names) die("%s: damaged", index);
        const char *path = x.names + f->name;
        struct stat st;
        if (lstat(path, &st)) { if (errno != ENOENT && errno != ENOTDIR) warn("%s: %s", path, strerror(errno)); continue; }
        if (!S_ISREG(st.st_mode)) continue;
        bool changed = st.st_size != f->size || st.st_mtim.tv_sec != f->sec || st.st_mtim.tv_nsec != f->nsec;
        if (votes[i] == groups || changed) found |= scan_file(path, needle, len, &t);
    }
    free(t.data);
    free(votes);
    return found;
}

int main(int argc, char **argv) {
    if (argc == 4 && !strcmp(argv[1], "index")) return make_index(argv[2], argv[3]);
    bool use_index = argc == 4 && !strcmp(argv[1], "find");
    if (argc < 2) die("usage: spot TEXT [FILE...] | spot index INDEX FOLDER | spot find INDEX TEXT");
    const char *needle = argv[use_index ? 3 : 1];
    size_t len = strlen(needle);
    if (!len || strchr(needle, '\n')) die("the text must not be empty or hold a line break");
    bool found = false;
    struct text t = {};
    if (use_index) found = find(argv[2], needle, len);
    else if (argc == 2) {
        if (!read_all(STDIN_FILENO, &t)) die("standard input: %s", strerror(errno));
        found = !is_binary(&t) && scan("-", &t, needle, len);
    } else for (int i = 2; i < argc; i++) found |= scan_file(argv[i], needle, len, &t);
    free(t.data);
    if (fflush(stdout) || ferror(stdout)) die("writing: %s", strerror(errno));
    return failed ? 2 : !found;
}
