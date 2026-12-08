# Stage 4: first programs. 5: arithmetic and flags. 6: branches and loops. 7: memory.

# ---------------------------------------------------------------- first
E("first", "Hello, world",
  "Write a program that prints <code>Hello, world!</code> and exits with code 0. Use only two system calls: <code>write</code> (1) and <code>exit</code> (60).",
  "asm hello.asm",
  files={"hello.asm": """
section .data
msg:    db "Hello, world!", 10      ; 10 is the newline byte
len:    equ $ - msg                 ; $ is "here", so this is the length: 14

section .text
global _start
_start:
    mov eax, 1          ; syscall number 1 = write
    mov edi, 1          ; fd 1 = standard output
    mov rsi, msg        ; address of the bytes
    mov edx, len        ; how many bytes
    syscall

    mov eax, 60         ; syscall number 60 = exit
    xor edi, edi        ; exit code 0
    syscall
"""},
  hint="System call arguments go in rdi, rsi, rdx (then r10, r8, r9). The call number goes in rax. Then run <code>syscall</code>.",
  must="Hello, world!",
  note="There is no <code>main</code> and no C library here. <code>ld</code> makes <code>_start</code> the entry point, and the kernel jumps straight to it. If you forget the exit call, the CPU runs on into whatever bytes come next and crashes.")

E("first", "The exit code is your first output",
  "Write a program that does nothing but exit with code 42.",
  "asm answer.asm",
  files={"answer.asm": """
section .text
global _start
_start:
    mov eax, 60
    mov edi, 42
    syscall
"""},
  code=42,
  note="The shell shows it with <code>echo $?</code>. Only the low 8 bits survive, so exit codes are 0 to 255. Early exercises use this as a cheap way to see a result.")

E("first", "Two messages, lengths worked out for you",
  "Print two lines, each from its own label, and let NASM work out each length with <code>equ $ - label</code>.",
  "asm two.asm",
  files={"two.asm": """
section .rodata                     ; read-only data
a:      db "first line", 10
a_len:  equ $ - a
b:      db "second line", 10
b_len:  equ $ - b

section .text
global _start
_start:
    mov eax, 1
    mov edi, 1
    mov rsi, a
    mov edx, a_len
    syscall
    mov eax, 1          ; syscall wrote its result into rax, so set it again
    mov edi, 1
    mov rsi, b
    mov edx, b_len
    syscall
    mov eax, 60
    xor edi, edi
    syscall
"""},
  must="first line\nsecond line",
  note="<code>syscall</code> returns its result in rax (here, bytes written) and also changes rcx and r11. Every other register keeps its value.")

E("first", "Standard error is file 2",
  "Print <code>to stdout</code> on fd 1 and <code>to stderr</code> on fd 2. The run command hides stdout, so only stderr shows.",
  "asm streams.asm > /dev/null",
  files={"streams.asm": """
section .rodata
out:    db "to stdout", 10
err:    db "to stderr", 10

section .text
global _start
_start:
    mov eax, 1
    mov edi, 1
    mov rsi, out
    mov edx, 10
    syscall
    mov eax, 1
    mov edi, 2          ; fd 2 = standard error
    mov rsi, err
    mov edx, 10
    syscall
    mov eax, 60
    xor edi, edi
    syscall
"""},
  must="to stderr",
  note="File descriptors are small numbers the kernel hands out. 0, 1 and 2 are open when a program starts: stdin, stdout, stderr.")

E("first", "Read input, echo it back",
  "Read up to 64 bytes from stdin into a buffer in <code>.bss</code>, then write exactly the bytes you got.",
  "echo 'echo me' | asm echo.asm",
  files={"echo.asm": """
section .bss
buf:    resb 64                     ; 64 bytes, zeroed, not stored in the file

section .text
global _start
_start:
    xor eax, eax        ; syscall 0 = read
    xor edi, edi        ; fd 0 = stdin
    mov rsi, buf
    mov edx, 64
    syscall             ; rax = bytes read

    mov rdx, rax        ; write that many
    mov eax, 1
    mov edi, 1
    mov rsi, buf
    syscall

    mov eax, 60
    xor edi, edi
    syscall
"""},
  must="echo me",
  note="<code>.bss</code> holds zeroed memory that takes no room in the file: the loader just maps empty pages. <code>resb</code> reserves bytes; <code>db</code> would store them.")

