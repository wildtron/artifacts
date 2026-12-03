// flags: -O2 -s
// Level 1: the password is a plain string in the binary.
#include <stdio.h>
#include <string.h>
int main(int argc, char **argv) {
    if (argc != 2) { puts("usage: crackme1 PASSWORD"); return 2; }
    if (strcmp(argv[1], "opensesame42") == 0) { puts("Correct!"); return 0; }
    puts("Wrong.");
    return 1;
}
