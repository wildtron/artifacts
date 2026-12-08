# Stage 21: performance. 22: ARM64. 23: RISC-V.

MCA = "llvm-mca -x86-asm-syntax=intel -mcpu=skylake -iterations=100"

# ---------------------------------------------------------------- perf
E("perf", "Latency against throughput",
  "Ask <code>llvm-mca</code> (a CPU pipeline simulator) how long four multiplies take when each needs the previous result, and when they are independent.",
  f"{MCA} chain.s | grep 'Total Cycles' && {MCA} indep.s | grep 'Total Cycles'",
  given={"chain.s": "imul rax, rax\nimul rax, rax\nimul rax, rax\nimul rax, rax\n",
         "indep.s": "imul rax, rax\nimul rbx, rbx\nimul rcx, rcx\nimul rdx, rdx\n"},
  must=["Total Cycles:      1203", "Total Cycles:      405"],
  note="Same 400 instructions, three times faster. <code>imul</code> has a latency of 3 cycles (time until its result is ready) but a throughput of 1 per cycle (a new one can start every cycle). A chain of dependent instructions runs at latency speed; independent work overlaps. Fast code keeps several independent chains going, for example by summing into two or four accumulators.")

E("perf", "What a divide costs",
  "Compare one 64-bit <code>div</code> with the multiply-and-shift that replaces a divide by 10.",
  f"{MCA} div.s | grep -E 'Total Cycles|RThroughput' && {MCA} magic.s | grep -E 'Total Cycles|RThroughput'",
  given={"div.s": "div rcx\n", "magic.s": "mov rax, rdi\nmul rcx\nshr rdx, 3\n"},
  must=["Total Cycles:      7603", "Total Cycles:      108"],
  note="About 76 cycles per divide (each one waits for the last, since it writes rax and rdx) against about 1. Newer CPUs (Intel Ice Lake, AMD Zen 2 and later) divide much faster, but still far slower than a multiply. Ask llvm-mca about other CPUs with <code>-mcpu=znver4</code> or <code>-mcpu=alderlake</code>.")

E("perf", "Cache misses: rows against columns",
  "Sum a 4 MB grid row by row, then column by column. Count level-1 data cache misses with cachegrind's cache simulator.",
  "gcc -O1 -static grid.c -o grid && r=$(count d1-misses ./grid) && c=$(count d1-misses ./grid col) && echo \"row by row:       $r misses\" && echo \"column by column: $c misses\" && echo \"column / row: $((c / r))x\"",
  given={"grid.c": """
#include <stdio.h>
#define N 1024
int g[N][N];                         /* 4 MB: far bigger than the L1 cache */
int main(int argc, char **argv) {
    for (int r = 0; r < N; r++) for (int c = 0; c < N; c++) g[r][c] = r ^ c;
    long s = 0;
    if (argc > 1)                    /* column by column */
        for (int c = 0; c < N; c++) for (int r = 0; r < N; r++) s += g[r][c];
    else                             /* row by row */
        for (int r = 0; r < N; r++) for (int c = 0; c < N; c++) s += g[r][c];
    printf("%ld\\n", s);
    return 0;
}
"""},
  must=["column / row: 8x"],
  note="Same answer, same instruction count, about 8 times the misses. Memory moves in 64-byte cache lines: row by row, one miss brings in 16 ints you are about to use. Column by column, every read is 4 KB from the last and needs its own line. On real hardware this can be several times slower. The fix is always the same: walk memory in the order it is laid out.")