E("first", "Count the command-line arguments",
  "When <code>_start</code> runs, <code>[rsp]</code> holds argc. Exit with argc as the code.",
  "asm argc.asm one two three",
  files={"argc.asm": """
section .text
global _start
_start:
    mov rdi, [rsp]      ; argc: the program name counts too
    mov eax, 60
    syscall
"""},
  code=4,
  note="The kernel lays out the start of the stack as: argc, then the argv pointers, a 0, then the environment pointers, a 0, then the auxiliary vector. Stage 18 walks through all of it.")

E("first", "Watch the system calls",
  "Run your hello world under <code>strace</code>, showing only write and exit calls.",
  "nasm -f elf64 hello.asm -o hello.o && ld -o hello hello.o && strace -o trace.txt -e trace=write,exit ./hello && cat trace.txt",
  given={"hello.asm": """
section .data
msg:    db "Hello, world!", 10
section .text
global _start
_start:
    mov eax, 1
    mov edi, 1
    mov rsi, msg
    mov edx, 14
    syscall
    mov eax, 60
    xor edi, edi
    syscall
"""},
  must=['write(1, "Hello, world!\\n", 14)', '= 14', "exit(0)", "+++ exited with 0 +++"],
  note="<code>strace</code> shows every request a program makes to the kernel. It is the fastest way to see what an unknown program does with files, the network and other programs.")

E("first", "What the linker adds",
  "Look at the file you built: its type, its size, and its symbol table.",
  "nasm -f elf64 hello.asm -o hello.o && ld -o hello hello.o && file hello | cut -d, -f1-2 && nm hello && wc -c < hello",
  given={"hello.asm": """
section .data
msg:    db "Hello, world!", 10
section .text
global _start
_start:
    mov eax, 1
    mov edi, 1
    mov rsi, msg
    mov edx, 14
    syscall
    mov eax, 60
    xor edi, edi
    syscall
"""},
  must=["ELF 64-bit LSB executable, x86-64", "T _start", "d msg"],
  note="<code>T</code> means the symbol is in the text (code) section and global; <code>d</code> means data, and lower case means local (only <code>_start</code> was declared <code>global</code>). <code>__bss_start</code>, <code>_edata</code> and <code>_end</code> were added by the linker. A C hello world linked the usual way is around 16 KB and pulls in the C library at run time; this one has no dependencies at all.")

# ---------------------------------------------------------------- arith
E("arith", "add and sub",
  "Compute 10 + 20 - 5 in registers and exit with the result.",
  "asm addsub.asm",
  files={"addsub.asm": """
section .text
global _start
_start:
    mov edi, 10
    add edi, 20
    sub edi, 5
    mov eax, 60
    syscall
"""},
  code=25,
  note="x86 instructions have two operands and the first is also the result: <code>add edi, 20</code> means edi = edi + 20.")

E("arith", "Multiply",
  "Compute 7 × 6 with <code>imul</code>, using the three-operand form.",
  "asm mul.asm",
  files={"mul.asm": """
section .text
global _start
_start:
    mov ecx, 7
    imul edi, ecx, 6    ; edi = ecx * 6
    mov eax, 60
    syscall
"""},
  code=42,
  note="<code>imul</code> has one-, two- and three-operand forms. The one-operand form (<code>imul rcx</code>) gives a 128-bit result in rdx:rax, like <code>mul</code> (stage 11).")

E("arith", "Divide: quotient and remainder",
  "Divide 100 by 7 with <code>div</code>. Print the quotient and remainder.",
  "asm div.asm",
  files={"div.asm": """
section .text
global _start
_start:
    mov eax, 100
    xor edx, edx        ; div divides the 128-bit rdx:rax, so clear rdx first
    mov ecx, 7
    div rcx             ; rax = 14, rdx = 2
    push rdx
    mov rdi, rax
    call print_u64
    mov edi, ' '
    call print_char
    pop rdi
    call print_u64
    call print_nl
    xor edi, edi
    call sys_exit
%include "print.inc"
"""},
  must="14 2",
  note="<code>div</code> is slow (tens of cycles) and takes its inputs from fixed registers. Compilers avoid it for constant divisors (stage 11).")

