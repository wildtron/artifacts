# Stage 8: stack and functions. 9: mixing with C. 10: gdb. 11: bit tricks. 12: floats and SIMD.

# ---------------------------------------------------------------- stack
E("stack", "push and pop move rsp by 8",
  "Save rsp, push two values, and print how far rsp moved. Then pop them back in reverse order.",
  "asm push.asm",
  files={"push.asm": """
section .text
global _start
_start:
    mov rbx, rsp
    push 111
    push 222
    mov rdi, rbx
    sub rdi, rsp            ; the stack grows DOWN, so start - now
    call print_u64
    call print_nl
    pop rdi                 ; last in, first out: 222
    call print_u64
    call print_nl
    pop rdi                 ; 111
    call print_u64
    call print_nl
    xor edi, edi
    call sys_exit
%include "print.inc"
"""},
  must="16\n222\n111",
  note="<code>push x</code> is <code>sub rsp, 8</code> then <code>mov [rsp], x</code>. <code>pop</code> is the reverse. <code>call</code> pushes the return address and <code>ret</code> pops it into rip.")

E("stack", "Your first function",
  "Write <code>square</code>: it takes a number in rdi and returns its square in rax. Call it with 12.",
  "asm square.asm",
  files={"square.asm": """
section .text
global _start
_start:
    mov edi, 12
    call square
    mov rdi, rax
    call print_u64
    call print_nl
    xor edi, edi
    call sys_exit

square:                     ; rax = rdi * rdi
    mov rax, rdi
    imul rax, rdi
    ret
%include "print.inc"
"""},
  must="144",
  note="The System V ABI (used by Linux, macOS and the BSDs) says: integer arguments in rdi, rsi, rdx, rcx, r8, r9; the result in rax. Windows uses a different set (rcx, rdx, r8, r9).")

E("stack", "Recursion: factorial",
  "Write a recursive <code>fact(n)</code> and print fact(10). Each call must keep its own n on the stack.",
  "asm fact.asm",
  files={"fact.asm": """
section .text
global _start
_start:
    mov edi, 10
    call fact
    mov rdi, rax
    call print_u64
    call print_nl
    xor edi, edi
    call sys_exit

fact:                       ; rax = n!
    cmp rdi, 1
    jbe .base
    push rdi                ; keep n: the recursive call will overwrite rdi
    dec rdi
    call fact               ; rax = (n-1)!
    pop rdi
    imul rax, rdi
    ret
.base:
    mov eax, 1
    ret
%include "print.inc"
"""},
  must="3628800",
  note="Every call pushes a return address plus the saved n: 16 bytes per level. A stack is 8 MB by default, so very deep recursion runs out and crashes with a segfault (a stack overflow).")

E("stack", "Two recursive calls: Fibonacci",
  "Write the slow recursive <code>fib(n)</code> and print fib(25). Save what you need across both calls in callee-saved registers.",
  "asm fib.asm",
  files={"fib.asm": """
section .text
global _start
_start:
    mov edi, 25
    call fib
    mov rdi, rax
    call print_u64
    call print_nl
    xor edi, edi
    call sys_exit

fib:                        ; rax = fib(rdi)
    cmp rdi, 2
    jb .small               ; fib(0)=0, fib(1)=1
    push rbx                ; callee-saved: we must give them back unchanged
    push r12
    sub rsp, 8              ; keep rsp 16-byte aligned at the next call
    mov rbx, rdi
    lea rdi, [rbx - 1]
    call fib
    mov r12, rax            ; fib(n-1)
    lea rdi, [rbx - 2]
    call fib
    add rax, r12
    add rsp, 8
    pop r12
    pop rbx
    ret
.small:
    mov rax, rdi
    ret
%include "print.inc"
"""},
  must="75025",
  note="Callee-saved registers (rbx, rbp, r12–r15) must look the same when a function returns, so a function that uses them saves them first. Everything else (rax, rcx, rdx, rsi, rdi, r8–r11) may be changed by any call: save those yourself if you need them after a call.")

