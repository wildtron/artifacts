// Small experiments behind the claims in systems-programming.html. Run by prove.py, one per process.
// Each probe shows the claim AND a control: the matching mistake, which must behave differently.
#define _GNU_SOURCE
#include <arpa/inet.h>
#include <errno.h>
#include <fcntl.h>
#include <linux/audit.h>
#include <linux/filter.h>
#include <linux/io_uring.h>
#include <linux/seccomp.h>
#include <net/if.h>
#include <netinet/in.h>
#include <poll.h>
#include <pthread.h>
#include <sched.h>
#include <signal.h>
#include <stddef.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/epoll.h>
#include <sys/ioctl.h>
#include <sys/mman.h>
#include <sys/prctl.h>
#include <sys/ptrace.h>
#include <sys/socket.h>
#include <sys/syscall.h>
#include <sys/user.h>
#include <sys/wait.h>
#include <unistd.h>

static int real_gid;
static int verdict(int claim, int control, const char *detail) {
    printf("%s (claim %s, control %s)\n", detail, claim ? "held" : "FAILED", control ? "held" : "FAILED");
    return claim && control ? 0 : 1;
}
// kill(-1, ...) would signal every process we own, and a failed fork returns -1. So: no unchecked fork, no pid <= 1.
static pid_t spawn(void) { pid_t p = fork(); if (p < 0) { perror("fork"); exit(2); } return p; }
static void stop(pid_t p, int sig) { if (p <= 1) { fprintf(stderr, "refusing to signal pid %d\n", p); exit(2); } kill(p, sig); }
static void stop_group(pid_t p, int sig) { if (p <= 1) { fprintf(stderr, "refusing to signal group %d\n", p); exit(2); } kill(-p, sig); }
static void ms(int n) { usleep(n * 1000); }
static int ready(int fd, int wait_ms) { struct pollfd p = {fd, POLLIN, 0}; return poll(&p, 1, wait_ms) > 0; }
static int reap(pid_t p) { int s = 0; while (waitpid(p, &s, 0) < 0 && errno == EINTR) {} return s; }
static sigset_t only(int sig) { sigset_t s; sigemptyset(&s); sigaddset(&s, sig); return s; }

static int listener(int reuse, uint16_t port, struct sockaddr_in *a) {
    int l = socket(AF_INET, SOCK_STREAM | SOCK_CLOEXEC, 0);
    setsockopt(l, SOL_SOCKET, SO_REUSEADDR, &reuse, sizeof reuse);
    *a = (struct sockaddr_in){.sin_family = AF_INET, .sin_port = port, .sin_addr.s_addr = htonl(INADDR_LOOPBACK)};
    if (bind(l, (void *)a, sizeof *a) || listen(l, 16)) { close(l); return -1; }
    socklen_t n = sizeof *a; getsockname(l, (void *)a, &n);
    return l;
}
static void tcp_pair(int fd[2]) {
    struct sockaddr_in a; int l = listener(1, 0, &a);
    fd[0] = socket(AF_INET, SOCK_STREAM, 0); connect(fd[0], (void *)&a, sizeof a);
    fd[1] = accept(l, 0, 0); close(l);
}