E("arith", "Forget to clear rdx and the CPU traps",
  "Run this division, where rdx holds 5 instead of 0. What happens?",
  "asm baddiv.asm",
  given={"baddiv.asm": """
section .text
global _start
_start:
    mov eax, 1
    mov edx, 5          ; garbage left in rdx
    mov ecx, 2
    div ecx             ; edx:eax = 5 * 2^32 + 1, divided by 2: too big for eax
"""},
  must="Floating point exception", code=136,
  note="The quotient does not fit in 32 bits, so the CPU raises a divide error. Linux turns it into the signal SIGFPE (8) even though no floats are involved, and the shell reports 128 + 8 = 136. Before a signed <code>idiv</code>, use <code>cdq</code> or <code>cqo</code> to fill edx/rdx with the sign.")

E("arith", "See the flags change",
  "Set al to 255, add 1, and look at the flags in gdb.",
  "nasm -f elf64 -g -F dwarf flags.asm -o flags.o && ld -o flags flags.o && gdb -q -batch -ex 'break done' -ex run -ex 'p $al' -ex 'p $eflags' ./flags 2>&1 | grep '^\\$'",
  files={"flags.asm": """
section .text
global _start
_start:
    mov al, 255
    add al, 1           ; 256 does not fit in 8 bits
done:
    mov eax, 60
    xor edi, edi
    syscall
"""},
  must=["$1 = 0", "CF", "ZF"],
  note="The result is 0 (ZF set) with a carry out (CF set). PF and AF are older flags (parity and half-carry) you will rarely use. IF is the interrupt flag, always on in user programs.")

E("arith", "neg flips the sign",
  "Put 5 in edi, negate it, and exit. Which exit code shows, and why?",
  "asm neg.asm",
  files={"neg.asm": """
section .text
global _start
_start:
    mov edi, 5
    neg edi             ; -5 = 0xfffffffb
    mov eax, 60
    syscall
"""},
  code=251,
  note="Only the low byte reaches the shell: 0xfb = 251 = 256 - 5.")

E("arith", "lea does math without touching flags",
  "Compute x × 5 + 3 for x = 7 with one <code>lea</code>.",
  "asm lea.asm",
  files={"lea.asm": """
section .text
global _start
_start:
    mov ecx, 7
    lea edi, [rcx + rcx*4 + 3]   ; 7 + 28 + 3
    mov eax, 60
    syscall
"""},
  code=38,
  note="<code>lea</code> (load effective address) computes an address but never reads memory, so compilers use it as a free add-and-multiply-by-1, 2, 4 or 8. You will see it constantly in compiler output.")

E("arith", "Zero-extend or sign-extend",
  "Load the byte 0xF0 into two 32-bit registers, once with <code>movzx</code> and once with <code>movsx</code>. Print both as signed numbers.",
  "asm ext.asm",
  files={"ext.asm": """
default rel
section .data
b:  db 0xF0

section .text
global _start
_start:
    movzx ebx, byte [b]     ; 0x000000F0 = 240
    movsx r12d, byte [b]    ; 0xFFFFFFF0 = -16
    mov edi, ebx
    call print_i64
    call print_nl
    movsxd rdi, r12d        ; widen to 64 bits keeping the sign
    call print_i64
    call print_nl
    xor edi, edi
    call sys_exit
%include "print.inc"
"""},
  must="240\n-16",
  note="I used rbx and r12 because the print helpers may change rax, rcx, rdx, rsi, rdi and r8–r11. In C, <code>unsigned char</code> becomes movzx and <code>signed char</code> becomes movsx.")

