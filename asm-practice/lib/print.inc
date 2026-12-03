; print.inc: small output helpers for the exercises. Put  %include "print.inc"  at the
; END of your file (the asm helper finds it). They follow the System V rules: argument in
; rdi (and rsi), and they may change rax, rcx, rdx, rsi, rdi, r8-r11. Nothing else.
;   print_str  rdi=address rsi=length     print_cstr rdi=address of a zero-ended string
;   print_u64  rdi (unsigned, decimal)    print_i64  rdi (signed, decimal)
;   print_hex  rdi (as 0x...)             print_char dil       print_nl      sys_exit rdi
section .text

print_str:                  ; write(1, rdi, rsi)
    mov rdx, rsi
    mov rsi, rdi
    mov eax, 1
    mov edi, 1
    syscall
    ret

print_cstr:                 ; find the zero byte, then print_str
    mov rsi, rdi
.scan:
    cmp byte [rsi], 0
    je .found
    inc rsi
    jmp .scan
.found:
    sub rsi, rdi
    jmp print_str

print_char:                 ; one byte, stored just below rsp (the 128-byte red zone)
    mov [rsp-1], dil
    lea rdi, [rsp-1]
    mov esi, 1
    jmp print_str

print_nl:
    mov edi, 10
    jmp print_char

print_u64:                  ; digits come out last-first, so fill a buffer downwards
    mov rax, rdi
    lea r8, [rsp-1]         ; where the last digit goes
    mov rsi, r8
    mov ecx, 10
.next:
    xor edx, edx            ; div divides rdx:rax, so rdx must be 0
    div rcx                 ; rax = quotient, rdx = remainder (the next digit)
    add dl, '0'
    mov [rsi], dl
    dec rsi
    test rax, rax
    jnz .next
    inc rsi                 ; first digit
    mov rdx, r8
    sub rdx, rsi
    inc rdx                 ; length
    mov eax, 1
    mov edi, 1
    syscall
    ret

print_i64:
    test rdi, rdi
    jns print_u64           ; not negative: same as unsigned
    push rdi
    mov edi, '-'
    call print_char
    pop rdi
    neg rdi
    jmp print_u64

print_hex:
    lea r8, [rsp-1]
    mov rsi, r8
.next:
    mov eax, edi
    and eax, 15
    lea rcx, [rel .digits]
    mov al, [rcx + rax]
    mov [rsi], al
    dec rsi
    shr rdi, 4
    jnz .next
    mov word [rsi-1], '0x'  ; rsi points just before the first digit
    dec rsi
    mov rdx, r8
    sub rdx, rsi
    inc rdx
    mov eax, 1
    mov edi, 1
    syscall
    ret
.digits: db "0123456789abcdef"

sys_exit:                   ; exit(rdi)
    mov eax, 60
    syscall