static int status_bits(void) {
    pid_t p = spawn(); if (!p) _exit(256 + 3);
    int s = reap(p);
    p = spawn(); if (!p) { signal(SIGSEGV, SIG_DFL); raise(SIGSEGV); }
    int t = reap(p);
    int sh = WEXITSTATUS(system("bash -c '(kill -SEGV $BASHPID)' 2>/dev/null"));
    char d[99]; sprintf(d, "exit(259) reads as %d; SIGSEGV: signalled=%d, shell says %d", WEXITSTATUS(s), WIFSIGNALED(t), sh);
    return verdict(WIFEXITED(s) && WEXITSTATUS(s) == 3 && WIFSIGNALED(t) && sh == 128 + SIGSEGV, !WIFEXITED(t), d);
}
static int pipe_eof(void) {
    int p[2]; char c; pipe(p);
    pid_t k = spawn(); if (!k) _exit(0);
    reap(k);
    int hung = !ready(p[0], 200);                       // the writer is dead, but we still hold p[1]
    close(p[1]);
    return verdict(hung, read(p[0], &c, 1) == 0, "no end-of-file until the parent closed its own write end");
}
static int stdio_buffer(void) {
    int early[2];
    for (int line = 0; line < 2; line++) {
        int p[2]; pipe(p); pid_t k = spawn();
        if (!k) { dup2(p[1], 1); close(p[0]); close(p[1]); stdout = fdopen(1, "w"); if (line) setvbuf(stdout, 0, _IOLBF, 0); printf("hello\n"); sleep(5); _exit(0); }
        early[line] = ready(p[0], 300); stop(k, SIGKILL); reap(k); close(p[0]); close(p[1]);
    }
    return verdict(!early[0], early[1], "printf(\"hello\\n\") into a pipe did not arrive in 300 ms; line-buffered did");
}
static int exec_pipe(void) {
    ssize_t n[2]; int e = 0;
    for (int good = 0; good < 2; good++) {
        int p[2], x = 0; pipe2(p, O_CLOEXEC); pid_t k = spawn();
        if (!k) { execlp(good ? "true" : "no-such-program", "x", NULL); x = errno; write(p[1], &x, sizeof x); _exit(127); }
        close(p[1]); n[good] = read(p[0], &x, sizeof x); if (!good) e = x; reap(k); close(p[0]);
    }
    return verdict(n[0] == sizeof(int) && e == ENOENT, n[1] == 0, "failed exec sent its errno (ENOENT); good exec closed the pipe");
}
static int sigchld_merge(void) {
    sigset_t s = only(SIGCHLD); sigprocmask(SIG_BLOCK, &s, 0);
    for (int i = 0; i < 10; i++) if (!spawn()) _exit(0);
    ms(300);
    struct timespec z = {0}; int sig = 0, dead = 0;
    while (sigtimedwait(&s, 0, &z) > 0) sig++;
    while (waitpid(-1, 0, WNOHANG) > 0) dead++;
    char d[80]; sprintf(d, "10 children died: %d SIGCHLD, %d found by the waitpid loop", sig, dead);
    return verdict(sig < 10, dead == 10, d);
}
static int mask_inherit(void) {
    int alive[2]; sigset_t s = only(SIGTERM), none; sigemptyset(&none);
    sigprocmask(SIG_BLOCK, &s, 0);
    for (int reset = 0; reset < 2; reset++) {
        pid_t k = spawn(); if (!k) { if (reset) sigprocmask(SIG_SETMASK, &none, 0); execlp("sleep", "sleep", "9", NULL); }
        ms(200); stop(k, SIGTERM); ms(200); alive[reset] = waitpid(k, 0, WNOHANG) == 0;
        if (alive[reset]) { stop(k, SIGKILL); reap(k); }
    }
    return verdict(alive[0], !alive[1], "a child started with SIGTERM blocked survived it; with the mask cleared it died");
}
static int groups(void) {
    int left[2];
    for (int group = 0; group < 2; group++) {
        int p[2]; pid_t gc = 0; pipe(p); pid_t k = spawn();
        if (!k) { setpgid(0, 0); pid_t g = spawn(); if (!g) { sleep(9); _exit(0); } write(p[1], &g, sizeof g); sleep(9); _exit(0); }
        read(p[0], &gc, sizeof gc); group ? stop_group(k, SIGTERM) : stop(k, SIGTERM); reap(k); ms(200);
        char f[40], st = 0; sprintf(f, "/proc/%d/stat", gc); FILE *h = fopen(f, "r");
        if (h) { fscanf(h, "%*d %*s %c", &st); fclose(h); }
        left[group] = st && st != 'Z'; if (left[group]) stop(gc, SIGKILL);
    }
    return verdict(left[0], !left[1], "kill(pid) left the grandchild running; kill(-pgid) took it too");
}
static int zombie(void) {
    pid_t k = spawn(); if (!k) _exit(0);
    ms(200); char f[40], st = 0; sprintf(f, "/proc/%d/stat", k);
    FILE *h = fopen(f, "r"); fscanf(h, "%*d %*s %c", &st); fclose(h); reap(k);
    return verdict(st == 'Z', access(f, F_OK) != 0, "a dead child is state Z until waitpid, then it is gone");
}
static int subreaper(void) {
    int mine[2];
    for (int on = 0; on < 2; on++) {
        prctl(PR_SET_CHILD_SUBREAPER, on); int p[2]; pid_t pp = 0; pipe(p);
        pid_t k = spawn(); if (!k) { if (!spawn()) { ms(300); pp = getppid(); write(p[1], &pp, sizeof pp); } _exit(0); }
        reap(k); read(p[0], &pp, sizeof pp); mine[on] = pp == getpid();
    }
    return verdict(mine[1], !mine[0], "an orphan came to us only after PR_SET_CHILD_SUBREAPER");
}
static int epoll_modes(void) {
    int again[2];
    for (int et = 0; et < 2; et++) {
        int p[2], e = epoll_create1(0); pipe(p); struct epoll_event v = {.events = EPOLLIN | (et ? EPOLLET : 0)};
        epoll_ctl(e, EPOLL_CTL_ADD, p[0], &v); write(p[1], "ab", 2); char c;
        epoll_wait(e, &v, 1, 100); read(p[0], &c, 1); again[et] = epoll_wait(e, &v, 1, 100);
    }
    return verdict(again[0] == 1, again[1] == 0, "with a byte left unread, level-triggered reported it again; edge-triggered stayed silent");
}
static int byte_order(void) {
    uint32_t n = htonl(1), h = 1; unsigned char *b = (void *)&n;
    return verdict(b[0] == 0 && b[3] == 1, ((unsigned char *)&h)[0] == 1, "htonl(1) is 00 00 00 01; the CPU's own order is 01 00 00 00");
}
static int boundaries(void) {
    int t[2]; char b[64]; tcp_pair(t);
    write(t[0], "one", 3); write(t[0], "two", 3); ms(100); ssize_t got = read(t[1], b, sizeof b);
    int u[2]; struct sockaddr_in a = {.sin_family = AF_INET, .sin_addr.s_addr = htonl(INADDR_LOOPBACK)}; socklen_t n = sizeof a;
    u[0] = socket(AF_INET, SOCK_DGRAM, 0); u[1] = socket(AF_INET, SOCK_DGRAM, 0);
    bind(u[1], (void *)&a, sizeof a); getsockname(u[1], (void *)&a, &n); connect(u[0], (void *)&a, n);
    write(u[0], "three", 5); write(u[0], "four", 4); ms(100);
    ssize_t cut = recv(u[1], b, 2, 0), next = recv(u[1], b, sizeof b, 0);
    char d[120]; sprintf(d, "TCP: 3+3 bytes sent, one read gave %zd. UDP: a 2-byte buffer got %zd, the rest was lost, next read gave %zd", got, cut, next);
    return verdict(got == 6, cut == 2 && next == 4, d);
}
static int backlog(void) {
    struct sockaddr_in a; int l = listener(1, 0, &a), c = socket(AF_INET, SOCK_STREAM, 0); char b[9] = {0};
    pid_t k = spawn(); if (!k) _exit(0);                 // the first "service" dies without accepting
    reap(k);
    int ok = connect(c, (void *)&a, sizeof a) == 0 && write(c, "hi", 2) == 2;
    k = spawn(); if (!k) { int s = accept(l, 0, 0); read(s, b, 2); write(s, b, 2); _exit(0); }   // the replacement
    ok = ok && read(c, b, 2) == 2 && !memcmp(b, "hi", 2); reap(k); close(l);
    int r = socket(AF_INET, SOCK_STREAM, 0); int refused = connect(r, (void *)&a, sizeof a) < 0 && errno == ECONNREFUSED;
    return verdict(ok, refused, "a client connected while no service was running and the next one answered it; with the socket closed it was refused");
}
static int sigpipe(void) {
    int t[2]; tcp_pair(t); close(t[1]); write(t[0], "x", 1); ms(100);
    ssize_t n = send(t[0], "x", 1, MSG_NOSIGNAL); int e = errno;
    pid_t k = spawn(); if (!k) { signal(SIGPIPE, SIG_DFL); write(t[0], "x", 1); _exit(0); }
    int s = reap(k);
    return verdict(WIFSIGNALED(s) && WTERMSIG(s) == SIGPIPE, n < 0 && e == EPIPE, "write to a closed connection killed the process; MSG_NOSIGNAL gave EPIPE instead");
}
static int async_connect(void) {
    struct sockaddr_in a; int l = listener(1, 0, &a), err[2], e1 = 0;
    for (int open = 1; open >= 0; open--) {
        if (!open) close(l);
        int c = socket(AF_INET, SOCK_STREAM | SOCK_NONBLOCK, 0); connect(c, (void *)&a, sizeof a); if (!open) e1 = errno;
        struct pollfd p = {c, POLLOUT, 0}; poll(&p, 1, 1000); socklen_t n = sizeof(int); getsockopt(c, SOL_SOCKET, SO_ERROR, &err[open], &n);
    }
    return verdict(e1 == EINPROGRESS && err[0] == ECONNREFUSED, err[1] == 0, "connect said EINPROGRESS, the socket became writable, and only SO_ERROR told failure from success");
}
static int peercred(void) {
    int s[2], l = socket(AF_UNIX, SOCK_STREAM, 0); struct sockaddr_un_ { sa_family_t f; char p[108]; } a = {AF_UNIX, "\0tend-proof"};
    (void)s; bind(l, (void *)&a, sizeof a); listen(l, 1);
    pid_t k = spawn(); if (!k) { int c = socket(AF_UNIX, SOCK_STREAM, 0); connect(c, (void *)&a, sizeof a); ms(400); _exit(0); }
    int c = accept(l, 0, 0); struct ucred u = {0}; socklen_t n = sizeof u; getsockopt(c, SOL_SOCKET, SO_PEERCRED, &u, &n); reap(k);
    return verdict(u.pid == k && u.uid == getuid(), u.pid != getpid(), "the kernel named the caller's real pid and uid");
}
static int reuseaddr(void) {
    int got[2];
    for (int on = 0; on < 2; on++) {
        struct sockaddr_in a, b; int l = listener(on, 0, &a), c = socket(AF_INET, SOCK_STREAM, 0); char x;
        connect(c, (void *)&a, sizeof a); int s = accept(l, 0, 0);
        close(s); read(c, &x, 1); close(c); close(l); ms(100);      // the server closed first: TIME_WAIT is on its side
        int again = listener(on, a.sin_port, &b); got[on] = again >= 0; if (again >= 0) close(again);
    }
    return verdict(!got[0], got[1], "restarting on the same port failed without SO_REUSEADDR and worked with it");
}
static int half_close(void) {
    int t[2]; char c; tcp_pair(t); shutdown(t[0], SHUT_WR);
    int eof = read(t[1], &c, 1) == 0; write(t[1], "r", 1); int back = read(t[0], &c, 1) == 1 && c == 'r';
    tcp_pair(t); close(t[0]); read(t[1], &c, 1); write(t[1], "r", 1); ms(100);
    int dead = send(t[1], "r", 1, MSG_NOSIGNAL) < 0;
    return verdict(eof && back, dead, "after shutdown(SHUT_WR) the reply still came back; after close() the reply failed");
}
static uint32_t crc32c(const unsigned char *p, size_t n) {
    uint32_t c = ~0u; while (n--) { c ^= *p++; for (int i = 0; i < 8; i++) c = c >> 1 ^ (c & 1 ? 0x82F63B78u : 0); } return ~c;
}
static int crc(void) {
    unsigned char m[64]; for (int i = 0; i < 64; i++) m[i] = i * 7; uint32_t good = crc32c(m, 64); int missed = 0;
    for (int b = 0; b < 512; b++) { m[b / 8] ^= 1 << b % 8; missed += crc32c(m, 64) == good; m[b / 8] ^= 1 << b % 8; }
    for (int n = 0; n < 64; n++) missed += crc32c(m, n) == good;
    return verdict(crc32c((void *)"123456789", 9) == 0xE3069283u && !missed, crc32c(m, 64) == good, "check value E3069283; all 512 one-bit flips and all 64 cut-off lengths were caught");
}
static int page_cache(void) {
    char a[] = "/tmp/tendXXXXXX", b[] = "/tmp/tendXXXXXX"; int f = mkstemp(a), g = mkstemp(b);
    pid_t k = spawn(); if (!k) { write(f, "kept", 4); FILE *h = fdopen(g, "w"); fputs("lost", h); raise(SIGKILL); }
    reap(k); off_t x = lseek(f, 0, SEEK_END), y = lseek(g, 0, SEEK_END); unlink(a); unlink(b);
    return verdict(x == 4, y == 0, "after SIGKILL, data from write() was there with no fsync; data in a stdio buffer was gone");
}
static int sigbus(void) {
    int s[2];
    for (int cut = 0; cut < 2; cut++) {
        pid_t k = spawn(); if (!k) {
            FILE *h = tmpfile(); int f = fileno(h); ftruncate(f, 8192); volatile char *m = mmap(0, 8192, PROT_READ, MAP_SHARED, f, 0);
            if (cut) ftruncate(f, 0); _exit(m[4096]);
        }
        s[cut] = reap(k);
    }
    return verdict(WIFSIGNALED(s[1]) && WTERMSIG(s[1]) == SIGBUS, WIFEXITED(s[0]), "reading a mapping past a truncated file raised SIGBUS");
}
static void *idle(void *x) { sleep(9); return x; }
static int fork_threads(void) {
    pthread_t t[3]; for (int i = 0; i < 3; i++) pthread_create(&t[i], 0, idle, 0);
    int n[2] = {0}; char line[99];
    pid_t k = spawn(); if (!k) { FILE *h = fopen("/proc/self/status", "r"); int c = 0; while (fgets(line, 99, h)) sscanf(line, "Threads: %d", &c); _exit(c); }
    n[0] = WEXITSTATUS(reap(k)); FILE *h = fopen("/proc/self/status", "r"); while (fgets(line, 99, h)) sscanf(line, "Threads: %d", &n[1]);
    char d[80]; sprintf(d, "the parent had %d threads, the forked child had %d", n[1], n[0]);
    return verdict(n[0] == 1, n[1] == 4, d);
}
static void ns(int flags) {                              // become root in a new user namespace
    int u = getuid(); if (unshare(CLONE_NEWUSER | flags)) { printf("SKIP: no unprivileged user namespaces here\n"); exit(77); }
    int f = open("/proc/self/uid_map", O_WRONLY); dprintf(f, "0 %d 1", u); close(f);
}
static int pid1(void) {
    pid_t k = spawn(); if (!k) for (;;) pause();           // control: an ordinary process dies from SIGTERM
    ms(100); stop(k, SIGTERM); int dies = WIFSIGNALED(reap(k));
    ns(CLONE_NEWPID); pid_t before = getpid(), in = 0; int p[2]; pipe(p);
    k = spawn(); if (!k) { in = getpid(); write(p[1], &in, sizeof in); for (;;) pause(); }
    read(p[0], &in, sizeof in); stop(k, SIGTERM); ms(200);
    int alive = waitpid(k, 0, WNOHANG) == 0; if (alive) { stop(k, SIGKILL); reap(k); }
    return verdict(alive && in == 1 && before == getpid(), dies, "unshare left the caller's pid alone, the first child was PID 1, and PID 1 ignored a default SIGTERM");
}
static int pid1_blocked(void) {
    int s[2];
    for (int blocks = 0; blocks < 2; blocks++) {
        pid_t w = spawn();
        if (!w) {
            ns(CLONE_NEWPID); pid_t k = spawn();
            if (!k) { sigset_t t = only(SIGTERM); struct timespec lim = {1, 0}; if (blocks) sigprocmask(SIG_BLOCK, &t, 0); else { ms(800); _exit(1); } _exit(sigtimedwait(&t, 0, &lim) == SIGTERM ? 42 : 1); }
            ms(200); stop(k, SIGTERM); _exit(WEXITSTATUS(reap(k)));
        }
        s[blocks] = WEXITSTATUS(reap(w)); if (s[blocks] == 77) return 77;
    }
    return verdict(s[1] == 42, s[0] == 1, "PID 1 that blocks SIGTERM and waits for it with sigtimedwait received it; one that did nothing never noticed");
}
static int gid_map(void) {
    ns(0); char m[32]; sprintf(m, "0 %d 1", real_gid);
    int f = open("/proc/self/gid_map", O_WRONLY), first = write(f, m, strlen(m)) < 0 && errno == EPERM; close(f);
    f = open("/proc/self/setgroups", O_WRONLY); write(f, "deny", 4); close(f);
    f = open("/proc/self/gid_map", O_WRONLY); int second = write(f, m, strlen(m)) > 0;
    return verdict(first, second, "gid_map was refused with EPERM until setgroups was set to deny");
}
static int netns(void) {
    int up[2], count[2];
    for (int in = 0; in < 2; in++) {
        if (in) ns(CLONE_NEWNET);
        struct if_nameindex *n = if_nameindex(); count[in] = 0; while (n[count[in]].if_index) count[in]++;
        struct ifreq r = {0}; strcpy(r.ifr_name, "lo"); ioctl(socket(AF_INET, SOCK_DGRAM, 0), SIOCGIFFLAGS, &r); up[in] = r.ifr_flags & IFF_UP;
    }
    return verdict(count[1] >= 1 && !up[1], up[0] && count[0] > 1, "a new network namespace had only its own interfaces, and lo was down");
}
static int seccomp_filter(void) {
    struct sock_filter f[] = {
        BPF_STMT(BPF_LD | BPF_W | BPF_ABS, offsetof(struct seccomp_data, arch)), BPF_JUMP(BPF_JMP | BPF_JEQ | BPF_K, AUDIT_ARCH_X86_64, 1, 0), BPF_STMT(BPF_RET | BPF_K, SECCOMP_RET_KILL_PROCESS),
        BPF_STMT(BPF_LD | BPF_W | BPF_ABS, offsetof(struct seccomp_data, nr)), BPF_JUMP(BPF_JMP | BPF_JEQ | BPF_K, SYS_getppid, 0, 1), BPF_STMT(BPF_RET | BPF_K, SECCOMP_RET_ERRNO | EPERM), BPF_STMT(BPF_RET | BPF_K, SECCOMP_RET_ALLOW)};
    struct sock_fprog p = {sizeof f / sizeof *f, f};
    if (!getuid()) { printf("SKIP: run as a normal user\n"); return 77; }
    int refused = syscall(SYS_seccomp, SECCOMP_SET_MODE_FILTER, 0, &p) < 0 && errno == EACCES;
    prctl(PR_SET_NO_NEW_PRIVS, 1, 0, 0, 0); int on = !syscall(SYS_seccomp, SECCOMP_SET_MODE_FILTER, 0, &p);
    int blocked = syscall(SYS_getppid) < 0 && errno == EPERM;
    return verdict(refused && on && blocked, getpid() > 0, "the filter was refused (EACCES) before no_new_privs; after it, the blocked call returned EPERM and others worked");
}
static int tracesysgood(void) {
    int st[2];
    for (int good = 0; good < 2; good++) {
        pid_t k = spawn(); if (!k) { ptrace(PTRACE_TRACEME, 0, 0, 0); raise(SIGSTOP); getppid(); _exit(0); }
        reap(k); ptrace(PTRACE_SETOPTIONS, k, 0, good ? PTRACE_O_TRACESYSGOOD : 0); ptrace(PTRACE_SYSCALL, k, 0, 0); st[good] = WSTOPSIG(reap(k)); stop(k, SIGKILL); reap(k);
    }
    return verdict(st[1] == (SIGTRAP | 0x80), st[0] == SIGTRAP, "with TRACESYSGOOD a syscall stop is SIGTRAP|0x80; without it, it looks like any SIGTRAP");
}
static int int3(void) {
    pid_t k = spawn(); if (!k) { ptrace(PTRACE_TRACEME, 0, 0, 0); __asm__ volatile("lea 0f(%%rip), %%rbx\n0: int3\nnop" ::: "rbx"); _exit(0); }
    int s = reap(k); struct user_regs_struct r; ptrace(PTRACE_GETREGS, k, 0, &r); stop(k, SIGKILL); reap(k);
    return verdict(WSTOPSIG(s) == SIGTRAP && r.rip == r.rbx + 1, r.rip != r.rbx, "after int3 the instruction pointer was one byte past the breakpoint");
}
static int alignment(void) {
    int s[2];
    for (int off = 0; off < 2; off++) {
        pid_t k = spawn(); if (!k) { _Alignas(16) char b[64]; __asm__ volatile("movaps %%xmm0, (%0)" ::"r"(b + 8 * off) : "memory"); _exit(0); }
        s[off] = reap(k);
    }
    return verdict(WIFSIGNALED(s[1]), WIFEXITED(s[0]), "movaps to an address 8 bytes off 16-byte alignment crashed; aligned worked");
}
static int uring(void) {
    struct io_uring_params p = {0}; int r = syscall(SYS_io_uring_setup, 64, &p);
    if (r < 0) { printf("SKIP: io_uring is not available (%s)\n", strerror(errno)); return 77; }
    char *sq = mmap(0, p.sq_off.array + p.sq_entries * 4, PROT_READ | PROT_WRITE, MAP_SHARED | MAP_POPULATE, r, IORING_OFF_SQ_RING);
    char *cq = mmap(0, p.cq_off.cqes + p.cq_entries * sizeof(struct io_uring_cqe), PROT_READ | PROT_WRITE, MAP_SHARED | MAP_POPULATE, r, IORING_OFF_CQ_RING);
    struct io_uring_sqe *e = mmap(0, p.sq_entries * sizeof *e, PROT_READ | PROT_WRITE, MAP_SHARED | MAP_POPULATE, r, IORING_OFF_SQES);
    unsigned *arr = (void *)(sq + p.sq_off.array);
    for (unsigned i = 0; i < 64; i++) { memset(&e[i], 0, sizeof *e); e[i].opcode = IORING_OP_NOP; e[i].user_data = 1000 + i; arr[i] = i; }
    unsigned *cqt = (void *)(cq + p.cq_off.tail), before = __atomic_load_n(cqt, __ATOMIC_ACQUIRE);
    __atomic_store_n((unsigned *)(sq + p.sq_off.tail), 64, __ATOMIC_RELEASE); ms(50);
    int quiet = __atomic_load_n(cqt, __ATOMIC_ACQUIRE) == before;             // control: nothing happens before enter
    int n = syscall(SYS_io_uring_enter, r, 64, 64, IORING_ENTER_GETEVENTS, 0, 0); unsigned sum = 0, done = __atomic_load_n(cqt, __ATOMIC_ACQUIRE);
    struct io_uring_cqe *c = (void *)(cq + p.cq_off.cqes); for (unsigned i = 0; i < done; i++) sum += c[i].user_data;
    return verdict(n == 64 && done == 64 && sum == 64 * 1000 + 2016, quiet, "one io_uring_enter submitted 64 operations and all 64 completions came back with their user_data");
}
static int broken(void) { return verdict(1 == 2, 1, "a claim that is false on purpose"); }