E("perf", "Branch misprediction",
  "Sum the values ≥ 128 from random bytes, unsorted and then sorted. Built at -O0 so the <code>if</code> stays a real branch. Count mispredicted branches.",
  "gcc -O0 -static br.c -o br && u=$(count mispredicts ./br) && s=$(count mispredicts ./br sorted) && echo \"unsorted: $u mispredicted branches\" && echo \"sorted:   $s\" && echo \"unsorted / sorted: $((u / s))x\"",
  given={"br.c": """
#include <stdio.h>
#include <stdlib.h>
#define N 100000
int d[N];
int main(int argc, char **argv) {
    srand(1);
    for (int i = 0; i < N; i++) d[i] = rand() % 256;
    if (argc > 1) {                  /* counting sort: values are 0..255 */
        static int count[256];
        for (int i = 0; i < N; i++) count[d[i]]++;
        for (int v = 0, i = 0; v < 256; v++) while (count[v]--) d[i++] = v;
    }
    long s = 0;
    for (int k = 0; k < 10; k++)
        for (int i = 0; i < N; i++)
            if (d[i] >= 128) s += d[i];
    printf("%ld\\n", s);
    return 0;
}
"""},
  must=["unsorted / sorted: 64x"],
  note="The CPU guesses which way each branch goes and starts work down that path; a wrong guess throws away 15–20 cycles of work. Random data makes the guess right only half the time. Sorted data is easy: false, false, …, then true, true. (cachegrind simulates a simple predictor; real ones are smarter, but they cannot predict random data either.)")

E("perf", "Branch-free code does not care",
  "Build the same program at -O2 and count mispredictions for both orders again.",
  "gcc -O2 -static br.c -o br && u=$(count mispredicts ./br) && s=$(count mispredicts ./br sorted) && echo \"unsorted: $u\" && echo \"sorted:   $s\" && cdis br.c | grep -oE 'pcmpgtd|pand' | sort -u",
  given={"br.c": """
#include <stdio.h>
#include <stdlib.h>
#define N 100000
int d[N];
int main(int argc, char **argv) {
    srand(1);
    for (int i = 0; i < N; i++) d[i] = rand() % 256;
    if (argc > 1) {
        static int count[256];
        for (int i = 0; i < N; i++) count[d[i]]++;
        for (int v = 0, i = 0; v < 256; v++) while (count[v]--) d[i++] = v;
    }
    long s = 0;
    for (int k = 0; k < 10; k++)
        for (int i = 0; i < N; i++)
            if (d[i] >= 128) s += d[i];
    printf("%ld\\n", s);
    return 0;
}
"""},
  must=["pand\npcmpgtd"],
  note="Now the two counts are about the same. gcc went further than a <code>cmov</code>: it vectorized the loop. <code>pcmpgtd</code> compares four values with 127 at once and makes a mask of all-ones or all-zeros per lane, and <code>pand</code> keeps only the values that passed. No branch per element means nothing to mispredict; what is left is loop branches and start-up code. Writing <code>s += (d[i] >= 128) * d[i]</code> is a way to ask for this by hand.")

E("perf", "Count instructions: -O0 against -O2",
  "Count how many instructions the grid program runs at -O0 and at -O2.",
  "gcc -O0 -static grid.c -o g0 && gcc -O2 -static grid.c -o g2 && a=$(count instructions ./g0) && b=$(count instructions ./g2) && echo \"-O0: $a instructions\" && echo \"-O2: $b\" && echo \"-O0 / -O2: $((a / b))x\"",
  given={"grid.c": """
#include <stdio.h>
#define N 1024
int g[N][N];
int main(void) {
    for (int r = 0; r < N; r++) for (int c = 0; c < N; c++) g[r][c] = r ^ c;
    long s = 0;
    for (int r = 0; r < N; r++) for (int c = 0; c < N; c++) s += g[r][c];
    printf("%ld\\n", s);
    return 0;
}
"""},
  must=["-O0 / -O2: 6x"],
  note="Six times fewer instructions for the same work: no loads and stores of every variable, and the loops are vectorized. Instruction counts from cachegrind are exact and repeatable, unlike timings, so they are handy for comparing versions of code in tests.")