E("stack", "The bug: a function that forgets to save rbx",
  "This program should print 0 1 2, but <code>helper</code> changes rbx without saving it. Fix <code>helper</code>, not the loop.",
  "asm saved.asm",
  given={"buggy.asm": """
section .text
global _start
_start:
    xor ebx, ebx            ; loop counter in rbx: callee-saved, should be safe
.loop:
    mov edi, ebx
    call helper
    inc ebx
    cmp ebx, 3
    jb .loop
    call print_nl
    xor edi, edi
    call sys_exit

helper:                     ; prints rdi and a space
    mov rbx, rdi            ; BUG: rbx belongs to the caller
    call print_u64
    mov edi, ' '
    call print_char
    mov rbx, 99
    ret
%include "print.inc"
"""},
  files={"saved.asm": """
section .text
global _start
_start:
    xor ebx, ebx
.loop:
    mov edi, ebx
    call helper
    inc ebx
    cmp ebx, 3
    jb .loop
    call print_nl
    xor edi, edi
    call sys_exit

helper:
    push rbx                ; save the caller's rbx
    mov rbx, rdi
    call print_u64
    mov edi, ' '
    call print_char
    mov rbx, 99
    pop rbx                 ; and give it back
    ret
%include "print.inc"
"""},
  must="0 1 2 ",
  note="The buggy version prints <code>0 </code> and stops: rbx comes back as 99, which is already past 3. Bugs like this are silent until some caller happens to rely on the register.")

E("stack", "Local variables live below rsp",
  "Reserve 40 bytes on the stack for a local array of five qwords, fill it with squares 1, 4, 9, 16, 25, then sum it.",
  "asm locals.asm",
  files={"locals.asm": """
section .text
global _start
_start:
    call sumsq
    mov rdi, rax
    call print_u64
    call print_nl
    xor edi, edi
    call sys_exit

sumsq:
    push rbp
    mov rbp, rsp            ; rbp marks this frame; locals are at negative offsets
    sub rsp, 48             ; 40 for the array, rounded to keep 16-byte alignment
    xor ecx, ecx
.fill:
    lea rax, [rcx + 1]
    imul rax, rax
    mov [rbp - 40 + rcx*8], rax
    inc ecx
    cmp ecx, 5
    jb .fill
    xor eax, eax
    xor ecx, ecx
.sum:
    add rax, [rbp - 40 + rcx*8]
    inc ecx
    cmp ecx, 5
    jb .sum
    mov rsp, rbp            ; free the locals
    pop rbp
    ret
%include "print.inc"
"""},
  must="55",
  note="This <code>push rbp / mov rbp, rsp / … / mov rsp, rbp / pop rbp</code> shape is the classic stack frame. Optimizing compilers usually skip rbp and address locals from rsp instead (<code>-fomit-frame-pointer</code>).")

E("stack", "More than six arguments",
  "Write <code>sum8</code>, which adds eight arguments. The first six come in registers; the 7th and 8th come on the stack.",
  "asm args.asm",
  files={"args.asm": """
section .text
global _start
_start:
    push 8                  ; 8th argument, pushed first (right to left)
    push 7                  ; 7th
    mov edi, 1
    mov esi, 2
    mov edx, 3
    mov ecx, 4
    mov r8d, 5
    mov r9d, 6
    call sum8
    add rsp, 16             ; the caller removes its stack arguments
    mov rdi, rax
    call print_u64
    call print_nl
    xor edi, edi
    call sys_exit

sum8:
    lea rax, [rdi + rsi]
    add rax, rdx
    add rax, rcx
    add rax, r8
    add rax, r9
    add rax, [rsp + 8]      ; [rsp] is the return address, then arg 7
    add rax, [rsp + 16]     ; arg 8
    ret
%include "print.inc"
"""},
  must="36",
  note="On entry, <code>[rsp]</code> is always the return address. Stack arguments sit just above it.")

# ---------------------------------------------------------------- libc
E("libc", "Call printf from assembly",
  "Link with the C library and call <code>printf(\"%d squared is %d\\n\", 9, 81)</code> from a <code>main</code> written in assembly.",
  "asmc printf.asm",
  files={"printf.asm": """
extern printf
section .rodata
fmt:    db "%d squared is %d", 10, 0

section .text
global main
main:                       ; the C runtime calls main, so we can return
    sub rsp, 8              ; on entry rsp is 8 off a 16-byte boundary; fix it
    mov rdi, fmt
    mov esi, 9
    mov edx, 81
    xor eax, eax            ; al = how many vector registers hold arguments: none
    call printf
    add rsp, 8
    xor eax, eax            ; return 0
    ret
"""},
  must="9 squared is 81",
  note="Two rules bite here. First, rsp must be a multiple of 16 at every <code>call</code>; main is entered with 8 bytes pushed (the return address), so we subtract 8 more. Second, for functions like printf that take any number of arguments, al says how many float arguments are in xmm registers.")

