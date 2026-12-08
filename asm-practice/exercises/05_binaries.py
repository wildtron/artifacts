# Stage 15: ELF, linking and loading. 16: reverse engineering. 17: memory safety defenses.

HELLO = """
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
"""
BUILD_HELLO = "nasm -f elf64 hello.asm -o hello.o && ld -o hello hello.o && "

# ---------------------------------------------------------------- elf
E("elf", "Read the ELF header",
  "Print the header of your hello program. Find its type, the CPU it is for, and the entry point.",
  BUILD_HELLO + "readelf -h hello | grep -E 'Class|Type|Machine|Entry'",
  given={"hello.asm": HELLO},
  must=["ELF64", "EXEC (Executable file)", "Advanced Micro Devices X86-64", "Entry point address:               0x401000"],
  note="Every Linux program, library and object file starts with this 64-byte header: the magic bytes <code>7f 45 4c 46</code> (\\x7fELF), then the class, byte order, type, CPU and where to start running. The entry point is <code>_start</code>.")

E("elf", "Sections for the linker, segments for the loader",
  "List the program headers (segments) and see which parts are readable, writable and executable.",
  BUILD_HELLO + "readelf -lW hello | grep -E 'LOAD|Section to|^   0'",
  given={"hello.asm": HELLO},
  must=["R E 0x1000", "RW  0x1000", ".text", ".data"],
  note="Sections (<code>.text</code>, <code>.data</code>…) are what the assembler and linker work with. Segments are what the kernel maps into memory, each with its own permissions. Code is readable and executable but not writable; data is writable but not executable. That split is a security feature (stage 17).")

E("elf", "Relocations: holes the linker fills",
  "Assemble a file that calls <code>puts</code> but do not link it. List the relocations in the object file.",
  "nasm -f elf64 hi.asm -o hi.o && readelf -rW hi.o | tail -n +4 | awk '{print $3, $5}'",
  given={"hi.asm": """
extern puts
section .rodata
s:  db "hi", 0
section .text
global main
main:
    sub rsp, 8
    mov rdi, s
    call puts wrt ..plt
    add rsp, 8
    xor eax, eax
    ret
"""},
  must=["R_X86_64_64 .rodata", "R_X86_64_PLT32 puts"],
  note="The assembler does not know where <code>.rodata</code> will live or where puts is, so it writes zeros and leaves a note for each hole. The linker (or, for shared libraries, the dynamic loader) fills them in. <code>wrt ..plt</code> asks for a call through the PLT, which is how calls into shared libraries work.")

E("elf", "Static and dynamic linking",
  "Build the same C program twice, once linked statically. Compare their sizes and what each needs to run.",
  "gcc -O2 hi.c -o dyn && gcc -O2 -static hi.c -o stat && ./dyn && ./stat && for f in dyn stat; do echo \"$f: $(file -b $f | cut -d, -f1), $(stat -c %s $f) bytes\"; done && ldd dyn | awk '{print $1}' && (ldd stat || true)",
  given={"hi.c": '#include <stdio.h>\nint main(void) { puts("hi"); return 0; }\n'},
  must=["dyn: ELF 64-bit LSB pie executable, ", "stat: ELF 64-bit LSB executable, ", "libc.so.6", "not a dynamic executable"],
  note="The dynamic one asks the loader (<code>ld-linux-x86-64.so.2</code>) to map libc at start-up. The static one carries its own copy of the parts of libc it uses, so it runs anywhere with no dependencies, but it is far bigger and does not get libc security fixes.")

E("elf", "Calls into libc go through the PLT",
  "Disassemble <code>main</code> of a dynamic program and find how it calls puts.",
  "gcc -O2 -no-pie hi.c -o hi && objdump -d -M intel --no-show-raw-insn hi | awk '/<main>:/,/^$/' && objdump -d -M intel --no-show-raw-insn -j .plt.sec -j .plt hi | grep -A2 '<puts@plt>:'",
  given={"hi.c": '#include <stdio.h>\nint main(void) { puts("hi"); return 0; }\n'},
  must=["call   401030 <puts@plt>", "<puts@plt>:", "jmp    QWORD PTR [rip+"],
  note="The call lands on a tiny stub in the PLT (procedure linkage table), which jumps through an address stored in the GOT (global offset table). The loader writes the real address of puts into the GOT. Hooking and many exploit techniques work by changing GOT entries, which is why modern builds make the GOT read-only after start-up (full RELRO).")