int main(int argc, char **argv) {
    real_gid = getgid(); setvbuf(stdout, 0, _IONBF, 0); alarm(20);
    struct { const char *n; int (*f)(void); } t[] = {
        {"status", status_bits}, {"pipe_eof", pipe_eof}, {"stdio_buffer", stdio_buffer}, {"exec_pipe", exec_pipe}, {"sigchld", sigchld_merge}, {"mask", mask_inherit},
        {"groups", groups}, {"zombie", zombie}, {"subreaper", subreaper}, {"epoll", epoll_modes}, {"byte_order", byte_order}, {"boundaries", boundaries}, {"backlog", backlog},
        {"sigpipe", sigpipe}, {"async_connect", async_connect}, {"peercred", peercred}, {"reuseaddr", reuseaddr}, {"half_close", half_close}, {"crc", crc}, {"page_cache", page_cache},
        {"sigbus", sigbus}, {"fork_threads", fork_threads}, {"pid1", pid1}, {"pid1_blocked", pid1_blocked}, {"gid_map", gid_map}, {"netns", netns}, {"seccomp", seccomp_filter},
        {"tracesysgood", tracesysgood}, {"int3", int3}, {"alignment", alignment}, {"uring", uring}, {"broken", broken}};
    for (size_t i = 0; i < sizeof t / sizeof *t; i++) if (argc > 1 && !strcmp(argv[1], t[i].n)) return t[i].f();
    return 2;
}