E("libc", "Call assembly from C",
  "Write <code>long add3(long a, long b, long c)</code> in assembly and call it from C.",
  "nasm -f elf64 add3.asm -o add3.o && gcc -no-pie main.c add3.o -o add3 && ./add3",
  given={"main.c": """
#include <stdio.h>
long add3(long a, long b, long c);
int main(void) {
    printf("%ld\\n", add3(100, 20, 3));
    return 0;
}
"""},
  files={"add3.asm": """
section .text
global add3
add3:
    lea rax, [rdi + rsi]
    add rax, rdx
    ret
"""},
  must="123",
  note="C does not care what language a function was written in, only that it follows the calling convention. This is how hand-tuned assembly ends up inside big C and Rust projects.")

E("libc", "Pass an array to assembly",
  "From C, pass an array and its length to an assembly function that returns the sum.",
  "nasm -f elf64 sum.asm -o sum.o && gcc -no-pie main.c sum.o -o sum && ./sum",
  given={"main.c": """
#include <stdio.h>
long sum(const int *a, long n);
int main(void) {
    int a[] = {5, -2, 10, 7, -20, 100};
    printf("%ld\\n", sum(a, 6));
    return 0;
}
"""},
  files={"sum.asm": """
section .text
global sum
sum:                        ; rdi = pointer to int (4 bytes each), rsi = count
    xor eax, eax
    xor ecx, ecx
.loop:
    cmp rcx, rsi
    jae .done
    movsxd rdx, dword [rdi + rcx*4]   ; int is signed and 32-bit: sign-extend
    add rax, rdx
    inc rcx
    jmp .loop
.done:
    ret
"""},
  must="100",
  note="A C array argument is just a pointer. Use the right size (<code>dword</code>, scale 4) and the right extension (<code>movsxd</code> for signed int): if you used movzx-style 32-bit loads, the negative numbers would add as about 4 billion.")

E("libc", "Floats go in xmm registers",
  "Call <code>printf(\"%.2f\\n\", 3.14159)</code> from assembly. The double goes in xmm0 and al must be 1.",
  "asmc pi.asm",
  files={"pi.asm": """
default rel
extern printf
section .rodata
fmt:    db "%.2f", 10, 0
pi:     dq 3.14159                  ; NASM writes the IEEE 754 bits for you

section .text
global main
main:
    sub rsp, 8
    mov rdi, fmt
    movsd xmm0, [pi]                ; first float argument
    mov eax, 1                      ; one vector register used
    call printf
    add rsp, 8
    xor eax, eax
    ret
"""},
  must="3.14",
  note="Float and double arguments go in xmm0–xmm7, separate from the integer registers, and are returned in xmm0.")

E("libc", "Sort with qsort and a comparator in assembly",
  "Call the C library's <code>qsort</code> on an array of ints, passing a compare function written in assembly. Print the result.",
  "asmc qsort.asm",
  files={"qsort.asm": """
extern qsort, printf
section .data
nums:   dd 42, 7, 19, -3, 0, 88, 7
N:      equ ($ - nums) / 4
fmt:    db "%d ", 0
nl:     db 10, 0

section .text
global main
main:
    push rbx
    mov rdi, nums
    mov esi, N
    mov edx, 4              ; size of each element
    mov rcx, cmp_int        ; pointer to our function
    call qsort
    xor ebx, ebx
.print:
    mov rdi, fmt
    mov esi, [nums + rbx*4]
    xor eax, eax
    call printf
    inc ebx
    cmp ebx, N
    jb .print
    mov rdi, nl
    xor eax, eax
    call printf
    pop rbx
    xor eax, eax
    ret

cmp_int:                    ; int cmp(const int *a, const int *b): <0, 0 or >0
    mov eax, [rdi]
    mov edx, [rsi]
    cmp eax, edx
    setg al                 ; al = 1 if a > b
    setl dl                 ; dl = 1 if a < b
    sub al, dl              ; 1, 0 or -1
    movsx eax, al
    ret
"""},
  must="-3 0 7 7 19 42 88 ",
  note="The <code>setg/setl</code> trick avoids the classic bug of returning <code>a - b</code>, which overflows for big numbers. Note <code>push rbx</code> in main does two jobs: it saves rbx and fixes the stack alignment.")