E("elf", "Replace a library function with LD_PRELOAD",
  "This program prints three 'random' numbers. Without changing or rebuilding it, make <code>rand()</code> always return 4.",
  "gcc -O2 dice.c -o dice && gcc -shared -fPIC -o fake.so fake.c && ./dice && LD_PRELOAD=./fake.so ./dice",
  given={"dice.c": """
#include <stdio.h>
#include <stdlib.h>
int main(void) {
    srand(1);
    for (int i = 0; i < 3; i++) printf("%d ", rand() % 6 + 1);
    puts("");
    return 0;
}
"""},
  files={"fake.c": "int rand(void) { return 3; }  /* chosen by a fair dice roll; 3 % 6 + 1 = 4 */\n"},
  must=["4 4 4 "],
  note="The first line comes from glibc's real rand with seed 1. The program prints <code>rand() % 6 + 1</code>, so the fake rand returns 3 to make every roll a 4. The loader looks up symbols in preloaded libraries first, which is how tools like profilers, fake-time libraries and some malware hook programs.")

E("elf", "Which program runs your program?",
  "Find the interpreter a dynamic executable asks for, then run a program through it by hand.",
  "gcc -O2 hi.c -o hi && readelf -lW hi | grep -o 'interpreter: [^]]*' && /lib64/ld-linux-x86-64.so.2 ./hi",
  given={"hi.c": '#include <stdio.h>\nint main(void) { puts("hi"); return 0; }\n'},
  must=["interpreter: /lib64/ld-linux-x86-64.so.2", "hi"],
  note="When you run a dynamic program, the kernel actually starts the dynamic loader named in the <code>PT_INTERP</code> segment, and the loader maps the libraries, fills the GOT, runs constructors, then jumps to the program's entry point.")

E("elf", "Build an ELF file by hand",
  "Write a whole executable byte by byte with <code>nasm -f bin</code>: ELF header, one program header, and code that exits with 42. No linker. How small can it be?",
  "nasm -f bin tiny.asm -o tiny && chmod +x tiny && wc -c < tiny && ./tiny",
  files={"tiny.asm": """
bits 64
org 0x400000                        ; where we ask the kernel to map the file

ehdr:                               ; ELF header (64 bytes)
    db 0x7f, "ELF", 2, 1, 1, 0      ; magic, 64-bit, little-endian, version 1
    times 8 db 0
    dw 2                            ; type: executable
    dw 0x3e                         ; machine: x86-64
    dd 1                            ; version
    dq _start                       ; entry point
    dq phdr - $$                    ; program headers start here
    dq 0                            ; no section headers
    dd 0                            ; flags
    dw ehdr_size, phdr_size, 1      ; header size, program header size, count
    dw 0, 0, 0                      ; no sections
ehdr_size equ $ - ehdr

phdr:                               ; one program header (56 bytes)
    dd 1                            ; PT_LOAD
    dd 5                            ; readable + executable
    dq 0                            ; from file offset 0
    dq $$, $$                       ; to this virtual (and physical) address
    dq file_size, file_size         ; bytes in the file, bytes in memory
    dq 0x1000                       ; alignment
phdr_size equ $ - phdr

_start:
    mov eax, 60
    mov edi, 42
    syscall
file_size equ $ - $$
"""},
  must=["132"], code=42,
  note="132 bytes: 64 of ELF header, 56 of program header, 12 of code. The kernel needs nothing else. (People have squeezed working ELF files under 100 bytes by overlapping the headers.) Doing this once makes every <code>readelf</code> line familiar.")

# ---------------------------------------------------------------- re
E("re", "Level 1: just look at the strings",
  "Build the practice binary <code>crackme1</code> (stripped: no symbol names) and find its password without disassembling anything.",
  "mktarget crackme1 && strings -n 6 crackme1 | grep -v -E '^(GLIBC|_|\\.)' | head -8 && ./crackme1 opensesame42",
  must=["opensesame42", "Correct!"],
  note="<code>strings</code> prints every run of printable bytes. Always try it first: passwords, URLs, file paths, error messages and library versions fall out. The answer: the password sits right next to the usage text.")

E("re", "Level 2: spy on the library calls",
  "<code>crackme2</code> does not store its password as text. But it has to compare at some point. Watch its calls into libc with <code>ltrace</code>.",
  "mktarget crackme2 && ltrace ./crackme2 guess 2>&1 | grep strcmp && ./crackme2 firefly",
  must=['strcmp("guess", "firefly")', "Correct!"],
  note="Decoding the string just before a <code>strcmp</code> hides it from <code>strings</code> but not from anyone watching the call. <code>ltrace</code> shows calls into shared libraries with their arguments; <code>strace</code> shows calls into the kernel.")