# ---------------------------------------------------------------- flow
E("flow", "if / else: the bigger of two",
  "Compare 17 and 42 and print the bigger one.",
  "asm max.asm",
  files={"max.asm": """
section .text
global _start
_start:
    mov rdi, 17
    mov rax, 42
    cmp rdi, rax        ; computes rdi - rax, keeps only the flags
    jge .done           ; signed >=: rdi is already the bigger one
    mov rdi, rax
.done:
    call print_i64
    call print_nl
    xor edi, edi
    call sys_exit
%include "print.inc"
"""},
  must="42",
  note="<code>cmp a, b</code> is a subtraction that throws away the result. The jump after it decides: <code>je jne jl jle jg jge</code> for signed numbers, <code>jb jbe ja jae</code> for unsigned.")

E("flow", "Sum 1 to 100",
  "Add the numbers 1 to 100 with a loop and print the total.",
  "asm sum.asm",
  files={"sum.asm": """
section .text
global _start
_start:
    xor edi, edi        ; total
    mov ecx, 1          ; i
.loop:
    add rdi, rcx
    inc rcx
    cmp rcx, 100
    jbe .loop           ; while i <= 100
    call print_u64
    call print_nl
    xor edi, edi
    call sys_exit
%include "print.inc"
"""},
  must="5050",
  note="Labels starting with a dot are local to the last plain label, so every function can have its own <code>.loop</code>.")

E("flow", "Count down to zero",
  "Print 5 4 3 2 1 by counting down. Use the flags that <code>dec</code> sets instead of a separate <code>cmp</code>.",
  "asm down.asm",
  files={"down.asm": """
section .text
global _start
_start:
    mov ebx, 5          ; rbx survives calls to the helpers
.loop:
    mov edi, ebx
    call print_u64
    mov edi, ' '
    call print_char
    dec ebx             ; sets ZF when it reaches 0
    jnz .loop
    call print_nl
    xor edi, edi
    call sys_exit
%include "print.inc"
"""},
  must="5 4 3 2 1 ",
  note="Counting down to zero saves the compare, so compilers often turn loops around. There is also a <code>loop</code> instruction (dec rcx, jump if not zero), but it is slow on most CPUs and compilers never use it.")

E("flow", "FizzBuzz",
  "Print 1 to 15, but Fizz for multiples of 3, Buzz for multiples of 5, FizzBuzz for both.",
  "asm fizz.asm",
  files={"fizz.asm": """
section .rodata
fizz:   db "Fizz"
buzz:   db "Buzz"

section .text
global _start
_start:
    mov ebx, 1              ; i
.loop:
    xor r12d, r12d          ; did we print a word?
    mov eax, ebx
    xor edx, edx
    mov ecx, 3
    div ecx
    test edx, edx
    jnz .not3
    mov rdi, fizz
    mov esi, 4
    call print_str
    mov r12d, 1
.not3:
    mov eax, ebx
    xor edx, edx
    mov ecx, 5
    div ecx
    test edx, edx
    jnz .not5
    mov rdi, buzz
    mov esi, 4
    call print_str
    mov r12d, 1
.not5:
    test r12d, r12d
    jnz .next
    mov edi, ebx
    call print_u64
.next:
    call print_nl
    inc ebx
    cmp ebx, 15
    jbe .loop
    xor edi, edi
    call sys_exit
%include "print.inc"
"""},
  must="1\n2\nFizz\n4\nBuzz\nFizz\n7\n8\nFizz\nBuzz\n11\nFizz\n13\n14\nFizzBuzz",
  note="<code>test a, b</code> is an AND that keeps only the flags, so <code>test edx, edx</code> asks 'is edx zero?' in one short instruction.")

E("flow", "Signed and unsigned compares disagree",
  "Compare -1 with 1 twice: once with <code>jl</code> (signed) and once with <code>jb</code> (unsigned). Print what each one decides.",
  "asm cmp.asm",
  files={"cmp.asm": """
section .rodata
less:   db "less", 10, 0
more:   db "greater", 10, 0

section .text
global _start
_start:
    mov rbx, -1
    cmp rbx, 1
    mov rdi, more
    mov rsi, less
    cmovl rdi, rsi          ; signed: -1 < 1, so pick "less"
    call print_cstr
    cmp rbx, 1
    mov rdi, more
    mov rsi, less
    cmovb rdi, rsi          ; unsigned: -1 is 0xffff...ffff, the biggest number
    call print_cstr
    xor edi, edi
    call sys_exit
%include "print.inc"
"""},
  must="less\ngreater",
  note="The bits are the same; the question differs. This is why C's mixing of signed and unsigned (<code>-1 &lt; 1u</code> is false) catches people.")