E("libc", "Misaligned stack: the crash everyone hits",
  "This version forgets <code>sub rsp, 8</code> before calling printf with a double. Run it and see what happens.",
  "asmc crash.asm",
  given={"crash.asm": """
default rel
extern printf
section .rodata
fmt:    db "%f", 10, 0
x:      dq 2.5

section .text
global main
main:
    mov rdi, fmt            ; no sub rsp, 8: rsp is 8 off a 16-byte boundary
    movsd xmm0, [x]
    mov eax, 1
    call printf
    xor eax, eax
    ret
"""},
  must="Segmentation fault", code=139,
  note="With float arguments, glibc's printf saves xmm registers with <code>movaps</code>, which needs a 16-byte aligned address and faults otherwise. Integer-only calls often seem fine with a misaligned stack, which is why the bug hides until a float shows up.")

E("libc", "What a C function looks like inside",
  "Compile a small C function to assembly with <code>cdis</code> (the toolbox's Compiler Explorer) at -O0 and read it next to the source.",
  "cdis add.c -O0",
  given={"add.c": """
int add(int a, int b) {
    int s = a + b;
    return s;
}
"""},
  must=["push\trbp", "mov\tDWORD PTR [rbp-20], edi", "pop\trbp"],
  note="At -O0, gcc stores every argument and variable on the stack and loads it back, so the debugger can always find them. That is slow but easy to map to the source. At -O2 this whole function becomes <code>lea eax, [rdi+rsi]</code> and <code>ret</code> (stage 13).")

# ---------------------------------------------------------------- gdb
GDB_SRC = """
default rel
section .data
msg:    db "gdb!", 10
nums:   dq 10, 20, 30
count:  dq 0

section .text
global _start
_start:
    mov rsi, msg
    xor ecx, ecx
.loop:
    mov rax, [nums + rcx*8]
    add [count], rax
    inc ecx
    cmp ecx, 3
    jb .loop
done:
    mov eax, 60
    xor edi, edi
    syscall
"""
BUILD = "nasm -f elf64 -g -F dwarf t.asm -o t.o && ld -o t t.o && "

E("gdb", "Step one instruction at a time",
  "Break at <code>_start</code>, then step four instructions with <code>stepi</code>, printing each next instruction with <code>x/i $pc</code>.",
  BUILD + "gdb -q -batch -ex 'break _start' -ex run -ex 'x/i $pc' -ex stepi -ex 'x/i $pc' -ex stepi -ex 'x/i $pc' -ex stepi -ex 'x/i $pc' ./t 2>&1 | grep '=>'",
  given={"t.asm": GDB_SRC},
  must=["movabs rsi,0x402000", "xor    ecx,ecx", "mov    rax,QWORD PTR [rcx*8+0x402005]", "add    QWORD PTR [rip+0x1002],rax"],
  note="<code>stepi</code> (<code>si</code>) runs one instruction; <code>nexti</code> (<code>ni</code>) does the same but runs a whole <code>call</code> as one step. <code>mov rsi, msg</code> became a 10-byte <code>movabs</code>: NASM cannot know where the linker will put <code>msg</code>, so it leaves room for a full 64-bit address. <code>mov esi, msg</code> (5 bytes) or <code>lea rsi, [rel msg]</code> (7 bytes, and works in PIE code) are shorter. <code>default rel</code> at the top makes <code>add [count], rax</code> address <code>count</code> relative to rip; NASM 3 warns when a file uses a plain label without saying <code>default rel</code> or <code>default abs</code>. gdb uses AT&amp;T syntax by default; <code>set disassembly-flavor intel</code> in <code>~/.gdbinit</code> switches it (the toolbox does this for you).")

E("gdb", "Look at memory",
  "Print <code>msg</code> as a string, as hex bytes, and the <code>nums</code> array as three 64-bit numbers.",
  BUILD + "gdb -q -batch -ex 'x/s &msg' -ex 'x/5xb &msg' -ex 'x/3dg &nums' ./t 2>&1",
  given={"t.asm": GDB_SRC},
  must=['"gdb!\\n\\n"', "0x67\t0x64\t0x62\t0x21\t0x0a", "10\t20", "30"],
  note="Why two newlines? <code>x/s</code> reads until a zero byte, and <code>msg</code> has none, so it ran on into <code>nums</code>, whose first byte is 10: another newline. That is exactly how C string bugs leak memory. <code>x/NFU addr</code>: N units, F format (x hex, d decimal, s string, i instruction), U unit size (b 1, h 2, w 4, g 8 bytes). It works without running the program, reading straight from the file.")

