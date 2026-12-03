// flags: -O2 -s
// Level 2: the password is not stored as plain text, but it is decoded before the compare.
#include <stdio.h>
#include <string.h>
static const unsigned char enc[] = {0x3c, 0x33, 0x28, 0x3f, 0x3c, 0x36, 0x23, 0};
int main(int argc, char **argv) {
    char key[sizeof enc];
    if (argc != 2) { puts("usage: crackme2 PASSWORD"); return 2; }
    for (size_t i = 0; i < sizeof enc; i++) key[i] = enc[i] ? enc[i] ^ 0x5a : 0;
    if (strcmp(argv[1], key) == 0) { puts("Correct!"); return 0; }
    puts("Wrong.");
    return 1;
}
