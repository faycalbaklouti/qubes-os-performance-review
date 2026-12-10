/*
 * Container dry run only (no Xen): LD_PRELOAD stand-in for the four libxengnttab calls the dummyqbs
 * driver makes, so its Xorg can start without /dev/xen/gntalloc from the kernel.
 *
 * Like the gntalloc driver, every allocation gets a new file offset from a counter that only grows and
 * is mapped from a file called /dev/xen/gntalloc, so the lab's abmeas.py counts "new gntalloc mappings"
 * and the "index advance" exactly as it does in a qube. The memory is ordinary shared memory: nothing is
 * granted to anyone, and CPU numbers measured with this stand-in say nothing about Xen.
 */
#define _GNU_SOURCE
#include <fcntl.h>
#include <stdint.h>
#include <stdlib.h>
#include <sys/mman.h>
#include <unistd.h>

#define PAGE 4096
#define MAX_LIVE 65536

struct fake_gntshr {
    int fd;
    uint64_t next;
};

static struct {
    void *addr;
    uint64_t offset;
    size_t len;
} live[MAX_LIVE];

void *xengntshr_open(void *logger, unsigned flags);
int xengntshr_close(void *xgs);
void *xengntshr_share_pages(void *xgs, uint32_t domid, int count, uint32_t *refs, int writable);
int xengntshr_unshare(void *xgs, void *start_address, uint32_t count);

void *xengntshr_open(void *logger, unsigned flags)
{
    struct fake_gntshr *h = calloc(1, sizeof(*h));

    (void)logger;
    (void)flags;
    if (h == NULL)
        return NULL;
    h->fd = open("/dev/xen/gntalloc", O_RDWR | O_CREAT | O_CLOEXEC, 0600);
    if (h->fd < 0) {
        free(h);
        return NULL;
    }
    return h;
}

int xengntshr_close(void *xgs)
{
    struct fake_gntshr *h = xgs;

    if (h != NULL) {
        close(h->fd);
        free(h);
    }
    return 0;
}

void *xengntshr_share_pages(void *xgs, uint32_t domid, int count, uint32_t *refs, int writable)
{
    struct fake_gntshr *h = xgs;
    size_t len = (size_t)count * PAGE;
    void *p;
    int i;

    (void)domid;
    (void)writable;
    for (i = 0; i < MAX_LIVE && live[i].addr != NULL; i++)
        ;
    if (count <= 0 || i == MAX_LIVE || ftruncate(h->fd, (off_t)(h->next + len)) < 0)
        return NULL;
    p = mmap(NULL, len, PROT_READ | PROT_WRITE, MAP_SHARED, h->fd, (off_t)h->next);
    if (p == MAP_FAILED)
        return NULL;
    for (int j = 0; j < count; j++)
        refs[j] = (uint32_t)(h->next / PAGE) + (uint32_t)j + 1;
    live[i].addr = p;
    live[i].offset = h->next;
    live[i].len = len;
    h->next += len;
    return p;
}

int xengntshr_unshare(void *xgs, void *start_address, uint32_t count)
{
    struct fake_gntshr *h = xgs;

    for (int i = 0; i < MAX_LIVE; i++) {
        if (live[i].addr == start_address && live[i].len == (size_t)count * PAGE) {
            munmap(start_address, live[i].len);
            fallocate(h->fd, FALLOC_FL_PUNCH_HOLE | FALLOC_FL_KEEP_SIZE, (off_t)live[i].offset, (off_t)live[i].len);
            live[i].addr = NULL;
            return 0;
        }
    }
    return -1;
}