E("gdb", "Watch a variable change",
  "Set a watchpoint on <code>count</code> and let the program run. gdb stops every time it changes.",
  BUILD + "gdb -q -batch -ex 'break _start' -ex run -ex 'watch (long)count' -ex continue -ex continue -ex continue ./t 2>&1 | grep -A1 'Old value'",
  given={"t.asm": GDB_SRC},
  must=["Old value = 0\nNew value = 10", "Old value = 10\nNew value = 30", "Old value = 30\nNew value = 60"],
  note="Watchpoints use the CPU's debug registers, so they cost nothing until the memory is written. They are the fastest way to answer 'who changed this?'.")

E("gdb", "Print registers at a breakpoint",
  "Stop at the label <code>done</code> and print rax, rcx, and count.",
  BUILD + "gdb -q -batch -ex 'break done' -ex run -ex 'p $rax' -ex 'p $rcx' -ex 'p (long)count' ./t 2>&1 | grep '^\\$'",
  given={"t.asm": GDB_SRC},
  must=["$1 = 30", "$2 = 3", "$3 = 60"],
  note="Without debug info about types, gdb does not know what <code>count</code> is, so you cast it: <code>(long)count</code>. <code>info registers</code> prints them all.")

E("gdb", "Find the return value of a C function",
  "Break in <code>fact</code>, then use <code>finish</code> to run until it returns and show the value.",
  "gcc -g -O0 fact.c -o fact && gdb -q -batch -ex 'break fact if n == 5' -ex run -ex finish ./fact 2>&1 | grep -E 'Run till|Value returned'",
  given={"fact.c": """
#include <stdio.h>
long fact(long n) { return n <= 1 ? 1 : n * fact(n - 1); }
int main(void) { printf("%ld\\n", fact(8)); return 0; }
"""},
  must=["Value returned is $1 = 120"],
  note="A conditional breakpoint (<code>if n == 5</code>) skips the calls you do not care about. <code>finish</code> runs until the current function returns, then shows rax as the function's return type.")

E("gdb", "See the bytes of each instruction",
  "Disassemble <code>_start</code> with raw bytes shown (<code>/r</code>).",
  BUILD + "gdb -q -batch -ex 'disassemble /r _start' ./t 2>&1 | head -4",
  given={"t.asm": GDB_SRC},
  must=["be 00 20 40 00", "31 c9"],
  note="Handy for checking instruction sizes, finding bytes to patch, and seeing that the same mnemonic can have many encodings.")

# ---------------------------------------------------------------- bitops
E("bitops", "Set, clear, flip and test a bit",
  "Start with 0b1010. Set bit 0, clear bit 3, flip bit 2, then test bit 1. Print the value after each step in hex.",
  "asm bits.asm",
  files={"bits.asm": """
section .text
global _start
_start:
    mov ebx, 0b1010
    or ebx, 1 << 0          ; set:   x | (1<<n)
    mov edi, ebx
    call print_hex
    call print_nl
    and ebx, ~(1 << 3)      ; clear: x & ~(1<<n)
    mov edi, ebx
    call print_hex
    call print_nl
    xor ebx, 1 << 2         ; flip:  x ^ (1<<n)
    mov edi, ebx
    call print_hex
    call print_nl
    bt ebx, 1               ; test: copies bit 1 into CF
    setc dil
    movzx edi, dil
    call print_u64
    call print_nl
    xor edi, edi
    call sys_exit
%include "print.inc"
"""},
  must="0xb\n0x3\n0x7\n1",
  note="These four patterns run every flag field, permission mask and hardware register. <code>bt</code>, <code>bts</code>, <code>btr</code> and <code>btc</code> do test, set, clear and flip in one instruction.")

