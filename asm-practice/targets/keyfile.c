// flags: -O2 -s
// Level 4: where does it look for its key? Watch it talk to the kernel.
#include <stdio.h>
#include <string.h>
int main(void) {
    char buf[64] = {0};
    FILE *f = fopen(".cfg/unlock.key", "r");
    if (!f) { puts("No key file."); return 1; }
    fgets(buf, sizeof buf, f);
    fclose(f);
    puts(strncmp(buf, "MAGIC", 5) == 0 ? "Unlocked!" : "Bad key.");
    return 0;
}
