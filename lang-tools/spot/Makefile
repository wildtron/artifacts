CFLAGS ?= -O2 -g
spot: spot.c
	$(CC) -std=gnu23 -Wall -Wextra -Wconversion -Wshadow $(CFLAGS) spot.c -o $@
clean:
	rm -f spot
.PHONY: clean