E("flow", "Collatz steps",
  "Start at 27. If n is even, halve it; if odd, make it 3n + 1. Count the steps to reach 1.",
  "asm collatz.asm",
  files={"collatz.asm": """
section .text
global _start
_start:
    mov eax, 27         ; n
    xor edi, edi        ; steps
.loop:
    cmp rax, 1
    je .done
    inc rdi
    test al, 1          ; lowest bit set means odd
    jnz .odd
    shr rax, 1
    jmp .loop
.odd:
    lea rax, [rax + rax*2 + 1]
    jmp .loop
.done:
    call print_u64
    call print_nl
    xor edi, edi
    call sys_exit
%include "print.inc"
"""},
  must="111",
  note="Even/odd is one bit test, halving is one shift, and 3n + 1 is one <code>lea</code>. No multiply or divide needed.")

E("flow", "Branch-free max with cmov",
  "Find the biggest of 8 numbers without a single jump inside the loop body, using <code>cmovg</code>.",
  "asm cmov.asm",
  files={"cmov.asm": """
default rel
section .data
nums:   dq 12, -3, 99, 45, 7, 100, -50, 64

section .text
global _start
_start:
    mov rdi, [nums]
    mov ecx, 1
.loop:
    mov rax, [nums + rcx*8]
    cmp rax, rdi
    cmovg rdi, rax      ; copy only if rax > rdi; no jump, nothing to mispredict
    inc ecx
    cmp ecx, 8
    jb .loop
    call print_i64
    call print_nl
    xor edi, edi
    call sys_exit
%include "print.inc"
"""},
  must="100",
  note="A conditional move never makes the CPU guess. That helps when the data is random, and can hurt when a branch would be easy to predict. Stage 21 measures it.")

E("flow", "A jump table (how switch works)",
  "Print the name of a weekday number 0–3 by jumping through a table of addresses, not a chain of compares.",
  "asm switch.asm",
  files={"switch.asm": """
section .rodata
s0: db "Sunday", 0
s1: db "Monday", 0
s2: db "Tuesday", 0
s3: db "Wednesday", 0
table:  dq case0, case1, case2, case3

section .text
global _start
_start:
    xor ebx, ebx
next_day:
    jmp [table + rbx*8]     ; jump to the address stored in the table
case0: mov rdi, s0
       jmp print_day
case1: mov rdi, s1
       jmp print_day
case2: mov rdi, s2
       jmp print_day
case3: mov rdi, s3
print_day:                  ; plain labels: a .label would belong to case3
    call print_cstr
    call print_nl
    inc ebx
    cmp ebx, 4
    jb next_day
    xor edi, edi
    call sys_exit
%include "print.inc"
"""},
  must="Sunday\nMonday\nTuesday\nWednesday",
  note="Compilers build tables like this for dense <code>switch</code> statements. Spotting <code>jmp [table + reg*8]</code> (or a relative-offset version of it in PIE code) in a disassembly tells you there is a switch.")

E("flow", "Print the first argument",
  "Find <code>argv[1]</code> on the stack and print it on its own line. If there is no argument, print <code>usage: arg1 WORD</code>.",
  "asm arg1.asm assembly && asm arg1.asm",
  files={"arg1.asm": """
section .rodata
usage:  db "usage: arg1 WORD", 10, 0

section .text
global _start
_start:
    cmp qword [rsp], 2      ; argc
    jb .usage
    mov rdi, [rsp + 16]     ; [rsp+8] is argv[0], [rsp+16] is argv[1]
    call print_cstr
    call print_nl
    xor edi, edi
    call sys_exit
.usage:
    mov rdi, usage
    call print_cstr
    mov edi, 2
    call sys_exit
%include "print.inc"
"""},
  must=["assembly", "usage: arg1 WORD"], code=2,
  note="The first run prints the word and exits 0, so <code>&amp;&amp;</code> runs the second, which has no argument and exits 2. Arguments are zero-ended C strings; their pointers sit on the stack.")