E("bitops", "Count bits and find the lowest and highest",
  "For 0b1011000 (88): count the 1 bits with <code>popcnt</code>, find the lowest set bit with <code>tzcnt</code>, and the highest with <code>lzcnt</code>.",
  "asm count.asm",
  files={"count.asm": """
section .text
global _start
_start:
    mov ebx, 88
    popcnt rdi, rbx         ; number of 1 bits
    call print_u64
    call print_nl
    tzcnt rdi, rbx          ; trailing zeros = index of the lowest 1
    call print_u64
    call print_nl
    lzcnt rdi, rbx          ; leading zeros in 64 bits
    mov eax, 63
    sub rax, rdi            ; index of the highest 1
    mov rdi, rax
    call print_u64
    call print_nl
    xor edi, edi
    call sys_exit
%include "print.inc"
"""},
  must="3\n3\n6",
  note="These need a CPU from about 2013 on (the BMI1 and ABM extensions). Older code uses <code>bsf</code> and <code>bsr</code>, which do nearly the same but are undefined for 0. C compilers reach them through <code>__builtin_popcount</code>, <code>__builtin_ctz</code> and <code>__builtin_clz</code>.")

E("bitops", "Rotate and byte-swap",
  "Rotate 0x12345678 left by 8 bits, then reverse its byte order with <code>bswap</code>.",
  "asm rot.asm",
  files={"rot.asm": """
section .text
global _start
_start:
    mov ebx, 0x12345678
    rol ebx, 8              ; bits that fall off the left come back on the right
    mov edi, ebx
    call print_hex
    call print_nl
    mov ebx, 0x12345678
    bswap ebx               ; little-endian <-> big-endian
    mov edi, ebx
    call print_hex
    call print_nl
    xor edi, edi
    call sys_exit
%include "print.inc"
"""},
  must="0x34567812\n0x78563412",
  note="Rotates show up in hashes and ciphers. <code>bswap</code> is how <code>ntohl</code> and friends convert network byte order.")

E("bitops", "A 64 × 64 multiply makes 128 bits",
  "Multiply 2<sup>64</sup> − 1 by 3 with the one-operand <code>mul</code>. Print the high half (rdx) and low half (rax).",
  "asm mul128.asm",
  files={"mul128.asm": """
section .text
global _start
_start:
    mov rax, -1             ; 0xffffffffffffffff
    mov ecx, 3
    mul rcx                 ; rdx:rax = rax * rcx
    mov rbx, rax
    mov rdi, rdx
    call print_hex
    call print_nl
    mov rdi, rbx
    call print_hex
    call print_nl
    xor edi, edi
    call sys_exit
%include "print.inc"
"""},
  must="0x2\n0xfffffffffffffffd",
  note="Big-number libraries (and crypto) are built on this. In C you reach it with <code>unsigned __int128</code>.")

E("bitops", "Signed division rounds toward zero",
  "Divide -7 by 2 with <code>idiv</code>. Use <code>cqo</code> to sign-extend rax into rdx first.",
  "asm idiv.asm",
  files={"idiv.asm": """
section .text
global _start
_start:
    mov rax, -7
    cqo                     ; rdx = all 1s, because rax is negative
    mov ecx, 2
    idiv rcx                ; rax = -3, rdx = -1
    mov rbx, rdx
    mov rdi, rax
    call print_i64
    mov edi, ' '
    call print_char
    mov rdi, rbx
    call print_i64
    call print_nl
    mov rdi, -7
    sar rdi, 1              ; an arithmetic shift rounds DOWN instead
    call print_i64
    call print_nl
    xor edi, edi
    call sys_exit
%include "print.inc"
"""},
  must="-3 -1\n-4",
  note="That is why a compiler cannot turn <code>x / 2</code> into a single <code>sar</code> when x is signed: it has to add 1 to negative numbers first. You will see that fix-up in stage 13.")

E("bitops", "Divide by 10 without dividing",
  "Compute x / 10 for several x by multiplying by the 'magic' number 0xCCCCCCCCCCCCCCCD and shifting the high half right by 3. Check it against <code>div</code>.",
  "asm magic.asm",
  files={"magic.asm": """
section .data
xs:     dq 0, 9, 10, 99, 12345, 18446744073709551615

section .text
global _start
_start:
    xor ebx, ebx
.loop:
    mov rax, [xs + rbx*8]
    mov rcx, 0xCCCCCCCCCCCCCCCD     ; about 2^67 / 10
    mul rcx                         ; rdx = high 64 bits of x * magic
    shr rdx, 3                      ; total shift of 67
    mov rdi, rdx
    call print_u64
    mov edi, ' '
    call print_char
    inc ebx
    cmp ebx, 6
    jb .loop
    call print_nl
    xor edi, edi
    call sys_exit
%include "print.inc"
"""},
  must="0 0 1 9 1234 1844674407370955161 ",
  note="A multiply takes about 3 cycles and a divide takes tens. Every compiler does this for constant divisors, which is why disassembly is full of odd constants like 0xCCCCCCCD. Stage 13 shows gcc making exactly this.")