E("re", "Find main in a stripped binary",
  "<code>crackme3</code> has no symbols, so <code>objdump</code> cannot show you <code>main</code>. Find it from the entry point: <code>_start</code> passes main's address to <code>__libc_start_main</code> in rdi.",
  "mktarget crackme3 && readelf -h crackme3 | grep Entry && objdump -d -M intel --no-show-raw-insn crackme3 | grep -A9 '^    1050:' | grep -E 'lea +rdi|call'",
  must=["Entry point address:               0x1050", "lea    rdi,[rip+0x107]        # 1172"],
  note="So main is at 0x1172. The <code>&lt;__cxa_finalize@plt+…&gt;</code> after the address is only objdump naming the nearest symbol it has left; ignore it. This start-up code is the same in every glibc program, so this trick always works. Tools like Ghidra and IDA do it for you and also name the function <code>main</code>.")

E("re", "Level 3: read the check",
  "Disassemble <code>crackme3</code> from main's address to the end of the check function it calls. Work out the rule each character must pass.",
  "mktarget crackme3 && objdump -d -M intel --no-show-raw-insn --start-address=0x1139 --stop-address=0x1172 crackme3 | tail -n +8",
  must=["xor    eax,0x13", "add    eax,edx", "cmp    al,BYTE PTR [rcx+rdx*1]", "cmp    rdx,0x8"],
  note="rdx is the index i, rdi points to your input, rcx to a table at 0x2030. For each of 8 characters: (c XOR 0x13) + i must equal table[i], and the 9th byte must be 0. Next exercise: read the table and run the rule backwards.")

E("re", "Level 3: undo the math",
  "Dump the 8 table bytes at 0x2030 and invert the rule: c = (table[i] − i) XOR 0x13. Then try the result.",
  "mktarget crackme3 && objdump -s -j .rodata crackme3 | grep ' 2030' && python3 solve.py && ./crackme3 $(python3 solve.py)",
  files={"solve.py": """
table = bytes.fromhex("6b2c276480757e67")    # copied from the objdump line
print("".join(chr(((t - i) & 0xff) ^ 0x13) for i, t in enumerate(table)))
"""},
  must=["2030 6b2c2764 80757e67", "x86rocks", "Correct!"],
  note="This is the core loop of most reverse engineering: find the check, write down what it does, then run it backwards (or, when it cannot be reversed, search for an input that passes).")

E("re", "Level 4: what does it look for?",
  "<code>keyfile</code> prints 'No key file.' Use <code>strace</code> to see which file it tried to open, then give it one.",
  "mktarget keyfile && strace -e trace=openat ./keyfile 2>&1 | grep -v -E 'ld.so|libc.so' && mkdir -p .cfg && echo MAGIC > .cfg/unlock.key && ./keyfile",
  must=['openat(AT_FDCWD, ".cfg/unlock.key", O_RDONLY) = -1 ENOENT', "Unlocked!"],
  note="ENOENT means 'no such file'. Watching system calls answers many questions in seconds: which files and sockets a program touches, what it executes, what it waits on. The contents (MAGIC) came from <code>strings</code> or from reading the compare after the read.")

E("re", "Break on a stripped address with gdb",
  "Run <code>crackme3</code> under gdb, stop at the check function (0x1139 in the file, which gdb places at 0x555555555139 with ASLR off) and look at its argument.",
  "mktarget crackme3 && gdb -q -batch -ex 'starti' -ex 'break *0x555555555139' -ex continue -ex 'x/s $rdi' --args ./crackme3 letmein 2>&1 | grep -E '^0x'",
  must=['"letmein"'],
  note="Without symbols you break on addresses: <code>break *ADDR</code>. A PIE program is loaded at a random base; gdb turns randomization off, which puts it at 0x555555554000, so add that to the file offset. <code>starti</code> stops at the very first instruction so the program is mapped before you set the breakpoint.")

# ---------------------------------------------------------------- safety
E("safety", "See the stack canary the compiler adds",
  "Compile a function with a local buffer, with and without <code>-fstack-protector-strong</code>, and find the extra code.",
  "cdis buf.c -fstack-protector-strong | grep -E 'fs:40|__stack_chk_fail' && echo ---- && cdis buf.c | grep -c 'fs:40' || true",
  given={"buf.c": """
#include <stdio.h>
#include <string.h>
void greet(const char *name) {
    char buf[32];
    strcpy(buf, name);
    puts(buf);
}
"""},
  must=["QWORD PTR fs:40", "__stack_chk_fail", "----\n0"],
  note="On entry the function copies a secret random value (kept at <code>fs:40</code>, in thread-local storage) onto the stack between the locals and the return address. Before returning it checks the value is unchanged. A write past the end of buf would have to overwrite it first, so the program stops instead of returning to a corrupted address. Distros turn this on by default.")

