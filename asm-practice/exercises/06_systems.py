# Stage 18: talking to the kernel. 19: threads and atomics. 20: bare metal.

# ---------------------------------------------------------------- os
E("os", "Create and write a file",
  "Open <code>out.txt</code> for writing (create it, empty it if it exists), write a line, close it. Then <code>cat</code> it.",
  "asm file.asm && cat out.txt",
  files={"file.asm": """
section .rodata
path:   db "out.txt", 0
text:   db "written by syscalls", 10
O_WRONLY equ 1
O_CREAT  equ 0x40
O_TRUNC  equ 0x200

section .text
global _start
_start:
    mov eax, 2                      ; open(path, flags, mode)
    mov rdi, path
    mov esi, O_WRONLY | O_CREAT | O_TRUNC
    mov edx, 0o644                  ; rw-r--r--
    syscall
    mov rbx, rax                    ; the new file descriptor (3)

    mov eax, 1                      ; write(fd, text, 20)
    mov rdi, rbx
    mov rsi, text
    mov edx, 20
    syscall

    mov eax, 3                      ; close(fd)
    mov rdi, rbx
    syscall
    xor edi, edi
    call sys_exit
%include "print.inc"
"""},
  must="written by syscalls",
  note="The C library's <code>fopen</code>, <code>fprintf</code> and <code>fclose</code> end up as exactly these three calls (plus buffering). The flag values come from the kernel headers: <code>grep -r O_CREAT /usr/include/asm-generic/fcntl.h</code>.")

E("os", "Errors are negative numbers",
  "Try to open a file that does not exist and print what the kernel returns.",
  "asm err.asm",
  files={"err.asm": """
section .rodata
path:   db "no/such/file", 0

section .text
global _start
_start:
    mov eax, 2
    mov rdi, path
    xor esi, esi                    ; O_RDONLY
    syscall
    mov rdi, rax
    call print_i64                  ; -2 is -ENOENT
    call print_nl
    xor edi, edi
    call sys_exit
%include "print.inc"
"""},
  must="-2",
  note="Raw system calls return -errno on failure (anything from -4095 to -1). The C wrapper turns that into -1 and stores the number in <code>errno</code>. <code>errno -l</code> or <code>/usr/include/asm-generic/errno-base.h</code> lists them: 2 is ENOENT, 'no such file or directory'.")

E("os", "Ask the kernel for memory with mmap",
  "Map one 4096-byte page of fresh memory, write a message into it, print it, and unmap it.",
  "asm mmap.asm",
  files={"mmap.asm": """
section .text
global _start
_start:
    mov eax, 9                      ; mmap(addr, len, prot, flags, fd, offset)
    xor edi, edi                    ; let the kernel choose the address
    mov esi, 4096
    mov edx, 3                      ; PROT_READ | PROT_WRITE
    mov r10d, 0x22                  ; MAP_PRIVATE | MAP_ANONYMOUS (4th arg is r10, not rcx!)
    mov r8, -1                      ; no file
    xor r9d, r9d
    syscall
    mov rbx, rax

    mov dword [rbx], 'page'         ; NASM stores the characters in order
    mov word [rbx + 4], ` \\n`       ; backquotes allow \\n
    mov rdi, rbx
    mov esi, 6
    call print_str

    mov eax, 11                     ; munmap(addr, len)
    mov rdi, rbx
    mov esi, 4096
    syscall
    xor edi, edi
    call sys_exit
%include "print.inc"
"""},
  must="page",
  note="<code>malloc</code> gets its memory this way (big blocks with mmap, small ones from a heap grown with <code>brk</code>). Note the one difference from the C calling convention: syscalls take the 4th argument in r10, because <code>syscall</code> itself overwrites rcx.")

E("os", "fork: one process becomes two",
  "Fork. The child prints a line and exits with 7; the parent waits for it and prints the child's exit code.",
  "asm fork.asm",
  files={"fork.asm": """
default rel
section .rodata
kid:    db "child: hello", 10, 0
par:    db "parent: child exited with ", 0

section .bss
status: resd 1

section .text
global _start
_start:
    mov eax, 57                     ; fork()
    syscall
    test rax, rax
    jnz .parent                     ; parent gets the child's pid; the child gets 0
    mov rdi, kid
    call print_cstr
    mov edi, 7
    call sys_exit
.parent:
    mov rdi, rax                    ; wait4(pid, &status, 0, NULL)
    mov rsi, status
    xor edx, edx
    xor r10d, r10d
    mov eax, 61
    syscall
    mov rdi, par
    call print_cstr
    movzx edi, byte [status + 1]    ; exit code lives in bits 8-15 of status
    call print_u64
    call print_nl
    xor edi, edi
    call sys_exit
%include "print.inc"
"""},
  must="child: hello\nparent: child exited with 7",
  note="After <code>fork</code>, both processes run the next instruction with the same memory contents; only rax differs. That is how every shell starts every command: fork, then the child calls execve.")

