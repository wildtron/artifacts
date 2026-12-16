// Built with AddressSanitizer: -DBROKEN keeps a pointer into a vector that grew.
#include <cstdio>
#include <vector>
int main() {
    std::vector<int> v{1}; v.shrink_to_fit();
#ifdef BROKEN
    int *p = &v[0]; for (int i = 0; i < 100; i++) v.push_back(i); std::printf("%d\n", *p);
#else
    for (int i = 0; i < 100; i++) v.push_back(i); std::printf("%d\n", v[0]);
#endif
}
