; Claims about raw x86-64 Linux: exit code is a bit per claim that failed (0 = all held).
; Run as: entry a b     (argc must be 3)
global _start
section .text
_start:
    xor ebp, ebp                ; failures
    cmp qword [rsp], 3          ; 1: argc is at the top of the stack
    je .a
    or ebp, 1
.a: test rsp, 15                ; 2: the stack is 16-byte aligned here
    jz .b
    or ebp, 2
.b: mov rbx, 0x1234
    mov rcx, 0x5555
    mov r11, 0x6666
    mov eax, 1                  ; write(-1, ...): a bad descriptor
    mov edi, -1
    mov rsi, rsp
    mov edx, 1
    syscall
    cmp rax, -9                 ; 4: the error comes back as -errno (EBADF is 9)
    je .c
    or ebp, 4
.c: cmp rcx, 0x5555             ; 8: syscall destroyed rcx and r11
    je .bad
    cmp r11, 0x6666
    jne .d
.bad: or ebp, 8
.d: cmp rbx, 0x1234             ; 16: control: rbx survived
    je .e
    or ebp, 16
.e: mov eax, 60
    mov edi, ebp
    syscall
