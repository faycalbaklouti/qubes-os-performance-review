/* Deterministic test for per-cycle warnings in the Qubes PipeWire module.
 *
 * The module source is compiled into this binary.  libvchan and QubesDB are
 * stubbed, pw_stream_{dequeue,queue}_buffer are wrapped at link time
 * (-Wl,--wrap=...), and a custom spa_log counts the warnings that reach the
 * log.  The real-time process callbacks are then run N_CYCLES times in the
 * states that occur in practice:
 *   - capture with no microphone attached (vchan never has data),
 *   - capture when PipeWire has no free buffer,
 *   - playback while dom0 does not drain the vchan (vchan full).
 * Pass: at most one warning of each kind reaches the log.  Before the fix,
 * every cycle logs one warning, so the test fails with N_CYCLES warnings. */
#include "qubes-pw-module.c"

#define N_CYCLES 1000

/* ---- libvchan / QubesDB stubs (only what the module references) ---- */
libvchan_t *libvchan_server_init(int domain, int port, size_t read_min, size_t write_min)
{ (void)domain; (void)port; (void)read_min; (void)write_min; return NULL; }
int libvchan_send(libvchan_t *ctrl, const void *data, size_t size)
{ (void)ctrl; (void)data; return (int)size; }
int libvchan_read(libvchan_t *ctrl, void *data, size_t size)
{ (void)ctrl; (void)data; (void)size; return 0; }
int libvchan_recv(libvchan_t *ctrl, void *data, size_t size)
{ (void)ctrl; (void)data; (void)size; return 0; }
int libvchan_wait(libvchan_t *ctrl) { (void)ctrl; return 0; }
void libvchan_close(libvchan_t *ctrl) { (void)ctrl; }
EVTCHN libvchan_fd_for_select(libvchan_t *ctrl) { (void)ctrl; return -1; }
int libvchan_is_open(libvchan_t *ctrl) { (void)ctrl; return VCHAN_CONNECTED; }
int libvchan_data_ready(libvchan_t *ctrl) { (void)ctrl; return 0; }   /* no mic data */
int libvchan_buffer_space(libvchan_t *ctrl) { (void)ctrl; return 0; } /* vchan full */
qdb_handle_t qdb_open(char *vmname) { (void)vmname; return NULL; }
char *qdb_read(qdb_handle_t h, char *path, unsigned int *len)
{ (void)h; (void)path; (void)len; errno = ENOENT; return NULL; }
int qdb_watch(qdb_handle_t h, char *path) { (void)h; (void)path; return 0; }
int qdb_watch_fd(qdb_handle_t h) { (void)h; return -1; }

/* ---- wrapped pw_stream buffer functions ---- */
static bool no_buffers;
static uint8_t audio[16384];
static struct spa_chunk chunk;
static struct spa_data sdata = { .maxsize = sizeof(audio), .data = audio, .chunk = &chunk };
static struct spa_buffer sbuf = { .n_datas = 1, .datas = &sdata };
static struct pw_buffer pbuf = { .buffer = &sbuf, .requested = 1024 };

struct pw_buffer *__wrap_pw_stream_dequeue_buffer(struct pw_stream *stream);
struct pw_buffer *__wrap_pw_stream_dequeue_buffer(struct pw_stream *stream)
{
    (void)stream;
    if (no_buffers) {
        errno = EPIPE;
        return NULL;
    }
    chunk.offset = 0;
    chunk.size = 4096;
    return &pbuf;
}
int __wrap_pw_stream_queue_buffer(struct pw_stream *stream, struct pw_buffer *buffer);
int __wrap_pw_stream_queue_buffer(struct pw_stream *stream, struct pw_buffer *buffer)
{ (void)stream; (void)buffer; return 0; }
bool __wrap_pw_stream_is_driving(struct pw_stream *stream);
bool __wrap_pw_stream_is_driving(struct pw_stream *stream)
{ (void)stream; return false; }