E("os", "execve: become another program",
  "Replace the running program with <code>/bin/echo from execve</code>. Nothing after the call runs if it works.",
  "asm exec.asm",
  files={"exec.asm": """
section .rodata
path:   db "/bin/echo", 0
a1:     db "from", 0
a2:     db "execve", 0
failed: db "execve failed", 10, 0

section .data
argv:   dq path, a1, a2, 0          ; argv array, ends with a null pointer

section .text
global _start
_start:
    mov eax, 59                     ; execve(path, argv, envp)
    mov rdi, path
    mov rsi, argv
    xor edx, edx                    ; no environment
    syscall
    mov rdi, failed                 ; only reached on error
    call print_cstr
    mov edi, 1
    call sys_exit
%include "print.inc"
"""},
  must="from execve",
  note="execve keeps the process (same pid, same open files) but throws away all its memory and loads the new program. fork + execve + wait is the whole story of how programs start other programs.")

E("os", "Catch a signal",
  "Install a handler for SIGUSR1 with <code>rt_sigaction</code>, send the signal to yourself, and print a line in the handler and another after it returns.",
  "asm sig.asm",
  files={"sig.asm": """
SIGUSR1     equ 10
SA_RESTORER equ 0x04000000

section .rodata
got:    db "handler: got signal ", 0
back:   db "main: back after the handler", 10, 0

section .data
act:    dq handler                  ; struct kernel_sigaction
        dq SA_RESTORER              ; flags
        dq restorer                 ; where the handler returns to
        dq 0                        ; signals to block while handling: none

section .text
global _start
_start:
    mov eax, 13                     ; rt_sigaction(sig, &act, NULL, sizeof mask)
    mov edi, SIGUSR1
    mov rsi, act
    xor edx, edx
    mov r10d, 8
    syscall

    mov eax, 39                     ; getpid()
    syscall
    mov rdi, rax
    mov esi, SIGUSR1
    mov eax, 62                     ; kill(pid, SIGUSR1)
    syscall

    mov rdi, back
    call print_cstr
    xor edi, edi
    call sys_exit

handler:                            ; called like a function: rdi = signal number
    push rdi
    mov rdi, got
    call print_cstr
    pop rdi
    call print_u64
    call print_nl
    ret                             ; returns into restorer

restorer:
    mov eax, 15                     ; rt_sigreturn: restore registers and carry on
    syscall
%include "print.inc"
"""},
  must="handler: got signal 10\nmain: back after the handler",
  note="The kernel saves all registers on the user stack, sets up a fake call to the handler, and makes the handler 'return' into the restorer, whose rt_sigreturn puts the saved registers back. libc supplies the restorer for you when you use <code>sigaction</code>.")

E("os", "What the kernel puts on the stack",
  "From <code>_start</code>, skip argc, argv and the environment to reach the auxiliary vector. Print the page size (AT_PAGESZ, type 6) and the entry point (AT_ENTRY, type 9).",
  "asm auxv.asm",
  files={"auxv.asm": """
section .text
global _start
_start:
    mov rbx, rsp
    mov rax, [rbx]                  ; argc
    lea rbx, [rbx + 8 + rax*8 + 8]  ; skip argc, argv[], and argv's null
.env:
    cmp qword [rbx], 0              ; walk envp[] to its null
    lea rbx, [rbx + 8]
    jne .env
.aux:                               ; pairs of (type, value) until type 0
    mov rax, [rbx]
    test rax, rax
    jz .done
    cmp rax, 6
    je .show
    cmp rax, 9
    jne .next
.show:
    mov rdi, [rbx + 8]
    call print_hex
    call print_nl
.next:
    add rbx, 16
    jmp .aux
.done:
    xor edi, edi
    call sys_exit
%include "print.inc"
"""},
  must="0x1000\n0x401000",
  note="The auxiliary vector is how the kernel tells a new program about its world: page size, where its program headers are, its entry point, a pointer to 16 random bytes (used for the stack canary), the vDSO address and more. <code>LD_SHOW_AUXV=1 /bin/true</code> prints it.")