E("perf", "Vectors: one instruction, many numbers",
  "Count instructions for the same sum loop scalar, with SSE (-O3), and with AVX2 (-O3 -march=x86-64-v3).",
  "gcc -O2 -fno-tree-vectorize -static v.c -o s && gcc -O3 -static v.c -o sse && gcc -O3 -march=x86-64-v3 -static v.c -o avx && a=$(count instructions ./s) && b=$(count instructions ./sse) && c=$(count instructions ./avx) && echo \"scalar: $a\" && echo \"SSE:    $b  ($((a / b))x fewer)\" && echo \"AVX2:   $c  ($((a / c))x fewer)\"",
  given={"v.c": """
#include <stdio.h>
#define N 1000000
int a[N];
int main(void) {
    for (int i = 0; i < N; i++) a[i] = i & 7;
    int s = 0;
    for (int i = 0; i < N; i++) s += a[i];
    printf("%d\\n", s);
    return 0;
}
"""},
  must=["(3x fewer)", "(7x fewer)"],
  note="4 ints per instruction with SSE, 8 with AVX2: close to 4× and 8× fewer instructions once you allow for program start-up (the script also rounds down). Whether it runs that much faster depends on memory: once data does not fit in cache, the loop waits on RAM no matter how wide the adds are.")

# ---------------------------------------------------------------- arm
A64 = "aarch64-linux-gnu-"

E("arm", "Hello from ARM64",
  "Write hello world for ARM64 Linux. The syscall number goes in x8, arguments in x0–x5, and <code>svc #0</code> makes the call. Run it with qemu's user-mode emulator.",
  f"{A64}as hello.s -o hello.o && {A64}ld hello.o -o hello && qemu-aarch64 ./hello",
  files={"hello.s": """
.global _start
.text
_start:
    mov x0, #1              // fd 1
    adr x1, msg             // address of msg, relative to this instruction
    mov x2, #len
    mov x8, #64             // write is 64 on ARM64 (it is 1 on x86-64)
    svc #0
    mov x0, #0
    mov x8, #93             // exit
    svc #0
msg: .ascii "Hello from ARM64\\n"
.equ len, . - msg
"""},
  must="Hello from ARM64",
  note="This uses GNU assembler syntax (destination first, like Intel). ARM64 has 31 general registers (x0–x30, with w0–w30 as their 32-bit halves), a zero register (xzr) and fixed 4-byte instructions. The system call numbers come from a newer, shared table, so they differ from x86-64.")

E("arm", "Load, compute, store",
  "ARM is a load/store design: arithmetic only works on registers. Load two numbers from memory, multiply, store the result, then exit with it.",
  f"{A64}as mul.s -o mul.o && {A64}ld mul.o -o mul && qemu-aarch64 ./mul",
  files={"mul.s": """
.global _start
.data
a: .quad 6
b: .quad 7
r: .quad 0
.text
_start:
    adr x3, a
    ldr x0, [x3]            // load
    ldr x1, [x3, #8]        // load b (8 bytes after a)
    mul x2, x0, x1          // three operands: x2 = x0 * x1
    str x2, [x3, #16]       // store r
    ldr x0, [x3, #16]
    mov x8, #93
    svc #0
"""},
  code=42,
  note="x86 lets one instruction read memory and compute (<code>add rax, [rbx]</code>); ARM needs a separate <code>ldr</code>. In return, every instruction is simple and the same size, which makes decoding many at once cheap: one reason ARM chips are efficient.")

E("arm", "The same C, compiled for ARM64",
  "Compile max, a sum loop and a call through a pointer for ARM64 and compare with the x86-64 versions you read in stages 13–14.",
  "CC=aarch64-linux-gnu-gcc cdis m.c",
  given={"m.c": """
long max(long a, long b) { return a > b ? a : b; }
int sum(const int *a, int n) { int s = 0; for (int i = 0; i < n; i++) s += a[i]; return s; }
long callit(long (*f)(long), long x) { return f(x) + 1; }
"""},
  must=["csel\tx0, x1, x0, ge", "ldr\tw3, [x2], 4", "stp\tx29, x30, [sp, -16]!", "blr\tx2"],
  note="<code>csel</code> is ARM's cmov. <code>ldr w3, [x2], 4</code> loads and then adds 4 to the pointer in one instruction (post-index). There is no return address on the stack: <code>bl</code>/<code>blr</code> put it in x30 (the link register), so a function that calls others must save x30 itself, here with <code>stp</code> (store pair) next to the frame pointer x29.")