/* ---- counting logger ---- */
static int n_underrun, n_overrun, n_nobuf;

static void count(enum spa_log_level level, const char *fmt, va_list args)
{
    char msg[512];
    if (level != SPA_LOG_LEVEL_WARN)
        return;
    vsnprintf(msg, sizeof(msg), fmt, args);
    if (strstr(msg, "Underrun"))
        n_underrun++;
    else if (strstr(msg, "Overrun"))
        n_overrun++;
    else if (strstr(msg, "out of capture buffers"))
        n_nobuf++;
}
static void t_logtv(void *o, enum spa_log_level l, const struct spa_log_topic *t,
                    const char *f, int line, const char *fn, const char *fmt, va_list a)
{ (void)o; (void)t; (void)f; (void)line; (void)fn; count(l, fmt, a); }
static void t_logt(void *o, enum spa_log_level l, const struct spa_log_topic *t,
                   const char *f, int line, const char *fn, const char *fmt, ...)
{ va_list a; va_start(a, fmt); t_logtv(o, l, t, f, line, fn, fmt, a); va_end(a); }
static void t_logv(void *o, enum spa_log_level l, const char *f, int line,
                   const char *fn, const char *fmt, va_list a)
{ t_logtv(o, l, NULL, f, line, fn, fmt, a); }
static void t_log(void *o, enum spa_log_level l, const char *f, int line,
                  const char *fn, const char *fmt, ...)
{ va_list a; va_start(a, fmt); t_logtv(o, l, NULL, f, line, fn, fmt, a); va_end(a); }

static const struct spa_log_methods t_methods = {
    SPA_VERSION_LOG_METHODS, .log = t_log, .logv = t_logv, .logt = t_logt, .logtv = t_logtv,
};
static struct spa_log t_log_iface;

int main(int argc, char **argv)
{
    pw_init(&argc, &argv);
    t_log_iface.iface = SPA_INTERFACE_INIT(SPA_TYPE_INTERFACE_Log, SPA_VERSION_LOG, &t_methods, NULL);
    t_log_iface.level = SPA_LOG_LEVEL_WARN;
    pw_log_set(&t_log_iface);
    pw_log_set_level(SPA_LOG_LEVEL_WARN);

    struct pw_loop *loop = pw_loop_new(NULL);
    if (!loop)
        return 2;
    struct impl *impl = calloc(1, sizeof(*impl));
    if (!impl)
        return 2;
    impl->data_system = loop->system;
    impl->frame_size = 4;
    struct qubes_stream *cap = &impl->stream[PW_DIRECTION_OUTPUT];
    struct qubes_stream *play = &impl->stream[PW_DIRECTION_INPUT];
    cap->impl = play->impl = impl;
    cap->direction = 1;
    play->direction = 0;
    cap->vchan = play->vchan = (libvchan_t *)(uintptr_t)1; /* never dereferenced by stubs */
    cap->stream = play->stream = (struct pw_stream *)(uintptr_t)1;

    for (int i = 0; i < N_CYCLES; i++)
        capture_stream_process(cap);        /* recording, no microphone attached */
    no_buffers = true;
    for (int i = 0; i < N_CYCLES; i++)
        capture_stream_process(cap);        /* no free capture buffer */
    no_buffers = false;
    for (int i = 0; i < N_CYCLES; i++)
        playback_stream_process(play);      /* vchan full */

    printf("cycles=%d underrun_warnings=%d nobuf_warnings=%d overrun_warnings=%d\n",
           N_CYCLES, n_underrun, n_nobuf, n_overrun);
    int ok = n_underrun == 1 && n_nobuf == 1 && n_overrun == 1;
    printf("%s\n", ok ? "PASS" : "FAIL (expected exactly 1 warning of each kind)");
    free(impl);
    pw_loop_destroy(loop);
    pw_deinit();
    return ok ? 0 : 1;
}
