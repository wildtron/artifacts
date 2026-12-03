# Assembly toolbox: every tool the study guide uses, pinned so the expected output never drifts.
FROM debian:trixie-slim@sha256:8aa5a7bf5a1955bddbe7d74fcdd0b91ab30e74362a8b73af672b0481b35b44a0
# Packages come from a fixed Debian snapshot, so a rebuild next year gets the same versions.
RUN echo 'deb [check-valid-until=no] http://snapshot.debian.org/archive/debian/20261125T000000Z trixie main' > /etc/apt/sources.list \
 && rm -f /etc/apt/sources.list.d/* \
 && apt-get update \
 && apt-get install -y --no-install-recommends \
      nasm binutils gcc libc6-dev gdb make file xxd strace ltrace python3 \
      valgrind llvm qemu-system-x86 qemu-user \
      gcc-aarch64-linux-gnu libc6-dev-arm64-cross gcc-riscv64-linux-gnu libc6-dev-riscv64-cross \
 && rm -rf /var/lib/apt/lists/*
RUN echo "set disassembly-flavor intel" >> /etc/gdb/gdbinit && echo "set debuginfod enabled off" >> /etc/gdb/gdbinit
ENV PATH=/repo/asm-practice/bin:$PATH
WORKDIR /repo/asm-practice/play