# ---------------------------------------------------------------- mem
E("mem", "Walk an array",
  "Sum an array of 64-bit numbers using <code>[base + index*8]</code> addressing.",
  "asm arr.asm",
  files={"arr.asm": """
section .data
arr:    dq 3, 1, 4, 1, 5, 9, 2, 6
count:  equ ($ - arr) / 8

section .text
global _start
_start:
    xor edi, edi
    xor ecx, ecx
.loop:
    add rdi, [arr + rcx*8]
    inc rcx
    cmp rcx, count
    jb .loop
    call print_u64
    call print_nl
    xor edi, edi
    call sys_exit
%include "print.inc"
"""},
  must="31",
  note="An x86 address can be <code>base + index × scale + offset</code>, scale being 1, 2, 4 or 8, all in one instruction. That covers arrays of bytes, shorts, ints, longs and pointers.")

E("mem", "Reverse a string in place",
  "Reverse <code>stressed</code> in memory with two pointers moving toward each other.",
  "asm rev.asm",
  files={"rev.asm": """
default rel
section .data
s:      db "stressed"
len:    equ $ - s

section .text
global _start
_start:
    mov rsi, s              ; left
    lea rdi, [s + len - 1]  ; right
.loop:
    cmp rsi, rdi
    jae .done
    mov al, [rsi]
    mov dl, [rdi]
    mov [rsi], dl
    mov [rdi], al
    inc rsi
    dec rdi
    jmp .loop
.done:
    mov rdi, s
    mov esi, len
    call print_str
    call print_nl
    xor edi, edi
    call sys_exit
%include "print.inc"
"""},
  must="desserts",
  note="x86 cannot move memory to memory in a normal <code>mov</code>, so each byte goes through a register. The string had to be in <code>.data</code>: <code>.rodata</code> is mapped read-only, and writing to it crashes.")

E("mem", "Uppercase a line from stdin",
  "Read a line into a buffer, turn a–z into A–Z, and print it.",
  "echo 'make me loud' | asm upper.asm",
  files={"upper.asm": """
section .bss
buf:    resb 256

section .text
global _start
_start:
    xor eax, eax
    xor edi, edi
    mov rsi, buf
    mov edx, 256
    syscall
    mov rbx, rax            ; byte count
    xor ecx, ecx
.loop:
    cmp rcx, rbx
    jae .print
    mov al, [buf + rcx]
    lea edx, [rax - 'a']
    cmp dl, 'z' - 'a'       ; unsigned trick: one compare checks a <= c <= z
    ja .next
    sub byte [buf + rcx], 32
.next:
    inc rcx
    jmp .loop
.print:
    mov rdi, buf
    mov rsi, rbx
    call print_str
    xor edi, edi
    call sys_exit
%include "print.inc"
"""},
  must="MAKE ME LOUD",
  note="Subtract 'a', then compare unsigned with 25: anything below 'a' wraps to a huge number. One compare instead of two is a classic trick you will also see compilers make.")

E("mem", "rep movsb and rep stosb",
  "Fill a buffer with 10 '*' bytes using <code>rep stosb</code>, copy a word over the middle with <code>rep movsb</code>, then print it.",
  "asm rep.asm",
  files={"rep.asm": """
default rel
section .rodata
word_:  db "HI"

section .bss
buf:    resb 10

section .text
global _start
_start:
    mov rdi, buf
    mov al, '*'
    mov ecx, 10
    rep stosb               ; store al at [rdi], rdi++, rcx times

    mov rsi, word_
    lea rdi, [buf + 4]
    mov ecx, 2
    rep movsb               ; copy [rsi] to [rdi], both ++, rcx times

    mov rdi, buf
    mov esi, 10
    call print_str
    call print_nl
    xor edi, edi
    call sys_exit
%include "print.inc"
"""},
  must="****HI****",
  note="The string instructions use fixed registers: rsi = source, rdi = destination, rcx = count. Modern CPUs make <code>rep movsb</code> fast for big copies (the ERMSB feature), so <code>memcpy</code> and <code>memset</code> often use it.")

