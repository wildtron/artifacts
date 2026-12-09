# Builds into ../build/c. Needs a C23 compiler (GCC 14 or newer).
CFLAGS ?= -std=c23 -Wall -Wextra -O2 -g
OUT = ../build/c

$(OUT)/myless: myless.c tui.c tui.h
	mkdir -p $(OUT)
	$(CC) $(CFLAGS) myless.c tui.c -o $@