E("arm", "An ARM64 function called from C",
  "Write <code>long sum(const long *a, long n)</code> in ARM64 assembly and call it from C.",
  f"{A64}gcc -static main.c sum.s -o sum && qemu-aarch64 ./sum",
  given={"main.c": """
#include <stdio.h>
long sum(const long *a, long n);
int main(void) {
    long a[] = {5, -2, 10, 7, -20, 100};
    printf("%ld\\n", sum(a, 6));
    return 0;
}
"""},
  files={"sum.s": """
.global sum
sum:                        // x0 = pointer, x1 = count; result in x0
    mov x2, #0
1:  cbz x1, 2f              // compare-and-branch-if-zero: no flags needed
    ldr x3, [x0], #8        // load, then pointer += 8
    add x2, x2, x3
    sub x1, x1, #1
    b 1b                    // 1b = label 1, searching backwards
2:  mov x0, x2
    ret                     // return to the address in x30
"""},
  must="100",
  note="Arguments in x0–x7, result in x0. <code>cbz</code>/<code>cbnz</code> test a register directly. Numeric labels like <code>1:</code> can be reused; <code>1b</code> and <code>2f</code> mean the nearest one backward or forward.")

E("arm", "Recursion and the link register",
  "Write a recursive <code>fact</code> in ARM64. Since <code>bl</code> overwrites x30, save it before calling yourself.",
  f"{A64}gcc -static main.c fact.s -o fact && qemu-aarch64 ./fact",
  given={"main.c": """
#include <stdio.h>
long fact(long n);
int main(void) { printf("%ld\\n", fact(10)); return 0; }
"""},
  files={"fact.s": """
.global fact
fact:
    cmp x0, #1
    b.le 1f
    stp x29, x30, [sp, #-16]!   // push frame pointer and return address
    str x0, [sp, #-16]!         // keep n (sp must stay 16-byte aligned)
    sub x0, x0, #1
    bl fact                     // x0 = fact(n-1); x30 = return address
    ldr x1, [sp], #16
    mul x0, x0, x1
    ldp x29, x30, [sp], #16     // pop them back
    ret
1:  mov x0, #1
    ret
"""},
  must="3628800",
  note="The link register makes leaf functions (ones that call nothing) cheaper: no stack traffic at all for call and return. Non-leaf functions pay to save it. ARM64 also requires sp to stay 16-byte aligned at all times, not just at calls.")

E("arm", "Flags are optional on ARM",
  "Sum 1 to 100 counting down. Use <code>subs</code> (subtract and set flags) where plain <code>sub</code> would leave the flags alone.",
  f"{A64}gcc -static main.c tri.s -o tri && qemu-aarch64 ./tri",
  given={"main.c": """
#include <stdio.h>
long tri(long n);
int main(void) { printf("%ld\\n", tri(100)); return 0; }
"""},
  files={"tri.s": """
.global tri
tri:
    mov x1, #0
1:  add x1, x1, x0
    subs x0, x0, #1         // the s means: update the flags
    b.ne 1b                 // branch while not zero
    mov x0, x1
    ret
"""},
  must="5050",
  note="On x86 almost every arithmetic instruction changes the flags; on ARM only the ones ending in s do (<code>adds</code>, <code>subs</code>, <code>ands</code>) plus <code>cmp</code> and <code>tst</code>. That lets the CPU and compiler move other work between a compare and its branch freely.")

# ---------------------------------------------------------------- rv
RV = "riscv64-linux-gnu-"

E("rv", "Hello from RISC-V",
  "Write hello world for 64-bit RISC-V Linux: number in a7, arguments in a0–a5, then <code>ecall</code>.",
  f"{RV}as hello.s -o hello.o && {RV}ld hello.o -o hello && qemu-riscv64 ./hello",
  files={"hello.s": """
.global _start
.text
_start:
    li a0, 1                # li = load immediate (a pseudo-instruction)
    la a1, msg              # la = load address
    li a2, 17
    li a7, 64               # write: the same number as ARM64
    ecall
    li a0, 0
    li a7, 93               # exit
    ecall
msg: .ascii "Hello from RISC-V\\n"
"""},
  must="Hello from RISC-V",
  note="RISC-V is an open instruction set: anyone can build a chip without a licence. Its base integer set has fewer than 50 instructions. Registers are x0–x31, with ABI names (a0–a7 for arguments, s0–s11 saved, t0–t6 temporary); x0 always reads as zero.")