# ---------------------------------------------------------------- conc
THREADS = """
#include <pthread.h>
#include <stdio.h>
#define N 5000000
"""

E("conc", "A data race loses updates",
  "Two threads each add 1 to a shared counter five million times, with no lock. Is the total ten million?",
  "gcc -O1 -pthread race.c -o race && ./race",
  given={"race.c": THREADS + """
volatile long counter;              /* volatile: really load and store every time */
pthread_barrier_t go;               /* both threads start together, so they overlap */
void *work(void *arg) {
    pthread_barrier_wait(&go);
    for (long i = 0; i < N; i++) counter++;
    return 0;
}
int main(void) {
    pthread_t a, b;
    pthread_barrier_init(&go, 0, 2);
    pthread_create(&a, 0, work, 0);
    pthread_create(&b, 0, work, 0);
    pthread_join(a, 0);
    pthread_join(b, 0);
    puts(counter == 2L * N ? "total is 10000000" : "lost updates: total is less than 10000000");
    return 0;
}
"""},
  must="lost updates",
  note="<code>counter++</code> is a load, an add and a store. If both threads load the same value, both store value + 1 and one update is lost. The exact total changes every run, so this page shows only whether it fell short.")

E("conc", "Fix it with lock add",
  "Write <code>atomic_inc(long *p)</code> in assembly with the <code>lock</code> prefix and use it from both threads.",
  "nasm -f elf64 inc.asm -o inc.o && gcc -O1 -pthread race2.c inc.o -o race2 && ./race2",
  given={"race2.c": THREADS + """
void atomic_inc(long *p);
long counter;
void *work(void *arg) { for (long i = 0; i < N; i++) atomic_inc(&counter); return 0; }
int main(void) {
    pthread_t a, b;
    pthread_create(&a, 0, work, 0);
    pthread_create(&b, 0, work, 0);
    pthread_join(a, 0);
    pthread_join(b, 0);
    printf("total is %ld\\n", counter);
    return 0;
}
"""},
  files={"inc.asm": """
section .text
global atomic_inc
atomic_inc:
    lock inc qword [rdi]            ; read-modify-write as one indivisible step
    ret
"""},
  must="total is 10000000",
  note="<code>lock</code> makes the CPU own the cache line for the whole read-modify-write, so no other core can sneak in. It costs roughly 20 cycles instead of 1, and more when cores fight over the same line.")

E("conc", "A spinlock from xchg",
  "Write <code>spin_lock</code> and <code>spin_unlock</code> in assembly, then protect a plain <code>counter++</code> with them.",
  "nasm -f elf64 spin.asm -o spin.o && gcc -O1 -pthread lock.c spin.o -o lock && ./lock",
  given={"lock.c": """
#include <pthread.h>
#include <stdio.h>
#define N 1000000
void spin_lock(int *l);
void spin_unlock(int *l);
int lk;
long counter;
void *work(void *arg) {
    for (long i = 0; i < N; i++) { spin_lock(&lk); counter++; spin_unlock(&lk); }
    return 0;
}
int main(void) {
    pthread_t a, b;
    pthread_create(&a, 0, work, 0);
    pthread_create(&b, 0, work, 0);
    pthread_join(a, 0);
    pthread_join(b, 0);
    printf("total is %ld\\n", counter);
    return 0;
}
"""},
  files={"spin.asm": """
section .text
global spin_lock, spin_unlock
spin_lock:
    mov eax, 1
.try:
    xchg eax, [rdi]                 ; swap in 1; xchg with memory is always locked
    test eax, eax
    jz .got                         ; it was 0: the lock is ours
.wait:
    pause                           ; tell the CPU we are spinning (saves power, helps the other thread)
    cmp dword [rdi], 0              ; read-only spin until it looks free
    jne .wait
    mov eax, 1
    jmp .try
.got:
    ret

spin_unlock:
    mov dword [rdi], 0              ; a plain store is enough on x86 to release
    ret
"""},
  must="total is 2000000",
  note="Spinning on a plain read (not on xchg) keeps the cache line shared until the lock is released, instead of bouncing it between cores. A plain store can release the lock because x86 never reorders a store before earlier loads and stores. Real mutexes spin briefly, then sleep in the kernel with <code>futex</code>.")

