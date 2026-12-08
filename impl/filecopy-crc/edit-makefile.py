#!/usr/bin/python3
# Adds the filecopy-test program to qrexec-lib/Makefile ("make check") and .gitignore.
p = "qrexec-lib/Makefile"
s = open(p).read()
old = """validator-test: validator-test.o ./$(pure_lib).$(pure_sover)
	libs=$$(pkg-config --libs icu-uc) && $(CC) '-Wl,-rpath,$$ORIGIN' $(LDFLAGS) -o $@ $^ $$libs
"""
new = old + """filecopy-test: filecopy-test.o ./libqubes-rpc-filecopy.so.$(SO_VER) ./$(pure_lib).$(pure_sover)
	$(CC) '-Wl,-rpath,$$ORIGIN' $(LDFLAGS) -o $@ $^
"""
assert s.count(old) == 1
s = s.replace(old, new)
old2 = """validator-test: CFLAGS += -UNDEBUG -std=gnu17
check: validator-test
	LD_LIBRARY_PATH=. ./validator-test
"""
new2 = """validator-test: CFLAGS += -UNDEBUG -std=gnu17
filecopy-test: CFLAGS += -UNDEBUG -std=gnu17
check: validator-test filecopy-test
	LD_LIBRARY_PATH=. ./validator-test
	LD_LIBRARY_PATH=. ./filecopy-test
"""
assert s.count(old2) == 1
s = s.replace(old2, new2)
open(p, "w").write(s)

g = ".gitignore"
s = open(g).read()
old3 = "/qrexec-lib/validator-test\n"
assert s.count(old3) == 1
s = s.replace(old3, old3 + "/qrexec-lib/filecopy-test\n")
open(g, "w").write(s)
