# Stage 13: compiler idioms. Stage 14: bigger patterns (loops, switch, structs, calls, UB).
# Every exercise: read the C, guess the assembly, then run cdis (gcc -O2, Intel syntax).

# ---------------------------------------------------------------- cc
E("cc", "-O0 against -O2",
  "Compile the same one-line function at -O0 and at -O2. Count the instructions in each.",
  "cdis add.c -O0 && echo ---- && cdis add.c -O2",
  given={"add.c": "int add(int a, int b) { return a + b; }\n"},
  must=["DWORD PTR [rbp-4], edi", "----\n\"add\":\n\tlea\teax, [rdi+rsi]\n\tret"],
  note="At -O2 the arguments never touch memory: they arrive in edi and esi, and <code>lea</code> adds them straight into eax, the return register. Always read optimized code when you want to know what really runs, and -O0 code when you want to map lines to source. gcc 16 and later put symbol names in quotes (<code>&quot;add&quot;:</code>) in Intel syntax; it is the same label.")

E("cc", "Multiplying by constants",
  "Guess how gcc multiplies by 3, 9, 15, 1024 and 100 before you look. Which ones use <code>imul</code>?",
  "cdis mul.c",
  given={"mul.c": """
long m3(long x)    { return x * 3; }
long m9(long x)    { return x * 9; }
long m15(long x)   { return x * 15; }
long m1024(long x) { return x * 1024; }
long m100(long x)  { return x * 100; }
"""},
  must=["lea\trax, [rdi+rdi*2]", "lea\trax, [rdi+rdi*8]", "sal\trax, 4\n\tsub\trax, rdi", "sal\trax, 10", "imul\trax, rdi, 100"],
  note="Only ×100. ×3 and ×9 are one <code>lea</code>; ×15 is ×16 − x; ×1024 is a shift. On new CPUs <code>imul</code> takes 3 cycles, while <code>lea</code> and shifts take 1, so the compiler uses a short chain of those when one exists, and plain <code>imul</code> when the chain would be as slow.")

E("cc", "Dividing by constants",
  "Read how gcc does unsigned x / 10, signed x / 2, unsigned x % 8 and signed x % 8. Where is the <code>div</code>?",
  "cdis div.c",
  given={"div.c": """
unsigned udiv10(unsigned x) { return x / 10; }
int      sdiv2(int x)       { return x / 2; }
unsigned umod8(unsigned x)  { return x % 8; }
int      smod8(int x)       { return x % 8; }
"""},
  must=["mov\tedx, 3435973837\n\timul\trax, rdx\n\tshr\trax, 35", "shr\teax, 31\n\tadd\teax, edi\n\tsar\teax", "and\teax, 7"],
  note="There is no <code>div</code> at all. 3435973837 is 0xCCCCCCCD, about 2<sup>35</sup>/10 (stage 11 did the 64-bit version by hand). Signed /2 adds the sign bit first so −7/2 rounds toward zero (−3) instead of down (−4). Unsigned %8 is one AND, signed %8 needs a fix-up for negatives. Prefer unsigned types when you know the value is never negative.")

E("cc", "Branches become conditional moves",
  "Look at max, a less-than that returns 0 or 1, and abs. Find any jump.",
  "cdis max.c",
  given={"max.c": """
long max(long a, long b)  { return a > b ? a : b; }
int  less(long a, long b) { return a < b; }
int  iabs(int x)          { return x < 0 ? -x : x; }
"""},
  must=["cmovge\trax, rsi", "setl\tal", "neg\teax\n\tcmovs\teax, edi"],
  note="No jumps. <code>cmov</code> picks a value, <code>setl</code> turns a flag into 0 or 1 (after <code>xor eax, eax</code>, because setcc writes only one byte), and abs negates then keeps the original if the result came out negative. When you see <code>xor eax,eax / cmp / setcc</code>, think 'returns a bool'.")

E("cc", "Calls that become jumps",
  "Find the <code>call</code> instructions. Then notice what happened to the recursion in fact and to the helper sq.",
  "cdis tail.c",
  given={"tail.c": """
long g(long);
long f(long x)               { return g(x + 1); }
long fact(long n, long acc)  { return n <= 1 ? acc : fact(n - 1, acc * n); }
static int sq(int x)         { return x * x; }
int use(int y)               { return sq(y) + 1; }
"""},
  must=["add\trdi, 1\n\tjmp\t\"g\"", "\"use\":\n\timul\tedi, edi\n\tlea\teax, [rdi+1]"],
  note="There are none. f ends in <code>jmp g</code>: a tail call, since g's return is f's return. fact calling itself last became a loop (and was unrolled twice). sq was inlined into use and its own copy dropped, since it is static and nothing else uses it. This is why a stack trace from optimized code can skip frames.")

