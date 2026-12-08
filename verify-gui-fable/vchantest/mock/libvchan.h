#pragma once
#include <stdbool.h>
#include <stddef.h>
typedef struct libvchan libvchan_t;
int libvchan_write(libvchan_t *c, const void *d, size_t s);
int libvchan_read(libvchan_t *c, void *d, size_t s);
int libvchan_buffer_space(libvchan_t *c);
int libvchan_data_ready(libvchan_t *c);
int libvchan_is_open(libvchan_t *c);
int libvchan_fd_for_select(libvchan_t *c);
int libvchan_wait(libvchan_t *c);
void libvchan_close(libvchan_t *c);
void libvchan_set_blocking(libvchan_t *c, bool b);
