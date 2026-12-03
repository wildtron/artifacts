# Stage 1: bits and numbers. Stage 2: gates to a CPU. Stage 3: how a real CPU sees code.

# ---------------------------------------------------------------- bits
E("bits", "One number, three spellings",
  "Print 10, 255, 256 and 4096 in decimal, hex and binary. Before you run it, guess which ones look round in hex.",
  "python3 nums.py",
  files={"nums.py": """
for n in (10, 255, 256, 4096):
    print(n, hex(n), bin(n))
"""},
  must=["255 0xff 0b11111111", "4096 0x1000"],
  note="One hex digit is exactly four bits, so hex is binary in short form. 255 is the biggest byte (eight 1 bits); 256 needs a ninth bit.")

E("bits", "Negative numbers are just bit patterns",
  "Show -1, -2, -128 and 127 as 8-bit two's complement patterns. Then read the pattern <code>10000000</code> as unsigned and as signed.",
  "python3 twos.py",
  files={"twos.py": """
for n in (-1, -2, -128, 127):
    print(f"{n:5} -> {n & 0xff:08b}")
b = 0b10000000
print("unsigned", b, "signed", b - 256 if b & 0x80 else b)
"""},
  must=["   -1 -> 11111111", " -128 -> 10000000", "unsigned 128 signed -128"],
  hint="Two's complement of x is: flip every bit, then add 1. <code>x &amp; 0xff</code> keeps the low 8 bits.",
  note="The CPU has no idea whether a byte is signed. The same add works for both; only the way you read the result (and which flags you check) differs.")

E("bits", "Adding past the top wraps around",
  "In 8 bits, add 200 + 100 as unsigned, and 100 + 50 as signed. Print what an 8-bit register would hold.",
  "python3 wrap.py",
  files={"wrap.py": """
import ctypes
print("200 + 100 unsigned =", ctypes.c_uint8(200 + 100).value)
print("100 + 50  signed   =", ctypes.c_int8(100 + 50).value)
"""},
  must=["unsigned = 44", "signed   = -106"],
  note="300 - 256 = 44: the carry out of bit 7 is lost (the CPU keeps it in the carry flag, CF). 150 does not fit in -128..127, so it reads as 150 - 256 = -106 (the overflow flag, OF, catches this).")

E("bits", "Little-endian: the small end comes first",
  "Write the 32-bit number <code>0x11223344</code> to a file the way an x86 CPU stores it, then dump the bytes.",
  "python3 endian.py && xxd num.bin",
  files={"endian.py": """
import struct
open("num.bin", "wb").write(struct.pack("<I", 0x11223344))  # < means little-endian
"""},
  must="00000000: 4433 2211",
  note="x86-64, ARM64 and RISC-V Linux are all little-endian: the lowest byte sits at the lowest address. Network byte order (in packet headers) is big-endian, which is why <code>htons</code> exists.")

E("bits", "Text is numbers too",
  "Dump the bytes of the text <code>Hi!</code> followed by a newline. Which byte is the newline?",
  "printf 'Hi!\\n' | xxd",
  must="4869 210a",
  note="ASCII: H = 0x48, i = 0x69, ! = 0x21, newline = 0x0a (10). Every string you print from assembly is just these bytes in memory.")

E("bits", "UTF-8 uses more than one byte",
  "Dump the bytes of <code>é</code> and <code>€</code>. How many bytes each?",
  "printf 'é€' | xxd",
  must="c3a9 e282 ac",
  note="é takes 2 bytes, € takes 3. So in assembly the length of a string is its byte count, not its character count.")