E("bitops", "Is it a power of two?",
  "Print 1 for each number that is a power of two, 0 otherwise, using <code>x &amp; (x - 1)</code>.",
  "asm pow2.asm",
  files={"pow2.asm": """
section .data
xs:     dq 1, 2, 3, 64, 96, 1024

section .text
global _start
_start:
    xor ebx, ebx
.loop:
    mov rax, [xs + rbx*8]
    lea rcx, [rax - 1]
    xor edi, edi
    test rax, rcx           ; x & (x-1) clears the lowest 1 bit
    setz dil                ; zero left over means there was only one
    call print_u64
    inc ebx
    cmp ebx, 6
    jb .loop
    call print_nl
    xor edi, edi
    call sys_exit
%include "print.inc"
"""},
  must="110101",
  note="<code>x &amp; (x-1)</code> drops the lowest set bit; <code>x &amp; -x</code> keeps only the lowest set bit. Both turn up everywhere in allocators and bitsets.")

# ---------------------------------------------------------------- fp
E("fp", "Scalar double math with SSE",
  "Compute (3.5 + 1.25) × 2 with <code>addsd</code> and <code>mulsd</code> and print it with printf.",
  "asmc dmath.asm",
  files={"dmath.asm": """
default rel
extern printf
section .rodata
fmt:    db "%g", 10, 0
a:      dq 3.5
b:      dq 1.25
two:    dq 2.0

section .text
global main
main:
    sub rsp, 8
    movsd xmm0, [a]
    addsd xmm0, [b]         ; sd = scalar double: one 64-bit float
    mulsd xmm0, [two]
    mov rdi, fmt
    mov eax, 1
    call printf
    add rsp, 8
    xor eax, eax
    ret
"""},
  must="9.5",
  note="On x86-64 all float math normally uses the SSE registers xmm0–xmm15. The old x87 stack (<code>fld</code>, <code>fadd</code>) still exists, and you will meet it in 32-bit code and for <code>long double</code>.")

E("fp", "Converting between ints and floats",
  "Convert -2.7 to an integer with <code>cvttsd2si</code> (truncate) and with <code>cvtsd2si</code> (round), then convert 7 to a double and halve it.",
  "asmc conv.asm",
  files={"conv.asm": """
default rel
extern printf
section .rodata
fmt:    db "%ld %ld %g", 10, 0
x:      dq -2.7
half:   dq 0.5

section .text
global main
main:
    sub rsp, 8
    movsd xmm1, [x]
    cvttsd2si rsi, xmm1     ; truncate toward zero: -2 (what C's (long)x does)
    cvtsd2si rdx, xmm1      ; round to nearest: -3
    mov eax, 7
    cvtsi2sd xmm0, rax      ; 7 -> 7.0
    mulsd xmm0, [half]
    mov rdi, fmt
    mov eax, 1
    call printf
    add rsp, 8
    xor eax, eax
    ret
"""},
  must="-2 -3 3.5",
  note="The extra <code>t</code> means truncate. Without it the CPU uses the current rounding mode, which is round-to-nearest-even by default.")

E("fp", "Square root in one instruction",
  "Compute the hypotenuse of a 3–4 right triangle with <code>sqrtsd</code>.",
  "asmc hyp.asm",
  files={"hyp.asm": """
default rel
extern printf
section .rodata
fmt:    db "%g", 10, 0
a:      dq 3.0
b:      dq 4.0

section .text
global main
main:
    sub rsp, 8
    movsd xmm0, [a]
    mulsd xmm0, xmm0
    movsd xmm1, [b]
    mulsd xmm1, xmm1
    addsd xmm0, xmm1
    sqrtsd xmm0, xmm0
    mov rdi, fmt
    mov eax, 1
    call printf
    add rsp, 8
    xor eax, eax
    ret
"""},
  must="5",
  note="Square root is a single, exactly-rounded hardware instruction. Sine and cosine are not: they are library code.")

