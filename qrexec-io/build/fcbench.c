/* Lab/real-hardware microbenchmark: the file-copy packer and unpacker of
 * libqubes-rpc-filecopy (the code qfile-agent and qfile-unpacker run), connected by a
 * socketpair in one qube, without qrexec, mount or chroot. Source: a sparse file (no disk
 * read), destination: a tmpfs directory (no disk write). Choose the library with
 * LD_LIBRARY_PATH.  usage: fcbench SRC_DIR FILE DST_DIR ROUNDS */
#define _GNU_SOURCE
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
#include <fcntl.h>
#include <time.h>
#include <sys/socket.h>
#include <sys/wait.h>
#include <sys/resource.h>
#include <sys/stat.h>
#include "libqubes-rpc-filecopy.h"

static double now(void) { struct timespec t; clock_gettime(CLOCK_MONOTONIC, &t); return t.tv_sec + t.tv_nsec / 1e9; }
static double cpu(const struct rusage *r) {
    return r->ru_utime.tv_sec + r->ru_utime.tv_usec / 1e6 + r->ru_stime.tv_sec + r->ru_stime.tv_usec / 1e6;
}

int main(int argc, char **argv) {
    if (argc != 5) { fprintf(stderr, "usage: %s SRC_DIR FILE DST_DIR ROUNDS\n", argv[0]); return 2; }
    const char *src_dir = argv[1], *file = argv[2], *dst = argv[3];
    int rounds = atoi(argv[4]);
    char path[4096];
    struct stat st;
    snprintf(path, sizeof path, "%s/%s", src_dir, file);
    if (stat(path, &st)) { perror("stat"); return 2; }
    double gib = (double)st.st_size / (1 << 30);
    for (int r = 0; r < rounds; r++) {
        /* two socketpairs, one per direction, as qrexec gives a service (libqrexec/exec.c) */
        int data[2], status[2];
        snprintf(path, sizeof path, "%s/%s", dst, file);
        unlink(path);
        if (socketpair(AF_UNIX, SOCK_STREAM, 0, data) || socketpair(AF_UNIX, SOCK_STREAM, 0, status)) {
            perror("socketpair"); return 2;
        }
        double t0 = now();
        pid_t pu = fork();
        if (pu == 0) {
            dup2(data[1], 0); dup2(status[1], 1);
            close(data[0]); close(data[1]); close(status[0]); close(status[1]);
            if (chdir(dst)) _exit(3);
            int pfd = open("/proc/self/fd", O_DIRECTORY | O_RDONLY | O_CLOEXEC);
            if (pfd >= 0) set_procfs_fd(pfd);
            _exit(do_unpack_ext(COPY_ALLOW_SYMLINKS | COPY_ALLOW_DIRECTORIES | COPY_ALLOW_NON_CANONICAL_SYMLINKS) ? 1 : 0);
        }
        pid_t pa = fork();
        if (pa == 0) {
            dup2(status[0], 0); dup2(data[0], 1);
            close(data[0]); close(data[1]); close(status[0]); close(status[1]);
            if (chdir(src_dir)) _exit(3);
            qfile_pack_init();
            do_fs_walk(file, 0);
            notify_end_and_wait_for_result();
            _exit(0);
        }
        close(data[0]); close(data[1]); close(status[0]); close(status[1]);
        int sa, su; struct rusage ra, ru;
        wait4(pa, &sa, 0, &ra);
        wait4(pu, &su, 0, &ru);
        double dt = now() - t0;
        struct stat dst_st;
        int ok = WIFEXITED(sa) && !WEXITSTATUS(sa) && WIFEXITED(su) && !WEXITSTATUS(su) &&
                 !stat(path, &dst_st) && dst_st.st_size == st.st_size;
        printf("round %d: %s %.0f MB/s, CPU s/GiB sender %.3f receiver %.3f (sender rc %d, receiver rc %d)\n",
               r, ok ? "ok" : "FAILED", st.st_size / dt / 1e6, cpu(&ra) / gib, cpu(&ru) / gib,
               WEXITSTATUS(sa), WEXITSTATUS(su));
        unlink(path);
    }
    return 0;
}