E("conc", "Compare-and-swap",
  "Use <code>lock cmpxchg</code> twice: once when memory holds the expected value (it swaps), once when it does not (it fails and loads the current value).",
  "asm cas.asm",
  files={"cas.asm": """
default rel
section .data
v:  dq 5

section .text
global _start
_start:
    mov eax, 5                      ; expected
    mov ecx, 9                      ; new value
    lock cmpxchg [v], rcx           ; if [v] == rax: [v] = rcx, ZF = 1; else rax = [v], ZF = 0
    setz dil
    movzx edi, dil
    call print_u64                  ; 1: it swapped
    mov edi, ' '
    call print_char
    mov eax, 5                      ; expect 5 again, but v is now 9
    mov ecx, 1
    lock cmpxchg [v], rcx
    setz bl
    mov rdi, rax                    ; the value it actually found
    call print_u64
    mov edi, ' '
    call print_char
    movzx edi, bl
    call print_u64                  ; 0: it failed
    call print_nl
    xor edi, edi
    call sys_exit
%include "print.inc"
"""},
  must="1 9 0",
  note="Compare-and-swap is the building block of lock-free code: read, compute a new value, CAS it in, and retry if someone else changed it first. ARM64 has the same thing as <code>cas</code> or as a load-exclusive/store-exclusive loop.")

E("conc", "What C11 atomics compile to",
  "Compile four atomic operations and match each to its instruction.",
  "cdis at.c",
  given={"at.c": """
#include <stdatomic.h>
atomic_long x;
void add(void)        { atomic_fetch_add(&x, 1); }
long add_get(void)    { return atomic_fetch_add(&x, 1); }
void store_sc(long v) { atomic_store(&x, v); }
void store_rel(long v){ atomic_store_explicit(&x, v, memory_order_release); }
int cas(long *e, long n) { return atomic_compare_exchange_strong(&x, e, n); }
"""},
  must=["lock add\tQWORD PTR \"x\"[rip], 1", "lock xadd\tQWORD PTR \"x\"[rip], rax", "xchg\trdi, QWORD PTR \"x\"[rip]", "\"store_rel\":\n\tmov\tQWORD PTR \"x\"[rip], rdi", "lock cmpxchg"],
  note="A sequentially-consistent store needs <code>xchg</code> (a full barrier); a release store is a plain <code>mov</code>, because x86's memory model is already that strong. On ARM64 the same C gives different instructions (<code>stlr</code>, <code>ldadd</code>), which is why you write atomics in C, not inline assembly, unless you have a reason.")

# ---------------------------------------------------------------- metal
SERIAL16 = """
print16:                            ; print the zero-ended string at ds:si to the serial port
    lodsb
    test al, al
    jz .done
    mov dx, 0x3f8
    out dx, al
    jmp print16
.done:
    ret
"""
POWEROFF = """
    mov al, 0x10                    ; qemu's debug-exit port: exit code (0x10 << 1) | 1 = 33
    out 0xf4, al
"""

E("metal", "A boot sector that talks",
  "Write a 512-byte boot sector that prints a line on the serial port and powers off. The BIOS loads it at 0x7c00 and jumps to it in 16-bit real mode.",
  "boot boot.asm",
  files={"boot.asm": """
bits 16
org 0x7c00                          ; the BIOS loads us here
start:
    xor ax, ax
    mov ds, ax                      ; data segment 0, so [msg] means 0:msg
    mov si, msg
    call print16
""" + POWEROFF + """
    hlt
""" + SERIAL16 + """
msg: db "Hello from the boot sector", 13, 10, 0
times 510 - ($ - $$) db 0           ; pad to 510 bytes
dw 0xaa55                           ; the two magic bytes that make it bootable
"""},
  must="Hello from the boot sector", code=33,
  note="There is no OS here: no syscalls, no C library, only the CPU, memory and I/O ports. <code>out</code> writes a byte to an I/O port; port 0x3f8 is the first serial port (COM1), which qemu connects to your terminal. In real mode an address is segment × 16 + offset, limited to about 1 MB.")