E("bits", "Floats are bit patterns with three parts",
  "Show the 32-bit pattern of 0.1 and of 1.0, and split 1.0 into sign, exponent and fraction. Then print 0.1 + 0.2.",
  "python3 floats.py",
  files={"floats.py": """
import struct
for x in (0.1, 1.0):
    bits = struct.unpack(">I", struct.pack(">f", x))[0]
    print(x, f"{bits:08x}", f"sign={bits >> 31} exp={(bits >> 23) & 0xff} frac={bits & 0x7fffff:#x}")
print(0.1 + 0.2)
"""},
  must=["0.1 3dcccccd", "1.0 3f800000 sign=0 exp=127 frac=0x0", "0.30000000000000004"],
  note="IEEE 754: value = (-1)<sup>sign</sup> × 1.frac × 2<sup>exp-127</sup>. 0.1 has no exact binary form, so it is rounded, and the error shows up in 0.1 + 0.2.")

E("bits", "Shifts multiply and divide by powers of two",
  "Show that shifting left by 3 multiplies by 8, and that shifting a negative number right needs care.",
  "python3 shifts.py",
  files={"shifts.py": """
print(5 << 3)               # 40
print(40 >> 3)              # 5
x = -40 & 0xff              # -40 as an unsigned byte
print(x >> 3)               # logical shift: zeros come in from the left
print((-40) >> 3)           # arithmetic shift: keeps the sign
"""},
  must=["40\n5\n27\n-5"],
  note="x86 has both: <code>shr</code> shifts in zeros (unsigned), <code>sar</code> copies the sign bit (signed). Compilers use these instead of slow divides whenever they can.")

# ---------------------------------------------------------------- logic
E("logic", "Everything from NAND",
  "Using only a <code>nand</code> function, build NOT, AND, OR and XOR. Print the truth table.",
  "python3 gates.py",
  files={"gates.py": """
def nand(a, b): return 1 - (a & b)
def NOT(a):    return nand(a, a)
def AND(a, b): return NOT(nand(a, b))
def OR(a, b):  return nand(NOT(a), NOT(b))
def XOR(a, b):
    n = nand(a, b)
    return nand(nand(a, n), nand(b, n))

print("a b and or xor")
for a in (0, 1):
    for b in (0, 1):
        print(a, b, " ", AND(a, b), " ", OR(a, b), " ", XOR(a, b))
"""},
  must=["0 1   0   1   1", "1 1   1   1   0"],
  note="A NAND gate is a few transistors. Every chip, down to the CPU running this, is built from gates like these. This is the idea behind the Nand2Tetris course.")

E("logic", "A 4-bit adder from gates",
  "Build a half adder, a full adder, then chain four full adders into a ripple-carry adder. Add 9 + 7 and 5 + 3.",
  "python3 adder.py",
  files={"adder.py": """
def XOR(a, b): return a ^ b
def AND(a, b): return a & b
def OR(a, b):  return a | b

def full_add(a, b, cin):
    s1 = XOR(a, b)
    return XOR(s1, cin), OR(AND(a, b), AND(s1, cin))   # sum, carry out

def add4(x, y):
    carry, out = 0, 0
    for i in range(4):                       # bit 0 first: the carry ripples upward
        s, carry = full_add((x >> i) & 1, (y >> i) & 1, carry)
        out |= s << i
    return out, carry

for x, y in ((9, 7), (5, 3)):
    s, c = add4(x, y)
    print(f"{x} + {y} = {s:04b} carry {c}")
"""},
  must=["9 + 7 = 0000 carry 1", "5 + 3 = 1000 carry 0"],
  note="9 + 7 = 16 does not fit in 4 bits, so the sum is 0000 and the carry is 1. A 64-bit adder is the same thing, 64 wide (real ones use faster carry-lookahead).")