E("safety", "The canary catches an overflow",
  "Copy a 100-character argument into a 16-byte buffer, in a build with canaries. What happens?",
  "gcc -O0 -fstack-protector-strong over.c -o over && ./over short && ./over $(python3 -c 'print(\"A\" * 100)')",
  given={"over.c": """
#include <stdio.h>
#include <string.h>
int main(int argc, char **argv) {
    char buf[16];
    strcpy(buf, argv[1]);            /* no length check: the bug */
    printf("copied %zu bytes\\n", strlen(buf));
    return 0;
}
"""},
  must=["copied 5 bytes", "*** stack smashing detected ***: terminated", "Aborted"], code=134,
  note="The overflow still happens, but it is caught at return and the program is killed with SIGABRT (128 + 6 = 134) instead of continuing in a corrupted state. The real fix is never to use unbounded copies: <code>snprintf</code>, or check lengths.")

E("safety", "Fortify catches it earlier",
  "Build the same bug with <code>-D_FORTIFY_SOURCE=2 -O2</code>. Which functions does the program call now?",
  "gcc -O2 -D_FORTIFY_SOURCE=2 over.c -o over && objdump -d over | grep -oE 'call.*<__[a-z]+_chk@plt>' | sed 's/.*<//' && ./over $(python3 -c 'print(\"A\" * 100)')",
  given={"over.c": """
#include <stdio.h>
#include <string.h>
int main(int argc, char **argv) {
    char buf[16];
    strcpy(buf, argv[1]);
    printf("copied %zu bytes\\n", strlen(buf));
    return 0;
}
"""},
  must=["__stpcpy_chk@plt>", "__printf_chk@plt>", "*** buffer overflow detected ***: terminated"], code=134,
  note="The compiler knows buf is 16 bytes, so it swaps in checking versions that are told the size and stop before writing past it. strcpy followed by strlen became one <code>stpcpy</code> (it returns the end of the string, so the length is free), and printf became <code>__printf_chk</code>, which refuses dangerous format strings.")

E("safety", "Stacks are not executable",
  "Check the <code>GNU_STACK</code> segment of a normal build and of one built with <code>-z execstack</code>.",
  "gcc hi.c -o a && gcc -z execstack hi.c -o b 2>/dev/null && readelf -lW a | grep GNU_STACK | awk '{print \"normal:\", $7}' && readelf -lW b | grep GNU_STACK | awk '{print \"execstack:\", $7}'",
  given={"hi.c": "int main(void) { return 0; }\n"},
  must=["normal: RW", "execstack: RWE"],
  note="The CPU's NX bit (no-execute) lets the kernel mark the stack and heap as data only. Code injected into a buffer there cannot run. Old exploits relied on that; modern attacks have to reuse code that already exists, which is much harder.")

E("safety", "Address randomization (ASLR)",
  "Print where the stack is mapped twice, then twice more with randomization turned off for that run.",
  "a=$(grep stack /proc/self/maps); b=$(grep stack /proc/self/maps); [ \"$a\" = \"$b\" ] && echo same || echo different; a=$(setarch -R grep stack /proc/self/maps); b=$(setarch -R grep stack /proc/self/maps); [ \"$a\" = \"$b\" ] && echo same || echo different",
  must="different\nsame",
  note="Every run gets a different stack, heap, library and (for PIE builds) program address, so an attacker cannot know where anything is. <code>setarch -R</code> (and gdb, by default) turns it off for one process, which is why debugging sessions show the same addresses every time.")

E("safety", "PIE: the program itself moves too",
  "Compare the ELF type of a default gcc build and a <code>-no-pie</code> build.",
  "gcc hi.c -o pie && gcc -no-pie hi.c -o nopie && readelf -h pie | grep Type && readelf -h nopie | grep Type",
  given={"hi.c": "int main(void) { return 0; }\n"},
  must=["DYN (Position-Independent Executable file)", "EXEC (Executable file)"],
  note="A position-independent executable uses rip-relative addresses everywhere, so the loader can put it anywhere. Most of this guide uses <code>-no-pie</code> so addresses stay simple; real distro binaries are PIE.")

E("safety", "AddressSanitizer finds the bug for you",
  "Build an off-by-one heap read with <code>-fsanitize=address</code> and run it.",
  "gcc -g -fsanitize=address oob.c -o oob && ./oob 2>&1 | grep -E 'ERROR: AddressSanitizer|READ of size|oob.c:' | sed 's/==[0-9]*==//; s/0x[0-9a-f]*/ADDR/g' | head -3",
  given={"oob.c": """
#include <stdlib.h>
int main(void) {
    int *a = malloc(4 * sizeof(int));
    for (int i = 0; i < 4; i++) a[i] = i;
    int bad = a[4];                  /* one past the end */
    free(a);
    return bad;
}
"""},
  must=["ERROR: AddressSanitizer: heap-buffer-overflow", "READ of size 4", "oob.c:5"],
  note="ASan puts poisoned 'red zones' around every allocation and checks each memory access, at about twice the run time. Run your tests with it: it turns silent memory corruption into a report with the exact line. (I replaced addresses and the process id with placeholders so the output is the same every run.)")