E("metal", "Load more code from the disk",
  "512 bytes is not much. Use the BIOS disk service (<code>int 0x13</code>) to load sector 2 into memory at 0x7e00 and jump there.",
  "boot stage.asm",
  files={"stage.asm": """
bits 16
org 0x7c00
start:
    xor ax, ax
    mov ds, ax
    mov es, ax
    mov ss, ax
    mov sp, 0x7c00                  ; stack grows down from just below us
    mov [drive], dl                 ; the BIOS passes the boot drive in dl: keep it,
    mov si, msg1                    ; because print16 uses dx for the port number
    call print16

    mov ah, 0x02                    ; BIOS: read sectors
    mov al, 1                       ; one sector
    mov ch, 0                       ; cylinder 0
    mov cl, 2                       ; sector 2 (sectors count from 1)
    mov dh, 0                       ; head 0
    mov dl, [drive]                 ; the drive we booted from
    mov bx, 0x7e00                  ; es:bx = where to put it
    int 0x13
    jc .fail                        ; carry flag set means it failed
    jmp stage2
.fail:
    mov si, err
    call print16
    hlt
""" + SERIAL16 + """
drive: db 0
msg1: db "stage 1: loading sector 2", 13, 10, 0
err:  db "disk read failed", 13, 10, 0
times 510 - ($ - $$) db 0
dw 0xaa55

stage2:                             ; this is sector 2, now at 0x7e00
    mov si, msg2
    call print16
""" + POWEROFF + """
msg2: db "stage 2: running from 0x7e00", 13, 10, 0
times 1024 - ($ - $$) db 0
"""},
  must="stage 1: loading sector 2\nstage 2: running from 0x7e00", code=33,
  note="Save dl first thing: my first version lost it to the print routine (which sets dx to the port number), and the read failed. This is how every bootloader starts, GRUB included: a tiny first stage loads a bigger second stage. <code>int 0x13</code> calls code in the BIOS through the interrupt table. Once you leave real mode, those BIOS services are gone and you must drive the hardware yourself.")

E("metal", "Switch to 32-bit protected mode",
  "Load a GDT with flat code and data segments, set bit 0 of cr0, far-jump into 32-bit code and print from there.",
  "boot pm.asm",
  files={"pm.asm": """
bits 16
org 0x7c00
start:
    cli                             ; no interrupts: there is no 32-bit IDT yet
    xor ax, ax
    mov ds, ax
    lgdt [gdt_ptr]
    mov eax, cr0
    or eax, 1                       ; PE: protection enable
    mov cr0, eax
    jmp 0x08:pm32                   ; far jump loads cs with the code selector

bits 32
pm32:
    mov ax, 0x10                    ; data selector for every data segment register
    mov ds, ax
    mov es, ax
    mov ss, ax
    mov esp, 0x90000
    mov esi, msg
.next:
    lodsb
    test al, al
    jz .done
    mov dx, 0x3f8
    out dx, al
    jmp .next
.done:
""" + POWEROFF + """
    hlt

align 8
gdt:
    dq 0                            ; entry 0 must be empty
    dq 0x00cf9a000000ffff           ; 0x08: code, base 0, limit 4 GB, 32-bit, ring 0
    dq 0x00cf92000000ffff           ; 0x10: data, base 0, limit 4 GB, writable
gdt_ptr:
    dw $ - gdt - 1                  ; size - 1 (the dw itself starts right after the table)
    dd gdt

msg: db "Now in 32-bit protected mode", 13, 10, 0
times 510 - ($ - $$) db 0
dw 0xaa55
"""},
  must="Now in 32-bit protected mode", code=33,
  note="The GDT (global descriptor table) describes memory segments. Modern systems make them all 'flat' (base 0, full size) and protect memory with paging instead, but the CPU still insists on the table. The far jump is needed because only a jump that loads cs switches the CPU to 32-bit decoding.")

