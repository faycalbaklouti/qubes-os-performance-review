/* Library-level benchmark and interoperability check for libqubes-rpc-filecopy.
 *
 * Runs the packer (what qfile-agent does: qfile_pack_init, do_fs_walk,
 * notify_end_and_wait_for_result) and the unpacker (what qfile-unpacker does
 * after its chroot: do_unpack_ext) as two separate processes connected by two
 * socketpairs, one per direction, like a qrexec service gets them.  Each side
 * re-executes this program with its own LD_LIBRARY_PATH, so the sender and the
 * receiver can use different builds of the library.  The sender compares the
 * receiver's CRC at the end and exits with "checksum mismatch" if it differs.
 *
 * usage: fcpair SRC_DIR FILE DST_DIR ROUNDS SENDER_LIBDIR RECEIVER_LIBDIR
 *        (LIBDIR "-" = the system library, i.e. no LD_LIBRARY_PATH)
 * Output per round: throughput, CPU seconds (user+sys) per GiB for each side,
 * exit status of each side, and whether the copy is byte-identical.
 */
#define _GNU_SOURCE
#include <dlfcn.h>
#include <fcntl.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/resource.h>
#include <sys/socket.h>
#include <sys/stat.h>
#include <sys/wait.h>
#include <time.h>
#include <unistd.h>
#include "libqubes-rpc-filecopy.h"

static double now(void)
{
    struct timespec t;
    clock_gettime(CLOCK_MONOTONIC, &t);
    return t.tv_sec + t.tv_nsec / 1e9;
}

static double cpu(const struct rusage *r)
{
    return r->ru_utime.tv_sec + r->ru_utime.tv_usec / 1e6 +
           r->ru_stime.tv_sec + r->ru_stime.tv_usec / 1e6;
}

static void report_library(const char *role)
{
    Dl_info info;
    if (dladdr((void *)Crc32_ComputeBuf, &info) && info.dli_fname)
        fprintf(stderr, "  %s uses %s\n", role, info.dli_fname);
}

static pid_t spawn(char *self, char **args, const char *libdir, int in, int out)
{
    pid_t pid = fork();
    if (pid == 0) {
        dup2(in, 0);
        dup2(out, 1);
        for (int fd = 3; fd < 64; fd++)
            close(fd);
        if (strcmp(libdir, "-"))
            setenv("LD_LIBRARY_PATH", libdir, 1);
        else
            unsetenv("LD_LIBRARY_PATH");
        execv(self, args);
        _exit(127);
    }
    return pid;
}

static int same_content(const char *a, const char *b)
{
    static char ba[1 << 20], bb[1 << 20];
    int fa = open(a, O_RDONLY), fb = open(b, O_RDONLY), same = fa >= 0 && fb >= 0;
    while (same) {
        ssize_t na = read(fa, ba, sizeof ba), nb = read(fb, bb, sizeof bb);
        if (na != nb || na < 0 || memcmp(ba, bb, na))
            same = 0;
        if (na <= 0)
            break;
    }
    if (fa >= 0) close(fa);
    if (fb >= 0) close(fb);
    return same;
}

int main(int argc, char **argv)
{
    if (argc == 4 && !strcmp(argv[1], "--send")) {
        report_library("sender");
        if (chdir(argv[2]))
            _exit(3);
        qfile_pack_init();
        do_fs_walk(argv[3], 0);
        notify_end_and_wait_for_result();
        _exit(0);
    }
    if (argc == 3 && !strcmp(argv[1], "--recv")) {
        report_library("receiver");
        if (chdir(argv[2]))
            _exit(3);
        int pfd = open("/proc/self/fd", O_DIRECTORY | O_RDONLY | O_CLOEXEC);
        if (pfd >= 0)
            set_procfs_fd(pfd);
        _exit(do_unpack_ext(COPY_ALLOW_SYMLINKS | COPY_ALLOW_DIRECTORIES |
                            COPY_ALLOW_NON_CANONICAL_SYMLINKS) ? 1 : 0);
    }
    if (argc != 7) {
        fprintf(stderr, "usage: %s SRC_DIR FILE DST_DIR ROUNDS SENDER_LIBDIR RECEIVER_LIBDIR\n", argv[0]);
        return 2;
    }
    char self[4096], src[4096], dst[4096];
    ssize_t n = readlink("/proc/self/exe", self, sizeof self - 1);
    if (n <= 0)
        return 2;
    self[n] = 0;
    snprintf(src, sizeof src, "%s/%s", argv[1], argv[2]);
    snprintf(dst, sizeof dst, "%s/%s", argv[3], argv[2]);
    struct stat st;
    if (stat(src, &st)) {
        perror("stat");
        return 2;
    }
    double gib = (double)st.st_size / (1 << 30);
    int rounds = atoi(argv[4]), failures = 0;
    for (int r = 0; r < rounds; r++) {
        int data[2], status[2], sa, su;
        struct rusage ra, ru;
        unlink(dst);
        if (socketpair(AF_UNIX, SOCK_STREAM, 0, data) || socketpair(AF_UNIX, SOCK_STREAM, 0, status)) {
            perror("socketpair");
            return 2;
        }
        double t0 = now();
        char *recv_args[] = { self, "--recv", argv[3], NULL };
        char *send_args[] = { self, "--send", argv[1], argv[2], NULL };
        pid_t pu = spawn(self, recv_args, argv[6], data[1], status[1]);
        pid_t pa = spawn(self, send_args, argv[5], status[0], data[0]);
        close(data[0]); close(data[1]); close(status[0]); close(status[1]);
        wait4(pa, &sa, 0, &ra);
        wait4(pu, &su, 0, &ru);
        double dt = now() - t0;
        int ok = WIFEXITED(sa) && !WEXITSTATUS(sa) && WIFEXITED(su) && !WEXITSTATUS(su);
        int same = same_content(src, dst);
        failures += !(ok && same);
        printf("round %d: %s, %.0f MB/s, CPU s/GiB sender %.3f receiver %.3f "
               "(sender exit %d, receiver exit %d, copy %s)\n",
               r, ok && same ? "ok" : "FAILED", st.st_size / dt / 1e6, cpu(&ra) / gib,
               cpu(&ru) / gib, WIFEXITED(sa) ? WEXITSTATUS(sa) : -1,
               WIFEXITED(su) ? WEXITSTATUS(su) : -1, same ? "identical" : "DIFFERENT");
        fflush(stdout);
        unlink(dst);
    }
    return failures ? 1 : 0;
}
