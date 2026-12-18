LUAU = -lLuau.Compiler -lLuau.Bytecode -lLuau.Ast -lLuau.VM -lLuau.Common
chore: chore.cpp runner.luau
	g++ -std=c++26 -O2 -Wall -Wextra -no-pie -I/usr/include/Luau chore.cpp -o chore $(LUAU)
test: chore
	luau-analyze runner.luau test.luau && luau test.luau && python3 ../accept.py chore ./chore
.PHONY: test