E("cc", "Constant folding: work done at compile time",
  "What does a call to <code>strlen(\"hello\")</code> cost? And a loop adding 0 to 999?",
  "cdis fold.c",
  given={"fold.c": """
#include <string.h>
size_t five(void) { return strlen("hello"); }
int spin(void) { int v = 0; for (int i = 0; i < 1000; i++) v += i; return v; }
"""},
  must=["\"five\":\n\tmov\teax, 5", "\"spin\":\n\tmov\teax, 499500"],
  note="Nothing at run time: both are constants. This is also why a hand-written benchmark loop can 'take zero time': the compiler worked out the answer and threw the loop away. Use the result, or the input, somewhere the compiler cannot see through.")

E("cc", "Struct fields and small copies",
  "Find the offset gcc uses for <code>p->y</code>, then see how a 16-byte memcpy is done.",
  "cdis st.c",
  given={"st.c": """
#include <string.h>
struct pt { int x, y; long tag; };
int gety(struct pt *p) { return p->y; }
void copy16(void *d, const void *s) { memcpy(d, s, 16); }
"""},
  must=["mov\teax, DWORD PTR [rdi+4]", "movdqu\txmm0, XMMWORD PTR [rsi]\n\tmovups\tXMMWORD PTR [rdi], xmm0"],
  note="y is at offset 4, after the 4-byte x. A known small memcpy is never a call: it becomes one 16-byte SSE load and store. In a disassembly, <code>[reg+4]</code>, <code>[reg+8]</code> on the same reg means 'struct'.")

E("cc", "The compiler recognizes your algorithm",
  "This loop counts set bits the clever way. Compile it for a CPU that has popcnt. Then compile the zeroing loop.",
  "cdis idiom.c -mpopcnt",
  given={"idiom.c": """
int bits(unsigned x) { int c = 0; while (x) { x &= x - 1; c++; } return c; }
void zero(char *p, int n) { for (int i = 0; i < n; i++) p[i] = 0; }
"""},
  must=["popcnt\teax, edi", "jmp\t\"memset\""],
  note="gcc spotted a population count and a memset and replaced both loops with the real thing. <code>-mpopcnt</code> (or <code>-march=native</code>) tells it the instruction exists; without it you get a slower fallback.")

# ---------------------------------------------------------------- ccx
E("ccx", "A loop at -O2",
  "Read the -O2 sum loop. Which register is the running total, and how does the loop know when to stop?",
  "cdis sum.c",
  given={"sum.c": """
int sum(const int *a, int n) {
    int s = 0;
    for (int i = 0; i < n; i++) s += a[i];
    return s;
}
"""},
  must=["lea\trdx, [rdi+rsi*4]", "add\teax, DWORD PTR [rdi]\n\tadd\trdi, 4\n\tcmp\trdi, rdx\n\tjne"],
  note="eax holds s. The index i is gone: gcc computes the end address once (rdx) and walks the pointer until it gets there. Turning 'index × 4 + base' into 'pointer += 4' is called strength reduction. The <code>test esi, esi / jle</code> at the top handles n ≤ 0.")

E("ccx", "The same loop, vectorized at -O3",
  "Compile with -O3 and find the vector part. How many ints does each trip through the main loop add?",
  "cdis sum.c -O3 | head -30",
  given={"sum.c": """
int sum(const int *a, int n) {
    int s = 0;
    for (int i = 0; i < n; i++) s += a[i];
    return s;
}
"""},
  must=["movdqu\txmm2, XMMWORD PTR [rax]\n\tadd\trax, 16\n\tpaddd\txmm0, xmm2", "psrldq\txmm1, 8", "psrldq\txmm1, 4"],
  note="Four per trip: one 16-byte load and one <code>paddd</code>. After the loop, the <code>psrldq</code>/<code>paddd</code> pairs add the four lanes together (the same reduction you wrote in stage 12), then a scalar tail handles the last 0–3 ints. Vector code always has this head, body, tail shape.")

E("ccx", "Wider vectors with -march",
  "Compile for x86-64-v3 (AVX2, about 2015 and later) and find the 256-bit registers.",
  "cdis sum.c -O3 -march=x86-64-v3 | grep -E 'ymm' | head -4",
  given={"sum.c": """
int sum(const int *a, int n) {
    int s = 0;
    for (int i = 0; i < n; i++) s += a[i];
    return s;
}
"""},
  must=["ymm"],
  note="Plain x86-64 means 2003-level features (SSE2), so distro packages only use 128-bit vectors unless code checks the CPU at run time. <code>-march=native</code> uses everything your CPU has, at the cost of not running on older machines.")