E("mem", "Structs are offsets",
  "Lay out a struct with NASM's <code>struc</code>: a 4-byte id, a 4-byte score and an 8-byte pointer. Sum the scores of an array of three.",
  "asm struct.asm",
  files={"struct.asm": """
struc player
    .id:    resd 1          ; offset 0
    .score: resd 1          ; offset 4
    .name:  resq 1          ; offset 8
endstruc                    ; player_size = 16

section .data
players:
    istruc player
        at player.id, dd 1
        at player.score, dd 30
        at player.name, dq 0
    iend
    istruc player
        at player.id, dd 2
        at player.score, dd 45
        at player.name, dq 0
    iend
    istruc player
        at player.id, dd 3
        at player.score, dd 25
        at player.name, dq 0
    iend

section .text
global _start
_start:
    xor edi, edi
    xor ecx, ecx
.loop:
    imul rax, rcx, player_size
    mov edx, [players + rax + player.score]
    add edi, edx
    inc ecx
    cmp ecx, 3
    jb .loop
    call print_u64
    mov edi, ' '
    call print_char
    mov edi, player_size
    call print_u64
    call print_nl
    xor edi, edi
    call sys_exit
%include "print.inc"
"""},
  must="100 16",
  note="A C struct is nothing but names for offsets. Reverse engineers rebuild structs by noticing the same base register used with offsets like +0, +4, +8.")

E("mem", "Write the number printer yourself",
  "Without the helper file, print 9001 in decimal: divide by 10 again and again, and build the digits from the end of a buffer.",
  "asm itoa.asm",
  files={"itoa.asm": """
default rel
section .bss
buf:    resb 20

section .text
global _start
_start:
    mov eax, 9001
    lea rsi, [buf + 19]     ; fill from the end
    mov byte [rsi], 10      ; newline last
    mov ecx, 10
.next:
    xor edx, edx
    div rcx                 ; rax = rax / 10, rdx = last digit
    add dl, '0'
    dec rsi
    mov [rsi], dl
    test rax, rax
    jnz .next

    lea rdx, [buf + 20]
    sub rdx, rsi            ; length
    mov eax, 1
    mov edi, 1
    syscall
    mov eax, 60
    xor edi, edi
    syscall
"""},
  must="9001",
  note="This is the heart of <code>print_u64</code> in <code>lib/print.inc</code>. Division gives the digits backwards, so you either fill from the end (as here) or reverse afterwards.")

E("mem", "A 2-D grid is a 1-D row of rows",
  "Store a 3×4 grid of bytes and print the value at row 2, column 1, worked out as <code>row × 4 + col</code>.",
  "asm grid.asm",
  files={"grid.asm": """
section .data
grid:   db 10, 11, 12, 13
        db 20, 21, 22, 23
        db 30, 31, 32, 33
COLS:   equ 4

section .text
global _start
_start:
    mov eax, 2              ; row
    mov ecx, 1              ; col
    lea rax, [rax*COLS]     ; row * 4 (lea with a scale of 4)
    movzx edi, byte [grid + rax + rcx]
    call print_u64
    call print_nl
    xor edi, edi
    call sys_exit
%include "print.inc"
"""},
  must="31",
  note="C stores arrays row by row (row-major). Walking a grid row by row reads memory in order and is fast; walking column by column jumps around and can be many times slower (stage 21).")

E("mem", "Little-endian, from the inside",
  "Store the 32-bit value 0x11223344, then read back just its first byte and its first 16-bit word.",
  "asm endian.asm",
  files={"endian.asm": """
default rel
section .data
v:  dd 0x11223344

section .text
global _start
_start:
    movzx edi, byte [v]
    call print_hex
    call print_nl
    movzx edi, word [v]
    call print_hex
    call print_nl
    xor edi, edi
    call sys_exit
%include "print.inc"
"""},
  must="0x44\n0x3344",
  note="Size words (<code>byte</code>, <code>word</code>, <code>dword</code>, <code>qword</code>) tell NASM how much memory to touch when nothing else says so.")
