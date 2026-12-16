// Built twice with ThreadSanitizer: -DORDER=relaxed must be reported, release/acquire must be clean.
#include <atomic>
#include <cstdio>
#include <thread>
int data; std::atomic<bool> ready{false};
int main() {
#ifdef BROKEN
    constexpr auto st = std::memory_order_relaxed, ld = std::memory_order_relaxed;
#else
    constexpr auto st = std::memory_order_release, ld = std::memory_order_acquire;
#endif
    std::thread t([&] { data = 42; ready.store(true, st); });
    while (!ready.load(ld)) {}
    std::printf("%d\n", data);
    t.join();
}
