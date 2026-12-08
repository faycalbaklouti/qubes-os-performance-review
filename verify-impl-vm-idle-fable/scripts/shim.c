/* verifier shim: report the control vchan as full in the main agent process while a flag file exists */
#define _GNU_SOURCE
#include <dlfcn.h>
#include <stdlib.h>
#include <unistd.h>
int libvchan_buffer_space(void *ctrl)
{
    static int (*real)(void *);
    static pid_t main_pid;
    const char *flag = getenv("FABLE_FULL_FLAG");
    if (!real)
        real = (int (*)(void *))dlsym(RTLD_NEXT, "libvchan_buffer_space");
    if (!main_pid)
        main_pid = getpid();
    if (flag && getpid() == main_pid && access(flag, F_OK) == 0)
        return 0;
    return real(ctrl);
}