E("ccx", "Three faces of switch",
  "Compile three switch statements: one returns numbers, one returns strings, one calls functions. Find the table in each.",
  "cdis sw.c",
  given={"sw.c": """
int f(int x) {
    switch (x) {
    case 0: return 11; case 1: return 22; case 2: return 37;
    case 3: return 41; case 4: return 53; case 5: return 68;
    default: return -1;
    }
}
const char *name(int x) {
    switch (x) {
    case 0: return "zero"; case 1: return "one"; case 2: return "two";
    case 3: return "three"; case 4: return "four"; default: return "many";
    }
}
void a(void); void b(void); void c(void); void d(void); void e(void);
void act(int x) {
    switch (x) { case 0: a(); break; case 1: b(); break; case 2: c(); break;
                 case 3: d(); break; case 4: e(); break; }
}
"""},
  must=["cmp\tedi, 5\n\tja", "\"CSWTCH.1\"[0+rdi*4]", "\"CSWTCH.3\"[0+rdi*8]", "jmp\t[QWORD PTR .L11[0+rdi*8]]"],
  note="The first two became lookup tables of values (CSWTCH): no jumps at all. The third is a real jump table. All three start with one unsigned compare (<code>cmp edi, 5 / ja</code>): it catches both too-big and negative x, because a negative int read as unsigned is huge.")

E("ccx", "Calls through pointers",
  "Find how a function pointer and a struct holding one (the shape of a C++ virtual call) are called.",
  "cdis fp.c",
  given={"fp.c": """
int call(int (*fn)(int), int x) { return fn(x) * 2; }
struct ops { int (*run)(int); };
int via(struct ops *o) { return o->run(7); }
"""},
  must=["call\trax", "mov\trax, QWORD PTR [rdi]\n\tmov\tedi, 7\n\tjmp\trax"],
  note="An indirect call (<code>call rax</code>, <code>call [rax+16]</code>) means a function pointer, a callback, or a virtual method. In C++ the first word of an object points to its vtable, so you see a load, then a call through an offset into that table. <code>sub rsp, 8</code> in call keeps the stack aligned.")

E("ccx", "Returning a big struct",
  "A struct of three longs does not fit in registers. Where does the result go?",
  "cdis big.c",
  given={"big.c": """
struct big { long a, b, c; };
struct big mk(long v) { struct big r = { v, v + 1, v + 2 }; return r; }
"""},
  must=["mov\tQWORD PTR [rdi], rsi", "mov\trax, rdi", "QWORD PTR [rdi+16]"],
  note="The caller passes a hidden pointer to space for the result in rdi, so the real argument v moves to rsi. The function fills the space and returns the same pointer in rax. Structs of 16 bytes or less come back in rax:rdx instead.")

E("ccx", "Undefined behavior deletes code",
  "Signed overflow is undefined in C; unsigned overflow wraps. Compare what gcc makes of <code>x + 1 > x</code> for each. Then look at a null check placed after the use.",
  "cdis ub.c",
  given={"ub.c": """
int grows(int x)       { return x + 1 > x; }
int ugrows(unsigned x) { return x + 1 > x; }
int deref(int *p)      { int v = *p; if (!p) return -1; return v; }
"""},
  must=["\"grows\":\n\tmov\teax, 1\n\tret", "cmp\tedi, -1\n\tsetne\tal", "\"deref\":\n\tmov\teax, DWORD PTR [rdi]\n\tret"],
  note="For int, gcc may assume overflow never happens, so x + 1 > x is always true: return 1. For unsigned it really is false at the top, so it checks x != 0xffffffff. In deref, p was already used, so it 'cannot' be null and the check is deleted. Real security bugs (including one in the Linux kernel, 2009) came from exactly this. Read the assembly when C semantics surprise you.")

E("ccx", "volatile keeps the load in the loop",
  "A loop waits for a flag that another thread or a signal handler sets. Look at what <code>volatile</code> forces.",
  "cdis vol.c",
  given={"vol.c": """
volatile int flag;
void wait(void) { while (!flag) { } }
"""},
  must=["mov\teax, DWORD PTR \"flag\"[rip]\n\ttest\teax, eax\n\tje"],
  note="Without volatile, gcc may load flag once and spin forever on a register copy. volatile makes every access a real memory access, which is right for hardware registers. For threads, use C11 atomics instead (stage 19): volatile gives no ordering guarantees between cores.")

E("ccx", "Read a whole function cold",
  "Without looking at the C, read this disassembly and say what it computes. Then check with the C in the Solution.",
  "gcc -O2 -c mystery.c -o m.o && objdump -d -M intel --no-show-raw-insn m.o | tail -n +7",
  files={"mystery.c": """
unsigned mystery(const char *s) {
    unsigned h = 5381;
    while (*s) h = h * 33 + (unsigned char)*s++;
    return h;
}
"""},
  must=["mov    eax,0x1505", "shl    ecx,0x5\n  29:\tadd    eax,ecx"],
  note="0x1505 is 5381, and <code>ecx = eax &lt;&lt; 5</code>, then <code>eax += ecx</code>, is h × 33: this is the djb2 string hash. The <code>nop</code> lines are padding that lines the loop start up on a 32-byte boundary. The steps that work for any function: find the loop, find what each register holds (what goes in, what is returned in eax), and look up odd constants.")