E("metal", "All the way to 64-bit long mode",
  "Build page tables that identity-map the first 2 MB, turn on PAE, set the LME bit in the EFER register, turn on paging, and jump to 64-bit code.",
  "boot lm.asm",
  files={"lm.asm": """
bits 16
org 0x7c00
PML4 equ 0x1000                     ; four-level page tables, one page each
PDPT equ 0x2000
PD   equ 0x3000
start:
    cli
    xor ax, ax
    mov ds, ax
    mov es, ax

    mov di, PML4                    ; zero 3 pages (3 * 4096 bytes) of tables
    xor eax, eax
    mov cx, 3 * 4096 / 4
    rep stosd
    mov dword [PML4], PDPT | 3      ; present + writable, points to the next level
    mov dword [PDPT], PD | 3
    mov dword [PD], 0 | 0x83        ; present + writable + huge: one 2 MB page at 0

    mov eax, cr4
    or eax, 1 << 5                  ; PAE: 64-bit page table entries
    mov cr4, eax
    mov eax, PML4
    mov cr3, eax                    ; where the page tables are
    mov ecx, 0xC0000080             ; EFER model-specific register
    rdmsr
    or eax, 1 << 8                  ; LME: long mode enable
    wrmsr
    mov eax, cr0
    or eax, (1 << 31) | 1           ; PG + PE: paging and protection together
    mov cr0, eax
    lgdt [gdt_ptr]
    jmp 0x08:lm64                   ; a 64-bit code segment finishes the switch

bits 64
lm64:
    mov rsi, msg
.next:
    lodsb
    test al, al
    jz .done
    mov dx, 0x3f8
    out dx, al
    jmp .next
.done:
    mov rax, 0x1122334455667788     ; a real 64-bit register at last
    shr rax, 60                     ; top 4 bits: 1
    add al, '0'
    out dx, al
    mov al, 10
    out dx, al
""" + POWEROFF + """
    hlt

align 8
gdt:
    dq 0
    dq 0x00af9a000000ffff           ; 0x08: code with the L (long) bit set
gdt_ptr:
    dw $ - gdt - 1
    dd gdt

msg: db "Hello from 64-bit long mode: ", 0
times 510 - ($ - $$) db 0
dw 0xaa55
"""},
  must="Hello from 64-bit long mode: 1", code=33,
  note="Long mode cannot run without paging, so you must build page tables first. A virtual address is split into 9-bit indexes for each table level plus an offset. Using a 2 MB 'huge' page saves the last level. Every 64-bit OS kernel runs this dance (or has the bootloader or UEFI firmware do it) before its first line of C.")

E("metal", "Handle interrupts with an IDT",
  "In 32-bit protected mode, install handlers for vector 3 (breakpoint, from <code>int3</code>) and vector 0 (divide error). Trigger both.",
  "boot idt.asm",
  files={"idt.asm": """
bits 16
org 0x7c00
start:
    cli
    xor ax, ax
    mov ds, ax
    lgdt [gdt_ptr]
    mov eax, cr0
    or eax, 1
    mov cr0, eax
    jmp 0x08:pm32

bits 32
pm32:
    mov ax, 0x10
    mov ds, ax
    mov es, ax
    mov ss, ax
    mov esp, 0x90000
    lidt [idt_ptr]                  ; tell the CPU where the interrupt table is

    int3                            ; trap: handler runs, iret comes back here
    mov esi, after
    call print32

    xor edx, edx
    xor ecx, ecx
    mov eax, 1
    div ecx                         ; divide by zero: fault, vector 0
    hlt

on_bp:
    mov esi, m_bp
    call print32
    iret                            ; return to the instruction after int3

on_de:                              ; a fault returns to the failing div, so do not iret
    mov esi, m_de
    call print32
""" + POWEROFF + """
    hlt

print32:
    lodsb
    test al, al
    jz .done
    mov dx, 0x3f8
    out dx, al
    jmp print32
.done:
    ret

%macro GATE 1                       ; 32-bit interrupt gate: handler address, code selector 0x08
    dw %1 - $$ + 0x7c00             ; low 16 bits of the address (all of it, below 64 KB)
    dw 0x08
    dw 0x8e00                       ; present, ring 0, 32-bit interrupt gate
    dw 0                            ; high 16 bits of the address
%endmacro
align 8
idt:
    GATE on_de                      ; vector 0: divide error
    dq 0, 0                         ; vectors 1, 2: unused
    GATE on_bp                      ; vector 3: breakpoint
idt_ptr:
    dw $ - idt - 1
    dd idt

align 8
gdt:
    dq 0
    dq 0x00cf9a000000ffff
    dq 0x00cf92000000ffff
gdt_ptr:
    dw $ - gdt - 1
    dd gdt

m_bp:  db "int3: breakpoint handler ran", 13, 10, 0
after: db "back after iret", 13, 10, 0
m_de:  db "vector 0: caught divide error", 13, 10, 0
times 510 - ($ - $$) db 0
dw 0xaa55
"""},
  must="int3: breakpoint handler ran\nback after iret\nvector 0: caught divide error", code=33,
  note="This is the mechanism behind Linux's SIGFPE (stage 5): the CPU jumps to the kernel's vector-0 handler, which sends your process the signal. A trap (int3) returns after the instruction; a fault (divide error, page fault) returns to the same instruction so it can be retried. Debuggers set breakpoints by writing the one-byte int3 (0xCC) over your code.")