E("logic", "An ALU with flags",
  "Write an 8-bit add that also returns the four flags x86 keeps: carry (CF), zero (ZF), sign (SF) and overflow (OF). Try 200+100, 100+50, 1+255 and 3+4.",
  "python3 alu.py",
  files={"alu.py": """
def add8(a, b):
    r = (a + b) & 0xff
    cf = int(a + b > 0xff)                          # unsigned result did not fit
    zf = int(r == 0)
    sf = r >> 7
    of = int((a >> 7) == (b >> 7) != (r >> 7))     # two same-sign inputs, other-sign result
    return r, dict(CF=cf, ZF=zf, SF=sf, OF=of)

for a, b in ((200, 100), (100, 50), (1, 255), (3, 4)):
    print(a, "+", b, "->", *add8(a, b))
"""},
  must=["200 + 100 -> 44 {'CF': 1, 'ZF': 0, 'SF': 0, 'OF': 0}",
        "100 + 50 -> 150 {'CF': 0, 'ZF': 0, 'SF': 1, 'OF': 1}",
        "1 + 255 -> 0 {'CF': 1, 'ZF': 1, 'SF': 0, 'OF': 0}"],
  note="Every conditional jump on x86 reads these flags. <code>jb</code> (below) means CF=1: unsigned less-than. <code>jl</code> (less) means SF≠OF: signed less-than. Same add, different reading.")

E("logic", "A tiny CPU",
  "Write an emulator for a toy CPU with one register (the accumulator), 16 memory cells and five instructions: LOAD addr, ADD addr, STORE addr, JNZ addr (jump if the accumulator is not zero) and HALT. Run a program that computes 6 × 7 by adding 6 seven times.",
  "python3 cpu.py",
  files={"cpu.py": """
LOAD, ADD, STORE, JNZ, HALT, SUB = range(6)

def run(prog, mem):
    pc, acc, steps = 0, 0, 0
    while True:
        op, arg = prog[pc]                        # fetch
        pc += 1
        steps += 1
        if op == LOAD:    acc = mem[arg]          # decode + execute
        elif op == ADD:   acc = (acc + mem[arg]) & 0xff
        elif op == SUB:   acc = (acc - mem[arg]) & 0xff
        elif op == STORE: mem[arg] = acc
        elif op == JNZ:   pc = arg if acc else pc
        elif op == HALT:  return steps

# mem[0]=6 (a), mem[1]=7 (counter), mem[2]=0 (result), mem[3]=1 (constant one)
mem = [6, 7, 0, 1] + [0] * 12
prog = [
    (LOAD, 2), (ADD, 0), (STORE, 2),   # result += a
    (LOAD, 1), (SUB, 3), (STORE, 1),   # counter -= 1
    (JNZ, 0),                          # loop while counter != 0
    (HALT, 0),
]
steps = run(prog, mem)
print("result", mem[2], "in", steps, "steps")
"""},
  hint="Keep a program counter (pc). Each step: fetch the instruction at pc, add 1 to pc, then do what the instruction says. A jump just sets pc.",
  must="result 42 in 50 steps",
  note="That loop (fetch, decode, execute, move the program counter) is what every CPU does billions of times a second. I added SUB because counting down needs it. Real CPUs overlap many instructions at once (stage 21), but the result must look as if they ran one by one.")

E("logic", "Machine code is just bytes",
  "Write a two-pass assembler for the toy CPU: it turns text like <code>loop: LOAD res</code> into bytes (high 4 bits = opcode, low 4 bits = address) and resolves labels. Print the bytes in hex.",
  "python3 toyasm.py",
  files={"toyasm.py": """
OPS = {"LOAD": 0, "ADD": 1, "STORE": 2, "JNZ": 3, "HALT": 4, "SUB": 5}
SRC = '''
loop:  LOAD res
       ADD a
       STORE res
       LOAD n
       SUB one
       STORE n
       JNZ loop
       HALT
'''
DATA = {"a": 0, "n": 1, "res": 2, "one": 3}     # memory addresses of the variables

lines = [l.split() for l in SRC.strip().splitlines()]
labels, code, pc = {}, [], 0
for parts in lines:                         # pass 1: where does each label point?
    if parts[0].endswith(":"):
        labels[parts[0][:-1]] = pc
        parts.pop(0)
    pc += 1
for parts in lines:                         # pass 2: emit bytes
    op = parts[0] if parts[0] in OPS else parts[1]
    arg = parts[-1] if parts[-1] not in OPS else "0"
    addr = labels.get(arg, DATA.get(arg, 0))
    code.append(OPS[op] << 4 | addr)
print(bytes(code).hex(" "))
"""},
  must="02 10 22 01 53 21 30 40",
  note="Real assemblers (NASM, GNU as) do the same job: turn names into numbers, work out where each label lands, then write bytes. Labels used before they are defined are why they need two passes.")

