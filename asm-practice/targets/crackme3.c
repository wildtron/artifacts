// flags: -O1 -s -fno-inline
// Level 3: no library compare to spy on. Each character is checked with arithmetic.
#include <stdio.h>
static const unsigned char tab[] = {107, 44, 39, 100, 128, 117, 126, 103};
static int check(const char *s) {
    int i;
    for (i = 0; i < (int)sizeof tab; i++)
        if (!s[i] || (unsigned char)((s[i] ^ 0x13) + i) != tab[i]) return 0;
    return s[i] == 0;
}
int main(int argc, char **argv) {
    if (argc != 2) { puts("usage: crackme3 PASSWORD"); return 2; }
    puts(check(argv[1]) ? "Correct!" : "Wrong.");
    return 0;
}