E("rv", "No flags at all",
  "RISC-V has no flags register: branches compare two registers directly. Write <code>max</code> with <code>bge</code> and call it from C.",
  f"{RV}gcc -static main.c max.s -o max && qemu-riscv64 ./max",
  given={"main.c": """
#include <stdio.h>
long max(long a, long b);
int main(void) { printf("%ld %ld\\n", max(3, 9), max(-4, -8)); return 0; }
"""},
  files={"max.s": """
.global max
max:                        # a0, a1 in; result in a0
    bge a0, a1, 1f          # if a0 >= a1 (signed), keep a0
    mv a0, a1
1:  ret
"""},
  must="9 -4",
  note="To get a 0/1 result without branching there is <code>slt</code> (set if less than). No flags means no hidden state between instructions, which makes fast out-of-order chips simpler to build.")

E("rv", "The same C, compiled for RISC-V",
  "Compile the same three functions for RISC-V and compare with x86-64 and ARM64.",
  "CC=riscv64-linux-gnu-gcc cdis m.c",
  given={"m.c": """
long max(long a, long b) { return a > b ? a : b; }
int sum(const int *a, int n) { int s = 0; for (int i = 0; i < n; i++) s += a[i]; return s; }
long callit(long (*f)(long), long x) { return f(x) + 1; }
"""},
  must=["bge\ta1,a0,.L2", "lw\ta4,0(a5)", "sd\tra,8(sp)", "jalr\ta5"],
  note="The base RISC-V set has no conditional move, so max uses a branch (the Zicond extension adds one). There is no post-increment load, so the pointer gets its own <code>addi</code>. Like ARM, the return address lives in a register (ra), saved with <code>sd</code> only by functions that call others.")

E("rv", "Recursive Fibonacci in RISC-V",
  "Write the slow recursive fib in RISC-V assembly. Save ra and the values you need across calls in s registers.",
  f"{RV}gcc -static main.c fib.s -o fib && qemu-riscv64 ./fib",
  given={"main.c": """
#include <stdio.h>
long fib(long n);
int main(void) { printf("%ld\\n", fib(20)); return 0; }
"""},
  files={"fib.s": """
.global fib
fib:
    li t0, 2
    blt a0, t0, 1f          # fib(0)=0, fib(1)=1
    addi sp, sp, -32
    sd ra, 24(sp)
    sd s0, 16(sp)           # s registers are callee-saved
    sd s1, 8(sp)
    mv s0, a0
    addi a0, s0, -1
    call fib                # call = jal ra, fib
    mv s1, a0
    addi a0, s0, -2
    call fib
    add a0, a0, s1
    ld ra, 24(sp)
    ld s0, 16(sp)
    ld s1, 8(sp)
    addi sp, sp, 32
1:  ret                     # ret = jalr x0, 0(ra)
"""},
  must="6765",
  note="Same shape as the x86-64 version in stage 8: save what you need, call, restore. Only the names change. Once you know one instruction set well, a new one is a week of reading, not a new skill.")

E("rv", "Compressed instructions",
  "Assemble the same three instructions with and without the C (compressed) extension and compare their sizes.",
  f"{RV}as -march=rv64g code.s -o g.o && {RV}as -march=rv64gc code.s -o gc.o && {RV}objdump -d g.o | tail -3 && echo ---- && {RV}objdump -d gc.o | tail -3",
  given={"code.s": "addi a0, a0, 1\nmv a1, a0\nret\n"},
  must=["00150513", "00050593", "00008067", "----", "0505", "85aa", "8082"],
  note="Without C every instruction is 4 bytes. With it, common ones shrink to 2 bytes, which makes code about 25% smaller. Linux distributions target rv64gc, so real RISC-V binaries mix both sizes.")