E("fp", "Four floats at once",
  "Add two arrays of four floats with one <code>addps</code> (packed single) and print the four results.",
  "asmc simd4.asm",
  files={"simd4.asm": """
default rel
extern printf
section .rodata
fmt:    db "%g %g %g %g", 10, 0
align 16
a:      dd 1.0, 2.0, 3.0, 4.0
b:      dd 10.0, 20.0, 30.0, 40.0

section .bss
alignb 16
out:    resd 4

section .text
global main
main:
    sub rsp, 8
    movaps xmm0, [a]        ; aligned load of 4 floats (16 bytes)
    addps xmm0, [b]         ; 4 adds in one instruction
    movaps [out], xmm0
    cvtss2sd xmm0, [out]    ; printf wants doubles
    cvtss2sd xmm1, [out + 4]
    cvtss2sd xmm2, [out + 8]
    cvtss2sd xmm3, [out + 12]
    mov rdi, fmt
    mov eax, 4
    call printf
    add rsp, 8
    xor eax, eax
    ret
"""},
  must="11 22 33 44",
  note="SIMD (single instruction, multiple data) is where much of a modern CPU's speed hides. <code>ps</code> = packed single, <code>pd</code> = packed double, <code>ss</code>/<code>sd</code> = scalar. <code>movaps</code> needs 16-byte alignment; <code>movups</code> does not.")

E("fp", "Sum 16 ints four at a time",
  "Sum the numbers 1 to 16 with <code>paddd</code>, four lanes at a time, then add the four lanes together.",
  "asm psum.asm",
  files={"psum.asm": """
section .data
align 16
nums:   dd 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16

section .text
global _start
_start:
    pxor xmm0, xmm0                 ; four running totals
    xor ecx, ecx
.loop:
    paddd xmm0, [nums + rcx*4]
    add ecx, 4
    cmp ecx, 16
    jb .loop
    pshufd xmm1, xmm0, 0b01001110   ; swap the 64-bit halves
    paddd xmm0, xmm1                ; lanes: a+c, b+d, c+a, d+b
    pshufd xmm1, xmm0, 0b10110001   ; swap neighbours
    paddd xmm0, xmm1                ; every lane holds the total
    movd edi, xmm0
    call print_u64
    call print_nl
    xor edi, edi
    call sys_exit
%include "print.inc"
"""},
  must="136",
  note="The add-the-lanes-together step at the end is a horizontal reduction. Compilers make this exact shape when they vectorize a sum loop (stage 14).")

E("fp", "Eight ints at once with AVX2",
  "Do the same sum with 256-bit ymm registers: eight ints per <code>vpaddd</code>.",
  "asm avx.asm",
  files={"avx.asm": """
default rel
section .data
align 32
nums:   dd 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16

section .text
global _start
_start:
    vmovdqa ymm0, [nums]
    vpaddd ymm0, ymm0, [nums + 32]  ; three operands: dest, a, b
    vextracti128 xmm1, ymm0, 1      ; top 128 bits
    vpaddd xmm0, xmm0, xmm1
    vpshufd xmm1, xmm0, 0b01001110
    vpaddd xmm0, xmm0, xmm1
    vpshufd xmm1, xmm0, 0b10110001
    vpaddd xmm0, xmm0, xmm1
    vmovd edi, xmm0
    vzeroupper                      ; avoid a slowdown when mixing with old SSE code
    call print_u64
    call print_nl
    xor edi, edi
    call sys_exit
%include "print.inc"
"""},
  must="136",
  note="AVX2 needs a CPU from about 2013 or later (<code>grep avx2 /proc/cpuinfo</code>); otherwise this dies with SIGILL, an illegal instruction. AVX-512 doubles the width again with zmm registers, where the CPU supports it.")

E("fp", "NaN is not equal to itself",
  "Compare NaN with NaN using <code>ucomisd</code>. The parity flag (PF) says 'unordered': at least one side is NaN.",
  "asm nan.asm",
  files={"nan.asm": """
default rel
section .rodata
nan:    dq __?QNaN?__               ; NASM's spelling of a quiet NaN
eq:     db "equal", 10, 0
ne:     db "not equal (unordered)", 10, 0

section .text
global _start
_start:
    movsd xmm0, [nan]
    ucomisd xmm0, xmm0
    mov rdi, ne
    jp .print                       ; PF=1: unordered, so not equal
    jne .print
    mov rdi, eq
.print:
    call print_cstr
    xor edi, edi
    call sys_exit
%include "print.inc"
"""},
  must="not equal (unordered)",
  note="<code>ucomisd</code> sets ZF, PF and CF as if comparing unsigned integers, and sets all three for NaN. That is why compiled float compares have an extra <code>jp</code>, and why <code>x != x</code> is the classic NaN test.")
