#!/usr/bin/python3
# Writes the CRC-only part of filecopy-test.c (for the first commit) to argv[2].
import sys

s = open(sys.argv[1]).read()
start = s.index("static size_t chunk_count;\n")
end = s.index("int main(void)\n")
s = s[:start] + s[end:]
for line in ("    test_copy_file_regular();\n", "    test_copy_file_stream();\n",
             "#include <sys/mman.h>\n", "#include <sys/socket.h>\n",
             "#include <sys/types.h>\n", "#include <sys/wait.h>\n",
             "#include <unistd.h>\n", "#define _GNU_SOURCE\n"):
    assert s.count(line) == 1, line
    s = s.replace(line, "")
s = s.replace("/* Tests for Crc32_ComputeBuf() and copy_file() of libqubes-rpc-filecopy */",
              "/* Tests for Crc32_ComputeBuf() of libqubes-rpc-filecopy */")
open(sys.argv[2], "w").write(s)