# ---------------------------------------------------------------- mach
E("mach", "See the bytes NASM makes",
  "Assemble the given file with a listing (<code>-l</code>) and read the machine code next to each line.",
  "nasm -f elf64 exit.asm -l exit.lst && cut -c8- exit.lst",
  given={"exit.asm": """
section .text
global _start
_start:
    mov eax, 60
    mov edi, 0
    syscall
"""},
  must=["B83C000000", "BF00000000", "0F05"],
  note="<code>B8</code> means 'mov a 32-bit value into eax'; the value 60 (0x3C) follows, little-endian. <code>BF</code> is the same for edi: the register is part of the opcode byte. <code>0F 05</code> is <code>syscall</code>.")

E("mach", "One instruction, many sizes",
  "Assemble these five ways to put 1 in a register and compare their lengths.",
  "nasm -f elf64 sizes.asm -l sizes.lst && cut -c8- sizes.lst",
  given={"sizes.asm": """
    mov rax, 1
    mov eax, 1
    mov ax, 1
    mov al, 1
    xor eax, eax
    mov rax, 0x1122334455667788
"""},
  must=["B801000000", "66B80100", "B001", "31C0", "48B8887766554433"],
  note="NASM shrinks <code>mov rax, 1</code> to the 5-byte <code>mov eax, 1</code>, because writing a 32-bit register clears the top half anyway. <code>66</code> is the 16-bit prefix, <code>48</code> (REX.W) asks for 64 bits. <code>xor eax, eax</code> is the shortest way to make zero, so compilers use it everywhere.")

E("mach", "Disassemble raw bytes",
  "You are given eight bytes of machine code and no source. Disassemble them.",
  "printf '\\x48\\x31\\xc0\\x48\\xff\\xc0\\x0f\\x05' > code.bin && objdump -D -b binary -m i386:x86-64 -M intel code.bin | tail -3",
  must=["xor    rax,rax", "inc    rax", "syscall"],
  note="This is the reverse engineer's starting point: bytes in, instructions out. The same bytes read as 32-bit code would decode differently, so you must know the mode.")

E("mach", "Registers inside registers",
  "Put <code>0x1122334455667788</code> in rax, then look at eax, ax, ah and al with gdb. Then write <code>mov eax, 1</code> and look at rax again.",
  "nasm -f elf64 -g -F dwarf regs.asm -o regs.o && ld -o regs regs.o && gdb -q -batch -ex 'break before' -ex 'break after' -ex run -ex 'p/x $rax' -ex 'p/x $eax' -ex 'p/x $ax' -ex 'p/x $ah' -ex 'p/x $al' -ex continue -ex 'p/x $rax' ./regs 2>&1 | grep '^\\$'",
  files={"regs.asm": """
section .text
global _start
_start:
    mov rax, 0x1122334455667788
before:
    mov eax, 1          ; writing a 32-bit register zeroes the top 32 bits
after:
    mov eax, 60
    xor edi, edi
    syscall
"""},
  must=["$1 = 0x1122334455667788", "$2 = 0x55667788", "$3 = 0x7788", "$4 = 0x77", "$5 = 0x88", "$6 = 0x1"],
  note="rax (64) contains eax (32) contains ax (16), which splits into ah and al (8). Writing eax clears the top half of rax; writing ax or al does not touch the rest. That rule trips up everyone once.")
